"""관리자 모니터링 API (A9 PHASE 5.3). 모의 모델 사용량(is_mock)과 실제 실행 상태를 구분해 반환한다."""
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import get_settings
from ..db import get_db
from ..models import (AgentRun, AuditLog, ChatSession, ContextCheckpoint, ContextHandoff, ContextUsage, HarnessVersion, ModelSpec,
                      OrchestratorRequest, WebSearchRequest, WorkJob, User)
from ..security import require_admin
from .common import err

router = APIRouter(prefix="/api/monitor", tags=["monitor"])


def _job(j: WorkJob) -> dict:
    return {"job_id": str(j.job_id), "job_no": j.job_no, "kind": j.kind, "ref_id": str(j.ref_id) if j.ref_id else None, "status": j.status,
            "attempts": j.attempts, "max_attempts": j.max_attempts, "locked_by": j.locked_by, "lease_until": j.lease_until, "needs_admin": j.needs_admin,
            "last_error": (j.last_error or "")[:300], "checkpoint_steps": (j.checkpoint or {}).get("steps_done", []), "history": j.history,
            "harness_version": j.harness_version, "created_at": j.created_at, "updated_at": j.updated_at, "finished_at": j.finished_at}


@router.get("/overview")
def overview(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    org = user.org_id
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    jobs_by = dict(db.execute(select(WorkJob.status, func.count()).where(WorkJob.org_id == org).group_by(WorkJob.status)).all())
    per_agent = []
    for agent_id, max_ratio, avg_tokens, n, compactions, model_key, is_mock in db.execute(
            select(ContextUsage.agent_id, func.max(ContextUsage.ratio), func.avg(ContextUsage.total_tokens), func.count(),
                   func.count().filter(ContextUsage.compacted.is_(True)), func.max(ContextUsage.model_key), func.bool_and(ContextUsage.is_mock))
            .where(ContextUsage.org_id == org).group_by(ContextUsage.agent_id)).all():
        owner = db.execute(select(User.name).join(AgentRun, AgentRun.user_id == User.user_id).where(AgentRun.agent_id == agent_id).limit(1)).scalar()
        per_agent.append({"agent_id": str(agent_id), "user": owner, "max_ratio": float(max_ratio) if max_ratio is not None else None,
                          "avg_tokens": int(avg_tokens or 0), "runs": n, "compactions": compactions, "model_key": model_key, "is_mock": is_mock})
    review = {
        "jobs": [_job(j) for j in db.scalars(select(WorkJob).where(WorkJob.org_id == org, WorkJob.needs_admin.is_(True)).order_by(WorkJob.job_no.desc()).limit(20))],
        "handoffs": [{"handoff_id": str(h.handoff_id), "kind": h.kind, "run_id": str(h.run_id) if h.run_id else None, "checks": h.checks, "created_at": h.created_at}
                     for h in db.scalars(select(ContextHandoff).where(ContextHandoff.org_id == org, ContextHandoff.needs_admin.is_(True))
                                         .order_by(ContextHandoff.created_at.desc()).limit(20))],
        "invalid_checkpoints": db.scalar(select(func.count()).select_from(ContextCheckpoint).where(ContextCheckpoint.org_id == org, ContextCheckpoint.status == "INVALID")),
    }
    return {
        "generated_at": datetime.now(timezone.utc),
        "is_mock_model": True,
        "note": "컨텍스트 사용량은 모의 모델(문자 기반 추정, MOCK) 값이다. 업무 큐·체크포인트·인계·재시도 수치는 실제 프로그램 실행 상태다.",
        "agents": {"active_24h": db.scalar(select(func.count(func.distinct(AgentRun.agent_id))).where(AgentRun.org_id == org, AgentRun.created_at >= since)),
                   "per_agent": per_agent},
        "sessions": {"active_24h": db.scalar(select(func.count(func.distinct(AgentRun.session_id))).where(AgentRun.org_id == org, AgentRun.created_at >= since)),
                     "total": db.scalar(select(func.count()).select_from(ChatSession).where(ChatSession.org_id == org, ChatSession.archived.is_(False)))},
        "context": {"compactions": db.scalar(select(func.count()).select_from(ContextCheckpoint).where(ContextCheckpoint.org_id == org, ContextCheckpoint.scope == "AGENT_SESSION")),
                    "orch_checkpoints": db.scalar(select(func.count()).select_from(ContextCheckpoint).where(ContextCheckpoint.org_id == org, ContextCheckpoint.scope == "ORCH_TASK")),
                    "handoffs": dict(db.execute(select(ContextHandoff.status, func.count()).where(ContextHandoff.org_id == org).group_by(ContextHandoff.status)).all())},
        "orchestrator": {"in_progress": db.scalar(select(func.count()).select_from(OrchestratorRequest).where(OrchestratorRequest.org_id == org, OrchestratorRequest.status.in_(("QUEUED", "RUNNING")))),
                         "by_status": dict(db.execute(select(OrchestratorRequest.status, func.count()).where(OrchestratorRequest.org_id == org).group_by(OrchestratorRequest.status)).all())},
        "jobs": {"by_status": jobs_by, "pending": jobs_by.get("QUEUED", 0) + jobs_by.get("RUNNING", 0),
                 "needs_admin": db.scalar(select(func.count()).select_from(WorkJob).where(WorkJob.org_id == org, WorkJob.needs_admin.is_(True))),
                 "retried": db.scalar(select(func.count()).select_from(WorkJob).where(WorkJob.org_id == org, WorkJob.attempts > 1))},
        "duplicates_blocked": db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.org_id == org, AuditLog.action == "agent.run_duplicate_blocked")),
        "api": {"runs_by_status": dict(db.execute(select(AgentRun.status, func.count()).where(AgentRun.org_id == org).group_by(AgentRun.status)).all()),
                "errors": dict(db.execute(select(AgentRun.error_code, func.count()).where(AgentRun.org_id == org, AgentRun.error_code.is_not(None)).group_by(AgentRun.error_code)).all()),
                "web_searches": db.scalar(select(func.count()).select_from(WebSearchRequest).where(WebSearchRequest.org_id == org)),
                "web_cost_usd": str(db.scalar(select(func.coalesce(func.sum(WebSearchRequest.cost_usd), 0)).where(WebSearchRequest.org_id == org))),
                "paid_api_calls": 0,
                "gemini_budget": __import__("app.gemini_budget", fromlist=["status"]).status(db, org)},
        "versions": {"models": [{"model_key": m.model_key, "provider": m.provider, "context_window": m.context_window, "compaction_ratio": float(m.compaction_ratio),
                                 "is_mock": m.is_mock, "spec_status": m.spec_status, "note": m.note} for m in db.scalars(select(ModelSpec))],
                     "harness": [{"version": h.version, "status": h.status, "activated_at": h.activated_at, "regression_run_id": str(h.regression_run_id) if h.regression_run_id else None}
                                 for h in db.scalars(select(HarnessVersion).where(HarnessVersion.org_id == org).order_by(HarnessVersion.created_at.desc()))]},
        "review": review,
    }


@router.get("/storage")
def storage_health(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    """저장 볼륨 사용률(OK/WARN/CRIT)과 백업 경고. 화면 상단 배너용 — 파일명·내용 없음."""
    from .. import backup
    from ..ingest import storage as st
    root = get_settings().storage_dir
    root.mkdir(parents=True, exist_ok=True)
    return {"storage": st.usage(root), "backup_alert": backup.alert(db) if backup.available() else None}


@router.get("/jobs")
def list_jobs(status: str | None = None, limit: int = 50, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    q = select(WorkJob).where(WorkJob.org_id == user.org_id)
    if status:
        q = q.where(WorkJob.status == status)
    return {"items": [_job(j) for j in db.scalars(q.order_by(WorkJob.job_no.desc()).limit(min(limit, 200)))]}


@router.get("/checkpoints")
def list_checkpoints(limit: int = 30, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.scalars(select(ContextCheckpoint).where(ContextCheckpoint.org_id == user.org_id).order_by(ContextCheckpoint.checkpoint_no.desc()).limit(min(limit, 100)))
    return {"items": [{"checkpoint_no": c.checkpoint_no, "scope": c.scope, "session_id": str(c.session_id) if c.session_id else None,
                       "orchestrator_request_id": str(c.orchestrator_request_id) if c.orchestrator_request_id else None, "reason": c.reason,
                       "from_seq": c.from_seq, "to_seq": c.to_seq, "tokens_before": c.tokens_before, "tokens_after": c.tokens_after,
                       "is_mock_tokens": c.is_mock_tokens, "status": c.status, "summary": c.summary, "verification": c.verification,
                       "summarizer": c.summarizer, "harness_version": c.harness_version, "created_at": c.created_at} for c in rows]}


@router.post("/jobs/{job_id}/requeue")
def requeue(job_id: str, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    """관리자 수동 재실행(검토 후). 시도 횟수는 초기화하되 이력은 보존한다."""
    j = db.get(WorkJob, uuid.UUID(job_id))
    if not j or j.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "업무 없음")
    if j.status not in ("QUARANTINED", "FAILED"):
        raise err(409, "NOT_REQUEUEABLE", f"재실행할 수 없는 상태입니다({j.status})")
    if j.kind == "AGENT_RUN":
        run = db.get(AgentRun, j.ref_id)
        if run and run.status == "FAILED":
            run.status, run.error_code, run.error, run.finished_at = "QUEUED", None, None, None
    j.history = list(j.history or []) + [{"attempt": j.attempts, "outcome": "ADMIN_REQUEUE", "by": str(user.user_id), "at": datetime.now(timezone.utc).isoformat()}]
    j.status, j.attempts, j.needs_admin, j.lease_until, j.finished_at = "QUEUED", 0, False, None, None
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="job.admin_requeue", target_type="job", target_id=j.job_id)
    db.commit()
    return _job(j)


# ------------------------------------------------------------------ 하네스 버전 (관리자 승인·회귀·롤백)
from pydantic import BaseModel, Field  # noqa: E402

from ..harness import versions  # noqa: E402
from ..models import RegressionRun  # noqa: E402

hrouter = APIRouter(prefix="/api/harness", tags=["harness"])


class HarnessIn(BaseModel):
    version: str = Field(pattern=r"^[A-Za-z0-9._:-]{3,40}$")
    config: dict
    note: str | None = None


def _hv(h: HarnessVersion) -> dict:
    return {"version": h.version, "status": h.status, "config": h.config, "parent_version": h.parent_version, "note": h.note,
            "regression_run_id": str(h.regression_run_id) if h.regression_run_id else None, "created_at": h.created_at, "activated_at": h.activated_at}


@hrouter.get("/versions")
def harness_versions(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    versions.ensure_baseline(db, user.org_id)
    db.commit()
    return {"items": [_hv(h) for h in db.scalars(select(HarnessVersion).where(HarnessVersion.org_id == user.org_id).order_by(HarnessVersion.created_at))],
            "switches": versions.DEFAULT_CONFIG}


@hrouter.post("/versions")
def create_version(body: HarnessIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    base = versions.ensure_baseline(db, user.org_id)
    if db.get(HarnessVersion, body.version):
        raise err(409, "EXISTS", "이미 있는 버전입니다")
    unknown = set(body.config) - set(versions.DEFAULT_CONFIG)
    if unknown:
        raise err(422, "UNKNOWN_SWITCH", f"알 수 없는 설정: {', '.join(sorted(unknown))}")
    h = HarnessVersion(version=body.version, org_id=user.org_id, config={**versions.DEFAULT_CONFIG, **(base.config or {}), **body.config},
                       status="DRAFT", parent_version=base.version, created_by=user.user_id, note=body.note)
    db.add(h)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="harness.create", target_type="harness_version", target_id=body.version, detail=body.model_dump())
    db.commit()
    return _hv(h)


@hrouter.post("/versions/{version}/regression")
def regression(version: str, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    h = db.get(HarnessVersion, version)
    if not h or h.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "하네스 버전 없음")
    rr = versions.run_regression(db, org_id=user.org_id, version=version, run_by=user.user_id)
    db.commit()
    return {"regression_run_id": str(rr.regression_run_id), "status": rr.status, "total": rr.total, "passed": rr.passed, "failed": rr.failed,
            "baseline_version": rr.baseline_version, "results": rr.results}


@hrouter.post("/versions/{version}/activate")
def activate(version: str, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    try:
        h = versions.activate(db, org_id=user.org_id, version=version, actor=user.user_id)
    except versions.HarnessError as e:
        db.rollback()
        raise err(409, e.code, e.message)
    db.commit()
    return _hv(h)


@hrouter.post("/versions/{version}/rollback")
def rollback(version: str, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    try:
        h = versions.rollback(db, org_id=user.org_id, to_version=version, actor=user.user_id)
    except versions.HarnessError as e:
        db.rollback()
        raise err(409, e.code, e.message)
    db.commit()
    return _hv(h)
