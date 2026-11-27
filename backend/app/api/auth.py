from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import get_settings
from ..db import get_db
from ..models import Agent, Org, User
from ..security import COOKIE, current_user, issue_token, verify_password
from .common import err

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginIn(BaseModel):
    email: str
    password: str


def me_dict(db: Session, u: User) -> dict:
    agent = db.scalar(select(Agent).where(Agent.user_id == u.user_id))
    org = db.get(Org, u.org_id)
    return {"user_id": str(u.user_id), "email": u.email, "name": u.name, "role": u.role, "department": u.department,
            "org_id": str(u.org_id), "org_name": org.name, "agent_id": str(agent.agent_id) if agent else None,
            "policy_version": agent.policy_version if agent else None}


@router.post("/login")
def login(body: LoginIn, response: Response, db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if not u or not u.active or not verify_password(body.password, u.password_hash):
        audit(db, org_id=u.org_id if u else None, actor_id=u.user_id if u else None, action="auth.login", status="DENIED",
              detail={"email": body.email[:100]})
        db.commit()
        raise err(401, "INVALID_CREDENTIALS", "이메일 또는 비밀번호가 올바르지 않습니다")
    token = issue_token(u)
    s = get_settings()
    response.set_cookie(COOKIE, token, httponly=True, samesite="lax", secure=s.cookie_secure, max_age=s.token_ttl_minutes * 60, path="/")
    audit(db, org_id=u.org_id, actor_id=u.user_id, action="auth.login")
    db.commit()
    return me_dict(db, u)


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/session")
def session(request: Request, db: Session = Depends(get_db)):
    """로그인 여부 확인용 (미로그인도 200 + authenticated=false). 인가가 필요한 API 는 /me 와 동일하게 401."""
    try:
        u = current_user(request, db)
    except Exception:
        return {"authenticated": False}
    return {"authenticated": True, "user": me_dict(db, u)}


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return me_dict(db, user)
