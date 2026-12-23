"""기록 후보 수명주기: 생성 → 검증 → (정정=새 버전 → 재검증) → 승인 트랜잭션.

정본(service_reports/qc_results/cal_events)은 approve() 의 단일 트랜잭션에서만 생성된다.
"""
import copy
import re
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from .audit import audit, new_trace
from .identify import resolve_customer, resolve_device
from .ingest.extract import EXTRACTOR_VERSION, SCHEMA_VERSION, parse_date, parse_decimal, split_hospital
from .models import (
    CalEvent,
    CandidateQcRow,
    Correction,
    Customer,
    Device,
    Document,
    ExtractedField,
    FailureItem,
    MemoryVersion,
    Message,
    Outbox,
    Page,
    QcResult,
    RecordCandidate,
    Score,
    ServiceReport,
    ValidationCase,
)
from .validation.rules import RULE_VERSION, run_rules
from .validation.scoring import SCORING_VERSION, score

TEXT_FIELDS = ["visit_date", "hospital", "model", "serial", "technician", "symptom", "suspected_cause", "confirmed_cause", "action", "outcome", "follow_up"]
ROW_COLS = ["measured_at", "analyte", "level", "lot", "value", "unit", "result"]


class CandidateError(Exception):
    def __init__(self, code: str, message: str, status: int = 409):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


# ------------------------------------------------------------------ helpers
def fields_of(db: Session, cid) -> list[ExtractedField]:
    return list(db.scalars(select(ExtractedField).where(ExtractedField.candidate_id == cid)))


def rows_of(db: Session, cid) -> list[CandidateQcRow]:
    return list(db.scalars(select(CandidateQcRow).where(CandidateQcRow.candidate_id == cid).order_by(CandidateQcRow.kind, CandidateQcRow.row_no)))


def identify(db: Session, org_id, fields: dict) -> tuple[dict, uuid.UUID | None, uuid.UUID | None]:
    name, region = split_hospital((fields.get("hospital") or {}).get("normalized"))
    cust = resolve_customer(db, org_id, name, region)
    customer_id = uuid.UUID(cust["customer_id"]) if cust["status"] == "OK" else None
    if cust["status"] == "EMPTY" and name:
        from .integration import _pending_master

        cust["pending_master"] = _pending_master(db, org_id, "CUSTOMER", "name", name)
    model = (fields.get("model") or {}).get("normalized")
    serial = (fields.get("serial") or {}).get("normalized")
    dev = resolve_device(db, org_id, customer_id, model, serial, parse_date((fields.get("visit_date") or {}).get("normalized")))
    device_id = uuid.UUID(dev["device_id"]) if dev["status"] == "OK" else None
    if dev["status"] != "OK" and serial:
        from .integration import _pending_master

        dev["pending_master"] = _pending_master(db, org_id, "EQUIPMENT", "serial_no", serial)
    return {"customer": cust, "device": dev}, customer_id, device_id


def _sources(db: Session, cand: RecordCandidate) -> dict:
    if cand.source_type in ("EXCEL", "PDF_TABLE"):
        from .integration import sources_for

        return sources_for(db, cand)
    if cand.source_type == "DOCUMENT":
        pages = {p.page_no: p.ocr_text or "" for p in db.scalars(select(Page).where(Page.document_id == cand.document_id))}
        t = (cand.identification or {}).get("transcript") or {}
        if cand.extractor_version == TRANSCRIPT_EXTRACTOR and t.get("page_text") is not None and t.get("slide"):
            pages[t["slide"]] = t["page_text"]  # 전산화본 처리 버전의 근거는 전산화본 텍스트(쪽 OCR 원문은 따로 보존, S3)
        return pages
    ids = [uuid.UUID(m) for m in cand.source_message_ids or []]
    return {str(m.message_id): m.content for m in db.scalars(select(Message).where(Message.message_id.in_(ids)))} if ids else {}


def _duplicates(db: Session, cand: RecordCandidate, visit: str | None) -> list[int]:
    if not (cand.customer_id and visit):
        return []
    d = parse_date(visit)
    same_lineage = select(RecordCandidate.candidate_id).where(RecordCandidate.lineage_id == cand.lineage_id)
    q = select(ServiceReport.report_no).where(ServiceReport.customer_id == cand.customer_id, ServiceReport.occurred_at == d,
                                              ServiceReport.candidate_id.not_in(same_lineage))  # 같은 계보(같은 원본 재처리)의 정본은 중복이 아니라 개정 대상
    q = q.where(ServiceReport.device_id == cand.device_id) if cand.device_id else q.where(ServiceReport.device_id.is_(None))
    return list(db.scalars(q))


# ------------------------------------------------------------------ validation
CONFIRM_KEYS = ("customer_confirmed", "device_confirmed", "decision", "target_customer_id")


def _infer_model(ident: dict) -> dict:
    """Owner 2026-12-21(VAL-01): 저장된 '모델 불일치'가 분류명 생략·표기 차이뿐이면 추론 보완(model_inferred)으로 바꾼다.
    재식별하지 않는 후보(대화 출처·장비 확인됨)에도 새 규칙이 적용되게 한다. 모델 코드가 다르면 그대로 둔다."""
    from .names import same_model
    dev = (ident or {}).get("device")
    if not isinstance(dev, dict) or not dev.get("model_conflict"):
        return ident
    mc = dev["model_conflict"]
    if not same_model(mc.get("written"), mc.get("registered")):
        return ident
    dev = {k: v for k, v in dev.items() if k != "model_conflict"}
    dev["model_inferred"] = {"written": mc.get("written"), "registered": mc.get("registered"), "note": "분류명·표기 차이 — 등록 장비 모델로 추론 보완"}
    return {**ident, "device": dev}


def reidentify(db: Session, cand: RecordCandidate) -> None:
    """재검증 시 확정되지 않은 식별을 승인된 기준 데이터로 다시 수행 (master 승인 후 이력 연결)."""
    if cand.source_type == "CHAT":
        cand.identification = _infer_model(copy.deepcopy(cand.identification or {}))
        return
    old = copy.deepcopy(cand.identification or {})
    if cand.record_type == "SERVICE_REPORT" and cand.source_type == "DOCUMENT":
        flds = {f.field_name: {"normalized": f.normalized_value} for f in fields_of(db, cand.candidate_id)}
        new, cid, did = identify(db, cand.org_id, flds)
    else:
        from .integration import identify_record, norm_values

        r = identify_record(db, cand, norm_values(db, cand))
        new, cid, did = r["ident"], r["customer_id"], r["device_id"]
    if old.get("customer_confirmed"):
        new["customer"], cid = old.get("customer"), cand.customer_id
    if old.get("device_confirmed"):
        new["device"], did = old.get("device"), cand.device_id
    for k in CONFIRM_KEYS + ("transcript", "source_page", "split_review"):  # 전산화본 메타·쪽 분할 계보 키(D-6) — 재식별에도 유지
        if k in old:
            new[k] = old[k]
    if did and cid and cand.record_type == "SERVICE_REPORT":
        from .identify import device_customer_at

        d = db.get(Device, did)
        dev = dict(new.get("device") or {})
        dev.pop("conflict", None)
        visit = parse_date(next((f.normalized_value for f in fields_of(db, cand.candidate_id) if f.field_name == "visit_date"), None))
        if device_customer_at(db, d, visit) != cid:
            dev["conflict"] = "SERIAL_BELONGS_TO_OTHER_CUSTOMER"
        new["device"] = dev
    cand.identification, cand.customer_id, cand.device_id = _infer_model(new), cid, did
    flag_modified(cand, "identification")


def validate(db: Session, cand: RecordCandidate, actor_id=None) -> ValidationCase:
    if cand.status == "REGISTERED":
        raise CandidateError("ALREADY_REGISTERED", "등록 자료는 독립 검수 경로에서 확인하세요")
    from .harness import versions

    if versions._override.get() is None:  # 활성 하네스 버전 설정으로 검증(회귀 재실행 중에는 그 버전 설정 유지)
        tok = versions._override.set(versions.active_config(db, cand.org_id))
        try:
            return validate(db, cand, actor_id)
        finally:
            versions._override.reset(tok)
    reidentify(db, cand)
    db.flush()
    if cand.record_type != "SERVICE_REPORT":
        from .integration import record_findings

        return _persist_case(db, cand, record_findings(db, cand, _sources(db, cand)), actor_id)
    flds = {f.field_name: {"raw": f.raw_value, "normalized": f.normalized_value, "page_no": f.page_no, "source_text": f.source_text,
                           "source_ref": f.source_ref, "origin": f.origin, "manual_verified": f.manual_verified} for f in fields_of(db, cand.candidate_id)}
    rows = []
    for r in rows_of(db, cand.candidate_id):
        rows.append({"row_no": r.row_no, "kind": r.kind, "analyte": r.analyte, "level": r.level, "lot": r.lot, "value_raw": r.value_raw,
                     "value": r.value, "unit": r.unit, "result": r.result, "measured_at": r.measured_at.isoformat() if r.measured_at else None,
                     "page_no": r.page_no, "source_text": r.source_text, "origin": r.origin, "manual_verified": r.manual_verified})
    ctx = {"source_type": cand.source_type, "fields": flds, "rows": rows, "sources": _sources(db, cand),
           "identification": cand.identification or {}, "customer_id": cand.customer_id, "device_id": cand.device_id,
           "duplicates": _duplicates(db, cand, (flds.get("visit_date") or {}).get("normalized")),
           "origin_compare": origin_compare(db, cand)}
    return _persist_case(db, cand, run_rules(ctx), actor_id)


def _sync_work_record(db: Session, cand: RecordCandidate, status: str | None = None) -> None:
    from .models import SessionWorkRecord

    # 정정으로 새 버전(v2, v3…)이 생겨도 같은 계보(lineage)의 업무 기록을 찾아 최신 버전으로 맞춘다
    # (이전에는 최초 제출 버전만 찾아, 정정 후 승인돼도 직원 화면이 '보완 필요'로 남았다 — 2026-11-28 시연 중 발견)
    lineage = select(RecordCandidate.candidate_id).where(RecordCandidate.lineage_id == cand.lineage_id)
    rec = db.scalar(select(SessionWorkRecord).where(SessionWorkRecord.candidate_id.in_(lineage)))
    if rec is None:
        return
    rec.candidate_id = cand.candidate_id
    if status:
        rec.status = status
    elif cand.status in ("NEEDS_INPUT", "FAILED"):
        rec.status = cand.status
    elif cand.status == "VERIFIED":
        rec.status = "SUBMITTED"


def _persist_case(db: Session, cand: RecordCandidate, findings, actor_id) -> ValidationCase:
    sc = score(findings)
    prev = db.scalar(select(ValidationCase).where(ValidationCase.candidate_id.in_(
        select(RecordCandidate.candidate_id).where(RecordCandidate.lineage_id == cand.lineage_id))).order_by(ValidationCase.case_no.desc()).limit(1))
    outcome = "FAIL" if sc["critical"] else ("NEEDS_INPUT" if sc["blocking"] else "PASS")
    case = ValidationCase(org_id=cand.org_id, candidate_id=cand.candidate_id, case_type="CANDIDATE", candidate_version=cand.version, document_id=cand.document_id,
                          session_id=cand.session_id, rule_version=RULE_VERSION, scoring_version=SCORING_VERSION, trace_id=new_trace(),
                          outcome=outcome, blocking=sc["blocking"], triggered_by=actor_id, previous_case_id=prev.case_id if prev else None)
    db.add(case)
    db.flush()
    for fd in findings:
        db.add(FailureItem(case_id=case.case_id, code=fd.code, category=fd.category, severity=fd.severity, target=fd.target, expected=fd.expected,
                           actual=fd.actual, page_no=fd.page_no, message_id=fd.message_id, message=fd.message))
    db.add(Score(case_id=case.case_id, scorer="RULE", status="SCORED", total=sc["total"], breakdown={"categories": sc["breakdown"], "grade": sc["grade"]},
                 criteria_version=SCORING_VERSION))
    # 실제 AI 평가는 MVP 에서 실행하지 않는다 (6단계). 가짜 점수 생성 금지 → NOT_RUN 기록
    db.add(Score(case_id=case.case_id, scorer="AI", status="NOT_RUN", total=None, breakdown=None, criteria_version=SCORING_VERSION))
    cand.status = {"PASS": "VERIFIED", "NEEDS_INPUT": "NEEDS_INPUT", "FAIL": "FAILED"}[outcome]
    _sync_work_record(db, cand)
    audit(db, org_id=cand.org_id, actor_id=actor_id, action="candidate.validate", target_type="candidate", target_id=cand.candidate_id,
          trace_id=case.trace_id, detail={"outcome": outcome, "score": str(sc["total"]), "codes": [x.code for x in findings]})
    return case


# ------------------------------------------------------------------ create
TRANSCRIPT_EXTRACTOR = "transcript-pptx-1.0"  # sr_transcript.EXTRACTOR (순환 import 회피)
ORIGIN_KO = {"TRANSCRIPT_PPT": "전산화본(PPT)", "OCR": "OCR 추출"}


def processing_origin(c: RecordCandidate) -> str:
    """처리 버전의 출처(S3). 검토자 정정 버전은 원래 처리 출처를 이어받는다(extractor_version 복사)."""
    return "TRANSCRIPT_PPT" if c.extractor_version == TRANSCRIPT_EXTRACTOR else "OCR"


def _cand_page(c: RecordCandidate):
    i = c.identification or {}
    sp = i.get("source_page")
    return sp if sp is not None else (i.get("transcript") or {}).get("slide")


def _norm_page(doc: Document, sp):
    """계보 키의 쪽 번호. 1쪽 문서는 '문서 전체'와 '1쪽'이 같은 원본 쪽이다."""
    return 1 if sp is None and (doc.page_count or 1) == 1 else sp


def lock_document(db: Session, document_id) -> None:
    """같은 원본 문서의 후보 생성(OCR 워커·전산화본 가져오기)을 직렬화 — 동시 실행에서 계보·정본 중복 방지(S3)."""
    db.execute(text("select pg_advisory_xact_lock(hashtextextended(:k,0))"), {"k": "sr-doc:" + str(document_id)})


def _doc_candidates(db: Session, doc: Document) -> list:
    return db.scalars(select(RecordCandidate).where(RecordCandidate.document_id == doc.document_id, RecordCandidate.record_type == "SERVICE_REPORT",
                                                    RecordCandidate.source_type == "DOCUMENT").order_by(RecordCandidate.version.desc())).all()


def _document_lineage(db: Session, doc: Document, source_page: int | None = None):
    """같은 원본 문서·같은 쪽(source_page, None=문서 전체)의 기존 SR 계보 — 재처리는 새 계보가 아니라 같은 계보의 새 버전(R2, OD-07).
    쪽 분할(D-6, P1-T8) 후 계보 키는 (문서, 쪽). OCR 워커와 전산화본 가져오기는 같은 쪽이면 같은 계보(S3).
    반려(삭제 포함)만 남은 계보는 잇지 않는다."""
    key = _norm_page(doc, source_page)
    rows = [c for c in _doc_candidates(db, doc) if _norm_page(doc, _cand_page(c)) == key]
    live = [c for c in rows if c.status != "REJECTED"]
    if not live:
        return None, 0, None
    lineage = live[0].lineage_id
    same = [c for c in rows if c.lineage_id == lineage]
    return lineage, max(c.version for c in same), max(same, key=lambda c: c.version)


def supersede_pending(db: Session, lineage, reason: str) -> None:
    for c in db.scalars(select(RecordCandidate).where(RecordCandidate.lineage_id == lineage, RecordCandidate.status.in_(("VALIDATING", "VERIFIED", "NEEDS_INPUT", "FAILED")))):
        c.status, c.change_reason = "SUPERSEDED", reason


def reviewer_designation(parent: RecordCandidate | None) -> dict | None:
    """계보에 지정 검토자가 있으면 새 처리 버전에도 지정만 이어준다(전산화본 판독 메타는 복사하지 않음)."""
    t = ((parent.identification or {}).get("transcript") or {}) if parent else {}
    d = {k: t[k] for k in ("reviewer_user_id", "batch_id", "slide") if k in t}
    return d or None


def origin_compare(db: Session, cand: RecordCandidate) -> dict | None:
    """같은 계보의 처리 출처별 최신 버전(전산화본·OCR) 필드 비교 — 검수 화면 불일치 표시(S3)."""
    if cand.record_type != "SERVICE_REPORT" or cand.source_type != "DOCUMENT":
        return None
    rows = db.scalars(select(RecordCandidate).where(RecordCandidate.lineage_id == cand.lineage_id, RecordCandidate.status != "REJECTED")
                      .order_by(RecordCandidate.version.desc())).all()
    latest: dict = {}
    for c in rows:
        latest.setdefault(processing_origin(c), c)
    if len(latest) < 2:
        return None
    vals = {o: {f.field_name: (f.normalized_value or f.raw_value) for f in fields_of(db, c.candidate_id)} for o, c in latest.items()}

    def norm(v):
        return " ".join(str(v).split()) if v not in (None, "") else None
    mism = []
    for n in TEXT_FIELDS:
        per = {o: vals[o].get(n) for o in vals}
        present = {norm(v) for v in per.values() if norm(v) is not None}
        if len(present) > 1:
            mism.append({"field": n, "kind": "DIFFERENT", "values": per})
        elif present and any(norm(v) is None for v in per.values()):
            mism.append({"field": n, "kind": "MISSING", "values": per})
    return {"versions": {o: {"candidate_id": str(c.candidate_id), "version": c.version, "status": c.status, "label": ORIGIN_KO.get(o, o)}
                         for o, c in latest.items()}, "mismatches": mism}


def create_from_pages(db: Session, doc: Document, pages: list) -> dict:
    """SR 원본 문서 → 후보(D-6 쪽 분할, P1-T8 S2). pages: [(page_no, text, words)].
    - 모든 쪽에 SR 양식 머리글이 있으면 쪽마다 후보 1건(계보 = 문서·쪽).
    - 일부 쪽만 머리글이면 추측하지 않고 문서 전체 1건 + split_review(사람 확인).
    - 문서 전체 계보가 이미 살아 있으면(이전 처리) 자동 분할하지 않는다 → 정본 중복 방지.
    - 이전에 쪽 분할된 문서는 재처리에서도 쪽 단위를 유지한다(머리글 판독이 흔들려도 문서 전체 계보를 새로 만들지 않음)."""
    from .ingest.extract import extract, is_sr_header_page

    lock_document(db, doc.document_id)
    heads = [no for no, txt, _ in pages if is_sr_header_page(txt)]
    live = [c for c in _doc_candidates(db, doc) if c.status != "REJECTED"]
    was_split = any(_cand_page(c) is not None for c in live)  # 쪽 분할된 OCR 또는 전산화본(쪽별) 후보가 있음
    whole_live = any(_cand_page(c) is None for c in live)
    multi = len(pages) > 1
    review = None
    split = multi and len(heads) == len(pages)
    if was_split:
        split = True
        if len(heads) != len(pages):
            review = "HEADER_MISSING_ON_REPROCESS"
    elif split and whole_live:
        split, review = False, "WHOLE_REPORT_EXISTS"
    elif multi and 1 < len(heads) < len(pages):
        review = "PARTIAL_HEADERS"
    if split:
        made = [create_from_extraction(db, doc, extract([p]), source_page=p[0], split_review=review) for p in pages]
    else:
        made = [create_from_extraction(db, doc, extract(pages), split_review=review)]
    return {"pages": len(pages), "candidates": len(made), "split": split, "header_pages": len(heads), "split_review": review,
            "fields": sum(1 for c in made for f in fields_of(db, c.candidate_id) if f.raw_value), "rows": sum(len(rows_of(db, c.candidate_id)) for c in made)}


def create_from_extraction(db: Session, doc: Document, ex, source_page: int | None = None, split_review: str | None = None) -> RecordCandidate:
    ident, customer_id, device_id = identify(db, doc.org_id, ex.fields)
    if source_page is not None:
        ident["source_page"] = source_page
    if split_review:
        ident["split_review"] = split_review
    lock_document(db, doc.document_id)
    lineage, last_version, parent = _document_lineage(db, doc, source_page)
    if lineage is None:
        lineage, last_version, parent = uuid.uuid4(), 0, None
    else:
        supersede_pending(db, lineage, "같은 원본 재처리로 새 버전 생성")
        if reviewer_designation(parent):
            ident["transcript"] = reviewer_designation(parent)
    cand = RecordCandidate(org_id=doc.org_id, lineage_id=lineage, version=last_version + 1, parent_candidate_id=parent.candidate_id if parent else None,
                           source_type="DOCUMENT", document_id=doc.document_id,
                           customer_id=customer_id, device_id=device_id, identification=ident, status="VALIDATING",
                           schema_version=SCHEMA_VERSION, extractor_version=EXTRACTOR_VERSION)
    db.add(cand)
    db.flush()
    for name in TEXT_FIELDS:
        fd = ex.fields[name]
        db.add(ExtractedField(candidate_id=cand.candidate_id, field_name=name, raw_value=fd["raw"], normalized_value=fd["normalized"],
                              page_no=fd["page_no"], bbox=fd["bbox"], source_text=fd["source_text"],
                              confidence=Decimal(str(fd["confidence"])) if fd.get("confidence") is not None else None))
    for r in ex.rows:
        db.add(CandidateQcRow(candidate_id=cand.candidate_id, row_no=r["row_no"] if r["kind"] == "QC" else 1000 + r["row_no"], kind=r["kind"],
                              analyte=r["analyte"], level=r.get("level"), lot=r.get("lot"), value_raw=r.get("value_raw"),
                              value=Decimal(r["value"]) if r.get("value") else None, unit=r.get("unit"), result=r.get("result"),
                              measured_at=date.fromisoformat(r["measured_at"]) if r.get("measured_at") else None,
                              page_no=r["page_no"], bbox=r["bbox"], source_text=r["source_text"]))
    db.flush()
    validate(db, cand)
    return cand


def create_from_chat(db: Session, *, org_id, session_id, user_id, fields: dict, message_ids: list[str], customer_id, device_id, ident: dict) -> RecordCandidate:
    cand = RecordCandidate(org_id=org_id, lineage_id=uuid.uuid4(), version=1, source_type="CHAT", session_id=session_id,
                           source_message_ids=message_ids, customer_id=customer_id, device_id=device_id, identification=ident,
                           status="VALIDATING", schema_version=SCHEMA_VERSION, extractor_version="chat-draft-rules-1.0", created_by=user_id)
    db.add(cand)
    db.flush()
    for name in TEXT_FIELDS:
        fd = fields.get(name) or {}
        db.add(ExtractedField(candidate_id=cand.candidate_id, field_name=name, raw_value=fd.get("raw"), normalized_value=fd.get("normalized"),
                              source_text=fd.get("source_text"), source_ref=fd.get("source_ref")))
    db.flush()
    validate(db, cand, actor_id=user_id)
    return cand


# ------------------------------------------------------------------ revise
def revise(db: Session, cand: RecordCandidate, *, user, field_edits: dict, row_edits: list, reason: str | None,
           customer_id: str | None = None, device_id: str | None = None, decision: dict | None = None) -> RecordCandidate:
    """정정은 원 버전을 수정하지 않고 새 후보 버전을 만든다."""
    if cand.status in ("APPROVED", "REGISTERED", "REJECTED", "SUPERSEDED"):
        raise CandidateError("NOT_EDITABLE", f"{cand.status} 상태 후보는 수정할 수 없습니다")
    from .security import can_manage_data
    is_admin = can_manage_data(user)   # 원본 확인 표시: 관리자·(설정 시) 데이터 통합 관리 직원
    new = RecordCandidate(org_id=cand.org_id, lineage_id=cand.lineage_id, version=cand.version + 1, parent_candidate_id=cand.candidate_id,
                          source_type=cand.source_type, document_id=cand.document_id, session_id=cand.session_id,
                          source_message_ids=cand.source_message_ids, customer_id=cand.customer_id, device_id=cand.device_id,
                          record_type=cand.record_type, sheet_name=cand.sheet_name, row_no=cand.row_no, mapping_id=cand.mapping_id,
                          identification=copy.deepcopy(cand.identification or {}), status="VALIDATING", schema_version=cand.schema_version,
                          extractor_version=cand.extractor_version, created_by=user.user_id, change_reason=reason)
    db.add(new)
    db.flush()

    def corr(target, old, newv):
        db.add(Correction(from_candidate_id=cand.candidate_id, to_candidate_id=new.candidate_id, target=target, old_value=old, new_value=newv,
                          reason=reason, corrected_by=user.user_id))

    from .integration import normalize as _norm

    existing_fields = fields_of(db, cand.candidate_id)
    for name in set(field_edits) - {f.field_name for f in existing_fields}:
        existing_fields.append(ExtractedField(field_name=name, origin="EXTRACTED", manual_verified=False))
    for f in existing_fields:
        e = field_edits.get(f.field_name)
        nf = ExtractedField(candidate_id=new.candidate_id, field_name=f.field_name, raw_value=f.raw_value, normalized_value=f.normalized_value,
                            page_no=f.page_no, bbox=f.bbox, source_text=f.source_text, source_ref=f.source_ref, confidence=f.confidence,
                            origin=f.origin, manual_verified=f.manual_verified, sheet_name=f.sheet_name, row_no=f.row_no)
        if e is not None and (e.get("value") or None) != f.normalized_value:
            v = (e.get("value") or "").strip() or None
            if v and cand.record_type == "SERVICE_REPORT" and f.field_name == "visit_date":
                d = parse_date(v)
                v = d.isoformat() if d else v
            elif v and cand.record_type != "SERVICE_REPORT":
                v = _norm(db, cand.org_id, cand.record_type, f.field_name, v) or v
            corr(f"field:{f.field_name}", f.normalized_value, v)
            nf.raw_value, nf.normalized_value, nf.origin = v, v, "MANUAL"
            nf.manual_verified = bool(e.get("verified_against_original")) and is_admin
            nf.confidence = None
        elif e is not None and is_admin and f.origin == "MANUAL" and bool(e.get("verified_against_original")) != bool(f.manual_verified):
            # 값은 그대로 두고 '원본 확인'만 표시/해제 — 이전에는 값이 바뀔 때만 반영돼 확인 표시가 무시됐다(2026-11-28 시연 중 발견)
            nf.manual_verified = bool(e.get("verified_against_original"))
            corr(f"verify:field:{f.field_name}", str(bool(f.manual_verified)), str(nf.manual_verified))
        db.add(nf)
    edits_by_row = {int(r["row_no"]): r for r in row_edits or []}
    for r in rows_of(db, cand.candidate_id):
        nr = CandidateQcRow(candidate_id=new.candidate_id, row_no=r.row_no, kind=r.kind, analyte=r.analyte, level=r.level, lot=r.lot,
                            value_raw=r.value_raw, value=r.value, unit=r.unit, result=r.result, measured_at=r.measured_at, page_no=r.page_no,
                            bbox=r.bbox, source_text=r.source_text, origin=r.origin, manual_verified=r.manual_verified)
        e = edits_by_row.get(r.row_no)
        if e:
            changed = False
            for col in ROW_COLS:
                if col not in e:
                    continue
                old = getattr(r, col)
                oldv = old.isoformat() if isinstance(old, date) else (str(old) if old is not None else None)
                newv = (str(e[col]).strip() if e[col] is not None else None) or None
                if col == "value" and newv is not None:
                    dv = parse_decimal(newv)
                    if dv is None:
                        raise CandidateError("INVALID_NUMBER", f"수치 형식 오류: {newv}", 422)
                    if oldv is not None and Decimal(oldv) == dv:
                        continue
                    nr.value, nr.value_raw = dv, newv
                elif col == "measured_at":
                    d = parse_date(newv) if newv else None
                    if newv and d is None:
                        raise CandidateError("INVALID_DATE", f"날짜 형식 오류: {newv}", 422)
                    if oldv == (d.isoformat() if d else None):
                        continue
                    nr.measured_at = d
                else:
                    if oldv == newv:
                        continue
                    setattr(nr, col, newv)
                corr(f"{r.kind.lower()}:{r.row_no}:{col}", oldv, newv)
                changed = True
            if changed:
                nr.origin = "MANUAL"
                nr.manual_verified = bool(e.get("verified_against_original")) and is_admin
            elif is_admin and r.origin == "MANUAL" and "verified_against_original" in e and bool(e["verified_against_original"]) != bool(r.manual_verified):
                nr.manual_verified = bool(e["verified_against_original"])  # 값 변경 없이 '원본 확인'만 표시/해제
                corr(f"verify:{r.kind.lower()}:{r.row_no}", str(bool(r.manual_verified)), str(nr.manual_verified))
        db.add(nr)
    ident = copy.deepcopy(new.identification or {})  # JSONB 제자리 수정 금지 (변경 감지 누락 방지)
    if customer_id is not None and str(cand.customer_id or "") != customer_id:
        c = db.get(Customer, uuid.UUID(customer_id)) if customer_id else None
        if customer_id and (not c or c.org_id != cand.org_id):
            raise CandidateError("INVALID_CUSTOMER", "거래처를 찾을 수 없습니다", 422)
        corr("customer", str(cand.customer_id) if cand.customer_id else None, customer_id or None)
        new.customer_id = c.customer_id if c else None
        ident["customer"] = {"status": "OK", "customer_id": customer_id, "method": "MANUAL", "candidates": [{"customer_id": customer_id, "name": c.canonical_name, "region": c.region}]} if c else {"status": "EMPTY"}
        ident["customer_confirmed"] = True
    if device_id is not None and str(cand.device_id or "") != device_id:
        d = db.get(Device, uuid.UUID(device_id)) if device_id else None
        if device_id and (not d or d.org_id != cand.org_id):
            raise CandidateError("INVALID_DEVICE", "장비를 찾을 수 없습니다", 422)
        corr("device", str(cand.device_id) if cand.device_id else None, device_id or None)
        new.device_id = d.device_id if d else None
        dev = {"status": "OK", "device_id": device_id, "method": "MANUAL", "candidates": [{"device_id": device_id, "model": d.model, "serial_no": d.serial_no, "customer_id": str(d.customer_id)}]} if d else {"status": "EMPTY"}
        ident["device"] = dev
        ident["device_confirmed"] = True
    # 장비-거래처 정합성 재확인 (수동 선택에도 동일 적용)
    if new.device_id:
        d = db.get(Device, new.device_id)
        dev = dict(ident.get("device") or {})
        dev.pop("conflict", None)
        if new.customer_id and d.customer_id != new.customer_id:
            dev["conflict"] = "SERIAL_BELONGS_TO_OTHER_CUSTOMER"
        ident["device"] = dev
    if decision:
        if decision.get("action") not in ("CREATE_NEW", "LINK_EXISTING"):
            raise CandidateError("INVALID_DECISION", "결정은 CREATE_NEW 또는 LINK_EXISTING", 422)
        if decision["action"] == "LINK_EXISTING":
            c = db.get(Customer, uuid.UUID(decision.get("target_customer_id") or str(uuid.UUID(int=0))))
            if not c or c.org_id != cand.org_id:
                raise CandidateError("INVALID_CUSTOMER", "연결할 기존 거래처가 없습니다", 422)
            ident["target_customer_id"] = str(c.customer_id)
        corr("decision", ident.get("decision"), decision["action"])
        ident["decision"] = decision["action"]
    new.identification = ident
    flag_modified(new, "identification")
    cand.status = "SUPERSEDED"
    db.flush()
    audit(db, org_id=cand.org_id, actor_id=user.user_id, action="candidate.revise", target_type="candidate", target_id=new.candidate_id,
          detail={"from": str(cand.candidate_id), "version": new.version, "reason": reason})
    validate(db, new, actor_id=user.user_id)
    return new


# ------------------------------------------------------------------ approve / reject
def latest_case(db: Session, cand: RecordCandidate) -> ValidationCase | None:
    return db.scalar(select(ValidationCase).where(ValidationCase.candidate_id == cand.candidate_id).order_by(ValidationCase.case_no.desc()).limit(1))


def approve(db: Session, candidate_id, *, user, expected_version: int | None = None) -> dict:
    from sqlalchemy import text
    db.execute(text("select pg_advisory_xact_lock(hashtextextended(:key,0))"),{"key":"direct-registration:"+str(user.org_id)})
    cand = db.scalar(select(RecordCandidate).where(RecordCandidate.candidate_id == candidate_id).with_for_update().execution_options(populate_existing=True))
    if cand is None or cand.org_id != user.org_id:
        raise CandidateError("NOT_FOUND", "후보 없음", 404)
    if cand.status == "REGISTERED":
        raise CandidateError("ALREADY_REGISTERED", "직원 등록 자료는 기존 승인 경로에서 재등록할 수 없습니다")
    if cand.record_type != "SERVICE_REPORT":
        return _approve_generic(db, cand, user, expected_version)
    rep = _approve_report(db, cand, user, expected_version)
    return {"record_type": "SERVICE_REPORT", "report_id": str(rep.report_id), "code": f"SR-{rep.report_no:04d}"}


def record_block(db: Session, candidate_id, user) -> None:
    """승인 차단 후(savepoint/트랜잭션 롤백 뒤) 차단 사유를 검증 사례로 보존한다."""
    cand = db.get(RecordCandidate, candidate_id)
    if cand and cand.status not in ("APPROVED", "REGISTERED", "REJECTED", "SUPERSEDED"):
        validate(db, cand, actor_id=user.user_id)


def _gate(db: Session, cand: RecordCandidate, user, expected_version) -> None:
    if expected_version is not None and expected_version != cand.version:
        raise CandidateError("VERSION_CONFLICT", "후보 버전이 변경되었습니다. 새로고침 후 다시 시도하세요")
    if cand.status != "VERIFIED":
        raise CandidateError("NOT_VERIFIED", f"검증 통과(VERIFIED) 후보만 승인 가능 (현재 {cand.status})")
    case = latest_case(db, cand)
    if case is None or case.blocking or case.outcome != "PASS" or case.candidate_version != cand.version:
        raise CandidateError("VALIDATION_BLOCKED", "최신 검증 결과가 승인 조건을 충족하지 않습니다")
    recheck = validate(db, cand, actor_id=user.user_id)
    if recheck.blocking:
        raise CandidateError("VALIDATION_BLOCKED", "승인 직전 재검증에서 차단 오류가 발견되었습니다")


def _approve_generic(db: Session, cand: RecordCandidate, user, expected_version) -> dict:
    from .integration import approve_record, refresh_document_status

    if cand.status == "APPROVED":
        return {"record_type": cand.record_type, "already": True}
    if cand.record_type == "MANUAL":   # 재처리·동시 처리로 상태만 되돌아간 등록 완료 매뉴얼: 중복 등록 대신 상태만 맞춘다
        from .models import KnowledgeDocument
        if db.scalar(select(KnowledgeDocument.knowledge_id).where(KnowledgeDocument.candidate_id == cand.candidate_id)):
            cand.status = "APPROVED"
            db.flush()
            refresh_document_status(db, cand.document_id)
            return {"record_type": "MANUAL", "already": True}
    _gate(db, cand, user, expected_version)
    res = approve_record(db, cand, user)
    cand.status = "APPROVED"
    audit(db, org_id=cand.org_id, actor_id=user.user_id, action="candidate.approve", target_type=cand.record_type.lower(), target_id=cand.candidate_id,
          detail={"version": cand.version, **{k: v for k, v in res.items() if isinstance(v, str)}})
    db.flush()
    if cand.document_id:
        refresh_document_status(db, cand.document_id)
    return res


REVISED_FIELDS = ("customer_id", "device_id", "occurred_at", "symptom", "suspected_cause", "confirmed_cause", "action", "outcome", "technician", "follow_up")


def _revise_report(db: Session, rep: ServiceReport, cand: RecordCandidate, user, flds: dict, occurred) -> ServiceReport:
    """같은 계보의 새 버전 승인 = 정본 개정(report_id·report_no 유지, revision=후보 버전). 새 정본을 만들지 않는다(R2).
    변경 전후 값은 감사 기록에 남긴다. 연결된 QC/Cal·CBR 사례는 자동으로 바꾸지 않는다(Owner 결정: 개정됨 표시·사람 수정)."""
    before = {k: str(getattr(rep, k)) if getattr(rep, k) is not None else None for k in REVISED_FIELDS}
    new_vals = {"customer_id": cand.customer_id, "device_id": cand.device_id, "occurred_at": occurred, "symptom": flds.get("symptom"),
                "suspected_cause": flds.get("suspected_cause"), "confirmed_cause": flds.get("confirmed_cause"), "action": flds.get("action"),
                "outcome": flds.get("outcome"), "technician": flds.get("technician"), "follow_up": flds.get("follow_up")}
    for k, v in new_vals.items():
        setattr(rep, k, v)
    old_candidate = rep.candidate_id
    rep.candidate_id, rep.revision, rep.approved_by = cand.candidate_id, cand.version, user.user_id
    from sqlalchemy import func as _f
    rep.approved_at = _f.now()
    cand.status = "APPROVED"
    after = {k: str(v) if v is not None else None for k, v in new_vals.items()}
    audit(db, org_id=cand.org_id, actor_id=user.user_id, action="report.revise", target_type="service_report", target_id=rep.report_id,
          detail={"from_candidate": str(old_candidate), "to_candidate": str(cand.candidate_id), "revision": cand.version,
                  "changed": {k: {"before": before[k], "after": after[k]} for k in REVISED_FIELDS if before[k] != after[k]},
                  "qc_cal_rows": "not_resynced"})
    db.flush()
    if cand.document_id:
        from .integration import refresh_document_status

        refresh_document_status(db, cand.document_id)
    # REC-04(AF-14): 정본 개정 → 파생 CBR 사례 재생성(장비가 바뀌었으면 이전·새 장비 모두), 공용 기억은 새 버전 추가(이전 버전 보존).
    from . import cbr
    for dev_id in {before.get("device_id"), str(rep.device_id) if rep.device_id else None} - {None, "None"}:
        cbr.rebuild_device(db, uuid.UUID(dev_id))
    cust = db.get(Customer, rep.customer_id)
    summary = (f"{cust.canonical_name} {occurred.isoformat()} 증상:{flds.get('symptom') or '-'} 조치:{flds.get('action') or '-'} "
               f"결과:{flds.get('outcome') or '-'} (개정 {cand.version})")
    last = db.scalar(select(func.max(MemoryVersion.version)).where(MemoryVersion.subject_type == "SERVICE_REPORT", MemoryVersion.subject_id == rep.report_id)) or 0
    db.add(MemoryVersion(org_id=cand.org_id, subject_type="SERVICE_REPORT", subject_id=rep.report_id, version=last + 1, summary=summary,
                         approved_by=user.user_id))
    db.flush()
    return rep


def _approve_report(db: Session, cand: RecordCandidate, user, expected_version) -> ServiceReport:
    existing = db.scalar(select(ServiceReport).where(ServiceReport.candidate_id == cand.candidate_id))
    if existing:
        return existing  # 멱등: 이미 승인된 후보
    _gate(db, cand, user, expected_version)  # 승인 직전 재검증 포함 (경합·우회 방지)
    flds = {f.field_name: f.normalized_value for f in fields_of(db, cand.candidate_id)}
    occurred = parse_date(flds.get("visit_date"))
    if not (cand.customer_id and occurred):
        raise CandidateError("VALIDATION_BLOCKED", "거래처와 방문일이 확정되어야 합니다")
    return _create_report(db, cand, user, flds, occurred)


def _create_report(db: Session, cand: RecordCandidate, user, flds: dict, occurred, action: str = "candidate.approve", extra: dict | None = None) -> ServiceReport:
    lineage_ids = select(RecordCandidate.candidate_id).where(RecordCandidate.lineage_id == cand.lineage_id)
    prev = db.scalar(select(ServiceReport).where(ServiceReport.candidate_id.in_(lineage_ids)).with_for_update())
    if prev is not None:
        return _revise_report(db, prev, cand, user, flds, occurred)
    report = ServiceReport(org_id=cand.org_id, customer_id=cand.customer_id, device_id=cand.device_id, occurred_at=occurred,
                           symptom=flds.get("symptom"), suspected_cause=flds.get("suspected_cause"), confirmed_cause=flds.get("confirmed_cause"),
                           action=flds.get("action"), outcome=flds.get("outcome"),
                           outcome_verification="DOCUMENTED" if cand.source_type == "DOCUMENT" else "STAFF_REPORTED",
                           technician=flds.get("technician"), follow_up=flds.get("follow_up"), revision=cand.version,
                           source_type=cand.source_type, source_document_id=cand.document_id, source_session_id=cand.session_id,
                           candidate_id=cand.candidate_id, approved_by=user.user_id, source_sheet=cand.sheet_name, source_row=cand.row_no,
                           source_page=next((f.page_no for f in fields_of(db, cand.candidate_id) if f.field_name in ("symptom", "action") and f.page_no), None))
    db.add(report)
    db.flush()
    for r in rows_of(db, cand.candidate_id):
        if not cand.device_id:
            break  # 장비 미확정이면 QC/Cal 정본 등록 불가 (검증에서 이미 차단)
        if r.kind == "QC":
            db.add(QcResult(org_id=cand.org_id, device_id=cand.device_id, report_id=report.report_id, candidate_id=cand.candidate_id, measured_at=r.measured_at, analyte=r.analyte,
                            level=r.level, lot=r.lot, value=r.value, value_raw=r.value_raw, unit=r.unit, source_document_id=cand.document_id,
                            page_no=r.page_no, source_row=r.row_no))
        else:
            db.add(CalEvent(org_id=cand.org_id, device_id=cand.device_id, report_id=report.report_id, candidate_id=cand.candidate_id, performed_at=r.measured_at, analyte=r.analyte,
                            lot=r.lot, result=r.result, source_document_id=cand.document_id, page_no=r.page_no, source_row=r.row_no))
    cand.status = "APPROVED"
    db.flush()
    if cand.document_id:
        from .integration import refresh_document_status

        refresh_document_status(db, cand.document_id)
    _sync_work_record(db, cand, "APPROVED")
    if cand.device_id:
        from . import cbr

        cbr.rebuild_device(db, cand.device_id)  # 승인 리포트 → 장애 사례(파생) 재생성
    cust = db.get(Customer, cand.customer_id)
    summary = f"{cust.canonical_name} {occurred.isoformat()} 증상:{flds.get('symptom') or '-'} 조치:{flds.get('action') or '-'} 결과:{flds.get('outcome') or '-'}"
    db.add(MemoryVersion(org_id=cand.org_id, subject_type="SERVICE_REPORT", subject_id=report.report_id, version=1, summary=summary, approved_by=user.user_id))
    ev = Outbox(org_id=cand.org_id, event_type="service_report.approved", dedupe_key=f"service_report.approved:{report.report_id}",
                payload={"report_id": str(report.report_id), "customer_id": str(cand.customer_id),
                         "device_id": str(cand.device_id) if cand.device_id else None, "summary": summary})
    db.add(ev)
    db.flush()
    from .memory_delivery import deliver

    deliver(db, ev)
    audit(db, org_id=cand.org_id, actor_id=user.user_id, action=action, target_type="service_report", target_id=report.report_id,
          detail={"candidate_id": str(cand.candidate_id), "version": cand.version, **(extra or {})})
    db.flush()
    return report


# ------------------------------------------------------------------ Owner 강제 승인 (Owner 2026-12-11)
# "입력을 했는데도 에러가 나온다 그냥 전부 승인처리해주고 나중에 서비스리포트 수정을 모든 직원이 직접 할수있게"
# 보완 필요(MAJOR) 소견은 Owner 결정으로 넘기되, DB 구조상 필수인 거래처·방문일은 있어야 한다(거래처 자동 생성 금지).
# 치명(CRITICAL: 원문에 없는 값·다른 거래처 장비 등) 소견이 있으면 넘기지 않는다. 불확실 표시는 값에 그대로 남긴다.
FORCEABLE = ("VERIFIED", "NEEDS_INPUT")
_MARKERS = re.compile(r"판독\s*불명|확인\s*필요|추정|[\[\]?]")
_DATE_RE = re.compile(r"(\d{4})\s*[년./-]\s*(\d{1,2})\s*[월./-]\s*(\d{1,2})")


def lenient(raw: str | None) -> str | None:
    """'[OO병원 추정]' → 'OO병원'. 불확실 표시만 지운 값(식별·날짜 해석용). 저장 값은 원문을 그대로 둔다."""
    if not raw:
        return None
    v = re.sub(r"\s+", " ", _MARKERS.sub(" ", raw)).strip(" :·,")
    return v or None


def _lenient_date(raw: str | None):
    m = _DATE_RE.search(lenient(raw) or "")
    if not m:
        return None
    try:
        d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
    return d if d <= date.today() else None


def guess_customer(db: Session, org_id, hospital: str | None, model: str | None):
    """강제 승인용 거래처 추정(Owner 12-11). 등록명/별칭 정확 일치 → 직원이 부르는 이름(…병원_시약 → …병원 등) 언급 일치 →
    유사도 1곳. 여러 곳이면 원문 장비 모델을 가진 거래처 1곳으로만 좁힌다. 끝내 1곳이 아니면 정하지 않는다(거래처 자동 생성 금지)."""
    from .identify import devices_for, find_customer_mentions

    if not hospital:
        return None, None
    name, region = split_hospital(hospital)
    rc = resolve_customer(db, org_id, name, region)
    if rc["status"] == "OK":
        return uuid.UUID(rc["customer_id"]), rc.get("method") or "EXACT"
    pool = {c["customer_id"]: c for c in rc.get("candidates") or []}
    method = "AMBIGUOUS"
    if not pool:
        for m in find_customer_mentions(db, org_id, hospital):
            for c in m["customers"]:
                pool[str(c.customer_id)] = c
        method = "NAME_FORM"
    if len(pool) == 1:
        return uuid.UUID(next(iter(pool))), method
    if len(pool) > 1:
        key = lambda v: re.sub(r"[^0-9A-Z가-힣]", "", (v or "").upper())   # noqa: E731  'BS-360E' == 'bs 360e'
        devs = {cid: devices_for(db, uuid.UUID(cid)) for cid in pool}
        mk = key(model)
        if mk:
            # Owner 12-11: 'bs360' 처럼 BS-360S·BS-360E 어느 쪽인지 모르는 부분 일치로는 연결하지 않는다(표기 차이만 무시한 완전 일치만)
            hit = [cid for cid, ds in devs.items() if any(key(d.model) == mk for d in ds)]
            if len(hit) == 1:
                return uuid.UUID(hit[0]), method + "+MODEL"
        has = [cid for cid, ds in devs.items() if ds]   # 같은 병원의 '_시약'·'_장비' 등록 중 장비가 있는 곳이 1곳이면 그곳
        if len(has) == 1:
            return uuid.UUID(has[0]), method + "+HAS_DEVICE"
    return None, None


def force_approve(db: Session, candidate_id, *, user, reason: str) -> dict:
    db.execute(text("select pg_advisory_xact_lock(hashtextextended(:key,0))"), {"key": "direct-registration:" + str(user.org_id)})
    cand = db.scalar(select(RecordCandidate).where(RecordCandidate.candidate_id == candidate_id).with_for_update().execution_options(populate_existing=True))
    if cand is None or cand.org_id != user.org_id or cand.record_type != "SERVICE_REPORT":
        raise CandidateError("NOT_FOUND", "서비스리포트 후보 없음", 404)
    existing = db.scalar(select(ServiceReport).where(ServiceReport.candidate_id == cand.candidate_id))
    if existing:
        return {"report_id": str(existing.report_id), "code": f"SR-{existing.report_no:04d}", "already": True}
    if cand.status not in FORCEABLE or is_discarded(cand):
        raise CandidateError("NOT_FORCEABLE", f"강제 승인 대상 아님(현재 {cand.status})", 409)
    case = validate(db, cand, actor_id=user.user_id)
    db.flush()   # autoflush 꺼짐: 방금 기록한 소견을 읽기 전에 반영
    items = list(db.scalars(select(FailureItem).where(FailureItem.case_id == case.case_id)))
    critical = [i.code for i in items if i.severity == "CRITICAL"]
    if critical:
        raise CandidateError("CRITICAL_FINDING", "치명 소견이 있어 강제 승인 불가: " + ", ".join(sorted(set(critical))), 409)
    fs = list(fields_of(db, cand.candidate_id))
    raw = {f.field_name: f.raw_value for f in fs}
    flds = {f.field_name: (f.normalized_value if f.normalized_value not in (None, "") else (f.raw_value or None)) for f in fs}
    occurred = parse_date((next((f.normalized_value for f in fs if f.field_name == "visit_date"), None))) or _lenient_date(raw.get("visit_date"))
    customer_id, device_id = cand.customer_id, cand.device_id
    customer_method = "LINKED" if customer_id else None
    if not customer_id:
        norm = {f.field_name: f.normalized_value for f in fs}
        pick = lambda k: lenient(norm.get(k) or raw.get(k))   # noqa: E731  검토자가 입력한 값 우선, 없으면 원문
        customer_id, customer_method = guess_customer(db, user.org_id, pick("hospital"), pick("model"))
        if not customer_id and norm.get("hospital") and raw.get("hospital"):
            customer_id, customer_method = guess_customer(db, user.org_id, lenient(raw.get("hospital")), pick("model"))
    if not customer_id:
        raise CandidateError("NO_CUSTOMER", "거래처를 정할 수 없습니다 — 검토 화면 거래처 검색에서 고르거나, 없으면 '새 거래처 등록'(대리점은 대리점명(병원명) 형식) 후 다시 승인하세요", 422)
    if not occurred:
        raise CandidateError("NO_DATE", "방문일을 날짜로 읽을 수 없습니다 — 검토 화면에서 방문일을 입력한 뒤 다시 승인하세요", 422)
    if not device_id:
        rd = resolve_device(db, user.org_id, customer_id, lenient(flds.get("model")), None, occurred)
        if rd["status"] in ("OK", "NEEDS_CONFIRM") and len(rd.get("candidates") or []) == 1 and not rd.get("conflict"):
            device_id = uuid.UUID(rd["candidates"][0]["device_id"])
    cand.customer_id, cand.device_id = customer_id, device_id
    rep = _create_report(db, cand, user, flds, occurred, action="candidate.owner_force_approve",
                         extra={"reason": reason, "bypassed": sorted({i.code for i in items}), "device_linked": bool(device_id),
                                "customer_method": customer_method})
    return {"report_id": str(rep.report_id), "code": f"SR-{rep.report_no:04d}", "device_linked": bool(device_id), "customer_method": customer_method,
            "bypassed": sorted({i.code for i in items})}


def reject(db: Session, cand: RecordCandidate, *, user, reason: str) -> None:
    if cand.status in ("APPROVED", "REGISTERED", "SUPERSEDED"):
        raise CandidateError("NOT_EDITABLE", f"{cand.status} 후보는 반려할 수 없습니다")
    cand.status = "REJECTED"
    cand.change_reason = reason
    _sync_work_record(db, cand, "REJECTED")
    db.flush()
    if cand.document_id:
        from .integration import refresh_document_status

        refresh_document_status(db, cand.document_id)
    audit(db, org_id=cand.org_id, actor_id=user.user_id, action="candidate.reject", target_type="candidate", target_id=cand.candidate_id, detail={"reason": reason})


# ------------------------------------------------------------------ discard (중복·불필요 후보 삭제 = 보존형 폐기)
DISCARD_MARK = "[삭제]"
DISCARDABLE = ("VALIDATING", "VERIFIED", "NEEDS_INPUT", "FAILED")


def is_discarded(cand: RecordCandidate) -> bool:
    return cand.status == "REJECTED" and (cand.change_reason or "").startswith(DISCARD_MARK)


def discarded_filter():
    """삭제(폐기)된 후보 조건 — 스키마 변경 없이 REJECTED + 사유 표식으로 구분하고, 감사 로그(candidate.discard)가 정본 기록."""
    return (RecordCandidate.status == "REJECTED") & RecordCandidate.change_reason.startswith(DISCARD_MARK)


def discard(db: Session, cand: RecordCandidate, *, user, reason: str | None = None) -> None:
    """관리자 전용 삭제: 물리 삭제하지 않고 최종 상태(REJECTED)로 검수 대기열에서 제외한다.
    원본 문서·추출 필드·검증 사례·이전 버전은 그대로 보존. 승인·등록된 후보는 삭제할 수 없다."""
    if cand.status not in DISCARDABLE:
        raise CandidateError("NOT_DISCARDABLE", f"{cand.status} 후보는 삭제할 수 없습니다 (승인·등록·반려·이전 버전은 보존)")
    prev = cand.status
    text = f"{DISCARD_MARK} {(reason or '').strip() or '중복 삭제'}"
    cand.status = "REJECTED"
    cand.change_reason = text[:500]
    _sync_work_record(db, cand, "REJECTED")
    db.flush()
    if cand.document_id:
        from .integration import refresh_document_status

        refresh_document_status(db, cand.document_id)
    audit(db, org_id=cand.org_id, actor_id=user.user_id, action="candidate.discard", target_type="candidate", target_id=cand.candidate_id,
          detail={"reason": text, "previous_status": prev, "lineage_id": str(cand.lineage_id), "version": cand.version})


# ------------------------------------------------------------------ SR 분리 (Owner 2026-12-11)
# "crp건, cre건 서비스리포트 따로 작성해달라고 직원이 요청했는데 gemini가 한건으로 뭉쳐버린거 같아 이런걸 헤르메스가 판독하고 분리작업"
# 첫 건 = 기존 정본 개정(번호 유지), 나머지 = 같은 원본 대화·거래처·장비·방문일의 새 정본. 원본 대화·이전 값은 감사·기억 버전으로 보존.
SPLIT_FIELDS = ("symptom", "suspected_cause", "confirmed_cause", "action", "outcome", "follow_up")
SPLIT_EXTRACTOR = "hermes-split-1.0"


def split_report(db: Session, report_id, *, user, parts: list[dict], reason: str) -> dict:
    from .ingest.extract import norm_text
    from .models import MemoryVersion
    from . import cbr

    if not reason or len(reason.strip()) < 2:
        raise CandidateError("REASON_REQUIRED", "분리 사유를 적어 주세요", 422)
    if not isinstance(parts, list) or not (2 <= len(parts) <= 5):
        raise CandidateError("BAD_PARTS", "분리할 건은 2~5개여야 합니다", 422)
    clean = []
    for p in parts:
        if not isinstance(p, dict):
            raise CandidateError("BAD_PARTS", "건마다 항목(dict)이어야 합니다", 422)
        unknown = set(p) - set(SPLIT_FIELDS) - {"title"}
        if unknown:
            raise CandidateError("BAD_PARTS", f"알 수 없는 항목: {sorted(unknown)}", 422)
        v = {k: (norm_text(str(p[k]))[:4000] if p.get(k) not in (None, "") else None) for k in SPLIT_FIELDS}
        if not (v["symptom"] or v["action"]):
            raise CandidateError("BAD_PARTS", "건마다 증상 또는 조치가 있어야 합니다", 422)
        clean.append(v)
    rep = db.get(ServiceReport, report_id, with_for_update=True, populate_existing=True)
    if rep is None or rep.org_id != user.org_id:
        raise CandidateError("NOT_FOUND", "리포트 없음", 404)
    code = f"SR-{rep.report_no:04d}"
    done = db.scalar(select(RecordCandidate.candidate_id).where(RecordCandidate.org_id == user.org_id,
                                                              RecordCandidate.identification["split_from"].astext == str(rep.report_id)).limit(1))
    if done:
        raise CandidateError("ALREADY_SPLIT", f"{code} 은 이미 분리되었습니다", 409)
    # 1) 첫 건: 기존 정본 개정
    before = {k: getattr(rep, k) for k in SPLIT_FIELDS}
    for k in SPLIT_FIELDS:
        setattr(rep, k, clean[0][k])
    rep.revision += 1
    cust = db.get(Customer, rep.customer_id)
    last = db.scalar(select(func.max(MemoryVersion.version)).where(MemoryVersion.subject_type == "SERVICE_REPORT",
                                                                   MemoryVersion.subject_id == rep.report_id)) or 0
    db.add(MemoryVersion(org_id=rep.org_id, subject_type="SERVICE_REPORT", subject_id=rep.report_id, version=last + 1, approved_by=user.user_id,
                         summary=f"{cust.canonical_name} {rep.occurred_at.isoformat()} 증상:{rep.symptom or '-'} 조치:{rep.action or '-'} "
                                 f"결과:{rep.outcome or '-'} (분리 개정 {rep.revision})"))
    db.flush()
    # 2) 나머지: 새 정본
    created = []
    for v in clean[1:]:
        cand = RecordCandidate(org_id=rep.org_id, lineage_id=uuid.uuid4(), version=1, source_type=rep.source_type, record_type="SERVICE_REPORT",
                               document_id=rep.source_document_id, session_id=rep.source_session_id, customer_id=rep.customer_id, device_id=rep.device_id,
                               identification={"split_from": str(rep.report_id), "split_from_code": code}, status="VALIDATING",
                               schema_version=SCHEMA_VERSION, extractor_version=SPLIT_EXTRACTOR, created_by=user.user_id,
                               change_reason=f"{code} 분리: {reason.strip()}"[:500])
        db.add(cand)
        db.flush()
        flds = dict(v, visit_date=rep.occurred_at.isoformat(), technician=rep.technician)
        for name, val in flds.items():
            if val:
                db.add(ExtractedField(candidate_id=cand.candidate_id, field_name=name, raw_value=val, normalized_value=val, origin="EXTRACTED",
                                      source_text=f"{code} 분리", page_no=rep.source_page))
        db.flush()
        new = _create_report(db, cand, user, flds, rep.occurred_at, action="report.split_create",
                             extra={"split_from": code, "reason": reason.strip()})
        created.append(f"SR-{new.report_no:04d}")
    if rep.device_id:
        cbr.rebuild_device(db, rep.device_id)
    audit(db, org_id=rep.org_id, actor_id=user.user_id, action="report.split", target_type="service_report", target_id=rep.report_id,
          detail={"code": code, "revision": rep.revision, "created": created, "reason": reason.strip(),
                  "before": {k: v for k, v in before.items() if v}})
    db.flush()
    return {"original": code, "revision": rep.revision, "created": created}
