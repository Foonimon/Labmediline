"""Owner 2026-12-22: "대기 건 전부 연결해. 거래처는 OCR 추정치를 직접 넣고, 등록되지 않은 거래처면 직접 등록해" — Hermes 용 일괄 처리.

① 대기 서비스리포트: 원문 병원명으로 거래처 연결 → 없으면 새 거래처 등록(정정 요청 MC-… 이력) → 강제 승인(기존 규칙 그대로).
② 이미 승인됐지만 장비가 비어 있는 리포트: 원문 모델·S/N 이 그 거래처 장비 1대로 정해지면 연결(리포트 개정, 되돌리기 가능).
서버가 하나로 정할 수 없는 건은 '불가'가 아니라 need(필요한 판단)와 후보를 돌려준다 — Hermes 가 원본을 보고 items 로 정해 다시 호출한다.
새 거래처 등록은 Owner 지시 처리 중에만(자동 점검·자료 판독 중 불가)."""
import difflib
import re
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from . import candidates as svc
from . import master_changes as mc
from .identify import devices_for, resolve_customer, resolve_device
from .ingest.extract import norm_key, split_hospital
from .models import Customer, CustomerAlias, Document, MasterChangeRequest, RecordCandidate, ServiceReport, User

PENDING = ("NEEDS_INPUT", "VERIFIED", "FAILED")
_KIND = re.compile(r"(요양병원|한방병원|치과병원|동물병원|대학교병원|대학병원|병원|의원|의료원|보건소|보건지소|센터|검진|클리닉|연구소|연구원|대학교|대학|재단|협회|수탁|랩)")
_GENERIC = re.compile(r"(의료법인|재단|대학교|대학|요양|종합|내과|외과|소아청소년과|소아과|이비인후과|비뇨기과|비뇨의학과|산부인과|정형|신경|가정의학과|"
                      r"피부과|안과|치과|한방|동물|병원|의원|의료원|보건소|센터|검진|클리닉)")


def _core(name: str | None) -> str:
    k = norm_key(name or "")
    return _GENERIC.sub("", k) or k


def _close(a: str, b: str) -> float:
    """'한빛내과의원'과 '한솔내과의원'처럼 공통 어미 때문에 비슷해 보이는 다른 병원을 구분하려고 고유 이름 부분만 비교."""
    return difflib.SequenceMatcher(None, _core(a), _core(b)).ratio()


def _names(db, org_id):
    rows = list(db.execute(select(Customer, Customer.canonical_name).where(Customer.org_id == org_id)))
    rows += list(db.execute(select(Customer, CustomerAlias.alias).join(CustomerAlias, CustomerAlias.customer_id == Customer.customer_id)
                            .where(Customer.org_id == org_id)))
    return rows


def _brief(db, c: Customer) -> dict:
    return {"customer_id": str(c.customer_id), "name": c.canonical_name, "region": c.region,
            "devices": [f"{d.model} S/N {d.serial_no or '-'}" for d in devices_for(db, c.customer_id)][:6]}


def similar(db: Session, org_id, name: str) -> list[dict]:
    best: dict = {}
    core = _core(name)
    for c, label in _names(db, org_id):
        lc = _core(label)
        r = _close(name, label)
        if min(len(core), len(lc)) >= 2 and (core in lc or lc in core):
            r = max(r, 0.8)
        if r >= 0.6 and r > best.get(c.customer_id, (0, c))[0]:
            best[c.customer_id] = (r, c)
    return [_brief(db, c) for _, c in sorted(best.values(), key=lambda x: -x[0])[:5]]


def register_customer(db: Session, owner: User, name: str, region: str | None, note: str, origin: str = "Hermes 등록(서비스리포트 원문 병원명)") -> Customer:
    """화면의 '새 거래처 등록'과 같은 경로(정정 요청 → 반영)로 등록해 MC 이력·감사를 남긴다."""
    req = MasterChangeRequest(org_id=owner.org_id, kind="CREATE", target_type="CUSTOMER", source="HERMES", status="PROPOSED", requested_by=owner.user_id,
                              reason=note[:500], changes={"canonical_name": {"old": None, "new": name}, "region": {"old": None, "new": region or ""},
                                                          "attr:note": {"old": None, "new": origin}})
    errs = mc.validate(db, req, set())
    if errs:
        raise svc.CandidateError("CUSTOMER_NAME", " · ".join(errs), 422)
    db.add(req)
    db.flush()
    try:
        mc.apply(db, req, owner, note[:500])
    except mc.Stale as e:
        raise svc.CandidateError("CUSTOMER_EXISTS", str(e), 409)
    db.flush()
    return db.get(Customer, req.target_id)


def _fields(db, cand_id) -> tuple[dict, dict]:
    fs = list(svc.fields_of(db, cand_id))
    return {f.field_name: f.raw_value for f in fs}, {f.field_name: f.normalized_value for f in fs}


def _find(db, owner, hospital: str, model: str | None):
    """(customer_id, method) 또는 (None, None). 유사 일치는 고유 이름까지 비슷할 때만 자동 연결."""
    if mc.dealer_parts(hospital):   # '대리점명(병원명)' 은 괄호가 지역이 아니다
        rc = resolve_customer(db, owner.org_id, hospital)
        return (uuid.UUID(rc["customer_id"]), "EXACT") if rc["status"] == "OK" and rc["method"] == "EXACT" else (None, None)
    cid, method = svc.guess_customer(db, owner.org_id, hospital, model)
    if cid and "REGION_MISMATCH" in (method or ""):
        return None, None
    if cid and "FUZZY" in (method or ""):
        name = split_hospital(hospital)[0] or hospital
        if max((_close(name, label) for c, label in _names(db, owner.org_id) if c.customer_id == cid), default=0) < 0.85:
            return None, None
    return cid, method


def _pick_customer(db, owner, item: dict, hospital: str | None, model: str | None, register_new: bool, note: str):
    """→ (customer_id, method, 새로 등록한 거래처 dict|None). 정하지 못하면 Need."""
    if item.get("customer_id"):
        c = db.get(Customer, uuid.UUID(str(item["customer_id"])))
        if not c or c.org_id != owner.org_id:
            raise svc.CandidateError("INVALID_CUSTOMER", "customer_id 거래처가 없습니다", 422)
        return c.customer_id, "HERMES_CHOICE", None
    explicit = " ".join(str(item.get("new_customer_name") or "").split()) or None
    name = explicit or hospital
    if not name:
        raise Need("HOSPITAL_NAME", "원문 병원명이 비었거나 판독불명 — view_page 로 원본을 보고 items 에 customer_id 또는 new_customer_name 을 넣어 다시 호출")
    cid, method = _find(db, owner, name, model)
    if cid and not (explicit and item.get("confirm_new") and method != "EXACT"):   # 다른 병원이라고 판단했으면 같은 이름일 때만 기존 거래처
        return cid, method, None
    near = similar(db, owner.org_id, name)
    if near and not (explicit and item.get("confirm_new")):
        raise Need("CHOOSE_CUSTOMER", "비슷한 거래처가 이미 있음 — 같은 곳이면 customer_id, 다른 곳이면 new_customer_name 과 confirm_new:true 로 다시 호출", near)
    if not explicit and not _KIND.search(name):
        raise Need("CONFIRM_NAME", "기관 이름인지 확실하지 않음 — 원본을 보고 정확한 이름을 new_customer_name 으로 다시 호출")
    if not register_new:
        raise Need("REGISTER_NEW", "등록되지 않은 거래처 — 새 등록은 Owner 지시 처리 중에만 가능")
    reg_name, region = (name, None) if explicit or mc.dealer_parts(name) else split_hospital(name)
    if mc.dealer_name_error(reg_name):
        raise Need("DEALER_NAME", mc.dealer_name_error(reg_name) + " (new_customer_name 으로 다시 호출)")
    c = register_customer(db, owner, reg_name, item.get("region") or region, note)
    return c.customer_id, "NEW", {"customer_id": str(c.customer_id), "name": c.canonical_name, "region": c.region}


class Need(Exception):
    def __init__(self, code, message, choices=None):
        super().__init__(message)
        self.code, self.message, self.choices = code, message, choices


def pending_ids(db: Session, org_id, document_id=None) -> list:
    newer = aliased(RecordCandidate)
    q = select(RecordCandidate.candidate_id).where(
        RecordCandidate.org_id == org_id, RecordCandidate.record_type == "SERVICE_REPORT", RecordCandidate.status.in_(PENDING),
        ~select(newer.candidate_id).where(newer.lineage_id == RecordCandidate.lineage_id, newer.version > RecordCandidate.version).exists())
    if document_id:
        q = q.where(RecordCandidate.document_id == uuid.UUID(str(document_id)))
    return list(db.scalars(q.order_by(RecordCandidate.created_at).limit(500)))


def _where(db, cand) -> dict:
    d = db.get(Document, cand.document_id) if cand and cand.document_id else None
    return {"document": f"DOC-{d.doc_no:04d}" if d else None, "page": (cand.identification or {}).get("source_page") if cand else None}


def _link_one(db, owner, cid, item, *, register_new, approve, reason) -> dict:
    cand = db.get(RecordCandidate, cid, populate_existing=True)
    if cand is None or cand.org_id != owner.org_id or cand.record_type != "SERVICE_REPORT":
        raise svc.CandidateError("NOT_FOUND", "서비스리포트 후보 없음", 404)
    raw, norm = _fields(db, cid)
    val = lambda k: svc.lenient(norm.get(k) or raw.get(k))   # noqa: E731
    out = {"candidate_id": str(cid)}
    edits = {k: str(item[k]) for k in ("visit_date", "model", "hospital") if item.get(k)}
    target = None
    ident = cand.identification or {}   # 등록 때 유사 일치로 임시 연결된 거래처는 고유 이름까지 다시 확인
    tentative = "FUZZY" in ((ident.get("customer") or {}).get("method") or "") and not ident.get("customer_confirmed")
    if item.get("customer_id") or item.get("new_customer_name") or not cand.customer_id or tentative:
        target, method, created = _pick_customer(db, owner, item, svc.lenient(edits.get("hospital")) or val("hospital"),
                                                 edits.get("model") or val("model"), register_new, reason)
        out |= {"method": method}
        if created:
            out["registered_customer"] = created
    if target and target != cand.customer_id or edits or item.get("device_id"):
        cand = svc.revise(db, cand, user=owner, reason=reason[:500], row_edits=[],
                          field_edits={k: {"value": v, "verified_against_original": False} for k, v in edits.items()},
                          customer_id=str(target) if target else None, device_id=item.get("device_id"))
        db.commit()   # 승인이 막혀도 거래처 연결은 남긴다
        out["candidate_id"] = str(cand.candidate_id)
    c = db.get(Customer, cand.customer_id)
    out["customer"] = c.canonical_name if c else None
    if approve:
        try:
            r = svc.force_approve(db, cand.candidate_id, user=owner, reason=reason)
            db.commit()
            out |= {"approved": r["code"], "device_linked": r.get("device_linked")}
        except svc.CandidateError as e:
            db.rollback()
            out["not_approved"] = {"code": e.code, "message": e.message}
    return out


def link_reports(db: Session, owner: User, reason: str, items: dict) -> dict:
    """승인된 리포트 중 장비가 비어 있는 것: 원문 S/N·모델이 그 거래처 장비 1대로 정해지면 연결."""
    from .api.report_edit import ReportEditIn, edit_report
    linked, need = [], []
    for rid in list(db.scalars(select(ServiceReport.report_id).where(ServiceReport.org_id == owner.org_id, ServiceReport.device_id.is_(None))
                               .order_by(ServiceReport.report_no).limit(500))):
        r = db.get(ServiceReport, rid)
        code, customer_id, occurred, rev = f"SR-{r.report_no:04d}", r.customer_id, r.occurred_at, r.revision
        raw, norm = _fields(db, r.candidate_id) if r.candidate_id else ({}, {})
        val = lambda k: svc.lenient(norm.get(k) or raw.get(k))   # noqa: E731
        did = (items.get(code) or {}).get("device_id")
        if not did:
            model, serial = val("model"), val("serial")
            rd = resolve_device(db, owner.org_id, customer_id, model, serial, occurred) if serial else {"candidates": []}
            ok = rd.get("method") == "SERIAL" and not rd.get("conflict") and not rd.get("model_conflict")
            if not ok and model:
                rd = resolve_device(db, owner.org_id, customer_id, model, None, occurred)
                ok = len(rd["candidates"]) == 1
            did = rd["candidates"][0]["device_id"] if ok else None
            if not did:
                need.append({"report": code, "model": model, "customer": _brief(db, db.get(Customer, customer_id))} | _where(db, db.get(RecordCandidate, r.candidate_id) if r.candidate_id else None))
                continue
        try:
            edit_report(str(rid), ReportEditIn(expected_revision=rev, device_id=did, reason=reason[:500]), user=owner, db=db)
            linked.append(code)
        except Exception as e:   # noqa: BLE001  한 건 실패가 나머지를 막지 않게
            db.rollback()
            need.append({"report": code, "error": str(getattr(e, "detail", None) or e)[:200]})
    return {"linked": linked, "need_device": need}


def run(db: Session, owner: User, a: dict, *, allow_new: bool) -> dict:
    items_in = [x for x in (a.get("items") or []) if isinstance(x, dict)]
    by_cand = {str(uuid.UUID(str(x["candidate_id"]))): x for x in items_in if x.get("candidate_id")}
    by_rep = {str(x["report"]).upper(): x for x in items_in if x.get("report")}
    ids = [uuid.UUID(str(x)) for x in (a.get("candidate_ids") or [])] + [uuid.UUID(x) for x in by_cand]
    if a.get("all_pending") or a.get("document_id"):
        ids += pending_ids(db, owner.org_id, a.get("document_id"))
    reason = str(a.get("reason") or "Owner 지시 — Hermes 거래처 연결·등록")
    register_new = allow_new and a.get("register_new", True) is not False
    done, need, errors = [], [], []
    ids = list(dict.fromkeys(ids))
    for cid in ids:
        try:
            done.append(_link_one(db, owner, cid, by_cand.get(str(cid), {}), register_new=register_new, approve=a.get("approve", True) is not False, reason=reason))
            db.commit()
        except Need as e:
            db.rollback()
            raw, norm = _fields(db, cid)
            need.append({"candidate_id": str(cid), "need": e.code, "message": e.message, "hospital": norm.get("hospital") or raw.get("hospital"),
                         "model": norm.get("model") or raw.get("model"), "visit_date": norm.get("visit_date") or raw.get("visit_date"),
                         "similar": e.choices} | _where(db, db.get(RecordCandidate, cid)))
        except svc.CandidateError as e:
            db.rollback()
            errors.append({"candidate_id": str(cid), "code": e.code, "message": e.message})
    out = {"targets": len(ids), "linked": len(done), "approved": sum("approved" in x for x in done),
           "customers_registered": [x["registered_customer"] for x in done if x.get("registered_customer")],
           "items": done, "need_decision": need, "errors": errors}
    if a.get("include_approved") or a.get("all_pending") or by_rep:
        out["approved_reports"] = link_reports(db, owner, reason, by_rep)
    if need or any("not_approved" in x for x in done) or (out.get("approved_reports") or {}).get("need_device"):
        out["next"] = ("남은 건을 '불가'로 끝내지 말 것: 원본을 view_page 로 보고 need_decision 은 items[{candidate_id, customer_id | new_customer_name(+confirm_new), "
                       "region?, visit_date?, model?}], 장비 미정 리포트는 items[{report:'SR-0001', device_id}] 로 정해 link_pending_sr 을 다시 호출. "
                       "장비가 등록돼 있지 않고 원문에 S/N 이 있으면 site_api /api/master-changes 로 장비를 등록한 뒤 연결. "
                       "원본으로도 읽을 수 없는 건만 show_to_owner 로 그 쪽을 띄워 묻는다.")
    return out
