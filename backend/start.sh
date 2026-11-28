#!/bin/sh
# 컨테이너 시작(Railway 등 단일 서비스 배포용): DB 마이그레이션 → 운영 관리자 초기화(멱등) → 원본 처리 worker(백그라운드) → API
# docker-compose 는 api/worker 서비스에 자체 command 를 지정하므로 이 스크립트를 쓰지 않는다.
set -e
if [ -n "$RAILWAY_ENVIRONMENT" ] && [ -z "$DATABASE_URL" ]; then
  echo "[start] 오류: DATABASE_URL 이 비어 있습니다 — api Variables 에서 DATABASE_URL 을 Postgres 참조(Add Reference → Postgres → DATABASE_URL)로 다시 지정하세요" >&2
  exit 1
fi
alembic upgrade head
python -m scripts.ops_init
if [ "${RUN_WORKER:-true}" = "true" ]; then
  python -m app.ingest.worker &
fi
# Railway 내부망(private networking)은 IPv6 — IPv6 가 있으면 '::'(IPv4·IPv6 모두 수신), 없으면 0.0.0.0
if [ -z "$HOST" ]; then
  if [ -s /proc/net/if_inet6 ]; then HOST="::"; else HOST="0.0.0.0"; fi
fi
echo "[start] listen $HOST:${PORT:-8000}"
exec uvicorn app.main:app --host "$HOST" --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
