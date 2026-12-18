#!/bin/sh
# 컨테이너 시작(Railway 등 단일 서비스 배포용): DB 마이그레이션 → 운영 관리자 초기화(멱등) → 원본 처리 worker(백그라운드) → API
# docker-compose 는 api/worker 서비스에 자체 command 를 지정하므로 이 스크립트를 쓰지 않는다.
set -e
if [ -n "$RAILWAY_ENVIRONMENT" ] && [ -z "$DATABASE_URL" ]; then
  echo "[start] 오류: DATABASE_URL 이 비어 있습니다 — api Variables 에서 DATABASE_URL 을 Postgres 참조(Add Reference → Postgres → DATABASE_URL)로 다시 지정하세요" >&2
  exit 1
fi
# Owner 2026-12-18: 적용할 migration 이 있으면 직전에 DB 전체 백업 + 복원 시험. 실패하면 이번에는 구조를 바꾸지 않고 기존 구조로 계속 실행.
if python -m scripts.pre_migration_backup; then
  alembic upgrade head
else
  echo "[start] 경고: migration 직전 백업·복원 시험 실패 — migration 을 적용하지 않았습니다(관리자 확인 필요)" >&2
fi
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
