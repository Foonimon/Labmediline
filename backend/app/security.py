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
# Owner 2026-12-21: 고객사 관리자는 관리자와 같은 범위(기록·일정·관리·데이터 품질)를 조회·쓰기 모두 한다('쓰기도 허용').
SUPERVISOR_SELF_PATHS = ("/api/auth/",)    # 본인 로그인·비밀번호·로그아웃은 실제 역할 그대로
SUPERVISOR_DENY = (                        # 조회·쓰기 모두 금지: 중앙 AI(Hermes)·SR 전산화본 가져오기·SR 거래처 후보·SR OCR 재분석, 직원 대화(채팅)
    "/api/admin/hermes", "/api/admin/sr-transcript", "/api/admin/sr-reprocess", "/api/admin/sr/",
    "/api/sessions", "/api/v1/agent", "/api/personal-agent", "/api/me/", "/api/web-search/", "/api/monitor/checkpoints",
)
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
    if user.role == SUPERVISOR:
        return _supervisor_view(request, db, user)
    return user


def _supervisor_view(request: Request, db: Session, user: User) -> User:
    """고객사 관리자: 제외 목록은 거부. 본인 계정 경로는 실제 역할 그대로. 그 밖에는 '관리자 범위' 사본(role=ADMIN, real_role=SUPERVISOR)으로 처리한다.
    사본은 DB 세션 밖 객체라 역할 값이 DB 에 저장될 수 없다(DB 의 역할은 SUPERVISOR 그대로). 관리자·고객사 관리자 역할 부여는 users API 가 막는다."""
    path = request.url.path
    if path.startswith(SUPERVISOR_DENY):
        raise HTTPException(403, detail={"code": "SUPERVISOR_EXCLUDED", "message": "고객사 관리자 계정에서는 쓸 수 없는 화면입니다"})
    if path.startswith(SUPERVISOR_SELF_PATHS):
        return user
    view = User(user_id=user.user_id, org_id=user.org_id, email=user.email, name=user.name, role="ADMIN", department=user.department,
                password_hash="", active=True, ai_test_enabled=False, must_change_password=user.must_change_password, created_at=user.created_at)
    view.real_role = SUPERVISOR
    return view


def is_supervisor(user) -> bool:
    """조회 전용 관리자 사본 포함. 대화 원문처럼 고객사 관리자에게 가릴 내용을 판정할 때 쓴다."""
    return getattr(user, "real_role", getattr(user, "role", None)) == SUPERVISOR


def require_oversight(user: User = Depends(current_user)) -> User:
    """직원 활용 현황: 관리자 또는 고객사 관리자."""
    if user.role not in ("ADMIN", SUPERVISOR):
        raise HTTPException(403, detail={"code": "DENIED", "message": "관리자 또는 고객사 관리자 권한이 필요합니다"})
    return user


def can_manage_data(user) -> bool:
    """데이터 통합 관리(업로드·매핑·검수·승인): 관리자, 또는 설정(staff_data_integration)이 켜졌을 때 모든 직원. 고객사 관리자는 조회만."""
    return user.role == "ADMIN" or (user.role == "STAFF" and get_settings().staff_data_integration)


def require_data_manager(user: User = Depends(current_user)) -> User:
    if not can_manage_data(user):
        raise HTTPException(403, detail={"code": "DENIED", "message": "데이터 통합 관리 권한이 필요합니다"})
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
