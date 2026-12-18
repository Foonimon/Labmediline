"""운영 시작 시 적용할 migration 이 남아 있으면, 그 직전에 DB 전체 논리 백업 + 임시 클러스터 복원 시험(Owner 2026-12-18 '백업도 니가 하고').

start.sh 가 `alembic upgrade head` 앞에서 실행한다.
- 종료 코드 0: 대기 migration 없음(백업 생략) 또는 백업·복원 시험 통과 → migration 진행.
- 종료 코드 1: 백업 도구 없음·덤프 실패·복원 시험 불일치 → start.sh 가 이번 시작에서 migration 을 건너뛴다(앱은 기존 구조로 계속).
백업 본문은 app.backup.run 과 같다(스냅샷 pg_dump -Fc → pg_restore --list → 임시 PG18 클러스터 복원 → revision·행 수·핵심 표 해시·참조 대조).
migration 직전 덤프는 일일 덤프 회전(최근 2개)과 별도로 `_backups/premigration/` 에 최근 KEEP 개를 보관한다.
"""
import json
import shutil
import sys

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text

from app import backup
from app.config import BACKEND_DIR, get_settings

KEEP = 5


def revisions() -> tuple[str | None, str]:
    head = ScriptDirectory.from_config(Config(str(BACKEND_DIR / "alembic.ini"))).get_current_head()
    eng = create_engine(get_settings().database_url)
    try:
        with eng.connect() as c:
            has = c.execute(text("select to_regclass('public.alembic_version')")).scalar()
            cur = c.execute(text("select version_num from alembic_version")).scalar() if has else None
    finally:
        eng.dispose()
    return cur, head


def keep_copy(res: dict, cur: str, head: str) -> str:
    """검증된 덤프를 premigration/ 에 복사(일일 회전에 지워지지 않게). 최근 KEEP 개만."""
    src = backup.backup_dir() / res["dump"]["file"]
    d = backup.backup_dir() / "premigration"
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"{cur}-to-{head}-{src.name}"
    shutil.copy2(src, dst)
    if src.with_suffix(".json").exists():
        shutil.copy2(src.with_suffix(".json"), dst.with_suffix(".json"))
    for old in sorted(d.glob("*.dump"))[:-KEEP]:
        old.unlink(missing_ok=True)
        old.with_suffix(".json").unlink(missing_ok=True)
    return dst.name


def main() -> int:
    cur, head = revisions()
    if cur is None:
        print("[pre-migration] 빈 DB(첫 설치) — 백업할 데이터 없음, migration 진행", flush=True)
        return 0
    if cur == head:
        print(f"[pre-migration] 대기 migration 없음(현재 {cur}) — 백업 생략", flush=True)
        return 0
    if not backup.available():
        print(f"[pre-migration] PostgreSQL 18 백업 도구 없음 — {cur}→{head} migration 보류", file=sys.stderr, flush=True)
        return 1
    print(f"[pre-migration] {cur}→{head} 적용 전 전체 백업·복원 시험 시작", flush=True)
    res = backup.run(restore=True, reason=f"pre-migration {cur}->{head}")
    if not res.get("ok"):
        print(f"[pre-migration] 백업·복원 시험 실패 — migration 보류: {json.dumps({k: res.get(k) for k in ('error', 'status')}, ensure_ascii=False)}",
              file=sys.stderr, flush=True)
        return 1
    kept = keep_copy(res, cur, head)
    d = res["dump"]
    print(f"[pre-migration] 통과 — 덤프 {d['file']} {d['bytes']}B sha256={d['sha256'][:12]} 표 {d['tables']}개·행 {d['rows']} "
          f"복원 시험 OK, 보존본 premigration/{kept} → migration 진행", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
