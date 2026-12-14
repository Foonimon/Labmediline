import threading
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, Form, HTTPException, Request, Response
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
            "policy_version": agent.policy_version if agent else None, "test_ai": _test_ai(u), "ai_models": _ai_models(u), "must_change_password": u.must_change_password,
            "is_owner": bool(get_settings().hermes_owner_email) and u.role == "ADMIN" and u.email.lower() == get_settings().hermes_owner_email.strip().lower()}


def _test_ai(u: User) -> list[dict]:
    from ..providers.test_ai import available_for

    return available_for(u)


def _ai_models(u: User) -> list[dict]:
    """채팅 모델 선택(Gemini·Claude 구분). 연결 안 된 모델도 사유와 함께 보여 준다."""
    from ..providers import claude, test_ai
    g_on, g_why = test_ai.user_allowed(u, "test_gemini"), ""
    c_on, c_why = claude.enabled()
    s = get_settings()
    return [{"provider": "test_gemini", "family": "Gemini", "model": (s.chat_agent_gemini_models.split(",")[0].strip() or test_ai.model_for("test_gemini")),
             "available": bool(g_on), "reason": "" if g_on else (g_why or "Gemini 미연결")},
            {"provider": "claude", "family": "Claude", "model": s.anthropic_chat_model,
             "available": bool(c_on and claude.user_allowed(u)), "reason": "" if c_on else c_why}]


# 로그인 실패 제한 (프로세스 메모리 — 임시 공개 검수용 최소 방어. 다중 프로세스 운영 시 DB/Redis 로 교체)
_fails: dict[str, deque] = defaultdict(deque)
_fails_lock = threading.Lock()


def _client_ip(request: Request) -> str:
    # cloudflared → Next.js rewrite → FastAPI 경로에서는 CF-Connecting-IP / X-Forwarded-For 가 원 접속지
    h = request.headers
    return (h.get("cf-connecting-ip") or (h.get("x-forwarded-for") or "").split(",")[0].strip()
            or (request.client.host if request.client else "unknown"))


def _recent(key: str, window: float) -> deque:
    q = _fails[key]
    now = time.monotonic()
    while q and now - q[0] > window:
        q.popleft()
    return q


@router.get("/config")
def auth_config():
    """로그인 화면 표시 설정(비밀값 없음)."""
    return {"show_demo_accounts": not get_settings().public_demo}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    u = _authenticate(db, request, body.email, body.password)
    _set_session(response, u)
    audit(db, org_id=u.org_id, actor_id=u.user_id, action="auth.login")
    db.commit()
    return me_dict(db, u)


def _set_session(response: Response, u: User) -> None:
    s = get_settings()
    response.set_cookie(COOKIE, issue_token(u), httponly=True, samesite="lax", secure=s.cookie_secure, max_age=s.token_ttl_minutes * 60, path="/")


def _same_origin(request: Request) -> bool:
    """폼 로그인 CSRF(로그인 위조) 방어: 브라우저가 보낸 출처가 이 사이트일 때만."""
    from urllib.parse import urlparse
    site = request.headers.get("sec-fetch-site")
    if site and site not in ("same-origin", "none"):
        return False
    origin = request.headers.get("origin") or request.headers.get("referer")
    if not origin:
        return bool(site)   # 출처 정보가 전혀 없으면 거부(최신 브라우저는 Sec-Fetch-Site 를 보냄)
    host = urlparse(origin).netloc.lower()
    allowed = {h.strip().lower() for h in (request.headers.get("x-forwarded-host") or "").split(",") if h.strip()} | {(request.headers.get("host") or "").lower()}
    return host in allowed


@router.post("/login-form")
def login_form(request: Request, username: str = Form(""), password: str = Form(""), next: str = Form("/"), db: Session = Depends(get_db)):
    """Owner 2026-12-09/12-14: 브라우저 비밀번호 관리자 저장 — 일반 폼 제출(페이지 이동)이라 모든 브라우저가 저장을 제안한다.
    비밀번호는 브라우저가 보관하며 사이트는 저장하지 않는다. 실패는 /login?error=코드 로 돌려보낸다."""
    from urllib.parse import quote
    from fastapi.responses import RedirectResponse
    dest = next if next.startswith("/") and not next.startswith("//") and not next.startswith("/login") else "/"
    if not _same_origin(request):
        return RedirectResponse("/login?error=ORIGIN", status_code=303)
    try:
        u = _authenticate(db, request, username, password)
    except HTTPException as e:
        code = (e.detail or {}).get("code", "ERROR") if isinstance(e.detail, dict) else "ERROR"
        return RedirectResponse(f"/login?error={quote(code)}&next={quote(dest)}", status_code=303)
    resp = RedirectResponse(dest, status_code=303)
    _set_session(resp, u)
    audit(db, org_id=u.org_id, actor_id=u.user_id, action="auth.login", detail={"via": "form"})
    db.commit()
    return resp


def _authenticate(db: Session, request: Request, email_in: str, password: str) -> User:
    s = get_settings()
    email = (email_in or "").strip().lower()
    keys = [f"e:{email}", f"ip:{_client_ip(request)}"]
    window = s.login_lock_minutes * 60
    with _fails_lock:
        if any(len(_recent(k, window)) >= s.login_max_failures for k in keys):
            raise err(429, "TOO_MANY_ATTEMPTS", f"로그인 실패가 반복되어 {s.login_lock_minutes}분간 제한됩니다")
    u = db.scalar(select(User).where(User.email == email))
    if not u or not u.active or not verify_password(password or "", u.password_hash):
        with _fails_lock:
            for k in keys:
                _fails[k].append(time.monotonic())
        audit(db, org_id=u.org_id if u else None, actor_id=u.user_id if u else None, action="auth.login", status="DENIED",
              detail={"email": (email_in or "")[:100]})
        db.commit()
        raise err(401, "INVALID_CREDENTIALS", "이메일 또는 비밀번호가 올바르지 않습니다")
    with _fails_lock:
        _fails.pop(keys[0], None)
    return u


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
