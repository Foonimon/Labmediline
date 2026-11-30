"""Claude(Anthropic) 직접 대화 제공자 게이트 — 유료 API.

활성 조건(모두 충족): ALLOW_PAID_API=true, ANTHROPIC_API_KEY 설정, ANTHROPIC_CHAT_ENABLED=true.
계정 조건: ANTHROPIC_CHAT_USERS 에 이메일 포함, '*' 전체, 또는 비어 있으면 관리자가 'AI 허용'한 계정.
키는 서버 환경변수에만 둔다(로그·응답·감사 기록에 남기지 않음). 실제 호출은 harness/direct_agent.py.
"""
from ..config import get_settings

PROVIDER = "claude"
LABEL = "Claude"


def enabled() -> tuple[bool, str]:
    s = get_settings()
    if not s.anthropic_chat_enabled:
        return False, "ANTHROPIC_CHAT_ENABLED=false"
    if not s.allow_paid_api:
        return False, "ALLOW_PAID_API=false (유료 API 미승인)"
    if not s.anthropic_api_key:
        return False, "ANTHROPIC_API_KEY 미설정"
    return True, "enabled"


def user_allowed(user) -> bool:
    if not enabled()[0] or not user or not user.active:
        return False
    if get_settings().chat_ai_all_staff:
        return True
    users = {u.strip().lower() for u in (get_settings().anthropic_chat_users or "").split(",") if u.strip()}
    if "*" in users:
        return True
    if users:
        return user.email.lower() in users
    return bool(getattr(user, "ai_test_enabled", False))


def option() -> dict:
    s = get_settings()
    return {"provider": PROVIDER, "label": LABEL, "model": s.anthropic_chat_model, "fallback": None}
