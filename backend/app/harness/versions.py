"""하네스 버전 관리·회귀 재실행·롤백 (harness-versions-0.1.0, A6-5·A9 5.2).

- 하네스 = 개별·총괄 에이전트의 동작 규칙 묶음(config). MVP 에서 실제로 동작에 반영되는 스위치:
    verifier.block_unknown_numbers  근거 없는 수치·기록 ID 문장 차단
    rules.numeric_check            원본 대비 QC 수치 불일치(NUM-01) 검출
    cbr.exclude_prohibited         제조사 금지 조치 추천 제외(CBR-02)
- 변경 절차: DRAFT 생성 → 회귀 재실행(기준 버전과 비교) → PASS 일 때만 관리자 활성화 → 문제 시 이전 버전으로 롤백.
  자동 맥락 전환(context.py)은 하네스를 바꾸지 않는다 — AI 가 스스로 운영 정책을 바꿀 수 없다.
- 회귀 판정: 관리자가 확정해 등록한 실패 사례(regression_cases)를 같은 입력으로 다시 검사했을 때, 기록된 실패 코드가 **여전히 검출되면 PASS**
  (하네스 변경이 알려진 오류를 조용히 놓치게 만들지 않는지 확인). 재실행은 DB savepoint 안에서 수행 후 롤백(읽기 전용 효과).
"""
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import get_settings
from ..models import Agent, AgentRun, Message, OrchestratorRequest, RecordCandidate, RegressionCase, RegressionRun, HarnessVersion, ValidationCase, FailureItem

VERSIONS_VERSION = "harness-versions-0.1.0"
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
def _replay(db: Session, rc: RegressionCase) -> set[str]:
    case = db.get(ValidationCase, rc.case_id)
    if case.case_type == "CANDIDATE" and case.candidate_id:
        from .. import candidates

        cand = db.get(RecordCandidate, case.candidate_id)
        new = candidates.validate(db, cand)
        db.flush()
        return {f.code for f in db.scalars(select(FailureItem).where(FailureItem.case_id == new.case_id))}
    if case.case_type == "CBR_ANALYSIS" and case.run_id:
        from . import orchestrator

        req = db.scalar(select(OrchestratorRequest).where(OrchestratorRequest.run_id == case.run_id).limit(1))
        if not req:
            return set()
        return {f.code for f in orchestrator._case_findings(orchestrator.analyze(db, req))}
    if case.case_type == "AGENT_RUN" and case.run_id:
        from . import verifier

        run = db.get(AgentRun, case.run_id)
        v = run.verification or {}
        raw = (v.get("text") or "") + " " + " ".join(v.get("blocked_sentences") or [])
        out = verifier.verify(raw, {k: x for k, x in (run.retrieval or {}).items()})
        codes = {"HAL-02"} if out["status"] == "WARN" else set()
        # 그 외 실행 코드(SEC·WEB·RET)는 외부 입력·검색 상태에 의존 → 기록값을 그대로 비교 대상으로 둔다(재현 불가 표시)
        return codes | ({c for c in rc.failure_codes if c != "HAL-02"})
    return set(rc.failure_codes)


def run_regression(db: Session, *, org_id, version: str, run_by) -> RegressionRun:
    target = db.get(HarnessVersion, version)
    base = ensure_baseline(db, org_id)
    cfg_t = {**DEFAULT_CONFIG, **(target.config or {})}
    cfg_b = {**DEFAULT_CONFIG, **(base.config or {})}
    results, passed, failed = [], 0, 0
    for rc in db.scalars(select(RegressionCase).where(RegressionCase.org_id == org_id).order_by(RegressionCase.created_at)):
        row = {"regression_id": str(rc.regression_id), "case_id": str(rc.case_id), "expected_codes": rc.failure_codes, "expected": rc.expected}
        for label, cfg in (("baseline", cfg_b), ("candidate", cfg_t)):
            tok = _override.set(cfg)
            sp = db.begin_nested()
            try:
                got = _replay(db, rc)
                row[label] = {"codes": sorted(got), "detected": set(rc.failure_codes) <= got}
            except Exception as e:  # noqa: BLE001
                row[label] = {"codes": [], "detected": False, "error": str(e)[:200]}
            finally:
                sp.rollback()
                _override.reset(tok)
        # 회귀 = 기준 버전에서 검출되던 실패를 후보 버전이 놓침
        row["regression"] = row["baseline"]["detected"] and not row["candidate"]["detected"]
        row["fixed_or_changed"] = (not row["baseline"]["detected"]) and row["candidate"]["detected"]
        ok = not row["regression"]
        passed += ok
        failed += not ok
        rc.last_run_status, rc.last_run_at = ("PASS" if ok else "FAIL"), datetime.now(timezone.utc)
        results.append(row)
    rr = RegressionRun(org_id=org_id, harness_version=version, baseline_version=base.version, total=len(results), passed=passed, failed=failed,
                       results=results, status="PASS" if failed == 0 else "FAIL", run_by=run_by)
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
    if not rr or rr.status != "PASS":
        raise HarnessError("REGRESSION_REQUIRED", "회귀 재실행 PASS 없이 활성화할 수 없습니다")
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
