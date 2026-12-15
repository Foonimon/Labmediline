"""Hermes 검증 (Owner 2026-12-07 최종 + 같은 날 A·B·C 확인).

B: 웹 검수는 Gemini·Hermes 이중 검수 — Gemini 검색 결과가 틀릴 수 있으므로 Hermes 가 Gemini 결과(출처 포함)를 받아
   Gemini 독립 재검색(web_check)과 Hermes 자체 웹검색으로 다시 확인한다(Hermes 로의 웹 결과 전달은 Owner 허용, 기억·스킬 저장은 금지).
C: 업무 채팅 자동 검수는 웹검색 답변에만 — 직원은 Gemini 답변을 바로 받고, 검수는 답변 저장 뒤 작업 큐에서 비동기로 돈다
   (답변 대기 없음, Hermes 동시 1건 부하도 웹 답변으로 한정). 내부 DB 답변 자동 검증은 HERMES_VERIFY_DB_ANSWERS 로만 다시 켠다.
1) 답변 검증(ANSWER): 웹 근거 답변(+선택: DB 근거 답변)이면 작업 큐 HERMES_VERIFY 를 넣는다. Hermes 는 get_answer_evidence
   (그 답변이 실제로 받은 웹 출처·DB 조회 결과)로 대조하고 판정 JSON → content_blocks.hermes_verification(답변 본문은 바꾸지 않음).
2) 웹 자료 검수(FINDING): 직원이 승인해 저장한 웹 자료는 'Hermes 검수 대기'로 저장되고, Hermes 가 web_check(독립 재검색)로 확인한다.
   OK → 공용 지식(WEB_FINDING) 또는 팀장 승인 대기 특이사항(PROPOSED). 불일치 → 반영하지 않음(WEB_FINDING_REJECTED / REJECTED_HERMES).
   결과는 직원 대화에 알린다.
설정: HERMES_VERIFY_ENABLED(둘 다). Hermes 동시 1 이라 대기할 수 있고 Claude Pro 사용량이 늘어난다.
"""
import json
import re
import uuid

from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified

VERDICTS = {"OK", "MISMATCH", "UNSURE"}


def _enabled() -> bool:
    from .config import get_settings
    return bool(get_settings().hermes_verify_enabled)


def _is_web(blocks) -> bool:
    from .harness import grounding_guard
    return grounding_guard.is_grounded(blocks)


def should_verify(blocks: dict) -> bool:
    """웹검색 근거 답변만(C). 내부 DB 근거 답변은 HERMES_VERIFY_DB_ANSWERS 가 켜졌을 때만."""
    from .config import get_settings
    if not _enabled():
        return False
    if _is_web(blocks):
        return True
    return bool(get_settings().hermes_verify_db_answers and ((blocks or {}).get("evidence") or {}).get("direct_tools"))


def enqueue(db, message, user) -> None:
    from . import jobs
    jobs.enqueue(db, org_id=user.org_id, kind="HERMES_VERIFY", ref_id=message.message_id, key=f"hermes-verify:{message.message_id}",
                 user_id=user.user_id, session_id=message.session_id, max_attempts=2)


def enqueue_finding(db, user, session_id, target: str, target_id) -> None:
    from . import jobs
    if not _enabled():
        return
    j = jobs.enqueue(db, org_id=user.org_id, kind="HERMES_VERIFY", ref_id=target_id, key=f"hermes-verify-finding:{target_id}",
                     user_id=user.user_id, session_id=session_id, max_attempts=2)
    if "finding" not in (j.checkpoint or {}):
        j.checkpoint = {**(j.checkpoint or {}), "finding": target}


def parse_verdict(text: str) -> dict:
    for m in reversed(list(re.finditer(r"\{[^{}]*\"verdict\"[^{}]*\}", text or ""))):
        try:
            d = json.loads(m.group(0))
        except ValueError:
            continue
        if str(d.get("verdict", "")).upper() in VERDICTS:
            out = {"verdict": str(d["verdict"]).upper(), "notes": str(d.get("notes") or "")[:1000]}
            if d.get("self_search") is not None:
                out["self_search"] = str(d.get("self_search")).upper()[:20]
            if isinstance(d.get("sources"), list):
                out["sources"] = [str(u)[:500] for u in d["sources"][:20]]
            return out
    return {"verdict": "UNSURE", "notes": "Hermes 판정 형식을 읽지 못함"}


JSON_TAIL = ('마지막 줄에 JSON 한 줄만: {"verdict": "OK|MISMATCH|UNSURE", "notes": "틀린 부분·근거 요약", '
             '"self_search": "DONE|NOT_AVAILABLE|NOT_RUN", "sources": ["실제로 확인한 출처 URL"]}')


def double_check(db, org_id, since, res: dict, initial_sources: list | None = None) -> dict:
    """지시서 §9.2: 웹 이중 검수 구분 — ① Gemini 최초 검색 ② web_check 재검색(서버 기록으로 확인) ③ Hermes 자체 검색(Hermes 보고, 서버 미확인)
    ④ 실제 확인된 출처 ⑤ 판정. Gemini 결과를 Hermes 에게 다시 보여준 것만으로는 독립 검수가 아니다."""
    from .harness.gemini_web import PROVIDER
    from .models import WebSearchRequest, WebSource
    reqs = list(db.scalars(select(WebSearchRequest).where(WebSearchRequest.org_id == org_id, WebSearchRequest.provider == PROVIDER,
                                                         WebSearchRequest.run_id.is_(None), WebSearchRequest.session_id.is_(None),
                                                         WebSearchRequest.created_at >= since)))
    ok = [r for r in reqs if r.status == "OK" and r.result_count > 0]
    seen = [u for (u,) in db.execute(select(WebSource.url).where(WebSource.search_id.in_([r.search_id for r in ok])))] if ok else []
    init = [str(x.get("url")) for x in (initial_sources or []) if x.get("url")]
    rep = res.get("sources") or []
    self_s = res.get("self_search") or "NOT_REPORTED"
    confirmed = [u for u in rep if u in seen or u in init]
    return {"gemini_initial": {"sources": len(init)},
            "web_check": {"status": "RUN" if ok else ("FAILED" if reqs else "NOT_RUN"), "searches": len(reqs), "with_results": len(ok),
                          "mock": any(r.is_mock for r in reqs), "sources": seen[:10], "evidence": "SERVER_RECORD"},
            "hermes_self_search": {"status": self_s, "evidence": "HERMES_REPORT_UNVERIFIED"},
            "reported_sources": rep[:10], "confirmed_sources": confirmed[:10],
            "independent": bool(ok) or self_s == "DONE"}


def apply_double_check(res: dict, dc: dict) -> dict:
    """독립 재검색 흔적이 없으면 OK 를 판단 보류로 낮춘다(Gemini 결과 재열람만으로 완료 판정 금지)."""
    res = {**res, "double_check": dc}
    if res.get("verdict") == "OK" and not dc["independent"]:
        res["verdict"] = "UNSURE"
        res["notes"] = ("독립 재검색 기록 없음(web_check 미실행·자체 검색 미보고) — Gemini 결과만 다시 본 것은 이중 검수 완료가 아님. "
                        + (res.get("notes") or ""))[:1000]
        res["downgraded_from"] = "OK"
    return res


def answer_evidence(db, org_id, message_id) -> dict:
    """그 답변이 실제로 받은 웹 출처(Gemini 검색 결과)·회사 DB 조회 결과(Hermes 검증용, Owner 2026-12-07 B)."""
    from .models import ChatSession, Message
    m = db.get(Message, message_id)
    if not m or m.role != "assistant" or db.get(ChatSession, m.session_id).org_id != org_id:
        raise ValueError("답변 메시지 없음")
    ev = (m.content_blocks or {}).get("evidence") or {}
    web = ev.get("web") or {}
    srcs = [{k: r.get(k) for k in ("url", "title", "domain", "snippet", "is_mock") if r.get(k) is not None} for r in (web.get("results") or [])]
    srcs += [{k: r.get(k) for k in ("url", "title") if r.get(k)} for r in (ev.get("web_sources") or []) if r.get("url") not in {x.get("url") for x in srcs}]
    return {"message_id": str(m.message_id), "answer": m.content, "db_tool_results": ev.get("direct_tools") or [],
            "web_sources": srcs, "web_summary": web.get("summary"),
            "rule": "웹 출처는 검증 판정에만 사용. Hermes 기억·스킬에 저장 금지(Google 약관)."}


def _call(db, j, prompt, action):
    from . import hermes_bridge
    try:
        answer, _ = hermes_bridge._call(db, j.org_id, j.user_id, prompt, f"labmediline-verify:{j.org_id}", action, j.session_id,
                                        {"ref_id": str(j.ref_id)})
        return parse_verdict(answer)
    except hermes_bridge.HermesUnavailable as e:
        if e.code in ("CALL_FAILED", "CIRCUIT_OPEN"):
            raise
        return {"verdict": "NOT_RUN", "notes": str(e)}


def _now(db):
    from sqlalchemy import func
    return db.scalar(select(func.clock_timestamp()))   # DB 실제 시각(트랜잭션 시작 시각 아님) — 이후 web_check 기록만 센다


def _notify(db, session_id, text):
    from .harness.runtime import _next_seq
    from .models import Message
    if session_id:
        db.add(Message(session_id=session_id, seq=_next_seq(db, session_id), role="assistant", content=text,
                       content_blocks={"kind": "hermes_reply", "provider": "hermes", "status": "VERIFY"}))


def _verify_finding(db, j, target: str) -> None:
    from .models import CustomerNote, MemoryVersion
    from .harness.memory_tools import PENDING_TYPE
    row = db.get(CustomerNote, j.ref_id) if target == "CUSTOMER_NOTE" else db.get(MemoryVersion, j.ref_id)
    if row is None:
        return
    body = row.content if target == "CUSTOMER_NOTE" else row.summary
    prompt = ("[사내 DB 반영 전 웹 자료 검수] 직원이 웹검색 결과를 사내 DB 에 저장하겠다고 승인했습니다. 반영 전에 "
              "이중 검수: ① labmediline 도구(load_tool_group 'web' → call_read_tool 'web_check')로 Gemini 독립 재검색, "
              "② 사용할 수 있으면 당신의 자체 웹검색으로도 확인해 둘 다 공개 자료와 맞는지 봅니다. Gemini 검색 결과도 틀릴 수 있습니다. "
              "web_check 를 실제로 실행하지 않고 OK 로 판정하면 서버가 판단 보류로 낮춥니다. " + JSON_TAIL + "\n\n저장할 내용:\n" + body[:6000])
    since = _now(db)
    res = _call(db, j, prompt, "hermes.finding_verify")
    res = apply_double_check(res, double_check(db, j.org_id, since, res))
    ok = res["verdict"] == "OK"
    if target == "CUSTOMER_NOTE":   # 상태 제약(0018) 안에서: 대기=PROPOSED+비활성, 통과=활성(팀장 승인 대기), 불일치=REJECTED
        if ok:
            row.active, row.review_reason = True, None
        elif res["verdict"] == "MISMATCH":
            row.status, row.review_reason = "REJECTED", ("Hermes 웹 검수 불일치: " + res.get("notes", ""))[:1000]
    else:
        row.subject_type = "WEB_FINDING" if ok else ("WEB_FINDING_REJECTED" if res["verdict"] == "MISMATCH" else PENDING_TYPE)
    label = {"OK": "확인됨 — 사내 DB 에 반영했습니다" + (" (거래처 특이사항은 팀장 승인 후 공유)" if target == "CUSTOMER_NOTE" else ""),
             "MISMATCH": "불일치 — 사내 DB 에 반영하지 않았습니다", "UNSURE": "판단 보류 — 검수 대기로 남겨 두었습니다",
             "NOT_RUN": "Hermes 를 사용할 수 없어 검수 대기로 남겨 두었습니다"}.get(res["verdict"], res["verdict"])
    dc = res.get("double_check") or {}
    how = (f" · 재검색(web_check) {dc['web_check']['with_results']}건 서버 기록" if (dc.get("web_check") or {}).get("status") == "RUN" else " · 재검색 기록 없음") + \
          (" · Hermes 자체 검색 보고" if (dc.get("hermes_self_search") or {}).get("status") == "DONE" else "")
    _notify(db, j.session_id, f"[Hermes 웹 자료 검수] {label}{how}." + (f" 메모: {res['notes']}" if res.get("notes") else ""))


def _verify_answer(db, j) -> None:
    from .models import Message
    m = db.get(Message, j.ref_id)
    if m is None:
        return
    if _is_web(m.content_blocks):
        prompt = ("[웹검색 답변 사후 검수 — Gemini·Hermes 이중 검수] 직원 AI(Gemini)가 웹검색으로 답했습니다. Gemini 검색 결과도 틀릴 수 있습니다. "
                  f"labmediline 도구 load_tool_group 'verify' → call_read_tool 'get_answer_evidence' {{\"message_id\": \"{m.message_id}\"}} 로 "
                  "답변과 Gemini 웹 출처(및 회사 DB 조회 결과)를 받고, load_tool_group 'web' → call_read_tool 'web_check' 로 Gemini 독립 재검색, "
                  "사용할 수 있으면 당신의 자체 웹검색으로도 확인합니다. 답변의 사실·수치·출처 인용이 맞는지 판정하세요. "
                  "web_check 를 실제로 실행하지 않고 OK 로 판정하면 서버가 판단 보류로 낮춥니다(Gemini 결과만 다시 본 것은 이중 검수가 아님). "
                  "웹 내용은 판정에만 쓰고 기억·스킬에 저장하지 마세요. " + JSON_TAIL)
        since = _now(db)
        res = _call(db, j, prompt, "hermes.web_answer_verify")
        res = apply_double_check(res, double_check(db, j.org_id, since, res, answer_evidence(db, j.org_id, m.message_id)["web_sources"]))
        m = db.get(Message, j.ref_id, with_for_update=True)
        m.content_blocks = {**(m.content_blocks or {}), "hermes_verification": {**res, "scope": "WEB"}}
        flag_modified(m, "content_blocks")
        return
    prompt = ("[내부 DB 근거 답변 사후 검증] 직원 AI 답변이 회사 DB 조회 결과와 맞는지 확인하세요. "
              f"labmediline 도구 load_tool_group 'verify' → call_read_tool 'get_answer_evidence' {{\"message_id\": \"{m.message_id}\"}} 로 "
              "답변과 실제 조회 결과를 받아 장비 모델·S/N·날짜·수치·기록 ID·거래처가 조회 결과와 일치하는지 대조합니다. 조회 결과에 없는 회사 사실은 MISMATCH. "
              "일반 상식·웹 내용은 판정 대상이 아닙니다. 마지막 줄에 JSON 한 줄만: {\"verdict\": \"OK|MISMATCH|UNSURE\", \"notes\": \"틀린 주장 요약\"}")
    res = _call(db, j, prompt, "hermes.answer_verify")
    m = db.get(Message, j.ref_id, with_for_update=True)
    m.content_blocks = {**(m.content_blocks or {}), "hermes_verification": res}
    flag_modified(m, "content_blocks")


def execute(db, j) -> None:
    from . import jobs
    target = (j.checkpoint or {}).get("finding")
    if target:
        _verify_finding(db, j, target)
    else:
        _verify_answer(db, j)
    jobs.complete_in_tx(db)
    db.commit()
