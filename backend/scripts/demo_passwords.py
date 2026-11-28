"""임시 공개 검수(터널)용: 데모 계정 비밀번호를 무작위 값으로 교체한다.

- 대상: fixture_data.USERS 의 합성 데모 계정만 (그 외 계정은 건드리지 않음)
- 새 비밀번호는 화면에 1회 출력하고 storage/demo_credentials.txt(Git 제외)에 저장
- seed --reset 을 다시 실행하면 기본 비밀번호로 돌아가므로, 공개 전 항상 이 스크립트를 마지막에 실행
실행: python -m scripts.demo_passwords            (무작위 — 임시 공개 검수용)
      python -m scripts.demo_passwords --default  (기본 데모 비밀번호로 복원 — 로컬 전용, 공개 모드에서는 거부)
"""
import sys
import secrets
import string
from datetime import datetime, timezone

from sqlalchemy import select

from app.audit import audit
from app.config import get_settings
from app.db import SessionLocal
from app.models import User
from app.security import hash_password
from scripts.fixture_data import DEMO_PASSWORD, USERS

ALPHABET = string.ascii_letters + string.digits


def main():
    default = "--default" in sys.argv
    if default and get_settings().public_demo:
        raise SystemExit("공개 검수 모드(PUBLIC_DEMO=true)에서는 기본 비밀번호로 되돌릴 수 없습니다 — 로컬 모드로 전환 후 실행")
    db = SessionLocal()
    out = []
    try:
        for email, *_ in USERS:
            u = db.scalar(select(User).where(User.email == email))
            if not u:
                print(f"[demo_passwords] {email} 없음 — 먼저 seed 실행")
                continue
            pw = DEMO_PASSWORD if default else "".join(secrets.choice(ALPHABET) for _ in range(14))
            u.password_hash = hash_password(pw)
            audit(db, org_id=u.org_id, actor_id=None, action="auth.password_rotated", target_type="user", target_id=u.user_id,
                  detail={"reason": "local_default" if default else "public_demo_review"})
            out.append((email, pw))
        db.commit()
    finally:
        db.close()
    path = get_settings().storage_dir / "demo_credentials.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# 임시 검수용 계정 ({datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC) — 공유는 검수자에게만, 검수 후 터널 종료"]
    lines += [f"{e}\t{p}" for e, p in out]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"[demo_passwords] 저장: {path}")


if __name__ == "__main__":
    main()
