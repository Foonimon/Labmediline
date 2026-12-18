import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import User, UserCustomerScope, Customer

COOKIE = "lm_session"
SUPERVISOR = "SUPERVISOR"   # 고객사 관리자(조회 전용)
SUPERVISOR_PATHS = ("/api/auth/", "/api/oversight/")
ALG = "HS256"


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=12)).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


def issue_token(user: User) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user.user_id), "org": str(user.org_id), "role": user.role, "iat": now, "exp": now + timedelta(minutes=s.token_ttl_minutes),
               "jti": uuid.uuid4().hex}
    return jwt.encode(payload, s.secret_key, algorithm=ALG)


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, detail={"code": "UNAUTHENTICATED", "message": "로그인이 필요합니다"})
    try:
        payload = jwt.decode(token, get_settings().secret_key, algorithms=[ALG])
    except jwt.PyJWTError:
        raise HTTPException(401, detail={"code": "UNAUTHENTICATED", "message": "세션이 만료되었습니다"})
    user = db.get(User, uuid.UUID(payload["sub"]))
    if not user or not user.active or str(user.org_id) != payload.get("org"):
        raise HTTPException(401, detail={"code": "UNAUTHENTICATED", "message": "비활성 계정"})
    # CSRF 방어: 상태 변경 요청은 동일 출처 커스텀 헤더 필수 (SameSite=Lax 쿠키와 병행)
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-requested-with") != "labmediline":
        raise HTTPException(403, detail={"code": "CSRF", "message": "요청 헤더 누락"})
    # Owner 2026-12-18: 고객사 관리자(SUPERVISOR)는 조회 전용 — 직원 활용 현황(/api/oversight)과 본인 로그인·비밀번호만.
    # 그 밖의 업무 API(채팅·등록·수정·관리자 기능)는 역할 검사 누락과 관계없이 여기서 모두 거부한다.
    if user.role == SUPERVISOR and not request.url.path.startswith(SUPERVISOR_PATHS):
        raise HTTPException(403, detail={"code": "SUPERVISOR_READ_ONLY", "message": "고객사 관리자 계정은 직원 활용 현황 조회만 할 수 있습니다"})
    return user


def require_oversight(user: User = Depends(current_user)) -> User:
    """직원 활용 현황: 관리자 또는 고객사 관리자."""
    if user.role not in ("ADMIN", SUPERVISOR):
        raise HTTPException(403, detail={"code": "DENIED", "message": "관리자 또는 고객사 관리자 권한이 필요합니다"})
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != "ADMIN":
        raise HTTPException(403, detail={"code": "DENIED", "message": "관리자 권한이 필요합니다"})
    return user


def allowed_customer_ids(db: Session, user: User) -> set[uuid.UUID]:
    from .config import get_settings
    if get_settings().all_staff_all_customers:  # Owner 2026-12-07: 거래처 DB 권한 전 직원 허용(개별 범위 행은 보존, 설정으로 되돌림)
        return set(db.scalars(select(Customer.customer_id).where(Customer.org_id == user.org_id)))
    scoped = set(db.scalars(select(UserCustomerScope.customer_id).where(UserCustomerScope.user_id == user.user_id)))
    if scoped and user.role != "ADMIN":
        return scoped
    return set(db.scalars(select(Customer.customer_id).where(Customer.org_id == user.org_id)))
