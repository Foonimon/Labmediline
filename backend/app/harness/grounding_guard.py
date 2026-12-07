"""Google 검색 그라운딩 결과의 타인 노출·분석 유입 차단 (P1-T9 R3·R4, Owner 2026-12-03).

약관: 그라운딩 결과·검색 제안은 질문한 최종 사용자에게만 표시, 분석·학습("analyze, train on, or otherwise learn from") 금지.
OD-03(업무 채팅 검수)·독립 검수 권한은 그대로 두고, 웹검색 근거가 붙은 AI 답변만 질문자 외에게 본문 대신 표지로 바꾼다.
직원 발화·회사 DB 조회 결과·일반 업무 답변은 바꾸지 않는다.
다른 사람(관리자·팀장·Hermes·검수 AI·평가 저장소)에게 메시지 내용을 넘기는 모든 경로는 이 함수를 거친다.
"""

PLACEHOLDER = "[웹검색(Google) 근거 답변 — 질문한 직원 본인만 열람 가능(약관). 출처 사이트 {n}곳]"


def _web(blocks: dict | None) -> tuple[bool, int]:
    ev = ((blocks or {}).get("evidence") or {})
    web = ev.get("web") or {}
    results = web.get("results") or []
    srcs = ev.get("web_sources") or []
    domains = {r.get("domain") or r.get("url") for r in results} | {s.get("url") for s in srcs}
    grounded = bool(results or srcs) or (web.get("provider") == "gemini_google_search" and web.get("status") == "OK")
    return grounded, len({d for d in domains if d})


def is_grounded(blocks: dict | None) -> bool:
    return _web(blocks)[0]


def for_viewer(role: str, content: str | None, blocks: dict | None, *, owner_id, viewer_id) -> str | None:
    """질문자 본인이 아니면 웹 근거 AI 답변 본문을 표지로 바꾼다. 그 밖의 메시지는 그대로."""
    if role != "assistant" or (owner_id is not None and viewer_id is not None and str(owner_id) == str(viewer_id)):
        return content
    grounded, n = _web(blocks)
    return PLACEHOLDER.format(n=n) if grounded else content


def strip_blocks(blocks: dict | None) -> dict | None:
    """다른 사람에게 메시지 블록을 줄 때 웹 결과 묶음 제거."""
    if not blocks or not is_grounded(blocks):
        return blocks
    ev = {k: v for k, v in (blocks.get("evidence") or {}).items() if k not in ("web", "web_sources")}
    return {**blocks, "evidence": ev}


_WEB_KEYS = {"web", "web_sources", "search_suggestions", "web_evidence"}


def scrub(obj):
    """다른 사람·AI(Hermes 등)에게 넘기는 구조에서 웹검색 결과 묶음을 재귀 제거하고, 메시지 형태면 웹 근거 답변 본문을 표지로."""
    if isinstance(obj, list):
        return [scrub(x) for x in obj]
    if not isinstance(obj, dict):
        return obj
    out = {k: scrub(v) for k, v in obj.items() if k not in _WEB_KEYS}
    if obj.get("role") == "assistant" and isinstance(obj.get("content"), str) and isinstance(obj.get("content_blocks"), dict):
        out["content"] = for_viewer("assistant", obj["content"], obj["content_blocks"], owner_id=None, viewer_id=None)
    return out


def scrub_for_hermes(obj):
    """Hermes 출구(Owner 2026-12-07 B: 웹 검수는 Gemini·Hermes 이중 검수 허용) — 웹 결과·웹 근거 답변 본문은 Hermes 에 그대로 보낸다.
    검색 제안 칩(search_suggestions, 표시 전용 HTML)만 걷어낸다. 다른 직원·관리자·검수 AI 로 가는 경로(R3)는 scrub/for_viewer 그대로.
    Hermes 기억·스킬 저장 금지는 MCP 지침과 도구 결과 rule 로 전달한다."""
    if isinstance(obj, list):
        return [scrub_for_hermes(x) for x in obj]
    if not isinstance(obj, dict):
        return obj
    return {k: scrub_for_hermes(v) for k, v in obj.items() if k != "search_suggestions"}
