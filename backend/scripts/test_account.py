"""임시 외부 AI 시험용 테스트 계정 생성(또는 비밀번호 재설정).

사용: python -m scripts.test_account --email test.ai@labmediline.local [--name "AI 시험"] [--password ...]
- 비밀번호를 주지 않으면 무작위로 만들어 한 번만 출력한다(DB 에는 해시만 저장).
- 이 계정 이메일을 .env 의 TEST_AI_USERS 에 넣어야 외부 AI 시험 응답을 쓸 수 있다(다른 계정은 DEMO 고정).
- 역할은 STAFF(관리자 권한 없음). 거래처 범위를 줄이려면 --scope "거래처명1,거래처명2" (정확한 이름).
"""
import argparse
import secrets

from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.models import Agent, Customer, Org, User, UserCustomerScope
from app.security import hash_password


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--email", required=True)
    ap.add_argument("--name", default="AI 시험 계정")
    ap.add_argument("--password")
    ap.add_argument("--scope", default="")
    a = ap.parse_args()
    pw = a.password or ("Test-" + secrets.token_urlsafe(9))
    db = SessionLocal()
    org = db.scalar(select(Org))
    if not org:
        raise SystemExit("조직이 없습니다 — 먼저 운영 적재(ops_load)를 실행하세요")
    u = db.scalar(select(User).where(User.email == a.email))
    if u:
        u.password_hash, u.active = hash_password(pw), True
        print("기존 계정 비밀번호를 재설정했습니다")
    else:
        u = User(org_id=org.org_id, email=a.email, name=a.name, role="STAFF", department="시험", password_hash=hash_password(pw))
        db.add(u)
        db.flush()
        db.add(Agent(user_id=u.user_id, org_id=org.org_id, policy_version=get_settings().policy_version))
        print("테스트 계정을 만들었습니다")
    for name in [n.strip() for n in a.scope.split(",") if n.strip()]:
        c = db.scalar(select(Customer).where(Customer.org_id == org.org_id, Customer.canonical_name == name))
        if not c:
            raise SystemExit(f"거래처 없음: {name}")
        if not db.scalar(select(UserCustomerScope).where(UserCustomerScope.user_id == u.user_id, UserCustomerScope.customer_id == c.customer_id)):
            db.add(UserCustomerScope(user_id=u.user_id, customer_id=c.customer_id))
    db.commit()
    print(f"아이디: {a.email}")
    if not a.password:
        print(f"비밀번호: {pw}   (이 출력에서만 확인 가능)")


if __name__ == "__main__":
    main()
