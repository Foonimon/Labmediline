"""업무 도구 레지스트리 (서버 실행 전용).

공통 반환: status=OK/EMPTY/AMBIGUOUS/DENIED/ERROR, records, source_ids, scope, total_count, next_cursor, trace_id.
- 입력은 Pydantic(JSON Schema)으로 검증, org/user 는 서버 인증 주체에서 결정.
- 파라미터 SQL 만 사용. 임의 SQL·승인·쓰기 도구 없음 (draft_work_record 는 정본 변경 불가).
- 5단계에서 동일 스키마를 Claude Tool Use 정의로 노출한다.
"""
import re
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import case, func, literal, or_, select
from sqlalchemy.orm import Session

from ..api.common import jsonable
from ..config import get_settings
from ..identify import resolve_customer as _resolve_customer
from ..ingest.extract import norm_key
from ..models import CalEvent, Consultation, Customer, CustomerAlias, Device, Document, EquipmentModel, KnowledgeChunk, KnowledgeDocument, QcResult, RecordCandidate, SalesLine, ServiceReport, User


@dataclass
class ToolContext:
    db: Session
    user: User
    allowed: set
    trace_id: str
    calendar_run_id: uuid.UUID | None = None
    web_tool: object | None = None  # 직접 에이전트 웹 검색(외부 공개 웹, 회사 DB 아님) — 켜진 실행에만
    trace: list | None = None       # 지시서 §21: 이번 실행의 도구 결과(문서 생성 시 기록 번호 대조)
    context: str = ""               # 이전 대화 문자열(대조용)


def _out(status, ctx, records=None, scope=None, total=None, source_ids=None, next_cursor=None, **extra):
    return {"status": status, "records": records or [], "source_ids": source_ids or [], "scope": scope or {}, "total_count": total,
            "next_cursor": next_cursor, "trace_id": ctx.trace_id, **extra}


class ResolveCustomerIn(BaseModel):
    query: str = Field(min_length=1, max_length=100)
    region: str | None = Field(default=None, max_length=100)


class ListDevicesIn(BaseModel):
    customer_id: uuid.UUID
    model: str | None = Field(default=None, max_length=50)


class QcHistoryIn(BaseModel):
    device_id: uuid.UUID
    date_from: date | None = None
    date_to: date | None = None
    analyte: str | None = Field(default=None, max_length=50)
    cursor: int | None = Field(default=None, ge=0)
    limit: int = Field(default=50, ge=1, le=200)


class CalHistoryIn(BaseModel):
    device_id: uuid.UUID
    date_from: date | None = None
    date_to: date | None = None


class ServiceHistoryIn(BaseModel):
    customer_id: uuid.UUID | None = None
    device_id: uuid.UUID | None = None
    query: str | None = Field(default=None, max_length=200)
    exclude_customer_id: uuid.UUID | None = None
    limit: int = Field(default=10, ge=1, le=50)


def _device_checked(ctx: ToolContext, device_id) -> Device | None:
    d = ctx.db.get(Device, device_id)
    if not d or d.org_id != ctx.user.org_id:
        return None
    return d


def _subseq(q: str, t: str) -> bool:
    it = iter(t)
    return all(ch in it for ch in q)


def fuzzy_customers(db, org_id, query: str, allowed, limit: int = 8) -> list[dict]:
    """줄임말·부분 이름 후보(직원이 '윤건호내과'처럼 줄여 부르는 경우). 권한 범위만, 정확도 순.
    1) 이름·별칭에 그대로 포함 2) 글자가 순서대로 모두 포함(중간 단어 생략) — 3글자 이상일 때만."""
    from ..ingest.extract import norm_key as _nk
    q = _nk(query)
    if len(q) < 2:
        return []
    names: dict = {}
    for c in db.scalars(select(Customer).where(Customer.org_id == org_id, Customer.customer_id.in_(allowed))):
        names.setdefault(c.customer_id, (c, set()))[1].add(_nk(c.canonical_name))
    for a in db.scalars(select(CustomerAlias).where(CustomerAlias.org_id == org_id, CustomerAlias.customer_id.in_(list(names)))):
        names[a.customer_id][1].add(a.normalized or _nk(a.alias))
    scored = []
    for cid, (c, keys) in names.items():
        if any(q in k for k in keys):
            scored.append((0, len(c.canonical_name), c, "PARTIAL"))
        elif len(q) >= 3 and any(_subseq(q, k) for k in keys):
            scored.append((1, len(c.canonical_name), c, "ABBREVIATION"))
    scored.sort(key=lambda x: (x[0], x[1]))
    return [{"customer_id": str(c.customer_id), "name": c.canonical_name, "region": c.region, "match": m} for _, _, c, m in scored[:limit]]


def resolve_customer(ctx: ToolContext, a: ResolveCustomerIn):
    r = _resolve_customer(ctx.db, ctx.user.org_id, a.query, a.region, ctx.allowed)
    if r["status"] in ("EMPTY", "NOT_FOUND", "NO_MATCH") or not r.get("candidates"):
        cands = fuzzy_customers(ctx.db, ctx.user.org_id, a.query, ctx.allowed)
        if cands:
            return _out("OK" if len(cands) == 1 else "AMBIGUOUS", ctx, records=cands, scope={"query": a.query, "region": a.region, "fuzzy": True},
                        total=len(cands), notice="정확히 일치하는 이름이 없어 부분·줄임말 후보를 찾았다. 둘 이상이면 사용자에게 확인한다.")
    return _out(r["status"], ctx, records=r.get("candidates"), scope={"query": a.query, "region": a.region}, total=len(r.get("candidates") or []))


def list_devices(ctx: ToolContext, a: ListDevicesIn):
    if a.customer_id not in ctx.allowed:
        return _out("DENIED", ctx, scope={"customer_id": str(a.customer_id)})
    q = select(Device).where(Device.customer_id == a.customer_id, Device.org_id == ctx.user.org_id)
    if a.model:
        q = q.where(func.upper(Device.model) == a.model.upper())
    devs = ctx.db.scalars(q.order_by(Device.model, Device.serial_no)).all()
    recs = [{"device_id": str(d.device_id), "customer_id":str(d.customer_id), "model": d.model,
             "manufacturer": d.manufacturer, "category": (d.attributes or {}).get("category_major") or (d.attributes or {}).get("category"),
             "serial_no": d.serial_no,"status":d.status,"approval_status":"APPROVED_MASTER",
             "source_candidate_id":str(d.source_candidate_id) if d.source_candidate_id else None}
            for d in devs]
    return _out("OK" if recs else "EMPTY", ctx, records=recs, total=len(recs),
                source_ids=[x["device_id"] for x in recs],
                scope={"customer_id":str(a.customer_id),"model":a.model,"approved_only":True})


def get_qc_history(ctx: ToolContext, a: QcHistoryIn):
    d = _device_checked(ctx, a.device_id)
    if d is None:
        return _out("EMPTY", ctx, scope={"device_id": str(a.device_id)})
    if d.customer_id not in ctx.allowed:
        return _out("DENIED", ctx, scope={"device_id": str(a.device_id)})
    s = get_settings()
    today = datetime.now(timezone.utc).date()
    dfrom = a.date_from or (today - timedelta(days=s.retrieval_days))
    dto = a.date_to or today
    base = select(QcResult, ServiceReport.report_no, ServiceReport.customer_id, RecordCandidate.customer_id, RecordCandidate.status, ServiceReport.revision).outerjoin(ServiceReport, ServiceReport.report_id == QcResult.report_id).outerjoin(RecordCandidate, RecordCandidate.candidate_id == QcResult.candidate_id).where(
        trusted(QcResult), QcResult.org_id == ctx.user.org_id, QcResult.device_id == d.device_id, QcResult.measured_at >= dfrom, QcResult.measured_at <= dto,
        or_(ServiceReport.customer_id.is_(None), ServiceReport.customer_id.in_(ctx.allowed)),
        or_(RecordCandidate.customer_id.is_(None), RecordCandidate.customer_id.in_(ctx.allowed)))
    if a.analyte:
        base = base.where(QcResult.analyte == a.analyte)
    total = ctx.db.scalar(select(func.count()).select_from(base.subquery()))
    off = a.cursor or 0
    rows = ctx.db.execute(base.order_by(QcResult.measured_at.desc(), QcResult.analyte, QcResult.level, QcResult.source_row, QcResult.qc_id).offset(off).limit(a.limit)).all()
    recs = [jsonable({"qc_id": q.qc_id, "measured_at": q.measured_at, "analyte": q.analyte, "level": q.level, "lot": q.lot, "value": q.value,
                      "value_raw": q.value_raw, "unit": q.unit, "reference_low": q.reference_low, "reference_high": q.reference_high,
                      "report_code": f"SR-{rn:04d}" if rn else None, "report_id": q.report_id, "source_document_id": q.source_document_id, "page_no": q.page_no,
                      "source_sheet": q.source_sheet, "source_row": q.source_row,
                      "customer_id": report_cid or candidate_cid, "device_id": d.device_id, "model": d.model, "serial_no": d.serial_no,
                      "approval_status": "APPROVED" if (candidate_status == "APPROVED" or (q.candidate_id is None and report_cid)) and (not report_cid or not candidate_cid or report_cid == candidate_cid) else "UNVERIFIED",
                      **_revised_note(rev)})
            for q, rn, report_cid, candidate_cid, candidate_status, rev in rows]
    nxt = off + len(recs) if off + len(recs) < total else None
    label = f"{d.model} {d.serial_no} · {dfrom.isoformat()}~{dto.isoformat()} · 최대 {a.limit}건"
    return _out("OK" if recs else "EMPTY", ctx, records=recs, total=total, next_cursor=nxt, source_ids=sorted({r["report_id"] for r in recs if r["report_id"]}),
                scope={"device_id": str(d.device_id), "from": dfrom.isoformat(), "to": dto.isoformat(), "limit": a.limit, "label": label, "approved_only": True})


def _revised_note(rev) -> dict:
    """REC-04(AF-14): 연결 서비스리포트가 개정됐으면 표시만 — QC/Cal 값은 자동으로 바꾸지 않는다(사람 재확인, Owner 결정 유지)."""
    return {"report_revised": True, "report_revision": rev,
            "revision_note": "연결 서비스리포트가 개정됨 — 이 QC/Cal 값은 자동 변경되지 않았으니 필요하면 사람이 재확인"} if rev and rev > 1 else {}


def get_cal_history(ctx: ToolContext, a: CalHistoryIn):
    d = _device_checked(ctx, a.device_id)
    if d is None:
        return _out("EMPTY", ctx)
    if d.customer_id not in ctx.allowed:
        return _out("DENIED", ctx)
    s = get_settings()
    today = datetime.now(timezone.utc).date()
    dfrom = a.date_from or (today - timedelta(days=s.retrieval_days))
    dto = a.date_to or today
    rows = ctx.db.execute(select(CalEvent, ServiceReport.report_no, ServiceReport.customer_id,
                                 RecordCandidate.customer_id, RecordCandidate.status, ServiceReport.revision)
        .outerjoin(ServiceReport, ServiceReport.report_id == CalEvent.report_id)
        .outerjoin(RecordCandidate, RecordCandidate.candidate_id == CalEvent.candidate_id).where(
        trusted(CalEvent), CalEvent.org_id == ctx.user.org_id, CalEvent.device_id == d.device_id,
        CalEvent.performed_at >= dfrom, CalEvent.performed_at <= dto,
        or_(ServiceReport.customer_id.is_(None), ServiceReport.customer_id.in_(ctx.allowed)),
        or_(RecordCandidate.customer_id.is_(None), RecordCandidate.customer_id.in_(ctx.allowed)))
        .order_by(CalEvent.performed_at.desc(), CalEvent.cal_id)).all()
    recs = [jsonable({"cal_id": c.cal_id, "performed_at": c.performed_at, "analyte": c.analyte, "lot": c.lot, "result": c.result,
                      "report_code": f"SR-{rn:04d}" if rn else None, "report_id": c.report_id, "source_document_id": c.source_document_id, "page_no": c.page_no,
                      "source_sheet": c.source_sheet, "source_row": c.source_row,
                      "customer_id": report_cid or candidate_cid, "device_id": d.device_id, "model": d.model, "serial_no": d.serial_no,
                      "approval_status": "APPROVED" if (candidate_status == "APPROVED" or (c.candidate_id is None and report_cid))
                          and (not report_cid or not candidate_cid or report_cid == candidate_cid) else "UNVERIFIED",
                      **_revised_note(rev)})
            for c, rn, report_cid, candidate_cid, candidate_status, rev in rows]
    return _out("OK" if recs else "EMPTY", ctx, records=recs, total=len(recs),
                source_ids=sorted({r["report_id"] for r in recs if r["report_id"]}),
                scope={"device_id": str(d.device_id), "from": dfrom.isoformat(), "to": dto.isoformat(),
                       "label": f"{d.model} {d.serial_no} · {dfrom.isoformat()}~{dto.isoformat()}", "approved_only": True})


def _sr_filters(ctx, a, q):
    q = q.where(ServiceReport.org_id == ctx.user.org_id, ServiceReport.customer_id.in_(ctx.allowed))
    if a.customer_id:
        q = q.where(ServiceReport.customer_id == a.customer_id)
    if a.device_id:
        q = q.where(ServiceReport.device_id == a.device_id)
    if a.exclude_customer_id:
        q = q.where(ServiceReport.customer_id != a.exclude_customer_id)
    if a.query:
        terms = [t for t in a.query.split() if len(t) >= 2][:6]
        if terms:
            q = q.where(or_(*[or_(ServiceReport.symptom.ilike(f"%{t}%"), ServiceReport.action.ilike(f"%{t}%"),
                                  ServiceReport.suspected_cause.ilike(f"%{t}%")) for t in terms]))
    return q


def _sr_rec(ctx, r, **extra):
    c = ctx.db.get(Customer, r.customer_id)
    d = ctx.db.get(Device, r.device_id) if r.device_id else None
    return jsonable({"report_id": r.report_id, "code": f"SR-{r.report_no:04d}", "occurred_at": r.occurred_at, "customer_name": c.canonical_name,
                     "customer_region": c.region, "device_label": f"{d.model} {d.serial_no}" if d else None, "symptom": r.symptom,
                     "suspected_cause": r.suspected_cause, "confirmed_cause": r.confirmed_cause, "action": r.action, "outcome": r.outcome,
                     "outcome_verification": r.outcome_verification, "follow_up": r.follow_up, "source_type": r.source_type,
                     "source_document_id": r.source_document_id, **extra})


def search_service_history(ctx: ToolContext, a: ServiceHistoryIn):
    """사내 DB 서비스리포트 검색(승인 정본 + Owner 2026-12-08 직원 직접 등록분 — 등록 즉시 확정, 관리자·팀장이 수정)."""
    if a.customer_id and a.customer_id not in ctx.allowed:
        return _out("DENIED", ctx, scope={"customer_id": str(a.customer_id)})
    base = _sr_filters(ctx, a, select(ServiceReport).where(trusted(ServiceReport)))
    total = ctx.db.scalar(select(func.count()).select_from(base.subquery()))
    reps = ctx.db.scalars(base.order_by(ServiceReport.occurred_at.desc(), ServiceReport.report_no.desc()).limit(a.limit)).all()
    recs = [_sr_rec(ctx, r) for r in reps]
    return _out("OK" if recs else "EMPTY", ctx, records=recs, total=total, source_ids=[r["report_id"] for r in recs],
                scope={"customer_id": str(a.customer_id) if a.customer_id else None, "device_id": str(a.device_id) if a.device_id else None,
                       "query": a.query, "limit": a.limit, "approved_only": True})


class ConsultationsIn(BaseModel):
    customer_id: uuid.UUID
    query: str | None = Field(default=None, max_length=200)
    limit: int = Field(default=5, ge=1, le=50)


class ManualsIn(BaseModel):
    query: str = Field(min_length=1, max_length=200)
    model: str | None = Field(default=None, max_length=50)
    limit: int = Field(default=3, ge=1, le=20)


def search_consultations(ctx: ToolContext, a: ConsultationsIn):
    if a.customer_id not in ctx.allowed:
        return _out("DENIED", ctx)
    base = select(Consultation).where(Consultation.customer_id == a.customer_id)
    if a.query:
        terms = [t for t in a.query.split() if len(t) >= 2][:6]
        if terms:
            base = base.where(or_(*[Consultation.content.ilike(f"%{t}%") for t in terms]))
    total = ctx.db.scalar(select(func.count()).select_from(base.subquery()))
    recs = [jsonable({"consult_id": c.consult_id, "code": f"CS-{c.consult_no:04d}", "occurred_at": c.occurred_at, "channel": c.channel, "content": c.content,
                      "staff": c.staff, "source_document_id": c.source_document_id, "source_sheet": c.source_sheet, "source_row": c.source_row})
            for c in ctx.db.scalars(base.order_by(Consultation.occurred_at.desc()).limit(a.limit))]
    return _out("OK" if recs else "EMPTY", ctx, records=recs, total=total, source_ids=[r["consult_id"] for r in recs], scope={"customer_id": str(a.customer_id), "approved_only": True})


_JOSA = re.compile(r"(?:으로|에서|에게|까지|부터|이나|이란|은|는|이|가|을|를|의|에|로|와|과|도|만)$")
_SOURCE_FORMAT = {"application/pdf": "PDF", "application/x-hwp": "HWP",
                  "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "DOCX", "image/png": "IMAGE", "image/jpeg": "IMAGE"}
_OFFICE_MIMES = {"application/x-hwp", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
_EXCEL_MIMES = {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/vnd.ms-excel"}
_SOURCE_FORMAT.update({m: "EXCEL" for m in _EXCEL_MIMES})


def _locator(mime: str, page_no: int) -> str:
    if mime in _OFFICE_MIMES:
        return f"본문 {page_no}번째 구간(원본 쪽 번호 아님)"
    if mime in _EXCEL_MIMES:   # 엑셀 매뉴얼·시약 파라미터: 시트(탭)·45행 묶음마다 이미지 1장(시트 이름은 본문 첫 줄)
        return f"엑셀 {page_no}번째 시트 이미지"
    return f"{page_no}쪽"
SEARCH_MAX_TERMS = 6
SEARCH_PER_DOC = 2  # 한 문서가 결과를 독점하지 않도록 상위 결과 안에서 문서당 최대 쪽 수(부족하면 나머지로 채움)


def _like_escape(t: str) -> str:
    return t.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _search_terms(query: str) -> list[list[str]]:
    """질의를 중복 없는 검색어(최대 6)로 쪼개고, 각 검색어에 한국어 조사를 뗀 변형을 붙인다(예: '누액이' → ['누액이','누액']). % _ 는 문자 그대로 검색."""
    out: list[list[str]] = []
    seen: set[str] = set()
    for t in query.split():
        t = t.strip(".,;:!?()[]{}\"'")
        if len(t) < 2 or t.lower() in seen:
            continue
        seen.add(t.lower())
        variants = [t]
        base = _JOSA.sub("", t)
        if base != t and len(base) >= 2:
            variants.append(base)
        out.append(variants)
        if len(out) >= SEARCH_MAX_TERMS:
            break
    return out


def _excerpt(text: str, variants: list[list[str]], width: int = 400) -> str:
    """첫 번째로 맞는 검색어 위치 주변을 발췌한다(문서 앞부분이 아니라 근거가 있는 부분)."""
    low = text.lower()
    pos = min((i for vs in variants for v in vs if (i := low.find(v.lower())) >= 0), default=-1)
    if pos < 0:
        return text[:width]
    st = max(0, pos - width // 4)
    return ("…" if st else "") + text[st:st + width] + ("…" if st + width < len(text) else "")


def search_manuals(ctx: ToolContext, a: ManualsIn):
    """승인된 매뉴얼·SOP 쪽(page) 검색. 검색어를 더 많이 포함한 쪽을 먼저(동점은 현행 문서 우선, 구버전 감점), 모델 필터는 limit 이전에 SQL 에서 적용한다.
    모델이 비어 있는(공통) 문서는 모델 필터에서 제외하지 않는다."""
    terms = _search_terms(a.query)
    if not terms:
        return _out("EMPTY", ctx, scope={"query": a.query, "model": a.model, "approved_only": True, "note": "검색어는 2자 이상이어야 합니다"})
    hit_exprs = [or_(*[KnowledgeChunk.text.ilike(f"%{_like_escape(v)}%", escape="\\") for v in vs]) for vs in terms]
    score = sum((case((h, 1), else_=0) for h in hit_exprs), start=literal(0))
    penalty = case((KnowledgeDocument.validity_status == "SUPERSEDED", 0.5), else_=0.0)
    model = None
    bonus = literal(0.0)
    if a.model:
        from ..integration import standardize_model

        model = standardize_model(ctx.db, ctx.user.org_id, a.model)[0] or a.model.strip()
        bonus = case((KnowledgeDocument.models.contains([model]), 0.25), else_=0.0)   # 동점이면 모델이 명시적으로 일치하는 문서를 모델 미상(공통) 문서보다 먼저
    rank = (score - penalty + bonus).label("rank")
    base = select(KnowledgeChunk, KnowledgeDocument, score.label("hits"), rank, Document.mime, Document.filename).join(
        KnowledgeDocument, KnowledgeDocument.knowledge_id == KnowledgeChunk.knowledge_id).join(
        Document, Document.document_id == KnowledgeDocument.source_document_id).where(KnowledgeDocument.org_id == ctx.user.org_id, or_(*hit_exprs))
    if model:
        base = base.where(or_(KnowledgeDocument.models.is_(None), KnowledgeDocument.models == [], KnowledgeDocument.models.contains([model])))
    rows = ctx.db.execute(base.order_by(rank.desc(), KnowledgeDocument.revised_on.desc().nulls_last(), KnowledgeDocument.knowledge_id, KnowledgeChunk.page_no)
                          .limit(a.limit * 8)).all()
    picked, rest, per_doc = [], [], {}
    for r in rows:
        k = r[1]
        if per_doc.get(k.knowledge_id, 0) < SEARCH_PER_DOC:
            per_doc[k.knowledge_id] = per_doc.get(k.knowledge_id, 0) + 1
            picked.append(r)
        else:
            rest.append(r)
    picked = (picked + rest)[: a.limit]
    recs = [jsonable({"knowledge_id": k.knowledge_id, "title": k.title, "doc_kind": k.doc_kind, "doc_version": k.doc_version, "page_no": c.page_no,
                      "excerpt": _excerpt(c.text, terms), "source_document_id": k.source_document_id,
                      "models": k.models or [], "validity_status": k.validity_status, "revised_on": k.revised_on,
                      "matched_terms": int(hits), "query_terms": len(terms),
                      # DOCX·HWP 는 원본에 쪽 번호가 없다: page_no 는 본문 구간 번호이므로 '○쪽'으로 인용하지 않도록 locator 를 함께 준다
                      "source_format": _SOURCE_FORMAT.get(mime, "FILE"), "source_file": fname,   # 같은 표지를 쓰는 문서의 구분용(제목은 원문에서 뽑은 값)
                      "locator": _locator(mime, c.page_no)}) for c, k, hits, _, mime, fname in picked]
    return _out("OK" if recs else "EMPTY", ctx, records=recs, total=len(recs), scope={"query": a.query, "model": model, "approved_only": True,
                                                                                       "next": "자세한 내용(표 전체·절차 전체)은 read_manual_page 로 그 쪽 전체를 읽는다"})


class ManualPageIn(BaseModel):
    knowledge_id: uuid.UUID
    page_no: int = Field(ge=1, le=5000, description="search_manuals 결과의 page_no")
    pages: int = Field(default=1, ge=1, le=3, description="이어서 읽을 쪽 수(최대 3)")


MANUAL_PAGE_MAX_CHARS = 15000


def read_manual_page(ctx: ToolContext, a: ManualPageIn):
    """등록된 매뉴얼·SOP·시약 파라미터의 쪽 전체 글자(엑셀은 시트 이미지 1장 분량의 모든 셀 값). 검색 발췌로 부족할 때 원문 전체를 확인한다.
    회사 공용 지식(등록본)만 — 등록 전 업로드·다른 회사 문서는 읽지 않는다."""
    k = ctx.db.get(KnowledgeDocument, a.knowledge_id)
    if not k or k.org_id != ctx.user.org_id:
        return _out("EMPTY", ctx, scope={"knowledge_id": str(a.knowledge_id), "note": "등록된 매뉴얼이 없습니다(search_manuals 로 먼저 찾기)"})
    doc = ctx.db.get(Document, k.source_document_id)
    last = a.page_no + a.pages - 1
    chunks = ctx.db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.knowledge_id == k.knowledge_id, KnowledgeChunk.page_no >= a.page_no,
                                                         KnowledgeChunk.page_no <= last).order_by(KnowledgeChunk.page_no)).all()
    n_pages = ctx.db.scalar(select(func.count()).select_from(KnowledgeChunk).where(KnowledgeChunk.knowledge_id == k.knowledge_id)) or 0
    mime = doc.mime if doc else ""
    recs = [jsonable({"knowledge_id": k.knowledge_id, "title": k.title, "doc_kind": k.doc_kind, "doc_version": k.doc_version, "models": k.models or [],
                      "validity_status": k.validity_status, "page_no": c.page_no, "locator": _locator(mime, c.page_no),
                      "source_format": _SOURCE_FORMAT.get(mime, "FILE"), "source_file": doc.filename if doc else None,
                      "text": c.text[:MANUAL_PAGE_MAX_CHARS], "truncated": len(c.text) > MANUAL_PAGE_MAX_CHARS}) for c in chunks]
    return _out("OK" if recs else "EMPTY", ctx, records=recs, total=len(recs),
                scope={"knowledge_id": str(k.knowledge_id), "title": k.title, "page_from": a.page_no, "page_to": last, "page_count": n_pages})


class CustomerProfileIn(BaseModel):
    customer_id: uuid.UUID
    sales_limit: int = Field(default=3, ge=0, le=20)


PROFILE_ATTRS = ("category_major", "installed_ym", "acquisition_type", "account_manager")  # 맥락 절약: 화면·응답에 쓰는 항목만


def get_customer_profile(ctx: ToolContext, a: CustomerProfileIn):
    """승인된 설치 장비 목록(Master 원본 추가 열 포함) + 매출명세 참고 요약. 매출은 참고 자료(검증·승인 대상 아님)."""
    if a.customer_id not in ctx.allowed:
        return _out("DENIED", ctx, scope={"customer_id": str(a.customer_id)})
    c = ctx.db.get(Customer, a.customer_id)
    if not c or c.org_id != ctx.user.org_id:
        return _out("DENIED",ctx)
    devs = ctx.db.scalars(select(Device).where(Device.customer_id == a.customer_id,
                          Device.org_id == ctx.user.org_id).order_by(Device.model, Device.serial_no)).all()
    recs = [{"device_id":str(d.device_id),"customer_id":str(c.customer_id),"customer_name":c.canonical_name,
             "model":d.model,"serial_no":d.serial_no,"status":d.status,
             "source_candidate_id":str(d.source_candidate_id) if d.source_candidate_id else None,
             "approval_status":"APPROVED_MASTER",
             **{k: (d.attributes or {}).get(k) for k in PROFILE_ATTRS if (d.attributes or {}).get(k)}} for d in devs[:40]]
    sq = select(SalesLine).where(SalesLine.customer_id == a.customer_id)
    s_total = ctx.db.scalar(select(func.count()).select_from(sq.subquery()))
    recent = ctx.db.scalars(sq.order_by(SalesLine.sale_date.desc(), SalesLine.source_row).limit(a.sales_limit)).all() if a.sales_limit else []
    sales = {"total_count": s_total, "is_reference": True,
             "recent": [jsonable({"sale_date": s.sale_date, "product_name": s.product_name}) for s in recent]}
    attrs = {k: v for k, v in (c.attributes or {}).items() if k in ("account_manager", "note", "check_flag") and v}
    from ..models import CustomerNote

    from .. import practice as _pr
    notes = [{"date": n.created_at.date().isoformat(), "note": n.content, "status": _pr.note_label(n)} for n in ctx.db.scalars(
        select(CustomerNote).where(CustomerNote.customer_id == a.customer_id, _pr.visible_notes_clause(ctx.user)).order_by(CustomerNote.created_at.desc()).limit(10))]
    status = "OK" if (recs or s_total or notes) else "EMPTY"
    return _out(status, ctx, records=recs, total=len(devs), scope={"customer_id": str(a.customer_id), "shown": len(recs), "approved_only":True},
                source_ids=[r["device_id"] for r in recs], customer_attributes=attrs, sales=sales,
                staff_notes=notes)


class OrgDeviceSearchIn(BaseModel):
    models: list[str] = Field(default_factory=list, max_length=5)
    category: str | None = Field(default=None, max_length=50)
    exclude_customer_id: uuid.UUID | None = None
    limit: int = Field(default=50, ge=1, le=200)


LEGACY_NUMERIC_MODEL = re.compile(r"(?:[^,]+,\s*)?([0-9]{4,})(?:\s*\(\s*E\s*\+\s*ID\s*\)?)?", re.I)


def numeric_model_name(name: str) -> str | None:
    # Recognize the original sheet's category and E+ID notation without
    # dropping arbitrary suffixes or rewriting the stored Model value.
    match = LEGACY_NUMERIC_MODEL.fullmatch(name.strip())
    return match[1] if match else None


def model_index(ctx: ToolContext):
    """승인된 표준 모델/별칭. 중복 별칭은 임의 선택하지 않는다."""
    rows = list(ctx.db.scalars(select(EquipmentModel).where(EquipmentModel.org_id == ctx.user.org_id)))
    by_id = {m.model_id: m for m in rows}
    by_key = {}
    for m in rows:
        for name in [m.standard_name, *(m.synonyms or [])]:
            by_key.setdefault(norm_key(name), set()).add(m.model_id)
            short_name = numeric_model_name(name)
            if short_name:
                by_key.setdefault(short_name, set()).add(m.model_id)
    return by_id, by_key


def model_identity(name, index, model_id=None):
    by_id, by_key = index
    if model_id in by_id:
        return ("id", model_id)
    key = norm_key(name or "")
    short_name = numeric_model_name(name or "")
    ids = by_key.get(key) or by_key.get(short_name, set())
    if len(ids) == 1:
        return ("id", next(iter(ids)))
    if not ids and key:
        return ("exact", short_name or key)
    return None


def category_matches(d, category):
    cat = norm_key(category or "")
    attrs = d.attributes or {}
    return bool(cat and cat in {norm_key(str(attrs.get(k) or "")) for k in ("category", "category_major")})


def _active_org_devices(ctx: ToolContext, customer_ids):
    return select(Device, Customer).join(Customer, Customer.customer_id == Device.customer_id).where(
        Device.org_id == ctx.user.org_id, Customer.org_id == ctx.user.org_id,
        Device.customer_id.in_(customer_ids), Customer.active.is_(True), Device.status == "ACTIVE")


def find_inventory_models(ctx: ToolContext, text: str) -> list[str]:
    """Identify exact mentions in visible inventory or the org's approved model index."""
    from .planner import detect_models

    index = model_index(ctx)
    rows = ctx.db.execute(_active_org_devices(ctx, ctx.allowed).with_only_columns(
        Device.model, Device.model_id, maintain_column_froms=True).distinct())
    names = {name for name, model_id in rows if model_identity(name, index, model_id) is not None}
    for model in index[0].values():
        names.update([model.standard_name, *(model.synonyms or [])])
    exact_versions = []
    for name in sorted(names, key=lambda name: (-len(name), name)):
        label = name.rsplit(",", 1)[-1].strip()
        if re.match(r"[0-9]{4,}\s*\(", label) and not numeric_model_name(name):
            # Numeric revisions such as 7180(II) must be mentioned in full.
            names.remove(name)
            pattern = rf"(?<![A-Za-z0-9_.-]){re.escape(label)}(?![A-Za-z0-9_-])"
            text, occurrences = re.subn(pattern, " ", text, flags=re.I)
            if occurrences:
                exact_versions.append(name)
    matches = {}
    mentions = [name for name in detect_models(text, sorted(names)) if name in names]
    for name in sorted([*mentions, *exact_versions], key=lambda name: (len(name), name)):
        display = numeric_model_name(name) or name
        identity = model_identity(display, index)
        # Preserve explicit ambiguous aliases for the search tool to reject.
        matches.setdefault(identity or ("ambiguous", display), display)
    return list(matches.values())


def search_devices_org(ctx: ToolContext, a: OrgDeviceSearchIn):
    """현재 ACTIVE 장비만, 정확 모델/승인 별칭으로 전체 후보 조회 후 거래처 ID별 정렬."""
    al = [c for c in ctx.allowed if c != a.exclude_customer_id]
    q = _active_org_devices(ctx, al)
    index = model_index(ctx)
    identities = {model_identity(m, index) for m in a.models}
    if None in identities:
        return _out("AMBIGUOUS", ctx, error="ambiguous_model", scope={"models": a.models})
    by = {}
    for d, c in ctx.db.execute(q):
        ok = model_identity(d.model, index, d.model_id) in identities if a.models else category_matches(d, a.category)
        if not ok:
            continue
        e = by.setdefault(c.customer_id, {"customer": c.canonical_name, "region": c.region, "customer_id": str(c.customer_id), "devices": []})
        e["devices"].append({"device_id": str(d.device_id), "model": d.model, "serial_no": d.serial_no, "status": d.status})
    recs = sorted(by.values(), key=lambda x: (-len(x["devices"]), x["customer"], x["customer_id"]))
    for row in recs:
        row["devices"].sort(key=lambda d: (d["model"], d["device_id"]))
        row["device_count"] = len(row["devices"])
        row["devices"] = row["devices"][:5]
    shown = recs[:a.limit]
    return _out("OK" if recs else "NO_MATCH", ctx, records=shown, total=len(recs),
                total_device_count=sum(row["device_count"] for row in recs),
                source_ids=[d["device_id"] for row in shown for d in row["devices"]],
                scope={"models": a.models, "category": a.category},
                searched={"models": a.models, "category": a.category, "searched_customers": len(al),
                          "excluded_current_customer": bool(a.exclude_customer_id), "shown": len(shown)})



class OrgSummaryIn(BaseModel):
    pass


def get_org_summary(ctx: ToolContext, a: OrgSummaryIn):
    """권한 범위 전체 집계: 거래처·장비·장비 분류별 대수·서비스리포트·검수 대기. 개별 거래처명은 포함하지 않는다."""
    from ..models import MasterChangeRequest, RecordCandidate

    al = list(ctx.allowed)
    n_c = len(al)
    n_d = ctx.db.scalar(select(func.count()).select_from(Device).where(Device.customer_id.in_(al))) or 0
    n_r = ctx.db.scalar(select(func.count()).select_from(ServiceReport).where(trusted(ServiceReport), ServiceReport.customer_id.in_(al))) or 0
    from sqlalchemy import literal_column

    cat = literal_column("devices.attributes->>'category'")
    cats = ctx.db.execute(select(cat, func.count()).where(Device.customer_id.in_(al)).group_by(cat).order_by(func.count().desc()).limit(8)).all()
    pending = ctx.db.scalar(select(func.count()).select_from(RecordCandidate).where(RecordCandidate.org_id == ctx.user.org_id,
                                                                                    RecordCandidate.status.in_(("VERIFIED", "NEEDS_INPUT", "FAILED")))) or 0
    mc = ctx.db.scalar(select(func.count()).select_from(MasterChangeRequest).where(MasterChangeRequest.org_id == ctx.user.org_id,
                                                                                    MasterChangeRequest.status == "PROPOSED")) or 0
    rec = {"customers": n_c, "devices": n_d, "service_reports": n_r, "devices_by_category": {k or "미분류": v for k, v in cats},
           "review_pending": pending, "master_change_pending": mc}
    return _out("OK", ctx, records=[rec], total=1, scope={"allowed_customers": n_c})


from ..direct_records import trusted
from .schedule_runtime import ScheduleQueryIn, result as get_schedule
from .agent_calendar import RosterIn, get_members, EventIn as ScheduleEventIn, get_event, RecommendIn, get_recommendation, ProposalIn, propose


class PracticalTasksIn(BaseModel):
    include_completed: bool = False


def get_practical_tasks(ctx, a):
    from . import practical
    rows=[practical.serialize(ctx.db,ctx.user,t) for t in practical.own_tasks(ctx.db,ctx.user)
          if a.include_completed or t.status not in practical.TERMINAL]
    return _out("OK" if rows else "EMPTY",ctx,records=rows,total=len(rows),
                source_ids=[r["task_id"] for r in rows],scope={"owner":"SELF"})


class SessionAttachmentsIn(BaseModel):
    limit:int=Field(default=5,ge=1,le=10)

def _sheet_text(doc, max_rows=60, max_cols=15, limit=3000):
    """xlsx 시트를 '시트명' 아래 행 단위 텍스트로(읽기 전용). xls·읽기 실패는 안내 문구만."""
    from ..ingest import storage
    if not doc or doc.mime not in storage.EXCEL_MIMES:
        return ""
    try:
        import openpyxl
        wb=openpyxl.load_workbook(storage.original_path(doc.storage_key),read_only=True,data_only=True)
        out=[]
        for ws in wb.worksheets[:5]:
            out.append(f"[시트] {ws.title}")
            for row in ws.iter_rows(max_row=max_rows,max_col=max_cols,values_only=True):
                vals=["" if v is None else str(v) for v in row]
                if any(vals):
                    out.append(" | ".join(vals).rstrip(" |"))
        wb.close()
        return "\n".join(out)[:limit]
    except Exception as e:  # 구형 xls·암호·손상 파일
        return f"(시트 내용을 읽지 못했습니다: {type(e).__name__})"


def get_session_attachments(ctx,a):
    from ..models import AgentRun,ChatSession
    from ..api.attachments import session_attachments_evidence
    run=ctx.db.scalar(select(AgentRun).where(AgentRun.trace_id==ctx.trace_id,AgentRun.user_id==ctx.user.user_id,AgentRun.org_id==ctx.user.org_id))
    if not run:return _out("DENIED",ctx,error="SESSION_NOT_BOUND")
    sess=ctx.db.get(ChatSession,run.session_id)
    if not sess or sess.archived or sess.user_id!=ctx.user.user_id:return _out("DENIED",ctx,error="SESSION_NOT_BOUND")
    from ..models import Document,Page
    import time as _time
    for _ in range(12):  # 방금 올린 첨부는 OCR 처리 중일 수 있다 — 짧게(최대 약 12초) 기다린다
        records=session_attachments_evidence(ctx.db,sess.session_id,a.limit)
        if not any(r["processing"] in ("QUEUED","PROCESSING") for r in records[:1]):break
        ctx.db.commit();_time.sleep(1)
    for r in records:  # 원문 OCR 텍스트(본인이 올린 본인 세션 첨부만 — 위 evidence 가 소유 확인) — 라벨·S/N 사진 등 구조화되지 않는 자료용
        pages=ctx.db.scalars(select(Page).where(Page.document_id==uuid.UUID(r["document_id"])).order_by(Page.page_no).limit(5)).all()
        r["ocr_text"]="\n".join((p.ocr_text or "") for p in pages)[:3000]
        if not r["ocr_text"]:  # FX-04(RV01-D5): Excel 은 OCR 페이지가 없으므로 시트 내용을 읽기 전용으로 전달
            r["ocr_text"]=_sheet_text(ctx.db.get(Document,uuid.UUID(r["document_id"])))
    return _out("OK" if records else "EMPTY",ctx,records=records,total=len(records),
                source_ids=[x["document_id"] for x in records],scope={"session_id":str(sess.session_id),"extraction_not_independent_review":True})

from . import work_tools as _wt
from . import memory_tools as _mt
from . import material_tools as _mat
from . import cbr_tools as _cbr_tools
from . import visit_prep as _visit_prep  # noqa: E402
from . import schedule_mutations  # noqa: E402

REGISTRY = {
    "generate_image": (_wt.GenerateImageIn, _wt.generate_image, "이미지 생성(교육·안내·인포그래픽) — 운영 미활성이면 BLOCKED. 검사 수치 그래프는 make_chart"),
    "register_call": (_wt.RegisterCallIn, _wt.register_call, "콜 접수 등록(거래처·장비·내용·접수 경로) — 콜 접수·처리 화면에 나옴"),
    "update_call": (_wt.UpdateCallIn, _wt.update_call, "콜 배정·진행·종결·해결 여부·서비스리포트 연결(종결≠해결)"),
    "list_calls": (_wt.ListCallsIn, _wt.list_calls, "콜 목록·접수/종결/해결 통계(읽기)"),
    "make_chart": (_wt.MakeChartIn, _wt.make_chart, "업무 그래프 — 실제 DB 를 서버가 계산(QC 추세·Cal 이력·업무 활동·모델별 장애·거래처별 방문·해결/재발·월별 리포트). 화면이 그린다(읽기)"),
    "make_document": (_wt.MakeDocumentIn, _wt.make_document, "업무 자료 파일 만들기(XLSX·DOCX·PPTX·PDF·MD) — 내려받기 링크, 회사 DB 등록 아님"),
    "search_asset_holdings": (_wt.SearchHoldingsIn, _wt.search_asset_holdings, "자산 대장 보류함 검색(병원명·S/N·모델) — DB 장비 목록에 없는 장비를 찾을 때. 정본 아님."),
    "get_activity_kpi": (_wt.ActivityKpiIn, _wt.get_activity_kpi, "확정 업무 활동 집계(기간·유형별 건수, 대면/비대면, 해결/미해결, 기록된 시간과 분모, 미확인·검수 대기 커버리지). 평가 점수·순위 없음. team=실무 팀장, org=관리자."),
    "get_session_attachments": (SessionAttachmentsIn,get_session_attachments,"현재 세션에 첨부된 파일(사진·캡처·PDF)의 OCR 원문·추출값·후보·검증 결과. 처리 중이면 잠시 기다린다."),

    "get_team_members": (RosterIn,get_members,"공유 일정 명단/등록 부서 식별. 미등록 부서는 추정하지 않음."),
    "get_schedule_event": (ScheduleEventIn,get_event,"공유 일정 상세와 현재 fingerprint. 본인만 변경 제안 가능."),
    "get_schedule_recommendation": (RecommendIn,get_recommendation,"승인 방문 조건과 본인 일정으로 후보 조회. 확정/이동 없음."),
    "propose_schedule": (ProposalIn,propose,"일정 등록/변경/취소의 검증된 제안만 생성. 실제 쓰기 권한 없음. 사용자의 후속 확정 필요."),

    "get_schedule": (ScheduleQueryIn,get_schedule,"기존 팀 일정에서 기간/본인/팀원/거래처 조건으로 조회. 쓰기 없음."),
    "get_practical_tasks": (PracticalTasksIn,get_practical_tasks,"본인 실무 업무 및 미완료 상태 조회. 쓰기 없음."),
    "get_my_activities": (_wt.MyActivitiesIn, _wt.get_my_activities, "본인 업무 활동 목록(기간, 초안 포함·취소 제외) — 일일·주간 보고 근거. 쓰기 없음."),
    "search_devices_org": (OrgDeviceSearchIn, search_devices_org, "권한 범위 전체 거래처에서 모델·장비구분으로 장비 보유 거래처 검색"),
    "get_org_summary": (OrgSummaryIn, get_org_summary, "권한 범위 전체 집계(거래처·장비·분류별 대수·검수 대기)"),
    "get_customer_profile": (CustomerProfileIn, get_customer_profile, "거래처 설치 장비 목록(세팅 년월·도입 형태·담당자 등)과 매출명세 참고 요약"),
    "search_consultations": (ConsultationsIn, search_consultations, "승인된 상담·통화 이력 (거래처 범위)"),
    "search_manuals": (ManualsIn, search_manuals, "승인된 기술 매뉴얼·SOP·시약 파라미터 조각(발췌)"),
    "read_manual_page": (ManualPageIn, read_manual_page, "등록된 매뉴얼·SOP·시약 파라미터의 쪽(엑셀은 시트 이미지 1장) 전체 글자 — 검색 발췌로 부족할 때"),
    "show_source_pages": (_mat.ShowPagesIn, _mat.show_source_pages, "원본 쪽·엑셀 시트를 이미지 그대로 채팅에 보여 주기(등록 매뉴얼·파라미터 시트·공용 지식 원본) — 직원이 원본·시트·이미지로 보여 달라고 할 때. 파라미터 시트는 query 에 검사명(+장비명)만 넣으면 바로 찾는다"),
    "resolve_customer": (ResolveCustomerIn, resolve_customer, "접근 가능한 병원 후보 ID·별칭·식별 상태"),
    "list_devices": (ListDevicesIn, list_devices, "권한 내 장비 ID, 모델, 일련번호"),
    "get_qc_history": (QcHistoryIn, get_qc_history, "QC 원본 행·단위·날짜·건수·다음 페이지 (승인 정본)"),
    "get_cal_history": (CalHistoryIn, get_cal_history, "Cal 원본 기록 및 출처 (승인 정본)"),
    "search_service_history": (ServiceHistoryIn, search_service_history, "사내 DB 서비스리포트 사례·조치·확정 여부·기록 ID(직원 직접 등록분 포함)"),
    "draft_master_change": (_wt.DraftMasterChangeIn, _wt.draft_master_change, "거래처·장비 정정/교체/신규 등록 초안 생성(정본 무변경). CREATE_CUSTOMER=장비 없이 거래처만 신규(changes.canonical_name 필수, region 선택), CREATE_DEVICE=기존 거래처에 장비 신규. 실제 반영은 submit_master_change"),
    "propose_record_registration": (_wt.ProposeRegistrationIn, _wt.propose_record_registration, "첨부 추출 QC·Cal·서비스리포트 후보의 등록 가능 여부(저장은 직원 버튼)"),
    "search_failure_cases": (_cbr_tools.FailureCaseSearchIn, _cbr_tools.search_failure_cases,
        "장애 상황이면 요청 없어도 호출: 과거 서비스 사례(동일 거래처→타 거래처 동일 모델→범위 확대 표시), stats=전체 SQL 집계. "
        "모델 번호는 수치 아님. symptom_codes 예: LEAK(누수·물샘)"),
    "get_service_report": (_cbr_tools.ServiceReportGetIn, _cbr_tools.get_service_report,
        "서비스리포트 단건. 'n번째 사례'는 case_state rank→report_id"),
    "prepare_visit": (_visit_prep.PrepareVisitIn, _visit_prep.prepare_visit_tool,
        "방문 전 자료 준비(장비·최근 SR·QC/Cal·특이사항·미완료 업무·미해결 장애·타 거래처 동일 모델 사례·체크리스트). day 기본=내일"),
}


LIVE_REGISTRY = {
    "register_asset_holding": (_wt.RegisterHoldingIn, _wt.register_asset_holding,
        "보류함 장비를 직원이 확인한 거래처(customer_id)·S/N 으로 DB 등록. 같은 S/N 장비가 있으면 연결만. 사용자가 등록을 원할 때만."),
    "record_activity": (_wt.RecordActivityIn, _wt.record_activity,
        "직원이 한 업무(방문·원격·통화·교육·영업 접촉·견적·설치·신규 거래처 세팅(SETUP) 등)를 공통 업무 활동 초안으로 기록(직원 확인 후 확정). 말한 값만 넣는다."),
    "link_record_material": (_wt.LinkMaterialIn, _wt.link_record_material,
        "QC·Cal 기록에 쓴 물질(Control·Calibrator·Reagent)의 제품명·Lot 연결. 원문에서 읽힌 값만."),
    "save_personal_memory": (_mt.SavePersonalMemoryIn, _mt.save_personal_memory,
        "'기억해: …'처럼 직원 본인의 개인 기억(거래처와 무관한 메모·선호·업무 습관)을 저장. 본인만 보이고 다음 대화부터 AI 가 참고."),
    "save_web_finding": (_mt.SaveWebFindingIn, _mt.save_web_finding,
        "웹검색으로 찾은 내용을 사내 DB 에 저장(직원 승인 후에만). 거래처 관련=CUSTOMER_NOTE(거래처 특이사항), 장비·일반 지식=SHARED_KNOWLEDGE(공용 지식). 출처 URL 포함."),
    "search_comparisons": (_wt.ComparisonSearchIn, _wt.search_comparisons,
        "장비 비교검사(타 기관·원내 결과 비교) 조회 — 검사명·장비·거래처로. 결과별 외부값·원내값·단위·참고치·차이·차이율"),
    "save_chat_knowledge": (_mt.SaveChatKnowledgeIn, _mt.save_chat_knowledge,
        "사용자가 대화 중 특정 내용을 '사내 DB에 저장/DB화해'라고 할 때 그 내용을 공용 지식으로 저장(모든 직원 AI 검색, 관리자·팀장 수정). 웹검색 내용은 불가."),
    "ask_hermes": (_mt.AskHermesIn, _mt.ask_hermes,
        "Hermes(총괄 AI)에 요청: 필요한 맥락을 못 찾았을 때(kind=ANSWER), 또는 직원이 원하는 그림·도식·안내 자료를 직접 만들 수 없을 때(kind=MATERIAL — 무엇을·어떤 내용으로·조회한 값까지 question 에). 결과는 이 대화에 자동으로 붙는다."),
    "search_shared_knowledge": (_mt.SearchSharedKnowledgeIn, _mt.search_shared_knowledge,
        "공용 지식(직원이 승인 저장한 웹 자료)·승인된 업무 기억 검색."),
    "save_customer_note": (_wt.SaveCustomerNoteIn, _wt.save_customer_note,
        "'기억해: ○○병원은 …' 같은 거래처 공용 특이사항 저장(권한 있는 모든 직원에게 보임). 사용자가 기억·메모를 요청할 때만."),
    "update_work_record": (_wt.UpdateWorkRecordIn, _wt.update_work_record,
        "대화 중 업무 보고(증상·원인·조치·결과·추가 조치·발생 일시 등)를 이 세션의 업무 기록(Staging)에 반영. 말한 내용만 넣고 지어내지 않는다."),
    "classify_attachment": (_wt.ClassifyAttachmentIn, _wt.classify_attachment,
        "채팅 첨부(사진·PDF)를 서비스리포트·QC/Cal·상담·매뉴얼로 처리해 등록 후보를 만든다. 사용자가 그 자료를 업무 기록으로 등록하려 할 때만."),
    "submit_master_change": (_wt.SubmitMasterChangeIn, _wt.submit_master_change,
        "본인 초안(draft_master_change 결과 request_id)을 실제 처리. 신규 거래처·장비는 중복 검사 후 바로 등록, 기존 정보 정정도 바로 반영(이전 값 이력 보존). 사용자가 등록·반영을 원할 때만."),
    "nearby_same_model_customers": (_wt.NearbySameModelIn, _wt.nearby_same_model_customers, "같은 모델 장비를 쓰는 가까운 거래처 거리순(직선거리 추정, 입력된 좌표만)(읽기)"),
    "semantic_case_search": (_wt.SemanticCasesIn, _wt.semantic_case_search, "의미 기반 사례 검색 — 증상 표현이 달라도 비슷한 과거 서비스리포트(유사도·원본 리포트 근거)(읽기)"),
    "find_related": (_wt.FindRelatedIn, _wt.find_related, "병원·장비 모델·증상 낱말로 연결된 병원·장비·증상과 유사 서비스리포트를 그래프에서 한 번에 찾기(읽기)"),
    "get_my_questions": (_wt.MyQuestionsIn, _wt.get_my_questions, "나에게 온(아직 답 안 한) 질문·협조 요청 — Hermes·동료가 보낸 것"),
    "answer_question": (_wt.AnswerQuestionIn, _wt.answer_question, "받은 질문에 답 저장(사내 DB 에는 답만, 대화 원문 아님). 직원이 답을 말했을 때"),
    "ask_colleague": (_wt.AskColleagueIn, _wt.ask_colleague, "다른 직원에게 질문·협조 요청 보내기(상대 개인 에이전트가 먼저 물어봄). 사용자가 요청할 때"),
    "save_work_record": (_wt.SaveWorkRecordIn, _wt.save_work_record,
        "이 대화의 업무 기록(서비스리포트)을 제출하고 검증을 통과하면 바로 사내 DB 정식 리포트로 저장(Hermes 사후 검증). 사용자가 저장·등록·작성 완료를 말할 때."),
    "register_record": (_wt.RegisterRecordIn, _wt.register_record,
        "첨부에서 만든 QC·Cal·서비스리포트 후보(검증 통과)를 사내 DB 에 바로 등록(Hermes 사후 검증). 사용자가 등록을 원할 때."),
    "apply_schedule": (
        schedule_mutations.ApplyScheduleIn, schedule_mutations.apply_tool,
        "일정 직접 등록·변경·취소. 월요일 시작 KST, 다음주 월~일. 방문은 당일·거래처 필수. "
        "담당자 TeamMember ID, 타인 일정은 허용 범위만. 여러 건은 operations 에 모두 담아 한 번에 호출. 결과 status OK 의 records 만 실제 반영, AWAITING_CONFIRMATION 은 미반영(완료·휴가 일정)."
    ),
}


def compact_schema(x):
    """계약 크기 축소: title·기본값 None 제거, Optional(anyOf null)은 JSON Schema type 배열로. 도구·인수는 그대로."""
    if isinstance(x, dict):
        any_of = x.get("anyOf")
        if isinstance(any_of, list) and len(any_of) == 2 and {"type": "null"} in any_of:
            other = compact_schema(next(a for a in any_of if a != {"type": "null"}))
            base = {k: compact_schema(v) for k, v in x.items() if k not in ("anyOf", "title") and not (k == "default" and v is None)}
            if isinstance(other.get("type"), str) and set(other) <= {"type", "format", "maxLength", "minLength", "maximum", "minimum", "enum", "pattern"}:
                return {**base, **other, "type": [other["type"], "null"]}
            return {**base, "anyOf": [other, {"type": "null"}]}
        out = {k: compact_schema(v) for k, v in x.items() if k not in ("title", "properties", "$defs") and not (k == "default" and v is None)}
        # properties·$defs 의 키는 필드·정의 이름이다. 'title' 이라는 이름의 필드를 메타데이터로 오인해 지우면 안 된다.
        for k in ("properties", "$defs"):
            if isinstance(x.get(k), dict):
                out[k] = {name: compact_schema(v) for name, v in x[k].items()}
        return out
    if isinstance(x, list):
        return [compact_schema(v) for v in x]
    return x


def tool_schemas(*, live: bool = False, compact: bool = False) -> list[dict]:
    """도구 정의. compact=True 는 JSON 계획 계약용(Native 선언은 원형 유지)."""
    return [{"name": n, "description": desc, "input_schema": compact_schema(m.model_json_schema()) if compact else m.model_json_schema()}
            for n, (m, _, desc) in (REGISTRY | LIVE_REGISTRY if live else REGISTRY).items()]


def execute(ctx: ToolContext, name: str, args: dict) -> dict:
    """허용 도구만, 입력 검증 후 실행. 모델이 조작한 인자도 동일 권한 검사를 통과해야 한다."""
    entry = REGISTRY.get(name) or (LIVE_REGISTRY.get(name) if ctx.calendar_run_id else None)
    if not entry:
        return _out("DENIED", ctx, error="unknown_tool")
    model, fn, _ = entry
    try:
        a = model.model_validate(args)
    except ValidationError as e:
        return _out("ERROR", ctx, error="invalid_args", detail=str(e)[:300])
    try:
        return fn(ctx, a)
    except Exception as e:  # 조회 오류는 EMPTY 와 구분
        ctx.db.rollback()
        return _out("ERROR", ctx, error="tool_failed", detail=str(e)[:300])
