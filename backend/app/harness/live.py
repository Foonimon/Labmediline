"""생성 중인 답변의 실시간 부분 텍스트(프로세스 메모리). SSE 가 'delta' 이벤트로 화면에 흘려 보낸다.
실행과 SSE 가 같은 프로세스일 때만 보이며(Railway 단일 서비스·개발 서버), 다른 프로세스면 완료 시 전체 답변만 보인다.
정본·이력에 쓰이지 않으며 최종 답변은 검증 후 메시지로 저장된다."""
import threading

_lock = threading.Lock()
_partial: dict[str, str] = {}


def set_text(run_id, text: str) -> None:
    with _lock:
        _partial[str(run_id)] = text


def get_text(run_id) -> str | None:
    with _lock:
        return _partial.get(str(run_id))


def clear(run_id) -> None:
    with _lock:
        _partial.pop(str(run_id), None)


# ---- Google 검색 제안(칩) HTML — 약관상 대화 이력 목적 저장 불가(P1-T9 R2, Owner 2026-12-03).
# 응답 시점 표시만: 프로세스 메모리에 질문한 사용자 기준으로 짧게(30분) 두고, DB·로그에 쓰지 않는다.
import time as _time

_SUGGEST_TTL = 1800
_suggest: dict[str, tuple[float, str, list[str]]] = {}


def put_suggestion(run_id, user_id, html: str) -> None:
    now = _time.time()
    with _lock:
        for k in [k for k, v in _suggest.items() if now - v[0] > _SUGGEST_TTL]:
            _suggest.pop(k, None)
        _, uid, items = _suggest.get(str(run_id), (now, str(user_id), []))
        _suggest[str(run_id)] = (now, uid, items + [html])


def get_suggestions(run_id, user_id) -> list[str]:
    with _lock:
        v = _suggest.get(str(run_id))
    if not v or v[1] != str(user_id) or _time.time() - v[0] > _SUGGEST_TTL:
        return []
    return list(v[2])
