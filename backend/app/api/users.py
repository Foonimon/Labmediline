"""직원 계정 관리(관리자) + 본인 비밀번호 변경 (Owner 2026-11-28: 일반 팀원도 웹 채팅으로 장비 등록·AI 사용).

- 관리자: 계정 생성(임시 비밀번호 1회 표시) · 역할/부서/이름 · AI 시험 허용 · 비활성화 · 비밀번호 재설정.
- 본인: 현재 비밀번호 확인 후 변경(임시 비밀번호로 로그인하면 변경 안내).
- 자기 자신의 관리자 권한 해제·비활성화는 막는다(관리자 0명 방지). 비밀번호는 응답·로그·감사 기록에 남기지 않는다(임시 비밀번호 생성 응답 1회 제외).
"""
import re
import secrets

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import get_settings
from ..db import get_db
from ..models import Agent, User
from ..security import is_supervisor, current_user, hash_password, require_admin, verify_password
from .common import err, parse_uuid, row

router = APIRouter(tags=["users"])
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _temp_password() -> str:
    return "Lm-" + secrets.token_urlsafe(9)


def _dict(u: User) -> dict:
    return row(u, "user_id", "email", "name", "role", "department", "active", "ai_test_enabled", "must_change_password", "created_at")


class UserIn(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    name: str = Field(min_length=1, max_length=100)
    role: str = "STAFF"
    department: str = ""
    ai_test_enabled: bool = False


class UserPatch(BaseModel):
    name: str | None = Field(default=None, max_length=100)
    department: str | None = Field(default=None, max_length=100)
    role: str | None = None
    active: bool | None = None
    ai_test_enabled: bool | None = None


class PasswordIn(BaseModel):
    current: str
    new: str = Field(min_length=10, max_length=200)


@router.get("/api/admin/users")
def list_users(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    us = db.scalars(select(User).where(User.org_id == admin.org_id).order_by(User.active.desc(), User.role, User.name)).all()
    from ..providers.test_ai import api_key

    s = get_settings()
    return {"items": [_dict(u) for u in us], "total_count": len(us),
            "ai": {"enabled": bool(s.test_ai_enabled and api_key("test_gemini")), "all_users": "*" in s.test_ai_users}}


@router.post("/api/admin/users")
def create_user(body: UserIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise err(422, "INVALID", "이메일 형식이 아닙니다")
    if body.role not in ("STAFF", "ADMIN", "SUPERVISOR"):
        raise err(422, "INVALID", "역할은 STAFF(직원)·ADMIN(관리자)·SUPERVISOR(고객사 관리자)")
    if is_supervisor(admin) and body.role != "STAFF":   # 고객사 관리자는 직원 계정만 — 관리자 권한 부여로 제외 화면(Hermes 등)에 닿지 않게
        raise err(403, "SUPERVISOR_LIMIT", "고객사 관리자는 직원(STAFF) 계정만 만들 수 있습니다")
    if db.scalar(select(User).where(func.lower(User.email) == email)):
        raise err(409, "DUPLICATE", "이미 등록된 이메일입니다")
    pw = _temp_password()
    supervisor = body.role == "SUPERVISOR"   # 고객사 관리자: 조회 전용 — 개인 AI 에이전트·AI 시험 허용 없음
    u = User(org_id=admin.org_id, email=email, name=body.name.strip(), role=body.role, department=body.department.strip(),
             password_hash=hash_password(pw), ai_test_enabled=body.ai_test_enabled and not supervisor, must_change_password=True)
    db.add(u)
    db.flush()
    if not supervisor:
        db.add(Agent(user_id=u.user_id, org_id=admin.org_id, policy_version=get_settings().policy_version))  # 직원별 개인 에이전트 1개
    audit(db, org_id=admin.org_id, actor_id=admin.user_id, action="user.create", target_type="user", target_id=u.user_id,
          detail={"email": email, "role": body.role, "ai_test_enabled": body.ai_test_enabled})
    db.commit()
    return _dict(u) | {"temp_password": pw}


@router.patch("/api/admin/users/{user_id}")
def patch_user(user_id: str, body: UserPatch, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = db.get(User, parse_uuid(user_id, "사용자"))
    if not u or u.org_id != admin.org_id:
        raise err(404, "NOT_FOUND", "사용자 없음")
    if u.user_id == admin.user_id and (body.active is False or (body.role and body.role != "ADMIN")):
        raise err(409, "SELF", "본인 계정의 관리자 권한 해제·비활성화는 할 수 없습니다")
    if is_supervisor(admin) and (u.role != "STAFF" or (body.role is not None and body.role != "STAFF")):
        raise err(403, "SUPERVISOR_LIMIT", "고객사 관리자는 직원(STAFF) 계정만 바꿀 수 있고 관리자 권한은 줄 수 없습니다")
    if body.role is not None and body.role not in ("STAFF", "ADMIN", "SUPERVISOR"):
        raise err(422, "INVALID", "역할은 STAFF(직원)·ADMIN(관리자)·SUPERVISOR(고객사 관리자)")
    changes = body.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(u, k, v.strip() if isinstance(v, str) else v)
    audit(db, org_id=admin.org_id, actor_id=admin.user_id, action="user.update", target_type="user", target_id=u.user_id, detail=changes)
    db.commit()
    return _dict(u)


@router.post("/api/admin/users/{user_id}/reset-password")
def reset_password(user_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = db.get(User, parse_uuid(user_id, "사용자"))
    if not u or u.org_id != admin.org_id:
        raise err(404, "NOT_FOUND", "사용자 없음")
    if is_supervisor(admin) and u.role != "STAFF":   # 관리자·고객사 관리자 계정의 비밀번호는 바꿀 수 없음(계정 탈취 방지)
        raise err(403, "SUPERVISOR_LIMIT", "고객사 관리자는 직원(STAFF) 계정의 비밀번호만 초기화할 수 있습니다")
    pw = _temp_password()
    u.password_hash, u.must_change_password = hash_password(pw), True
    audit(db, org_id=admin.org_id, actor_id=admin.user_id, action="user.reset_password", target_type="user", target_id=u.user_id)
    db.commit()
    return {"user_id": str(u.user_id), "email": u.email, "temp_password": pw}


@router.post("/api/auth/password")
def change_password(body: PasswordIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current, user.password_hash):
        raise err(403, "WRONG_PASSWORD", "현재 비밀번호가 맞지 않습니다")
    if body.new == body.current:
        raise err(422, "SAME", "새 비밀번호가 현재와 같습니다")
    user.password_hash, user.must_change_password = hash_password(body.new), False
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="user.change_password", target_type="user", target_id=user.user_id)
    db.commit()
    return {"status": "OK"}
