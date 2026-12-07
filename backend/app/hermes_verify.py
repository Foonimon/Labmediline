"""웹 근거 답변 Hermes 자동 사후 검증 (Owner 2026-12-07: 사실 검증은 외부 웹 검증만, Hermes 가 답변 후 개입).

- 직원 AI 답변에 실제 웹검색 결과가 쓰였으면(evidence.web OK, MOCK 아님) 작업 큐에 HERMES_VERIFY 를 넣는다(설정 HERMES_WEB_VERIFY_ENABLED).
- Hermes 는 MCP 도구 web_check(독립 재검색)로 답변의 외부 사실을 다시 확인하고 마지막 줄에 판정 JSON 을 낸다.
- 판정은 그 메시지 content_blocks.web_verification 에 기록 → 채팅에 '웹 재확인: 확인됨 / 불일치 / 불확실' 표시. 답변 본문은 바꾸지 않는다.
- 회사 DB 사실 검증은 하지 않는다(Owner 결정 범위 밖).
"""
import json
import re

from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified

VERDICTS = {"OK", "MISMATCH", "UNSURE"}


def should_verify(blocks: dict) -> bool:
    from .config import get_settings
    web = ((blocks or {}).get("evidence") or {}).get("web") or {}
    return bool(get_settings().hermes_web_verify_enabled and web.get("status") == "OK" and web.get("results") and not web.get("is_mock"))


def enqueue(db, message, user) -> None:
    from . import jobs
    jobs.enqueue(db, org_id=user.org_id, kind="HERMES_VERIFY", ref_id=message.message_id, key=f"hermes-verify:{message.message_id}",
                 user_id=user.user_id, session_id=message.session_id, max_attempts=2)


def parse_verdict(text: str) -> dict:
    for m in reversed(list(re.finditer(r"\{[^{}]*\"verdict\"[^{}]*\}", text or ""))):
        try:
            d = json.loads(m.group(0))
        except ValueError:
            continue
        if str(d.get("verdict", "")).upper() in VERDICTS:
            return {"verdict": str(d["verdict"]).upper(), "notes": str(d.get("notes") or "")[:1000]}
    return {"verdict": "UNSURE", "notes": "Hermes 판정 형식을 읽지 못함"}


def execute(db, j) -> None:
    from . import hermes_bridge, jobs
    from .models import Message
    m = db.get(Message, j.ref_id)
    if m is None:
        jobs.complete_in_tx(db)
        db.commit()
        return
    question = db.scalar(select(Message.content).where(Message.session_id == m.session_id, Message.seq < m.seq,
                                                                                Message.role == "user").order_by(Message.seq.desc()).limit(1)) or ""
    srcs = [f"- {r.get('title')} ({r.get('url')})" for r in (((m.content_blocks or {}).get("evidence") or {}).get("web") or {}).get("results") or []][:10]
    prompt = ("[웹 근거 답변 사후 검증] 직원 AI 가 웹검색을 근거로 아래처럼 답했습니다. 외부 공개 정보에 해당하는 주장만 "
              "labmediline 도구(load_tool_group 'web' → call_read_tool 'web_check')로 독립 재검색해 확인하세요. 회사 내부 정보는 검증하지 않습니다. "
              "마지막 줄에 JSON 한 줄만: {\"verdict\": \"OK|MISMATCH|UNSURE\", \"notes\": \"틀린 부분·근거 출처 요약\"}\n\n"
              f"질문: {question[:2000]}\n\n답변: {(m.content or '')[:8000]}\n\n원래 출처:\n" + "\n".join(srcs))
    try:
        answer, _ = hermes_bridge._call(db, j.org_id, j.user_id, prompt, f"labmediline-verify:{j.org_id}", "hermes.web_verify", m.session_id,
                                        {"message_id": str(m.message_id)})
        res = parse_verdict(answer)
    except hermes_bridge.HermesUnavailable as e:
        if e.code in ("CALL_FAILED", "CIRCUIT_OPEN"):
            raise
        res = {"verdict": "NOT_RUN", "notes": str(e)}
    m = db.get(Message, j.ref_id, with_for_update=True)
    m.content_blocks = {**(m.content_blocks or {}), "web_verification": res}
    flag_modified(m, "content_blocks")
    jobs.complete_in_tx(db)
    db.commit()
