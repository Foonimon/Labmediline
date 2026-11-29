"""하네스 버전 관리·회귀 재실행·롤백 (harness-versions-0.2.0, A6-5·A9 5.2).

- 하네스 = 개별·총괄 에이전트의 동작 규칙 묶음(config). MVP 에서 실제로 동작에 반영되는 스위치:
    verifier.block_unknown_numbers  근거 없는 수치·기록 ID 문장 차단
    rules.numeric_check            원본 대비 QC 수치 불일치(NUM-01) 검출
    cbr.exclude_prohibited         제조사 금지 조치 추천 제외(CBR-02)
- 변경 절차: DRAFT 생성 → 회귀 재실행(기준 버전과 비교) → PASS 일 때만 관리자 활성화 → 문제 시 이전 버전으로 롤백.
  자동 맥락 전환(context.py)은 하네스를 바꾸지 않는다 — AI 가 스스로 운영 정책을 바꿀 수 없다.
- 회귀 여부와 후보 버전의 기대 코드 충족 여부를 분리한다. 빈 데이터셋, 재실행 오류, 재현 불가 사례는 활성화를 차단한다.
  재실행은 DB savepoint 안에서 수행 후 롤백한다. 이 게이트는 등록된 코드 및 합성 verifier 대조군 범위의 검증이다.
"""
import uuid
import hashlib
import json
from contextvars import ContextVar
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import get_settings
from ..models import Agent, AgentRun, Message, OrchestratorRequest, RecordCandidate, RegressionCase, RegressionRun, HarnessVersion, ValidationCase, FailureItem

VERSIONS_VERSION = "harness-versions-0.2.0"
DEFAULT_CONFIG = {"verifier.block_unknown_numbers": True, "rules.numeric_check": True, "cbr.exclude_prohibited": True}
_override: ContextVar[dict | None] = ContextVar("harness_override", default=None)


def flag(name: str) -> bool:
    cfg = _override.get()
    if cfg is not None and name in cfg:
        return bool(cfg[name])
    return bool(DEFAULT_CONFIG.get(name, True))


def ensure_baseline(db: Session, org_id) -> HarnessVersion:
    v = db.scalar(select(HarnessVersion).where(HarnessVersion.org_id == org_id, HarnessVersion.status == "ACTIVE"))
    if v:
        return v
    base = get_settings().policy_version
    v = db.get(HarnessVersion, base) or HarnessVersion(version=base, org_id=org_id, config=dict(DEFAULT_CONFIG), status="ACTIVE",
                                                        note="기준 하네스(초기 배포 값)", activated_at=datetime.now(timezone.utc))
    v.status = "ACTIVE"
    db.add(v)
    db.flush()
    return v


def active_config(db: Session, org_id) -> dict:
    return {**DEFAULT_CONFIG, **(ensure_baseline(db, org_id).config or {})}


# ------------------------------------------------------------------ 회귀 재실행
class ReplayUnavailable(Exception):
    """실제 재실행으로 증명할 수 없는 사례는 기대 코드를 반환하지 않는다."""
    def __init__(self, message: str, status: str = "NOT_REPRODUCIBLE"):
        super().__init__(message)
        self.status = status


def _replay(db: Session, rc: RegressionCase) -> set[str]:
    case = db.get(ValidationCase, rc.case_id)
    if not case or case.org_id != rc.org_id:
        raise ReplayUnavailable("원본 검증 사례 없음 또는 조직 불일치", "BLOCKED")
    if case.case_type == "CANDIDATE" and case.candidate_id:
        from .. import candidates

        cand = db.get(RecordCandidate, case.candidate_id)
        if not cand or cand.org_id != rc.org_id:
            raise ReplayUnavailable("원본 후보 없음 또는 조직 불일치", "BLOCKED")
        new = candidates.validate(db, cand)
        db.flush()
        return {f.code for f in db.scalars(select(FailureItem).where(FailureItem.case_id == new.case_id))}
    if case.case_type == "CBR_ANALYSIS" and case.run_id:
        from . import orchestrator

        req = db.scalar(select(OrchestratorRequest).where(OrchestratorRequest.run_id == case.run_id).limit(1))
        if not req or req.org_id != rc.org_id:
            raise ReplayUnavailable("총괄 요청 없음 또는 조직 불일치", "BLOCKED")
        return {f.code for f in orchestrator._case_findings(orchestrator.analyze(db, req))}
    if case.case_type == "AGENT_RUN" and case.run_id:
        from . import verifier

        run = db.get(AgentRun, case.run_id)
        if not run or run.org_id != rc.org_id:
            raise ReplayUnavailable("원본 실행 없음 또는 조직 불일치", "BLOCKED")
        if set(rc.failure_codes) - {"HAL-02"}:
            raise ReplayUnavailable("SEC/WEB/RET 등은 실제 입력·도구 실행 재현이 필요")
        v = run.verification or {}
        mode = v.get("mode")
        if mode not in ("strict", "conversational"):
            raise ReplayUnavailable("원본 verifier 모드 미기록")
        if run.retrieval is None or not isinstance(v.get("text"), str):
            raise ReplayUnavailable("원본 응답 또는 근거 미기록")
        if v.get("blocked_sentences") or v.get("status") != "PASS":
            # 차단 후 텍스트에 원문 조각을 덧붙이는 것은 동일 입력 재현이 아니다.
            raise ReplayUnavailable("차단 전 전체 응답을 정확하게 복원할 수 없음")
        out = verifier.verify(v["text"], run.retrieval, conversational=mode == "conversational")
        return {"HAL-02"} if out["status"] == "WARN" else set()
    raise ReplayUnavailable("지원되지 않는 회귀 유형")


def _verifier_controls() -> list[dict]:
    """허용된 정상 답변과 오류 답변을 동일 설정에서 실제 verifier로 검사한다."""
    from . import verifier

    evidence = {"context": {"customer_name": "합성병원"}, "total": 3}
    cases = [
        ("strict_known", "합성병원 장비 3 대.", False, "PASS"),
        ("strict_unknown", "합성병원 장비 99 대.", False, "WARN"),
        ("conversational_known", "합성병원 장비 3 대.", True, "PASS"),
        ("conversational_unknown", "합성병원 장비 99 대.", True, "WARN"),
        ("general_knowledge", "물은 100 도에서 끓습니다.", True, "PASS"),
    ]
    results = []
    for name, text, conversational, expected in cases:
        out = verifier.verify(text, evidence, conversational=conversational)
        actual = out["status"]
        unchanged = out["text"] == text if expected == "PASS" else bool(out["blocked_sentences"])
        results.append({"id": name, "expected": expected, "actual": actual,
                        "mode": "conversational" if conversational else "strict",
                        "status": "PASS" if actual == expected and unchanged else "FAIL"})
    return results


def _evaluate_replay(db, rc, cfg: dict) -> dict:
    tok = _override.set(cfg)
    try:
        # ContextVar 복원은 savepoint 생성/rollback 예외에도 수행한다.
        sp = db.begin_nested()
        try:
            got = _replay(db, rc)
        finally:
            sp.rollback()
        expected = set(rc.failure_codes)
        missing, unexpected = expected - got, got - expected
        return {"codes": sorted(got), "detected": not missing,
                "missing_codes": sorted(missing), "unexpected_codes": sorted(unexpected),
                "status": "PASS" if not missing and not unexpected else "FAIL"}
    except ReplayUnavailable as exc:
        return {"codes": [], "detected": False, "status": exc.status, "reason": str(exc)}
    except Exception as exc:
        return {"codes": [], "detected": False, "status": "BLOCKED", "error": type(exc).__name__}
    finally:
        _override.reset(tok)


def _evaluate_controls(cfg: dict) -> dict:
    tok = _override.set(cfg)
    try:
        results = _verifier_controls()
        return {"status": "PASS" if results and all(x["status"] == "PASS" for x in results) else "FAIL",
                "results": results}
    except Exception as exc:
        return {"status": "BLOCKED", "error": type(exc).__name__, "results": []}
    finally:
        _override.reset(tok)


def _case_signature(rc) -> dict:
    return {"regression_id": str(rc.regression_id), "case_id": str(rc.case_id),
            "expected_codes": sorted(set(rc.failure_codes)), "expected": rc.expected,
            "input_sha256": hashlib.sha256(json.dumps(rc.input, ensure_ascii=False, sort_keys=True,
                                                        separators=(",", ":")).encode("utf-8")).hexdigest()}


def _registered_cases(db, org_id):
    return list(db.scalars(select(RegressionCase).where(RegressionCase.org_id == org_id)
                           .order_by(RegressionCase.created_at)))


def run_regression(db: Session, *, org_id, version: str, run_by) -> RegressionRun:
    target = db.get(HarnessVersion, version)
    if not target or target.org_id != org_id:
        raise HarnessError("NOT_FOUND", "하네스 버전 없음")
    base = ensure_baseline(db, org_id)
    cfg_t = {**DEFAULT_CONFIG, **(target.config or {})}
    cfg_b = {**DEFAULT_CONFIG, **(base.config or {})}
    results, passed = [], 0
    controls = {"baseline": _evaluate_controls(cfg_b), "candidate": _evaluate_controls(cfg_t)}
    cases = _registered_cases(db, org_id)
    for rc in cases:
        row = {**_case_signature(rc), "gate_version": VERSIONS_VERSION,
               "baseline_config": cfg_b, "candidate_config": cfg_t, "controls": controls}
        for label, cfg in (("baseline", cfg_b), ("candidate", cfg_t)):
            row[label] = _evaluate_replay(db, rc, cfg)
        b, c = row["baseline"], row["candidate"]
        compared = all(x["status"] in ("PASS", "FAIL") for x in (b, c))
        row["regression"] = (bool((set(b["codes"]) & set(rc.failure_codes)) - set(c["codes"]))
                             or bool(set(c["unexpected_codes"]) - set(b["unexpected_codes"]))) if compared else None
        # 대조군의 정상 동작이 후보 설정에서 깨지는 경우도 회귀로 기록한다.
        if all(controls[k]["status"] in ("PASS", "FAIL") for k in ("baseline", "candidate")):
            passed_controls = {x["id"] for x in controls["baseline"]["results"] if x["status"] == "PASS"}
            failed_controls = {x["id"] for x in controls["candidate"]["results"] if x["status"] == "FAIL"}
            row["control_regressions"] = sorted(passed_controls & failed_controls)
            if compared and row["control_regressions"]:
                row["regression"] = True
        row["fixed_or_changed"] = compared and b["status"] == "FAIL" and c["status"] == "PASS"
        row["absolute_status"] = (c["status"] if c["status"] != "PASS" else controls["candidate"]["status"])
        if not compared:
            row["status"] = "BLOCKED" if "BLOCKED" in (b["status"], c["status"]) else "NOT_REPRODUCIBLE"
        elif controls["baseline"]["status"] == "BLOCKED" or controls["candidate"]["status"] == "BLOCKED":
            row["status"] = "BLOCKED"
        elif row["regression"] or c["status"] != "PASS" or controls["candidate"]["status"] != "PASS":
            row["status"] = "FAIL"
        else:
            row["status"] = "PASS"
        passed += row["status"] == "PASS"
        rc.last_run_status, rc.last_run_at = row["status"], datetime.now(timezone.utc)
        results.append(row)
    failed = len(results) - passed  # 모든 비통과 상태를 집계 (상세 상태는 results에 보존)
    statuses = {r["status"] for r in results}
    status = ("NOT_TESTED" if not cases else "FAIL" if "FAIL" in statuses else
              "BLOCKED" if "BLOCKED" in statuses else "NOT_REPRODUCIBLE" if "NOT_REPRODUCIBLE" in statuses else
              "PASS" if not failed else "BLOCKED")
    rr = RegressionRun(org_id=org_id, harness_version=version, baseline_version=base.version, total=len(results), passed=passed, failed=failed,
                       results=results, status=status, run_by=run_by)
    db.add(rr)
    db.flush()
    target.regression_run_id = rr.regression_run_id
    audit(db, org_id=org_id, actor_id=run_by, action="harness.regression", target_type="harness_version", target_id=version,
          status=rr.status, detail={"total": rr.total, "failed": failed, "baseline": base.version})
    return rr


# ------------------------------------------------------------------ 활성화·롤백
class HarnessError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def _switch(db: Session, org_id, to: HarnessVersion, prev_status: str, actor) -> None:
    cur = ensure_baseline(db, org_id)
    if cur.version != to.version:
        cur.status = prev_status
    to.status, to.activated_at, to.approved_by = "ACTIVE", datetime.now(timezone.utc), actor
    # 직원 에이전트의 하네스 버전 갱신 — 진행 중 실행은 재개 시 버전 불일치로 관리자 검토(runtime 인계 검증)
    db.execute(update(Agent).where(Agent.org_id == org_id).values(policy_version=to.version))


def activate(db: Session, *, org_id, version: str, actor) -> HarnessVersion:
    v = db.get(HarnessVersion, version)
    if not v or v.org_id != org_id:
        raise HarnessError("NOT_FOUND", "하네스 버전 없음")
    rr = db.get(RegressionRun, v.regression_run_id) if v.regression_run_id else None
    if (not rr or rr.status != "PASS" or rr.org_id != org_id or rr.harness_version != version
            or rr.total <= 0 or rr.passed != rr.total or rr.failed != 0 or len(rr.results or []) != rr.total
            or any(r.get("gate_version") != VERSIONS_VERSION or r.get("status") != "PASS"
                   or r.get("absolute_status") != "PASS" or r.get("regression") is not False
                   or r.get("controls", {}).get("candidate", {}).get("status") != "PASS" for r in rr.results)):
        raise HarnessError("REGRESSION_REQUIRED", "유효한 회귀 및 절대 기준 PASS 없이 활성화할 수 없습니다")
    base = ensure_baseline(db, org_id)
    cfg_b = {**DEFAULT_CONFIG, **(base.config or {})}
    cfg_t = {**DEFAULT_CONFIG, **(v.config or {})}
    current = {str(rc.regression_id): _case_signature(rc) for rc in _registered_cases(db, org_id)}
    saved = {r["regression_id"]: {k: r.get(k) for k in ("regression_id", "case_id", "expected_codes", "expected", "input_sha256")} for r in rr.results}
    if (rr.baseline_version != base.version or saved != current
            or any(r.get("baseline_config") != cfg_b or r.get("candidate_config") != cfg_t for r in rr.results)):
        raise HarnessError("REGRESSION_REQUIRED", "기준·후보 설정 또는 회귀 데이터셋 변경 — 재실행 필요")
    _switch(db, org_id, v, "RETIRED", actor)
    audit(db, org_id=org_id, actor_id=actor, action="harness.activate", target_type="harness_version", target_id=version,
          detail={"regression_run_id": str(rr.regression_run_id)})
    return v


def rollback(db: Session, *, org_id, to_version: str, actor) -> HarnessVersion:
    v = db.get(HarnessVersion, to_version)
    if not v or v.org_id != org_id or v.status not in ("RETIRED", "ROLLED_BACK"):
        raise HarnessError("NOT_ROLLBACKABLE", "이전에 사용한 버전으로만 롤백할 수 있습니다")
    _switch(db, org_id, v, "ROLLED_BACK", actor)
    audit(db, org_id=org_id, actor_id=actor, action="harness.rollback", target_type="harness_version", target_id=to_version)
    return v
