"""사례 분석(CBR)·장애 분석 대시보드·분류 사전·기술자료 유효성·총괄 요청 API."""
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import cbr
from ..audit import audit
from ..db import get_db
from ..harness import orchestrator
from ..models import (
    ActionGuideline,
    CaseRevision,
    CaseVisit,
    CbrSetting,
    FailureCase,
    FailureItem,
    KnowledgeDocument,
    OrchestratorRequest,
    SymptomCode,
    SymptomCodeHistory,
    ToolCall,
    User,
    ValidationCase,
)
from ..security import allowed_customer_ids, current_user, require_admin
from .common import err, jsonable, parse_uuid, row

router = APIRouter(tags=["cbr"])
EDITABLE = {"resolution_status": {"RESOLVED", "PARTIAL", "UNRESOLVED", "UNKNOWN"}, "recurrence_status": {"RECURRED", "NO_RECURRENCE_OBSERVED", "UNKNOWN"},
            "symptom_code": None, "confirmed_cause": None}


@router.get("/api/analytics/failures")
def failures(model: str | None = None, date_from: date | None = None, date_to: date | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    allowed = allowed_customer_ids(db, user)
    agg = cbr.aggregate(db, user.org_id, allowed, model or None, None, date_from, date_to)
    cases = agg["cases"]
    syms = {s.code: s.label for s in cbr.symptom_dict(db, user.org_id)} | {"UNCLASSIFIED": "미분류(검수 대기)"}
    by = {}
    vis_count = {}
    for v in agg["visits"]:
        vis_count[v.failure_case_id] = vis_count.get(v.failure_case_id, 0) + 1
    for c in cases:
        k = (c.model, c.symptom_code)
        b = by.setdefault(k, {"model": c.model, "symptom_code": c.symptom_code, "label": syms.get(c.symptom_code, c.symptom_code), "cases": 0, "visits": 0, "recurred": 0, "unknown": 0})
        b["cases"] += 1
        b["visits"] += vis_count.get(c.failure_case_id, 0)
        b["recurred"] += c.recurrence_status == "RECURRED"
        b["unknown"] += c.resolution_status == "UNKNOWN"
    rows = cbr.case_rows(agg, db)
    for r in rows:
        r["symptom_label"] = syms.get(r["symptom_code"], r["symptom_code"])
        r["needs_follow_up"] = r["resolution_status"] in ("UNKNOWN", "PARTIAL", "UNRESOLVED") or r["recurrence_status"] == "RECURRED"
    qc = []
    base = select(ValidationCase).where(ValidationCase.org_id == user.org_id, ValidationCase.case_type.in_(["AGENT_RUN", "CBR_ANALYSIS"]))
    if user.role != "ADMIN":
        base = base.where(ValidationCase.session_id.is_(None))  # 직원은 집계만 (타인 실행 상세 비공개)
    for c in db.scalars(base.order_by(ValidationCase.case_no.desc()).limit(30)):
        codes = sorted({i.code for i in db.scalars(select(FailureItem).where(FailureItem.case_id == c.case_id))})
        if any(x.startswith(("RET", "WEB", "CBR", "HAL")) for x in codes):
            qc.append({"case_id": str(c.case_id), "code": f"VF-{c.case_no:03d}", "case_type": c.case_type, "codes": codes, "outcome": c.outcome})
    models = sorted(set(db.scalars(select(FailureCase.model).where(FailureCase.org_id == user.org_id).distinct())))
    return jsonable({"models": models, "stats": agg["stats"], "actions": agg["actions"], "by_model": sorted(by.values(), key=lambda x: (-x["cases"], x["model"])),
                     "cases": rows[::-1], "unclassified": sum(1 for c in cases if c.symptom_code == "UNCLASSIFIED"),
                     "dictionary_version": cbr.dictionary_version(db, user.org_id), "quality_cases": qc, "engine": cbr.ENGINE})


class CaseFix(BaseModel):
    field: str
    value: str | None
    reason: str = Field(min_length=2, max_length=500)


@router.patch("/api/cbr/cases/{case_id}")
def fix_case(case_id: str, body: CaseFix, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    c = db.get(FailureCase, parse_uuid(case_id))
    if not c or c.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "사례 없음")
    if body.field not in EDITABLE:
        raise err(422, "NOT_EDITABLE", f"정정 가능 필드: {', '.join(EDITABLE)}")
    allowed = EDITABLE[body.field]
    if allowed and body.value not in allowed:
        raise err(422, "INVALID_VALUE", f"허용 값: {', '.join(sorted(allowed))}")
    if body.field == "symptom_code" and body.value not in {s.code for s in cbr.symptom_dict(db, user.org_id)}:
        raise err(422, "INVALID_VALUE", "분류 사전에 없는 코드")
    anchor = db.scalar(select(CaseVisit.report_id).where(CaseVisit.failure_case_id == c.failure_case_id).order_by(CaseVisit.visit_seq).limit(1))
    db.add(CaseRevision(failure_case_id=c.failure_case_id, anchor_report_id=anchor, field=body.field, old_value=str(getattr(c, body.field) or ""),
                        new_value=body.value, reason=body.reason, revised_by=user.user_id))
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="cbr.case_revise", target_type="failure_case", target_id=c.failure_case_id, detail=body.model_dump())
    db.flush()
    cbr.rebuild_device(db, c.device_id)  # 원본 리포트는 그대로, 정정 이력을 적용해 파생 사례 재생성
    db.commit()
    return {"ok": True}


@router.get("/api/cbr/settings")
def get_settings(user: User = Depends(current_user), db: Session = Depends(get_db)):
    cur = cbr.settings(db, user.org_id)
    db.commit()
    vs = db.scalars(select(CbrSetting).where(CbrSetting.org_id == user.org_id).order_by(CbrSetting.version.desc())).all()
    return {"current": row(cur, "version", "params", "status", "created_at"), "versions": [row(v, "version", "status", "created_at") for v in vs]}


class SettingIn(BaseModel):
    params: dict


@router.post("/api/cbr/settings")
def propose_settings(body: SettingIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    cur = cbr.settings(db, user.org_id)
    merged = cur.params | body.params
    for k in ("min_sample", "observation_days", "merge_window_days", "recurrence_window_days"):
        if not isinstance(merged.get(k), int) or merged[k] <= 0:
            raise err(422, "INVALID_PARAM", f"{k} 는 양의 정수")
    s = CbrSetting(org_id=user.org_id, version=cur.version + 1, params=merged, status="PROPOSED", created_by=user.user_id)
    db.add(s)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="cbr.settings_propose", detail={"version": s.version, "params": body.params})
    db.flush()
    cbr.rebuild_all(db, user.org_id)
    db.commit()
    return row(s, "version", "params", "status")


@router.get("/api/cbr/symptoms")
def symptoms(user: User = Depends(current_user), db: Session = Depends(get_db)):
    items = cbr.symptom_dict(db, user.org_id)
    db.commit()
    hist = db.scalars(select(SymptomCodeHistory).where(SymptomCodeHistory.org_id == user.org_id, SymptomCodeHistory.action != "SEED").order_by(SymptomCodeHistory.history_id.desc()).limit(50)).all()
    return {"version": cbr.dictionary_version(db, user.org_id), "items": [row(s, "code", "label", "synonyms") for s in items],
            "history": [row(h, "version", "code", "action", "value", "reason", "created_at") | {"by": db.get(User, h.changed_by).name if h.changed_by else "system"} for h in hist]}


class SynIn(BaseModel):
    synonym: str = Field(min_length=1, max_length=50)
    reason: str = Field(min_length=2, max_length=300)


@router.post("/api/cbr/symptoms/{code}/synonyms")
def add_synonym(code: str, body: SynIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    s = db.get(SymptomCode, (code, user.org_id))
    if not s or s.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "분류 코드 없음")
    w = body.synonym.strip()
    if w.lower() in [x.lower() for x in s.synonyms]:
        raise err(409, "EXISTS", "이미 등록된 동의어")
    other = [x.code for x in cbr.symptom_dict(db, user.org_id) if x.code != code and w.lower() in [y.lower() for y in x.synonyms]]
    if other:
        raise err(409, "CONFLICT", f"다른 분류({other[0]})에 이미 있는 표현 — 분류 충돌")
    s.synonyms = s.synonyms + [w]
    ver = cbr.dictionary_version(db, user.org_id) + 1
    db.add(SymptomCodeHistory(org_id=user.org_id, version=ver, code=code, action="ADD_SYNONYM", value=w, reason=body.reason, changed_by=user.user_id))
    db.flush()
    n = cbr.rebuild_all(db, user.org_id)  # 미분류 사례 재분류
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="cbr.dictionary_change", detail={"code": code, "synonym": w, "version": ver})
    db.commit()
    return {"version": ver, "rebuilt_cases": n}


@router.get("/api/cbr/knowledge")
def knowledge(user: User = Depends(current_user), db: Session = Depends(get_db)):
    out = []
    for k in db.scalars(select(KnowledgeDocument).where(KnowledgeDocument.org_id == user.org_id).order_by(KnowledgeDocument.revised_on.desc().nulls_last())):
        gs = db.scalars(select(ActionGuideline).where(ActionGuideline.knowledge_id == k.knowledge_id)).all()
        out.append(row(k, "knowledge_id", "title", "doc_kind", "models", "doc_version", "manufacturer", "hw_version", "sw_version", "revised_on", "scope",
                       "validity_status", "validity_note", "approved_at") | {"guidelines": [row(g, "action_type", "stance", "text", "page_no") for g in gs]})
    return {"items": out}


@router.get("/api/cbr/requests/{request_id}")
def get_request(request_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = db.get(OrchestratorRequest, parse_uuid(request_id))
    if not r or r.user_id != user.user_id and user.role != "ADMIN":
        raise err(404, "NOT_FOUND", "요청 없음")
    calls = db.scalars(select(ToolCall).where(ToolCall.orchestrator_request_id == r.request_id).order_by(ToolCall.call_id)).all()
    return row(r, "request_id", "kind", "status", "attempts", "engine", "settings_version", "result", "error", "created_at", "finished_at") | {
        "tool_calls": [row(c, "caller", "tool", "args", "status", "total_count", "latency_ms", "error", "created_at") for c in calls]}


@router.post("/api/cbr/requests/{request_id}/retry")
def retry_request(request_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = db.get(OrchestratorRequest, parse_uuid(request_id))
    if not r or r.user_id != user.user_id:
        raise err(404, "NOT_FOUND", "요청 없음")
    if r.status != "FAILED":
        raise err(409, "NOT_FAILED", "실패한 요청만 재시도할 수 있습니다")
    orchestrator.execute(db, r)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="cbr.retry", target_type="orchestrator_request", target_id=r.request_id, detail={"attempts": r.attempts})
    db.commit()
    return row(r, "request_id", "status", "attempts", "result", "error")


@router.get("/api/cbr/tools")
def tools(user: User = Depends(current_user)):
    return {"tools": orchestrator.tool_definitions(), "note": "총괄 전용 제한 도구 — 임의 SQL 없음, 권한·대상 세션은 백엔드 확정"}
