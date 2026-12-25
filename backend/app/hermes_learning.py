"""Hermes 전사 학습·자율 개선(지시서 PART B §10~§16, 2026-12-16) — migration 없음, 기존 표 재사용.

학습 = 모델 가중치 재학습이 아니라 검증된 회사 지식·운영 기억·업무 스킬·평가 데이터를 쌓고 고치는 것(§11).
- §16 답변 피드백: 직원이 자기 대화의 AI 답에 남김 → validation_cases(case_type=AGENT_RUN) + failure_items(category FB, code FB-*).
  Hermes 가 원인 분류(failure_items.target)·교정 답(expected) → 검증된 오류는 regression_cases(§12.4 평가 기억)로.
  웹 근거 답변 본문은 평가 데이터에 저장하지 않는다(Google 약관 — 학습·분석 금지). 평가 데이터는 인사 평가에 쓰지 않는다(관리자 전용).
- §14 도구 공백 신호: 직원 AI 실행 기록(도구 상태·반복 호출·사실 대조 결과·피드백)을 집계 → 개선 제안(propose_task 확장: 구조화 제안,
  단계 발견→분석→제안→협의→승인/반려→개발→시험→배포→효과 검증, 개발 명세). 개발 시스템 자동 연결은 없음(명세 생성·상태 관리까지).
- §15 스킬: memory_versions(HERMES_SKILL) — 버전 보존·개선 이유·연결 오류 사례·실제 도구 이름 검증·평가 기록 후 Owner 승인으로 활성·이전 버전 복구.
- §12.3 운영 기억: memory_versions(HERMES_OPS) — 검수 오류·품질 문제·실패 원인·정책·절차·결정. 웹 자료(URL)는 저장 거부.
- §13 사례 지식: memory_versions(CASE_KNOWLEDGE) — 서비스리포트(사후 검수 통과) 근거, 사실/직원 경험 가설/제조사 구분, 같은 모델·적용 조건,
  성공·재발·제조사 금지, 빈도(근거 리포트 수)와 효과(적용 성공·실패)를 따로. 직원 Gemini 공용 지식 검색에 나온다(가설은 가설로 표시).
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, func, select

from .audit import audit
from .models import (AgentRun, ChatSession, FailureItem, MemoryVersion, Message, RecordRegistration, RegressionCase, RegressionRun,
                     ServiceReport, User, ValidationCase, WorkJob)

FEEDBACK = {"CORRECT": "답변이 정확함", "WRONG": "정보가 잘못됨", "INSUFFICIENT": "정보가 부족함", "WRONG_DEVICE": "다른 장비의 정보가 안내됨",
            "STALE": "이미 수정된 과거 정보가 사용됨", "NOT_EXECUTED": "요청한 업무가 실행되지 않음", "SOURCE_MISMATCH": "원본과 AI 설명이 일치하지 않음"}
CAUSES = {"SEARCH_FAIL": "검색 실패", "DATA_ERROR": "데이터 자체의 오류", "OCR_ERROR": "OCR 오인식", "STALE_MEMORY": "기억 최신성 문제",
          "DEVICE_ID_FAIL": "장비 식별 실패", "TOOL_GAP": "도구 부족", "MODEL_REASONING": "모델 추론 오류", "PERMISSION": "권한 및 데이터 접근 문제",
          "INTENT": "사용자 의도 해석 실패", "PROMPT_SKILL": "프롬프트 또는 스킬 문제"}
REMEDIES = {"DATA_FIX": "데이터 교정", "SEARCH_IMPROVE": "검색 개선", "SKILL_IMPROVE": "스킬 개선", "TOOL_PROPOSAL": "도구 제안",
            "DEV_REQUEST": "개발 요청", "NONE": "조치 없음"}
REACTION = "직원 대화에서 찾은 불만(자동 감지)"   # code FB-REACTION — answer_coach
FB_VERSION = "answer-feedback-1"
SKILL_TYPE, OPS_TYPE, CASE_TYPE = "HERMES_SKILL", "HERMES_OPS", "CASE_KNOWLEDGE"
HIDDEN_FROM_STAFF = (SKILL_TYPE, OPS_TYPE)     # 직원 공용 지식 검색에서 제외(운영·스킬은 Hermes 전용)
META = "\n⟦meta⟧"
URL_RE = re.compile(r"https?://", re.I)


class LearningError(ValueError):
    pass


def _now():
    return datetime.now(timezone.utc)


def _meta(text: str) -> tuple[str, dict]:
    body, _, raw = (text or "").partition(META)
    try:
        return body, json.loads(raw) if raw else {}
    except ValueError:
        return body, {}


def _pack(body: str, meta: dict) -> str:
    return body.strip() + META + json.dumps(meta, ensure_ascii=False, default=str)


def _latest(db, org_id, stype, subject_id) -> MemoryVersion | None:
    return db.scalar(select(MemoryVersion).where(MemoryVersion.org_id == org_id, MemoryVersion.subject_type == stype,
                                                 MemoryVersion.subject_id == subject_id).order_by(MemoryVersion.version.desc()).limit(1))


def _new_version(db, org_id, stype, subject_id, body, meta, actor_id) -> MemoryVersion:
    cur = _latest(db, org_id, stype, subject_id)
    mv = MemoryVersion(org_id=org_id, subject_type=stype, subject_id=subject_id, version=(cur.version + 1) if cur else 1,
                       summary=_pack(body, meta), approved_by=actor_id)
    db.add(mv)
    db.flush()
    return mv


def _grounded(blocks) -> bool:
    from .harness import grounding_guard
    return grounding_guard.is_grounded(blocks)


# ------------------------------------------------------------------ §16 답변 피드백
def give_feedback(db, user: User, sess: ChatSession, msg: Message, kind: str, note: str = "") -> dict:
    """직원 본인 대화의 AI 답변 피드백. 같은 답변은 1건(다시 누르면 갱신, 이력은 감사 기록)."""
    if kind not in FEEDBACK:
        raise LearningError("피드백 종류가 올바르지 않습니다")
    if msg.session_id != sess.session_id or msg.role != "assistant":
        raise LearningError("AI 답변에만 남길 수 있습니다")
    note = (note or "").strip()[:1000]
    item = db.scalar(select(FailureItem).join(ValidationCase, ValidationCase.case_id == FailureItem.case_id).where(
        FailureItem.message_id == str(msg.message_id), FailureItem.category == "FB", ValidationCase.triggered_by == user.user_id))
    b = msg.content_blocks or {}
    if item is None:
        case = ValidationCase(org_id=user.org_id, run_id=msg.run_id if msg.run_id and db.get(AgentRun, msg.run_id) else None, case_type="AGENT_RUN",
                              session_id=sess.session_id, rule_version=FB_VERSION, scoring_version=FB_VERSION,
                              trace_id=str(b.get("trace_id") or "")[:64], outcome="PASS" if kind == "CORRECT" else "FAIL", blocking=False,
                              triggered_by=user.user_id)
        db.add(case)
        db.flush()
        item = FailureItem(case_id=case.case_id, code=f"FB-{kind}"[:20], category="FB", severity="MINOR" if kind in ("CORRECT", "INSUFFICIENT") else "MAJOR",
                           message_id=str(msg.message_id), message=note or FEEDBACK[kind], status="CONFIRMED_OK" if kind == "CORRECT" else "OPEN")
        db.add(item)
    else:
        case = db.get(ValidationCase, item.case_id)
        case.outcome = "PASS" if kind == "CORRECT" else "FAIL"
        item.code, item.message = f"FB-{kind}"[:20], note or FEEDBACK[kind]
        item.severity = "MINOR" if kind in ("CORRECT", "INSUFFICIENT") else "MAJOR"
        item.status, item.target, item.expected, item.actual = ("CONFIRMED_OK" if kind == "CORRECT" else "OPEN"), None, None, None
    db.flush()
    from sqlalchemy.orm.attributes import flag_modified
    msg.content_blocks = {**b, "feedback": {"kind": kind, "label": FEEDBACK[kind], "note": note or None, "at": _now().isoformat(), "item_id": str(item.item_id)}}
    flag_modified(msg, "content_blocks")
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="answer.feedback", target_type="message", target_id=msg.message_id,
          detail={"kind": kind, "item_id": str(item.item_id), "has_note": bool(note)})
    return {"item_id": str(item.item_id), "kind": kind, "label": FEEDBACK[kind], "status": item.status}


def _qa(db, item: FailureItem) -> dict:
    """피드백이 붙은 답변과 바로 앞 직원 질문(직원이 피드백으로 제출한 그 한 쌍만). 웹 근거 답변 본문은 넘기지 않는다."""
    try:
        m = db.get(Message, uuid.UUID(item.message_id))
    except (ValueError, TypeError):
        m = None
    if m is None:
        return {"question": None, "answer": None}
    q = db.scalar(select(Message).where(Message.session_id == m.session_id, Message.seq < m.seq, Message.role == "user")
                  .order_by(Message.seq.desc()).limit(1))
    b = m.content_blocks or {}
    web = _grounded(b)
    tools = [{"tool": t.get("tool"), "status": t.get("status") or (t.get("result") or {}).get("status")} for t in ((b.get("evidence") or {}).get("direct_tools") or [])]
    return {"question": (q.content if q else None), "answer": None if web else m.content, "web_grounded": web,
            "answer_note": "웹 검색 근거 답변 — 본문은 평가·기억에 쓰지 않음(약관)" if web else None,
            "tools": tools, "fact_check": (b.get("verification") or {}).get("status"), "model": b.get("model_id"),
            "message_id": str(m.message_id), "answered_at": m.created_at.isoformat() if m.created_at else None}


def feedback_items(db, org_id, reader: User | None = None, status: str = "OPEN", limit: int = 30) -> list[dict]:
    q = select(FailureItem, ValidationCase).join(ValidationCase, ValidationCase.case_id == FailureItem.case_id).where(
        ValidationCase.org_id == org_id, FailureItem.category == "FB")
    if status != "ALL":
        q = q.where(FailureItem.status == status)
    rows = db.execute(q.order_by(ValidationCase.created_at.desc()).limit(max(1, min(limit, 100)))).all()
    out = []
    for it, case in rows:
        kind = (it.code or "").removeprefix("FB-")
        out.append({"item_id": str(it.item_id), "kind": kind, "label": REACTION if kind == "REACTION" else FEEDBACK.get(kind, kind), "note": it.message, "status": it.status,
                    "cause": it.target, "cause_label": CAUSES.get(it.target or ""), "corrected": it.expected, "analysis": it.actual,
                    "case_no": case.case_no, "created_at": case.created_at.isoformat() if case.created_at else None, **_qa(db, it)})
    if reader is not None and out:
        audit(db, org_id=org_id, actor_id=reader.user_id, action="hermes.feedback_read", detail={"items": len(out), "status": status})
    return out


def classify(db, actor: User, item_id, cause: str, remedy: str, corrected: str = "", note: str = "", register_regression: bool = False) -> dict:
    """Hermes 원인 분류 → 조치 연결. 검증된 오류는 회귀 평가 사례로(같은 오류 반복 여부를 다시 평가할 수 있게)."""
    if cause not in CAUSES:
        raise LearningError(f"원인은 {', '.join(CAUSES)} 중 하나")
    if remedy not in REMEDIES:
        raise LearningError(f"조치는 {', '.join(REMEDIES)} 중 하나")
    try:
        it = db.get(FailureItem, uuid.UUID(str(item_id)), with_for_update=True)
    except ValueError:
        it = None
    case = db.get(ValidationCase, it.case_id) if it else None
    if not it or it.category != "FB" or case.org_id != actor.org_id:
        raise LearningError("피드백을 찾을 수 없습니다")
    it.target = cause
    it.expected = (corrected or "").strip()[:4000] or it.expected
    it.actual = f"조치={remedy} · {(note or '').strip()}"[:2000]
    it.status = "RESOLVED" if remedy == "NONE" else "CLASSIFIED"
    reg = None
    if register_regression:
        if not it.expected:
            raise LearningError("회귀 사례로 등록하려면 교정된 답(corrected)이 필요합니다")
        reg = db.scalar(select(RegressionCase).where(RegressionCase.case_id == case.case_id))
        qa = _qa(db, it)
        inp = {"question": qa["question"], "answer": qa["answer"], "web_grounded": qa["web_grounded"], "tools": qa["tools"],
               "fact_check": qa["fact_check"], "message_id": qa["message_id"], "feedback": it.code, "kind": "AGENT_ANSWER"}
        if it.code == "FB-REACTION":   # 직원이 제출한 것이 아니라 대화에서 찾은 것 — 원문을 평가 자료에 옮기지 않는다
            inp |= {"question": it.message, "answer": None}
        if reg is None:
            reg = RegressionCase(org_id=actor.org_id, case_id=case.case_id, input=inp, expected=it.expected,
                                 failure_codes=[it.code, cause], registered_by=actor.user_id)
            db.add(reg)
        else:
            reg.expected, reg.failure_codes = it.expected, [it.code, cause]
        db.flush()
    audit(db, org_id=actor.org_id, actor_id=actor.user_id, action="hermes.feedback_classify", target_type="failure_item", target_id=it.item_id,
          detail={"cause": cause, "remedy": remedy, "regression_id": str(reg.regression_id) if reg else None})
    hint = {"TOOL_PROPOSAL": "propose_task(action_type NEW_TOOL, proposal{...}) 로 도구 제안", "DEV_REQUEST": "propose_task 로 개발 요청",
            "SKILL_IMPROVE": "owner_action skill_propose 로 스킬 새 버전", "DATA_FIX": "site_api·revise_candidate 로 원본 데이터 교정(근거 확인 후)",
            "SEARCH_IMPROVE": "검색어·도구 사용법 개선 — 스킬 또는 제안"}.get(remedy)
    return {"item_id": str(it.item_id), "status": it.status, "cause": cause, "remedy": remedy,
            "regression_id": str(reg.regression_id) if reg else None, "next": hint}


def repeats(db, org_id, days: int = 30) -> dict:
    """같은 오류가 반복되는지(원인·종류별 건수) + 회귀 사례 현황."""
    since = _now() - timedelta(days=days)
    rows = db.execute(select(FailureItem.code, FailureItem.target, FailureItem.status).join(ValidationCase, ValidationCase.case_id == FailureItem.case_id)
                      .where(ValidationCase.org_id == org_id, FailureItem.category == "FB", ValidationCase.created_at >= since)).all()
    by_kind, by_cause = {}, {}
    for code, cause, st in rows:
        k = (code or "").removeprefix("FB-")
        by_kind[k] = by_kind.get(k, 0) + 1
        if cause:
            by_cause[cause] = by_cause.get(cause, 0) + 1
    regs = list(db.scalars(select(RegressionCase).where(RegressionCase.org_id == org_id).order_by(RegressionCase.created_at.desc()).limit(200)))
    return {"days": days, "feedback_by_kind": by_kind, "by_cause": by_cause,
            "repeated_causes": sorted([{"cause": c, "label": CAUSES.get(c), "count": n} for c, n in by_cause.items() if n >= 2], key=lambda x: -x["count"]),
            "open": sum(1 for _c, _t, st in rows if st == "OPEN"),
            "regression": {"total": len(regs), "never_run": sum(1 for r in regs if not r.last_run_status),
                           "last_fail": sum(1 for r in regs if r.last_run_status == "FAIL"),
                           "items": [{"regression_id": str(r.regression_id), "codes": r.failure_codes, "last_run": r.last_run_status,
                                      "question": ((r.input or {}).get("question") or "")[:200], "expected": (r.expected or "")[:300]} for r in regs[:20]]}}


def record_regression_run(db, actor: User, results: list[dict], harness: str = "hermes-review") -> dict:
    """Hermes 가 회귀 사례를 다시 확인한 결과 기록(사례별 PASS/FAIL·근거). 자동 재현 하네스가 아니라 Hermes 재평가임을 표시."""
    ok, bad, out = 0, 0, []
    for r in results or []:
        try:
            reg = db.get(RegressionCase, uuid.UUID(str(r.get("regression_id"))))
        except ValueError:
            reg = None
        if reg is None or reg.org_id != actor.org_id:
            raise LearningError(f"회귀 사례 없음: {r.get('regression_id')}")
        st = "PASS" if r.get("passed") else "FAIL"
        reg.last_run_status, reg.last_run_at = st, _now()
        ok, bad = ok + (st == "PASS"), bad + (st == "FAIL")
        out.append({"regression_id": str(reg.regression_id), "status": st, "evidence": str(r.get("evidence") or "")[:500]})
    if not out:
        raise LearningError("결과가 없습니다")
    run = RegressionRun(org_id=actor.org_id, harness_version=harness[:40], total=len(out), passed=ok, failed=bad, results=out,
                        status="PASS" if not bad else "FAIL", run_by=actor.user_id)
    db.add(run)
    db.flush()
    audit(db, org_id=actor.org_id, actor_id=actor.user_id, action="hermes.regression_run", target_type="regression_run",
          target_id=run.regression_run_id, detail={"passed": ok, "failed": bad, "method": "HERMES_REEVALUATION"})
    return {"regression_run_id": str(run.regression_run_id), "passed": ok, "failed": bad, "status": run.status,
            "method": "HERMES_REEVALUATION(Hermes 가 근거 도구로 다시 확인 — 자동 재현 하네스 아님)"}


# ------------------------------------------------------------------ §14 도구 공백 신호
def _model_errors(db, org_id, since) -> list[dict]:
    """HT-602: AI 서버가 돌려준 오류(최근 10건) — 상태 코드·오류 문구·호출별 상태. 질문·답은 넣지 않는다."""
    p = AgentRun.plan
    rows = db.scalars(select(AgentRun).where(AgentRun.org_id == org_id, AgentRun.created_at >= since,
                                             (p["model_error"].astext.is_not(None)) | (p["ai_first_failed"]["calls"].astext.is_not(None)))
                      .order_by(AgentRun.created_at.desc()).limit(10))
    out = []
    for r in rows:
        f = r.plan.get("ai_first_failed") or {}
        out.append({"at": r.created_at.isoformat(), "answered": not f, "reason": f.get("reason") or "DIRECT_GEMINI_HTTP_400", "calls": f.get("calls"),
                    "detail": f.get("detail") or r.plan.get("model_error")})
    return out


def tool_gap_signals(db, org_id, days: int = 14, limit: int = 2000) -> dict:
    """직원 AI 실행 기록에서 도구 부족·반복·오류 신호를 집계(대화 본문은 넣지 않음 — 도구 이름·상태·인수 요약만)."""
    since = _now() - timedelta(days=days)
    msgs = list(db.scalars(select(Message).join(ChatSession, ChatSession.session_id == Message.session_id).where(
        ChatSession.org_id == org_id, Message.role == "assistant", Message.created_at >= since).order_by(Message.created_at.desc()).limit(limit)))
    tools: dict = {}
    sigs: dict = {}
    fact = {}
    failed = {}
    busy = 0
    repeated = 0
    runs = 0
    for m in msgs:
        b = m.content_blocks or {}
        route = b.get("execution_route")
        if route not in ("DIRECT_AGENT", "DIRECT_AGENT_FAILED"):
            continue
        runs += 1
        if route == "DIRECT_AGENT_FAILED":
            r = str(b.get("error_code") or (b.get("ai_first_failed") or {}).get("reason") or b.get("error") or "UNKNOWN")[:60]
            failed[r] = failed.get(r, 0) + 1
        busy += bool((b.get("agent_usage") or {}).get("busy_retries"))
        repeated += int((b.get("agent_usage") or {}).get("repeated_calls") or 0)
        v = (b.get("verification") or {}).get("status")
        if v:
            fact[v] = fact.get(v, 0) + 1
        for t in ((b.get("evidence") or {}).get("direct_tools") or []):
            name = t.get("tool") or "?"
            st = t.get("status") or (t.get("result") or {}).get("status") or "?"
            row = tools.setdefault(name, {"tool": name, "calls": 0, "OK": 0, "EMPTY": 0, "ERROR": 0, "DENIED": 0, "OTHER": 0})
            row["calls"] += 1
            row[st if st in ("OK", "EMPTY", "ERROR", "DENIED") else "OTHER"] += 1
            sig = name + " " + json.dumps(t.get("args") or {}, ensure_ascii=False, sort_keys=True)[:120]
            sigs[sig] = sigs.get(sig, 0) + 1
    rows = sorted(tools.values(), key=lambda r: -r["calls"])
    hints = []
    for r in rows:
        bad = r["ERROR"] + r["DENIED"]
        if r["calls"] >= 5 and bad / r["calls"] >= 0.3:
            hints.append({"signal": "TOOL_ERRORS", "tool": r["tool"], "detail": f"실패 {bad}/{r['calls']} — 입력·출력·권한 점검"})
        if r["calls"] >= 5 and r["EMPTY"] / r["calls"] >= 0.5:
            hints.append({"signal": "EMPTY_RESULTS", "tool": r["tool"], "detail": f"결과 없음 {r['EMPTY']}/{r['calls']} — 자료가 있는데 찾는 방법이 부족한지 확인"})
    rep = sorted([{"call": k, "count": n} for k, n in sigs.items() if n >= 3], key=lambda x: -x["count"])[:10]
    if rep:
        hints.append({"signal": "REPEATED_QUERIES", "detail": f"같은 조회 반복 {len(rep)}종 — 직원이 같은 정보를 반복 질문하거나 기억·요약이 부족"})
    if repeated >= 5:
        hints.append({"signal": "REPEATED_CALLS", "detail": f"한 답변 안 같은 도구 반복 호출 {repeated}회"})
    if fact.get("FAIL", 0) + fact.get("WARN", 0) >= 3:
        hints.append({"signal": "FACT_CHECK", "detail": f"근거 없는 기록 번호·건수 {fact.get('FAIL', 0)}+{fact.get('WARN', 0)}건 — 검색·스킬 점검"})
    fb = repeats(db, org_id, days)
    for c in fb["repeated_causes"]:
        hints.append({"signal": "FEEDBACK_" + c["cause"], "detail": f"피드백 원인 '{c['label']}' {c['count']}회 반복"})
    return {"days": days, "answers": runs, "tools": rows[:40], "repeated_queries": rep, "fact_check": fact, "failed_runs": failed,
            "model_errors": _model_errors(db, org_id, since), "recovered_after_busy": busy,
            "repeated_calls": repeated, "feedback": {k: fb[k] for k in ("feedback_by_kind", "by_cause", "open")}, "hints": hints,
            "next": "기존 도구·스킬·검색 개선으로 해결되는지 먼저 판단하고, 신규 도구가 필요하면 propose_task(action_type NEW_TOOL, proposal{...})"}


# ------------------------------------------------------------------ §14 개선 제안 단계·개발 명세
STAGES = ("DISCOVERED", "ANALYZED", "PROPOSED", "DISCUSSING", "APPROVED", "REJECTED", "DEVELOPING", "TESTING", "DEPLOYED", "VERIFIED")
HERMES_STAGES = {"DISCOVERED", "ANALYZED", "PROPOSED", "DISCUSSING", "VERIFIED"}
NEXT = {"DISCOVERED": {"ANALYZED", "PROPOSED", "REJECTED"}, "ANALYZED": {"PROPOSED", "REJECTED"}, "PROPOSED": {"DISCUSSING", "APPROVED", "REJECTED"},
        "DISCUSSING": {"DISCUSSING", "PROPOSED", "APPROVED", "REJECTED"}, "APPROVED": {"DEVELOPING", "REJECTED"},
        "DEVELOPING": {"TESTING"}, "TESTING": {"DEVELOPING", "DEPLOYED"}, "DEPLOYED": {"VERIFIED", "DEVELOPING"}, "VERIFIED": set(), "REJECTED": set()}
PROPOSAL_FIELDS = {"problem": "발생한 업무 문제", "frequency": "발생 빈도", "evidence": "관련 근거", "why_not_existing": "현재 도구로 어려운 이유",
                   "needed": "필요한 신규 도구 또는 기능", "reuse": "기존 도구 재사용 가능성", "io": "입력 및 출력 구조", "effect": "예상 업무 개선 효과",
                   "permissions": "필요한 권한", "data_impact": "데이터 변경 영향", "implementation": "구현 방법", "verification": "검증 방법",
                   "cost": "예상 비용", "owner_questions": "Owner 에게 확인할 사항"}


def clean_proposal(p) -> dict:
    if not isinstance(p, dict):
        return {}
    return {k: str(p[k])[:3000] for k in PROPOSAL_FIELDS if p.get(k) not in (None, "")}


def set_stage(db, actor: User, job_id, stage: str, note: str = "", proposal: dict | None = None, by_owner: bool = False) -> dict:
    from .hermes_bridge import TASK_KIND, task_dict
    if stage not in STAGES:
        raise LearningError(f"단계는 {', '.join(STAGES)} 중 하나")
    j = db.scalar(select(WorkJob).where(WorkJob.job_id == uuid.UUID(str(job_id)), WorkJob.org_id == actor.org_id, WorkJob.kind == TASK_KIND)
                  .with_for_update())
    if not j:
        raise LearningError("제안을 찾을 수 없습니다")
    ck = dict(j.checkpoint or {})
    cur = ck.get("stage") or ("PROPOSED" if j.status == "AWAITING_APPROVAL" else {"APPROVED": "APPROVED", "REJECTED": "REJECTED"}.get(j.status, "PROPOSED"))
    if not by_owner and stage not in HERMES_STAGES:
        raise LearningError(f"{stage} 는 Owner·관리자만 정합니다(Hermes 는 발견·분석·제안·협의·효과 검증까지)")
    if stage != cur and stage not in NEXT.get(cur, set()):
        raise LearningError(f"{cur} → {stage} 로 바꿀 수 없습니다")
    if proposal:
        old = ck.get("proposal") or {}
        ck["proposal_versions"] = (ck.get("proposal_versions") or []) + ([{"at": _now().isoformat(), "proposal": old}] if old else [])
        ck["proposal"] = {**old, **clean_proposal(proposal)}
    ck["stage"] = stage
    j.checkpoint = ck
    if stage in ("APPROVED", "REJECTED") and j.status == "AWAITING_APPROVAL":
        j.status, j.needs_admin = stage, False
    who = "owner" if by_owner else "hermes"
    j.history = (j.history or []) + [{"at": _now().isoformat(), "outcome": f"STAGE:{stage}", "by": who if not by_owner else str(actor.user_id),
                                      "note": (note or "")[:1000] or None}]
    audit(db, org_id=actor.org_id, actor_id=actor.user_id, action="hermes.proposal_stage", target_type="work_job", target_id=j.job_id,
          detail={"from": cur, "to": stage, "by": who})
    return task_dict(j) | {"stage": stage, "proposal": ck.get("proposal")}


def dev_spec(j: WorkJob) -> str:
    """승인된 제안 → Claude Code 개발세션에 줄 개발 명세(마크다운). 자동 전달 연결은 없음 — Owner 가 복사해 전달."""
    c = j.checkpoint or {}
    p = c.get("proposal") or {}
    lines = [f"# 개발 요청 HT-{j.job_no} — {c.get('title')}", "",
             f"- 제안: Hermes · 유형 {c.get('action_type')} · 위험도 {c.get('risk')} · 단계 {c.get('stage') or j.status}",
             f"- 상태 이력: " + " → ".join(h.get("outcome", "") for h in (j.history or [])), "", "## 설명", c.get("description") or "", ""]
    for k, label in PROPOSAL_FIELDS.items():
        if p.get(k):
            lines += [f"## {label}", p[k], ""]
    lines += ["## 개발 규칙(저장소 CLAUDE.md)", "- 합성 데이터로 시험, migration 은 증분만(Owner 백업 후 배포), 유료 API·권한 정책 변경은 Owner 승인",
              "- 완료 보고: 된 것 / 검증한 것 / 남은 문제 — 배포 SHA 와 함께 이 요청 번호로 단계 갱신(DEVELOPING → TESTING → DEPLOYED)", "",
              "> 이 명세는 자동으로 개발 시스템에 전달되지 않습니다. Owner 가 Claude Code 개발세션에 붙여 넣어 전달합니다."]
    return "\n".join(lines)


# ------------------------------------------------------------------ §15 스킬
def _tool_names() -> set[str]:
    from . import hermes_owner_actions as oa, hermes_tools as ht
    from .hermes_bridge import MCP_TOOLS
    names = set(MCP_TOOLS) | set(oa.ACTIONS)
    for g in ht.GROUPS.values():
        names |= set(g["tools"])
    try:
        from . import hermes_changes as hc
        names |= set(hc.TOOLS)
    except (ImportError, AttributeError):
        pass
    return names


def _skill_id(org_id, name: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"hermes-skill:{org_id}:{name.strip().lower()}")


def skill_propose(db, actor: User, name: str, purpose: str, steps: list, reason: str, linked_cases: list | None = None) -> dict:
    name = (name or "").strip()[:80]
    if len(name) < 2 or not steps:
        raise LearningError("스킬 이름과 실행 절차(steps)가 필요합니다")
    known = _tool_names()
    clean = []
    for i, s in enumerate(steps[:30], 1):
        tool = str((s or {}).get("tool") or "").strip()
        if tool not in known:
            raise LearningError(f"{i}단계 도구 '{tool}' 가 실제 Hermes 도구 목록에 없습니다(텍스트만 저장하는 스킬은 만들지 않음)")
        clean.append({"step": str((s or {}).get("step") or "")[:500], "tool": tool, "args_hint": (s or {}).get("args_hint")})
    cases = []
    for c in linked_cases or []:
        try:
            reg = db.get(RegressionCase, uuid.UUID(str(c)))
        except ValueError:
            reg = None
        if reg is None or reg.org_id != actor.org_id:
            raise LearningError(f"연결할 회귀 사례가 없습니다: {c}")
        cases.append(str(reg.regression_id))
    if URL_RE.search(json.dumps(clean, ensure_ascii=False) + purpose + reason):
        raise LearningError("웹 자료(URL)는 Hermes 스킬에 저장하지 않습니다(약관)")
    sid = _skill_id(actor.org_id, name)
    cur = _latest(db, actor.org_id, SKILL_TYPE, sid)
    meta = {"name": name, "purpose": purpose[:1000], "steps": clean, "reason": reason[:2000], "linked_cases": cases, "status": "CANDIDATE",
            "base_version": cur.version if cur else None, "eval": None}
    mv = _new_version(db, actor.org_id, SKILL_TYPE, sid, f"[Hermes 스킬 후보] {name} — {purpose[:200]}", meta, actor.user_id)
    audit(db, org_id=actor.org_id, actor_id=actor.user_id, action="hermes.skill_propose", target_type="hermes_skill", target_id=sid,
          detail={"name": name, "version": mv.version, "steps": len(clean), "linked_cases": len(cases)})
    return {"skill_id": str(sid), "name": name, "version": mv.version, "status": "CANDIDATE",
            "next": "격리 평가(연결한 회귀 사례·기존 정상 동작) 후 skill_evaluate 로 결과 기록 → Owner 승인 시 활성"}


def _skill(db, org_id, name: str) -> tuple[uuid.UUID, MemoryVersion | None, dict]:
    sid = _skill_id(org_id, name)
    cur = _latest(db, org_id, SKILL_TYPE, sid)
    return sid, cur, (_meta(cur.summary)[1] if cur else {})


def skill_evaluate(db, actor: User, name: str, version: int, results: list[dict], regression_ok: bool, notes: str = "") -> dict:
    sid, cur, meta = _skill(db, actor.org_id, name)
    if not cur or cur.version != int(version) or meta.get("status") != "CANDIDATE":
        raise LearningError("평가할 최신 후보 버전이 아닙니다(다시 조회)")
    regs = set(meta.get("linked_cases") or [])
    checked = []
    for r in results or []:
        rid = str(r.get("regression_id") or r.get("case") or "")
        if rid and rid not in regs and rid != "baseline":
            raise LearningError(f"이 스킬에 연결되지 않은 사례: {rid}")
        checked.append({"case": rid or "baseline", "passed": bool(r.get("passed")), "note": str(r.get("note") or "")[:300]})
    if regs and not regs <= {c["case"] for c in checked}:
        raise LearningError("연결한 회귀 사례를 모두 평가해야 합니다")
    passed = bool(checked) and all(c["passed"] for c in checked) and bool(regression_ok)
    meta = {**meta, "status": "EVALUATED" if passed else "EVAL_FAILED",
            "eval": {"results": checked, "regression_ok": bool(regression_ok), "notes": notes[:1000], "at": _now().isoformat(), "by": "hermes"}}
    mv = _new_version(db, actor.org_id, SKILL_TYPE, sid, _meta(cur.summary)[0], meta, actor.user_id)
    audit(db, org_id=actor.org_id, actor_id=actor.user_id, action="hermes.skill_evaluate", target_type="hermes_skill", target_id=sid,
          detail={"version": mv.version, "status": meta["status"], "cases": len(checked)})
    return {"name": name, "version": mv.version, "status": meta["status"]}


def skill_activate(db, admin: User, name: str, version: int | None = None) -> dict:
    """Owner·관리자 승인(기존 승인 절차) — 평가 통과(EVALUATED) 최신 버전만 활성."""
    sid, cur, meta = _skill(db, admin.org_id, name)
    if not cur or (version is not None and cur.version != int(version)):
        raise LearningError("최신 버전이 아닙니다(다시 조회)")
    if meta.get("status") != "EVALUATED":
        raise LearningError("평가를 통과한 버전만 활성화할 수 있습니다")
    meta = {**meta, "status": "ACTIVE", "activated": {"at": _now().isoformat(), "by": str(admin.user_id), "from_version": cur.version}}
    mv = _new_version(db, admin.org_id, SKILL_TYPE, sid, _meta(cur.summary)[0].replace("[Hermes 스킬 후보]", "[Hermes 스킬]"), meta, admin.user_id)
    audit(db, org_id=admin.org_id, actor_id=admin.user_id, action="hermes.skill_activate", target_type="hermes_skill", target_id=sid,
          detail={"version": mv.version, "from_version": cur.version})
    return {"name": name, "version": mv.version, "status": "ACTIVE"}


def skill_rollback(db, admin: User, name: str, to_version: int) -> dict:
    sid, cur, _ = _skill(db, admin.org_id, name)
    old = db.scalar(select(MemoryVersion).where(MemoryVersion.org_id == admin.org_id, MemoryVersion.subject_type == SKILL_TYPE,
                                                MemoryVersion.subject_id == sid, MemoryVersion.version == int(to_version)))
    if not cur or not old:
        raise LearningError("되돌릴 버전이 없습니다")
    body, meta = _meta(old.summary)
    if meta.get("status") not in ("ACTIVE", "EVALUATED"):
        raise LearningError("활성 또는 평가 통과였던 버전으로만 되돌립니다")
    meta = {**meta, "status": "ACTIVE", "rollback": {"from_version": cur.version, "to_version": old.version, "at": _now().isoformat(), "by": str(admin.user_id)}}
    mv = _new_version(db, admin.org_id, SKILL_TYPE, sid, body, meta, admin.user_id)
    audit(db, org_id=admin.org_id, actor_id=admin.user_id, action="hermes.skill_rollback", target_type="hermes_skill", target_id=sid,
          detail={"from_version": cur.version, "to_version": old.version, "new_version": mv.version})
    return {"name": name, "version": mv.version, "status": "ACTIVE", "restored_from": old.version}


def skills(db, org_id, include_history: bool = False) -> list[dict]:
    rows = list(db.scalars(select(MemoryVersion).where(MemoryVersion.org_id == org_id, MemoryVersion.subject_type == SKILL_TYPE)
                           .order_by(MemoryVersion.subject_id, MemoryVersion.version)))
    by: dict = {}
    for r in rows:
        by.setdefault(r.subject_id, []).append(r)
    out = []
    for sid, vers in by.items():
        latest = vers[-1]
        meta = _meta(latest.summary)[1]
        active = next((v for v in reversed(vers) if _meta(v.summary)[1].get("status") == "ACTIVE"), None)
        item = {"skill_id": str(sid), "name": meta.get("name"), "latest_version": latest.version, "latest_status": meta.get("status"),
                "active_version": active.version if active else None, "purpose": meta.get("purpose"),
                "active_steps": _meta(active.summary)[1].get("steps") if active else None, "reason": meta.get("reason"),
                "eval": meta.get("eval"), "linked_cases": meta.get("linked_cases"), "updated_at": latest.created_at.isoformat() if latest.created_at else None}
        if include_history:
            item["history"] = [{"version": v.version, "status": _meta(v.summary)[1].get("status"), "at": v.created_at.isoformat() if v.created_at else None}
                               for v in vers]
        out.append(item)
    return sorted(out, key=lambda x: x["name"] or "")


# ------------------------------------------------------------------ §12.3 Hermes 운영 기억
OPS_KINDS = {"REVIEW_ERROR": "과거 검수 오류", "DATA_QUALITY": "해결한 데이터 품질 문제", "FAILURE_CAUSE": "반복 실패 원인", "POLICY": "회사 운영 정책",
             "PROCEDURE": "처리 절차·사용 도구", "DECISION": "개선 제안·Owner 결정", "OUTCOME": "이전 업무 성공·실패"}


def ops_save(db, actor: User, kind: str, subject: str, content: str, evidence: list | None = None, valid_until: str | None = None) -> dict:
    if kind not in OPS_KINDS:
        raise LearningError(f"종류는 {', '.join(OPS_KINDS)} 중 하나")
    subject, content = (subject or "").strip()[:200], (content or "").strip()[:4000]
    if len(subject) < 2 or len(content) < 2:
        raise LearningError("대상과 내용이 필요합니다")
    if URL_RE.search(content + subject + json.dumps(evidence or [], ensure_ascii=False)):
        raise LearningError("웹 자료(URL)는 Hermes 영속 기억에 저장하지 않습니다(약관) — 회사 DB 근거만")
    sid = uuid.uuid5(uuid.NAMESPACE_URL, f"hermes-ops:{actor.org_id}:{kind}:{subject.lower()}")
    meta = {"kind": kind, "subject": subject, "evidence": [str(e)[:200] for e in (evidence or [])][:20], "valid_until": valid_until, "status": "ACTIVE"}
    mv = _new_version(db, actor.org_id, OPS_TYPE, sid, f"[{OPS_KINDS[kind]}] {subject}: {content}", meta, actor.user_id)
    audit(db, org_id=actor.org_id, actor_id=actor.user_id, action="hermes.ops_memory", target_type="hermes_ops", target_id=sid,
          detail={"kind": kind, "version": mv.version})
    return {"memory_id": str(sid), "version": mv.version, "kind": kind}


def ops_search(db, org_id, query: str = "", kind: str | None = None, limit: int = 20) -> list[dict]:
    latest = select(MemoryVersion.subject_id, func.max(MemoryVersion.version).label("v")).where(
        MemoryVersion.org_id == org_id, MemoryVersion.subject_type == OPS_TYPE).group_by(MemoryVersion.subject_id).subquery()
    q = select(MemoryVersion).join(latest, and_(latest.c.subject_id == MemoryVersion.subject_id, latest.c.v == MemoryVersion.version)).where(
        MemoryVersion.subject_type == OPS_TYPE)
    for t in [t for t in (query or "").split() if len(t) >= 2][:5]:
        q = q.where(MemoryVersion.summary.ilike(f"%{t}%"))
    out = []
    today = _now().date().isoformat()
    for m in db.scalars(q.order_by(MemoryVersion.created_at.desc()).limit(max(1, min(limit, 50)))):
        body, meta = _meta(m.summary)
        if kind and meta.get("kind") != kind:
            continue
        expired = bool(meta.get("valid_until") and str(meta["valid_until"]) < today)
        out.append({"memory_id": str(m.subject_id), "version": m.version, "kind": meta.get("kind"), "subject": meta.get("subject"), "content": body,
                    "evidence": meta.get("evidence"), "valid_until": meta.get("valid_until"), "expired": expired,
                    "status": "EXPIRED" if expired else meta.get("status"), "saved_at": m.created_at.isoformat() if m.created_at else None})
    return out


# ------------------------------------------------------------------ §13 사례 지식(직원 경험 → 회사 지식)
CASE_KINDS = {"FACT": "확인된 사실", "STAFF_HYPOTHESIS": "직원 경험 가설(확정 아님)", "MANUFACTURER": "제조사 자료 근거"}


def case_from_report(db, actor: User, report_id, statement: str, kind: str, conditions: str = "", same_model_only: bool = True,
                     success: bool | None = None, recurrence: bool | None = None, manufacturer_prohibition: str = "",
                     evidence: list | None = None) -> dict:
    """사후 검수 통과(또는 승인 경로) 서비스리포트를 근거로 적용 조건이 붙은 사례 지식을 만든다. 단일 경험을 일반 정답으로 확정하지 않는다."""
    from .names import model_key
    if kind not in CASE_KINDS:
        raise LearningError(f"종류는 {', '.join(CASE_KINDS)} 중 하나")
    statement = (statement or "").strip()[:2000]
    if len(statement) < 5:
        raise LearningError("지식 문장이 필요합니다")
    if URL_RE.search(statement + conditions + manufacturer_prohibition):
        raise LearningError("웹 자료(URL)는 사례 지식에 넣지 않습니다 — 회사 DB·제조사 원본 문서 근거만")
    try:
        rep = db.get(ServiceReport, uuid.UUID(str(report_id)))
    except ValueError:
        rep = None
    if rep is None or rep.org_id != actor.org_id:
        raise LearningError("서비스리포트를 찾을 수 없습니다")
    reg = db.scalar(select(RecordRegistration).where(RecordRegistration.report_id == rep.report_id))
    if reg is not None and reg.review_status != "AI_REVIEWED":
        raise LearningError(f"사후 검수가 끝나지 않은 리포트입니다({reg.review_status}) — 검수·직원 확인 뒤에 지식으로 만듭니다")
    from .models import Device, EquipmentModel
    dev = db.get(Device, rep.device_id) if rep.device_id else None
    std = db.get(EquipmentModel, dev.model_id) if dev and dev.model_id else None
    model = (std.standard_name if std else (dev.model if dev else None))
    if same_model_only and not model:
        raise LearningError("장비 모델이 없는 리포트는 '같은 모델만' 조건을 붙일 수 없습니다")
    sid = uuid.uuid5(uuid.NAMESPACE_URL, f"case-knowledge:{actor.org_id}:{rep.report_id}:{hashlib.sha256(statement.encode()).hexdigest()[:10]}")
    meta = {"kind": kind, "report_id": str(rep.report_id), "report_code": f"SR-{rep.report_no:04d}", "report_revision": rep.revision,
            "model": model, "model_key": model_key(model) if model else None, "manufacturer": (std.manufacturer if std else (dev.manufacturer if dev else None)),
            "same_model_only": bool(same_model_only), "conditions": conditions[:1000], "symptom": (rep.symptom or "")[:300],
            "cause": (rep.confirmed_cause or rep.suspected_cause or "")[:300], "action": (rep.action or "")[:300], "outcome": (rep.outcome or "")[:300],
            "success": success, "recurrence": recurrence, "manufacturer_prohibition": manufacturer_prohibition[:500],
            "evidence": [str(e)[:200] for e in (evidence or [])][:10], "supporting_reports": [str(rep.report_id)], "applied": {"success": 0, "fail": 0}}
    label = CASE_KINDS[kind]
    body = (f"[사례 지식 · {label}] {statement} · 모델 {model or '미상'}{' (같은 모델만)' if same_model_only else ''}"
            f"{' · 적용 조건: ' + conditions if conditions else ''} · 근거 {meta['report_code']}(개정 {rep.revision})"
            f"{' · 제조사 금지: ' + manufacturer_prohibition if manufacturer_prohibition else ''}")
    mv = _new_version(db, actor.org_id, CASE_TYPE, sid, body, meta, actor.user_id)
    audit(db, org_id=actor.org_id, actor_id=actor.user_id, action="hermes.case_knowledge", target_type="case_knowledge", target_id=sid,
          detail={"report": meta["report_code"], "kind": kind, "version": mv.version})
    return {"knowledge_id": str(sid), "version": mv.version, "kind": kind, "report": meta["report_code"]}


def case_update(db, actor: User, knowledge_id, statement: str | None = None, reason: str = "", outcome: str | None = None,
                add_report_id=None, kind: str | None = None, retire: bool = False) -> dict:
    """사례 지식 교정(새 버전)·적용 결과 누적(효과)·근거 리포트 추가(빈도)·폐기. 이전 버전은 보존."""
    try:
        sid = uuid.UUID(str(knowledge_id))
    except ValueError:
        raise LearningError("지식 ID 형식이 아닙니다")
    cur = _latest(db, actor.org_id, CASE_TYPE, sid)
    if cur is None:
        raise LearningError("사례 지식이 없습니다")
    body, meta = _meta(cur.summary)
    if meta.get("retired"):
        raise LearningError("폐기된 지식입니다")
    meta = dict(meta)
    if outcome is not None:
        if outcome not in ("SUCCESS", "FAIL"):
            raise LearningError("outcome 은 SUCCESS|FAIL")
        a = dict(meta.get("applied") or {"success": 0, "fail": 0})
        a["success" if outcome == "SUCCESS" else "fail"] += 1
        meta["applied"] = a
    if add_report_id:
        rep = db.get(ServiceReport, uuid.UUID(str(add_report_id)))
        if rep is None or rep.org_id != actor.org_id:
            raise LearningError("추가할 리포트가 없습니다")
        meta["supporting_reports"] = sorted(set(meta.get("supporting_reports") or []) | {str(rep.report_id)})
    if kind:
        if kind not in CASE_KINDS:
            raise LearningError("종류 오류")
        meta["kind"] = kind
    if statement:
        if URL_RE.search(statement):
            raise LearningError("웹 자료(URL)는 넣지 않습니다")
        body = re.sub(r"^\[사례 지식 · [^\]]*\] .*? · 모델", f"[사례 지식 · {CASE_KINDS[meta['kind']]}] {statement.strip()[:2000]} · 모델", body, count=1)
    elif kind:
        body = re.sub(r"^\[사례 지식 · [^\]]*\]", f"[사례 지식 · {CASE_KINDS[meta['kind']]}]", body, count=1)
    if retire:
        from .chat_knowledge import DELETED
        body, meta["retired"] = f"{DELETED} {body}", True
    meta["last_change"] = {"reason": reason[:500], "at": _now().isoformat(), "by": str(actor.user_id)}
    mv = _new_version(db, actor.org_id, CASE_TYPE, sid, body, meta, actor.user_id)
    audit(db, org_id=actor.org_id, actor_id=actor.user_id, action="hermes.case_knowledge_update", target_type="case_knowledge", target_id=sid,
          detail={"version": mv.version, "outcome": outcome, "retire": retire, "reason": reason[:200]})
    return {"knowledge_id": str(sid), "version": mv.version, "applied": meta.get("applied"), "supporting_reports": len(meta.get("supporting_reports") or []),
            "retired": bool(meta.get("retired"))}


def present(db, m: MemoryVersion) -> dict:
    """공용 지식 검색 결과용 — 사례 지식은 사실/가설·적용 조건·근거 개정·효과(성공/실패)·빈도(근거 리포트 수)를 함께."""
    body, meta = _meta(m.summary)
    if m.subject_type != CASE_TYPE:
        return {"summary": body}
    rep = db.get(ServiceReport, uuid.UUID(meta["report_id"])) if meta.get("report_id") else None
    stale = bool(rep and rep.revision != meta.get("report_revision"))
    a = meta.get("applied") or {}
    return {"summary": body, "case_kind": meta.get("kind"), "case_kind_label": CASE_KINDS.get(meta.get("kind"), meta.get("kind")),
            "model": meta.get("model"), "same_model_only": meta.get("same_model_only"), "conditions": meta.get("conditions") or None,
            "manufacturer_prohibition": meta.get("manufacturer_prohibition") or None, "evidence_report": meta.get("report_code"),
            "report_revision": meta.get("report_revision"), "source_changed": stale,
            "frequency_reports": len(meta.get("supporting_reports") or []), "applied_success": a.get("success", 0), "applied_fail": a.get("fail", 0),
            "note": ("근거 리포트가 이후 수정됨 — get_service_report 로 최신 확인 후 사용. " if stale else "")
                    + ("직원 경험 가설 — 확정 사실처럼 말하지 말고 적용 조건(같은 모델·증상)을 확인." if meta.get("kind") == "STAFF_HYPOTHESIS" else "")}


def summary(db, org_id) -> dict:
    """Hermes 화면 '학습·개선' 패널."""
    from . import answer_coach
    from .hermes_bridge import TASK_KIND, task_dict
    props = list(db.scalars(select(WorkJob).where(WorkJob.org_id == org_id, WorkJob.kind == TASK_KIND).order_by(WorkJob.created_at.desc()).limit(30)))
    return {"coach": answer_coach.overview(db, org_id), "feedback": repeats(db, org_id, 30), "skills": skills(db, org_id, include_history=True),
            "proposals": [task_dict(j) | {"stage": (j.checkpoint or {}).get("stage"), "has_proposal": bool((j.checkpoint or {}).get("proposal"))} for j in props],
            "case_knowledge": db.scalar(select(func.count(func.distinct(MemoryVersion.subject_id))).where(
                MemoryVersion.org_id == org_id, MemoryVersion.subject_type == CASE_TYPE)) or 0,
            "ops_memory": db.scalar(select(func.count(func.distinct(MemoryVersion.subject_id))).where(
                MemoryVersion.org_id == org_id, MemoryVersion.subject_type == OPS_TYPE)) or 0}
