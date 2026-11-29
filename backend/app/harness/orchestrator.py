"""총괄 오케스트레이터 — MVP: 규칙·SQL 엔진(cbr-rules-0.1.0)으로 실제 실행. 자연어 분석(6단계 Claude)은 인터페이스만.

개별 에이전트는 '여러 거래처 사례 종합·조치 효과 분석'이 필요할 때만 request_orchestrator_analysis 로 요청한다.
요청자 권한(거래처 범위)과 대상 세션은 백엔드가 확정해 input 에 고정하며, 모델/AI 가 바꿀 수 없다.
도구는 아래 10종뿐이며 임의 SQL 없음. 모든 호출은 tool_calls 에 기록.
"""
import time
import traceback
import uuid
from datetime import date, datetime, timezone

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import cbr
from ..models import FailureItem, OrchestratorRequest, Score, SessionInbox, ToolCall, User, ValidationCase
from ..security import allowed_customer_ids
from ..validation.rules import RULE_VERSION, Finding
from ..validation.scoring import SCORING_VERSION, score


# ------------------------------------------------------------------ 도구 계약 (입력 스키마)
class ResolveModelIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class ExpandSymptomIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class SimilarCasesIn(BaseModel):
    model: str = Field(max_length=100)
    symptom_codes: list[str] = Field(max_length=10)
    limit: int = Field(default=10, ge=1, le=50)


class FailureHistoryIn(BaseModel):
    device_id: uuid.UUID


class AggregateIn(BaseModel):
    model: str = Field(max_length=100)
    symptom_codes: list[str] = Field(max_length=10)
    date_from: date | None = None
    date_to: date | None = None


class RankIn(AggregateIn):
    pass


class ValidateIn(AggregateIn):
    pass


class PublishIn(BaseModel):
    summary: str = Field(max_length=2000)


TOOL_SCHEMAS = {
    "resolve_equipment_model": (ResolveModelIn, "장비 모델 표준명 식별(토큰 정확 일치, 유사명 제외 목록 반환)"),
    "expand_symptom_query": (ExpandSymptomIn, "표준 장애 분류·동의어 확장"),
    "search_similar_service_cases": (SimilarCasesIn, "유사 장애 사례 상세(Top-K) — 통계 계산에 사용 금지"),
    "get_equipment_failure_history": (FailureHistoryIn, "특정 장비의 장애 사례 이력"),
    "aggregate_action_outcomes": (AggregateIn, "권한 범위 전체 승인 사례 SQL 집계(해결·조치·출처)"),
    "analyze_recurrence": (AggregateIn, "관찰 기간 충족 사례의 재발 분석"),
    "rank_supported_actions": (RankIn, "제조사 지침+사례 결과 규칙 정렬(금지 조치 제외)"),
    "validate_case_sources": (ValidateIn, "ID·날짜·권한·집계 재계산 독립 검증"),
    "request_orchestrator_analysis": (AggregateIn, "개별 에이전트 → 총괄 분석 요청(백엔드가 권한·세션 확정)"),
    "publish_session_context": (PublishIn, "분석 결과를 요청 세션에 전달(대상 세션은 백엔드 확정)"),
}


def tool_definitions() -> list[dict]:
    return [{"name": n, "description": d, "input_schema": m.model_json_schema()} for n, (m, d) in TOOL_SCHEMAS.items()]


class ToolRunner:
    def __init__(self, db: Session, org_id, req: OrchestratorRequest | None, run_id=None, caller="ORCHESTRATOR"):
        self.db, self.org_id, self.req, self.run_id, self.caller = db, org_id, req, run_id, caller

    def call(self, name: str, args: dict, fn):
        model, _ = TOOL_SCHEMAS[name]
        t0 = time.time()
        try:
            a = model.model_validate(args)
        except ValidationError as e:
            self._log(name, args, "ERROR", None, t0, f"invalid_args: {str(e)[:200]}")
            raise
        try:
            out = fn(a)
            total = out.get("total_count") if isinstance(out, dict) else None
            self._log(name, args, "OK" if (not isinstance(out, dict) or out.get("status", "OK") in ("OK", "PASS")) else out.get("status"), total, t0, None)
            return out
        except Exception as e:
            self._log(name, args, "ERROR", None, t0, str(e)[:300])
            raise

    def _log(self, name, args, status, total, t0, err):
        safe = {k: (str(v) if not isinstance(v, (int, float, list, type(None))) else v) for k, v in args.items()}
        self.db.add(ToolCall(org_id=self.org_id, caller=self.caller, run_id=self.run_id, orchestrator_request_id=self.req.request_id if self.req else None,
                             tool=name, args=safe, status=status, total_count=total, latency_ms=int((time.time() - t0) * 1000), error=err))
        self.db.flush()


# ------------------------------------------------------------------ 분석 실행
def analyze(db: Session, req: OrchestratorRequest) -> dict:
    inp = req.input
    user = db.get(User, req.user_id)
    allowed = allowed_customer_ids(db, user)  # 요청자 권한 범위 (백엔드 확정)
    tr = ToolRunner(db, req.org_id, req, req.run_id)
    org = req.org_id
    st = cbr.settings(db, org)
    mres = tr.call("resolve_equipment_model", {"text": inp["text"]}, lambda a: cbr.resolve_equipment_model(db, org, a.text))
    codes = tr.call("expand_symptom_query", {"text": inp["text"]}, lambda a: {"codes": cbr.classify_symptom(db, org, a.text), "status": "OK"})["codes"]
    if mres["status"] != "OK" or not codes:
        return {"status": "INSUFFICIENT", "engine": cbr.ENGINE, "settings_version": st.version, "settings_status": st.status,
                "scope": {"model": ", ".join(m["model"] for m in mres["models"]) or "식별 불가", "symptom_labels": codes, "customers_allowed": len(allowed)},
                "limits": ["장비 모델을 하나로 식별할 수 없습니다 (표준 모델명 또는 등록 동의어로 말씀해 주세요)." if mres["status"] != "OK" else "증상을 표준 장애 분류로 식별할 수 없습니다 — 분류 사전에 없는 표현입니다(검수 대기)."],
                "stats": None, "actions": [], "ranking": [], "cases": []}
    model = mres["models"][0]
    syms = {s.code: s for s in cbr.symptom_dict(db, org)}
    agg = tr.call("aggregate_action_outcomes", {"model": model["model"], "symptom_codes": codes},
                  lambda a: cbr.aggregate(db, org, allowed, a.model, a.symptom_codes) | {"status": "OK", "total_count": None})
    tr.call("analyze_recurrence", {"model": model["model"], "symptom_codes": codes}, lambda a: {"status": "OK", **agg["stats"]["recurrence"]})
    guides, guide_list, old_conf = cbr.guidelines_for(db, org, model["model"])
    for a in agg["actions"]:
        a["guideline"] = guides.get(a["action_type"])  # 현행(CURRENT) 지침만 연결
    ranking = tr.call("rank_supported_actions", {"model": model["model"], "symptom_codes": codes},
                      lambda a: {"status": "OK", "items": cbr.rank_actions(agg, guides, old_conf, agg["params"])})["items"]
    val = tr.call("validate_case_sources", {"model": model["model"], "symptom_codes": codes},
                  lambda a: cbr.validate_sources(db, org, allowed, agg, a.model, a.symptom_codes))
    topk = tr.call("search_similar_service_cases", {"model": model["model"], "symptom_codes": codes, "limit": 10},
                   lambda a: {"status": "OK", "items": cbr.case_rows(agg, db)[-a.limit:][::-1], "total_count": agg["stats"]["unique_cases"]})["items"]
    excl = cbr.excluded_counts(db, org, allowed, model["model"], codes, mres["excluded_similar"])
    s = agg["stats"] | {"excluded": excl}
    limits = []
    if s["unique_cases"] == 0:
        limits.append("권한 범위 내 승인된 관련 사례가 없습니다 — 근거 부족.")
    if not s["resolution"]["sufficient"]:
        limits.append(f"결과가 확인된 사례가 {s['resolution']['confirmed']}건으로 최소 표본 {agg['params']['min_sample']}건 미만 — 해결률은 참고용.")
    if not s["recurrence"]["sufficient"]:
        limits.append(f"재발 판단 가능한 사례(관찰 {s['recurrence']['observation_days']}일 충족)가 {s['recurrence']['eligible']}건뿐 — 재발률은 참고용.")
    if s["resolution"]["unknown"]:
        limits.append(f"결과 미기재 사례 {s['resolution']['unknown']}건은 해결로 간주하지 않았습니다.")
    if excl["unapproved"]:
        limits.append(f"아직 승인되지 않은(검수 대기·미연결) 관련 기록 {excl['unapproved']}건은 분석 범위 밖입니다.")
    limits.append("DB 에 등록되지 않은 과거 리포트는 분석에 포함되지 않습니다.")
    limits += old_conf
    dates = [c.occurred_at for c in agg["cases"]]
    result = {
        "status": "COMPLETED" if s["unique_cases"] else "INSUFFICIENT", "engine": cbr.ENGINE, "settings_version": st.version, "settings_status": st.status,
        "request_id": str(req.request_id), "intent": "CASE_ANALYSIS", "routing": "개별 에이전트 → 총괄 오케스트레이터(규칙·SQL 엔진)",
        "scope": {"model": model["model"], "manufacturer": model["manufacturer"], "symptom_codes": codes, "symptom_labels": [syms[c].label for c in codes],
                  "synonyms": [w for c in codes for w in syms[c].synonyms][:12], "excluded_models": mres["excluded_similar"], "customers_allowed": len(allowed),
                  "approved_only": True, "dictionary_version": cbr.dictionary_version(db, org),
                  "period": {"from": min(dates).isoformat() if dates else None, "to": datetime.now(timezone.utc).date().isoformat()},
                  "sql_total_cases": s["unique_cases"], "topk_returned": len(topk)},
        "stats": s, "actions": agg["actions"], "ranking": ranking, "cases": topk, "guidelines": guide_list, "limits": limits, "validation": val,
    }
    if val["status"] != "PASS":
        result["status"] = "FAILED"
        result["error"] = "독립 검증 실패 — 결과 표시·추천 차단: " + "; ".join(val["failed"][:3])
        result["ranking"] = []
    # 자연어 요약: MVP 는 Fixture(DEMO) — 숫자는 위 SQL 결과에서만 가져옴
    if result["status"] == "COMPLETED":
        r = s["resolution"]
        top = [x for x in ranking if not x["excluded"]][:2]
        ex = [x["label"] for x in ranking if x["excluded"]]
        result["narrative"] = (f"[DEMO 모의 응답 · 실제 AI 아님] 승인된 {model['model']} {', '.join(result['scope']['symptom_labels'])} 사례는 {s['customers']}개 거래처, {s['unique_cases']}건(방문 {s['visits']}회)입니다. "
                               f"결과가 확인된 {r['confirmed']}건 중 해결 {r['resolved']}건, 부분 해결 {r['partial']}건, 미해결 {r['unresolved']}건이며 {r['unknown']}건은 결과가 기록되지 않았습니다. "
                               + (f"권장 순서는 {' → '.join(x['label'] for x in top)} 순(규칙 정렬)입니다. " if top else "")
                               + (f"{', '.join(ex)}은(는) 제조사 지침상 금지로 제외했습니다. " if ex else "")
                               + "실행 전 담당자 확인이 필요합니다.")
    return result


def _case_findings(result: dict) -> list[Finding]:
    f = []
    if result["status"] == "FAILED":
        f.append(Finding("CBR-04", "CRITICAL", result.get("error", "분석 검증 실패"), target="analysis"))
    if result["status"] == "INSUFFICIENT":
        f.append(Finding("CBR-05", "MAJOR", "근거 부족 — " + "; ".join(result.get("limits", [])[:1]), target="analysis"))
    s = result.get("stats") or {}
    if s and not s.get("resolution", {}).get("sufficient", True):
        f.append(Finding("CBR-01", "MINOR", "해결률 표본 부족", target="stats"))
    for r in result.get("ranking", []):
        if r["excluded"]:
            f.append(Finding("CBR-02", "MINOR", f"제조사 금지 조치 '{r['label']}' 추천 제외", target=r["action_type"]))
        if any("구버전" in x for x in r["flags"]):
            f.append(Finding("CBR-03", "MAJOR", f"'{r['label']}' 구버전 지침과 충돌 — 담당자 확인", target=r["action_type"]))
    return f


def _step(req: OrchestratorRequest, done: str, nxt: str | None, cp: dict | None = None) -> None:
    """총괄 업무 단위 상태 기록 — 재개 시 대화 이력이 아니라 이 상태·근거로 복원한다(A9 3.5)."""
    req.steps_done = list(req.steps_done or []) + ([done] if done not in (req.steps_done or []) else [])
    req.next_step = nxt
    if cp is not None:
        req.checkpoint = {**(req.checkpoint or {}), **cp}
    req.last_checkpoint_at = datetime.now(timezone.utc)


def execute(db: Session, req: OrchestratorRequest) -> dict:
    req.status, req.attempts = "RUNNING", req.attempts + 1
    _step(req, "STARTED", "ANALYZE")
    db.flush()
    try:
        result = analyze(db, req)
        req.result, req.status, req.error = result, ("FAILED" if result["status"] == "FAILED" else "COMPLETED"), result.get("error")
    except Exception as e:
        db.rollback()
        req = db.get(OrchestratorRequest, req.request_id)
        req.status, req.error = "FAILED", f"{e}"[:500]
        req.attempts = (req.attempts or 0) + 1
        result = {"status": "FAILED", "error": f"총괄 분석 오류: {e}"[:300], "request_id": str(req.request_id), "trace": traceback.format_exc()[-300:]}
        req.result = result
    req.finished_at = datetime.now(timezone.utc)
    st = result.get("stats") or {}
    _step(req, "ANALYZED" if req.status == "COMPLETED" else "FAILED", "DELIVER" if req.status == "COMPLETED" else None,
          {"status": result.get("status"), "unique_cases": st.get("unique_cases"), "settings_version": req.settings_version,
           "requester": str(req.user_id), "target_session": str(req.session_id)})
    req.recoverable = True  # 결정적 SQL·규칙 엔진 — 같은 입력으로 재실행 가능
    _orch_checkpoint(db, req, result)
    # 분석 평가 사례 (객관 검증 결과 저장 — AI 평가는 NOT_RUN)
    findings = _case_findings(result)
    if findings:
        from ..validation.scoring import RUN_NOT_APPLICABLE

        sc = score(findings, RUN_NOT_APPLICABLE)
        case = ValidationCase(org_id=req.org_id, run_id=req.run_id, session_id=req.session_id, case_type="CBR_ANALYSIS", rule_version=RULE_VERSION,
                              scoring_version=SCORING_VERSION, trace_id=str(req.request_id).replace("-", ""), outcome="FAIL" if sc["critical"] else ("NEEDS_INPUT" if sc["blocking"] else "PASS"),
                              blocking=sc["blocking"])
        db.add(case)
        db.flush()
        for x in findings:
            db.add(FailureItem(case_id=case.case_id, code=x.code, category=x.category, severity=x.severity, target=x.target, message=x.message))
        db.add(Score(case_id=case.case_id, scorer="RULE", status="SCORED", total=sc["total"], breakdown={"categories": sc["breakdown"], "grade": sc["grade"]}, criteria_version=SCORING_VERSION))
        db.add(Score(case_id=case.case_id, scorer="AI", status="NOT_RUN", criteria_version=SCORING_VERSION))
    db.flush()
    return result


def _orch_state(db: Session, req: OrchestratorRequest) -> dict:
    from .context import digest
    user = db.get(User, req.user_id)
    result = req.result or {}
    return {"request_id": str(req.request_id), "requester": str(req.user_id),
            "target_session": str(req.session_id), "run_id": str(req.run_id),
            "input_sha256": digest(req.input), "result_sha256": digest(result),
            "status": result.get("status"), "request_status": req.status,
            "steps_done": list(req.steps_done or []), "next_step": req.next_step,
            "delivery_status": req.delivery_status, "sources": result.get("sources") or [],
            "stats": result.get("stats") or {}, "engine": req.engine,
            "settings_version": req.settings_version,
            "allowed_customer_ids": sorted(str(x) for x in allowed_customer_ids(db, user)) if user else []}


def _orch_checkpoint(db: Session, req: OrchestratorRequest, result: dict) -> None:
    from ..models import ContextCheckpoint
    state = _orch_state(db, req)
    db.add(ContextCheckpoint(org_id=req.org_id, scope="ORCH_TASK", orchestrator_request_id=req.request_id,
                             run_id=req.run_id, reason="THRESHOLD", state=state,
                             summary=f"[총괄 업무 {str(req.request_id)[:8]}] {result.get('status')}",
                             summarizer="rules-0.2.0", harness_version=req.harness_version or req.engine,
                             status="PENDING", is_mock_tokens=True))


def verify_delivery(db: Session, req: OrchestratorRequest) -> bool:
    from ..models import AgentRun, ChatSession, ContextCheckpoint, ContextHandoff
    db.flush()
    ck = db.scalar(select(ContextCheckpoint).where(ContextCheckpoint.orchestrator_request_id == req.request_id,
                   ContextCheckpoint.scope == "ORCH_TASK").order_by(ContextCheckpoint.checkpoint_no.desc()).limit(1))
    run = db.get(AgentRun, req.run_id)
    sess = db.get(ChatSession, req.session_id)
    user = db.get(User, req.user_id)
    scope_ok = bool(run and sess and user and user.active and not sess.archived and run.org_id == sess.org_id == user.org_id == req.org_id
                    and run.user_id == sess.user_id == req.user_id and run.session_id == req.session_id)
    actual = _orch_state(db, req)
    # The delivery transition is the only permitted change after verification.
    if req.delivery_status == "DELIVERED":
        actual["steps_done"] = [x for x in actual["steps_done"] if x != "DELIVERED"]
        actual["next_step"] = "DELIVER"
        actual["delivery_status"] = None
    checks = {"target_scope": scope_ok,
              "harness_version_match": bool(ck and ck.harness_version == (req.harness_version or req.engine)),
              "checkpoint_scope": bool(ck and ck.org_id == req.org_id and ck.run_id == req.run_id),
              "state_preserved": bool(ck and ck.state == actual),
              "ready_to_deliver": req.status == "COMPLETED" and actual["next_step"] == "DELIVER"}
    checks["ok"] = all(checks.values())
    if ck:
        ck.status = "VALID" if checks["ok"] else "INVALID"
        ck.verification = checks
    db.add(ContextHandoff(org_id=req.org_id, kind="ORCH_DELIVERY",
                          checkpoint_id=ck.checkpoint_id if ck else None, run_id=req.run_id,
                          session_id=req.session_id, checks=checks,
                          status="VERIFIED" if checks["ok"] else "FAILED", needs_admin=not checks["ok"]))
    return checks["ok"]


def request_analysis(db: Session, *, user: User, session_id, run_id, text: str) -> OrchestratorRequest:
    """request_orchestrator_analysis: 권한·대상 세션은 인증 주체에서 확정 (입력으로 받지 않음)."""
    req = OrchestratorRequest(org_id=user.org_id, user_id=user.user_id, session_id=session_id, run_id=run_id, kind="CBR_ANALYSIS",
                              input={"text": text[:2000], "requested_by": str(user.user_id), "session_id": str(session_id)}, status="QUEUED", engine=cbr.ENGINE,
                              settings_version=cbr.settings(db, user.org_id).version, harness_version=f"orchestrator:{cbr.ENGINE}",
                              steps_done=["REQUESTED"], next_step="ANALYZE")
    db.add(req)
    db.flush()
    ToolRunner(db, user.org_id, req, run_id, caller="AGENT")._log("request_orchestrator_analysis", {"session_id": str(session_id)}, "OK", None, time.time(), None)
    return req


def publish_session_context(db: Session, req: OrchestratorRequest) -> bool:
    if not verify_delivery(db, req):
        req.delivery_status = "FAILED"
        return False
    if req.delivery_status != "DELIVERED":
        ToolRunner(db, req.org_id, req, req.run_id)._log("publish_session_context", {"session_id": str(req.session_id)}, "OK", None, time.time(), None)
        req.delivery_status = "DELIVERED"
        _step(req, "DELIVERED", None)
    return True
