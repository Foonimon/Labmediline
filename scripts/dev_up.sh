#!/bin/bash
# 로컬 개발 스택 기동(컨테이너 재시작 후 복구용): Docker DB → migration → API(job loop 내장)·수입 worker·Next dev.
# 데이터는 유지한다(seed 하지 않음). 처음이거나 초기화가 필요하면: cd backend && .venv/bin/python -m scripts.seed --reset
set -u
cd "$(dirname "$0")/.."
if ! docker info >/dev/null 2>&1; then
  if ! pgrep -x dockerd >/dev/null; then
    # 컨테이너 재시작 후 남은 pid 파일 정리(해당 프로세스가 살아 있지 않을 때만)
    for f in /var/run/docker.pid /var/run/docker/containerd/containerd.pid; do
      [ -f "$f" ] && ! kill -0 "$(cat "$f" 2>/dev/null)" 2>/dev/null && rm -f "$f"
    done
    (dockerd >/tmp/dockerd.log 2>&1 &)
  fi
  for i in $(seq 1 40); do docker info >/dev/null 2>&1 && break; sleep 1; done
fi
docker compose up -d db >/dev/null 2>&1
for i in $(seq 1 40); do docker compose exec -T db pg_isready -q 2>/dev/null && break; sleep 1; done
cd backend
.venv/bin/alembic upgrade head 2>&1 | tail -1
pkill -f "uvicorn app.main:app --port 8000" 2>/dev/null; pkill -f "app.ingest.worker" 2>/dev/null
(nohup .venv/bin/uvicorn app.main:app --port 8000 >/tmp/api.log 2>&1 &)
(nohup .venv/bin/python -m app.ingest.worker >/tmp/worker.log 2>&1 &)
pgrep -f "next dev" >/dev/null || (cd ../frontend && nohup npm run dev >/tmp/web.log 2>&1 &)
for i in $(seq 1 30); do curl -sf -m 5 http://127.0.0.1:8000/api/health >/dev/null && break; sleep 1; done
echo "api: $(curl -s -m 5 -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/api/health) · web: $(curl -s -m 60 -o /dev/null -w '%{http_code}' http://127.0.0.1:3000/login)"
