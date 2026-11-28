"""운영 배포 첫 기동 시 조직·관리자 계정 생성(합성 데이터 없음). 이미 사용자가 있으면 아무것도 하지 않는다.

환경변수: OPS_ADMIN_EMAIL, OPS_ADMIN_PASSWORD(10자 이상), OPS_ADMIN_NAME(선택), OPS_ORG_NAME(선택)
Railway 등에서 start.sh 가 매 기동 시 호출한다(멱등). 비밀번호는 로그에 출력하지 않는다.
"""
import os

from sqlalchemy import func, select

from app.config import get_settings
from app.db import SessionLocal
from app.models import Agent, Org, User
from app.security import hash_password


def main():
    db = SessionLocal()
    try:
        if db.scalar(select(func.count()).select_from(User)):
            print("[ops_init] 사용자가 이미 있어 건너뜀")
            return
        email, pw = os.environ.get("OPS_ADMIN_EMAIL", "").strip(), os.environ.get("OPS_ADMIN_PASSWORD", "")
        if not email or len(pw) < 10:
            print("[ops_init] 경고: DB 가 비어 있지만 OPS_ADMIN_EMAIL / OPS_ADMIN_PASSWORD(10자 이상)가 없어 관리자를 만들지 않음")
            return
        org = db.scalar(select(Org)) or Org(name=os.environ.get("OPS_ORG_NAME", "Labmediline"))
        db.add(org)
        db.flush()
        u = User(org_id=org.org_id, email=email, name=os.environ.get("OPS_ADMIN_NAME", "관리자"), role="ADMIN", department="관리",
                 password_hash=hash_password(pw))
        db.add(u)
        db.flush()
        db.add(Agent(user_id=u.user_id, org_id=org.org_id, policy_version=get_settings().policy_version))
        db.commit()
        print(f"[ops_init] 조직·관리자 계정 생성: {email}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
