import secrets
import uuid
from contextvars import ContextVar

from sqlalchemy.orm import Session

from .models import AuditLog

# Owner 2026-12-15 D4: Hermes 가 바꾼 것을 한 화면에 모으고 되돌리기 — Hermes 실행 중 남는 감사 기록에 via=hermes 표시.
HERMES_VIA: ContextVar[dict | None] = ContextVar("hermes_via", default=None)
INTERNAL_TOKEN = secrets.token_hex(16)   # 프로세스마다 새로(외부에서 머리글을 흉내 내 Hermes 표시를 붙일 수 없게)


class HermesTagMiddleware:
    """site_api 내부 요청(비밀 머리글 일치)만 그 요청 동안 Hermes 표시를 켠다(순수 ASGI)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http":
            h = dict(scope.get("headers") or [])
            if h.get(b"x-hermes-internal") == INTERNAL_TOKEN.encode():
                tok = HERMES_VIA.set({"via": "hermes", "hermes_job": h.get(b"x-hermes-job", b"").decode()[:20], "through": "site_api"})
                try:
                    await self.app(scope, receive, send)
                finally:
                    HERMES_VIA.reset(tok)
                return
        await self.app(scope, receive, send)


def new_trace() -> str:
    return uuid.uuid4().hex


def audit(db: Session, *, org_id, actor_id, action: str, target_type: str | None = None, target_id=None, status: str = "OK",
          trace_id: str | None = None, detail: dict | None = None) -> None:
    via = HERMES_VIA.get()
    if via and not action.startswith("hermes."):
        detail = {**(detail or {}), **via}
    db.add(AuditLog(org_id=org_id, actor_id=actor_id, action=action, target_type=target_type,
                    target_id=str(target_id) if target_id else None, status=status, trace_id=trace_id, detail=detail))
