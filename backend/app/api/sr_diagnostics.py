"""SR 진단(관리자 읽기 전용): 업로드한 서비스 리포트 원본 → 검수 후보가 왜 그 건수가 되었는지, 왜 '보완 필요'인지.

- 조회만 한다(쓰기·재식별·재검증 없음). 저장된 후보·검증 결과(ValidationCase/FailureItem)·식별 결과만 읽는다.
- 조직 범위(관리자 본인 조직)만. OCR 원문은 반환하지 않고 필드 값은 짧게 자른 조각만 보인다.
- 한 원본에서 후보가 2건 이상 나오는 경로(코드 기준):
  PAGE_SPLIT          모든 쪽에 SR 머리글 → 쪽마다 후보(candidates.create_from_pages)
  TRANSCRIPT_PAGES    전산화본(PPT) 가져오기 → 쪽(슬라이드)마다 후보(sr_transcript)
  WHOLE_AND_PAGES     다쪽 원본이 '문서 전체' 계보와 '쪽' 계보를 동시에 가짐(OCR 전체 처리 후 전산화본 쪽별 가져오기 등)
  NEW_LINEAGE_AFTER_REJECT 반려만 남은 계보 이후 재처리 → 새 계보(candidates._document_lineage)
  MULTI_LIVE_VERSIONS 같은 계보에 대기 외 버전이 함께 보임(승인 후 재처리 등)
  SAME_PAGE_MULTI_LINEAGE 같은 원본 쪽에 살아 있는 계보가 2개 이상
  TABLE_ROWS          Excel/표 원본 → 행마다 후보
- 다른 원본 간 같은 장(재스캔·이미지/PDF 이중 업로드 등)으로 보이는 후보는 cross_document 로 묶어 보인다(해시가 달라 업로드 중복 차단을 통과).
"""
from collections import Counter, defaultdict
from datetime import date, datetime, time, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import candidates as svc
from ..datatypes import FIELD_SPECS
from ..db import get_db
from ..ingest.extract import norm_key
from ..models import Customer, Device, Document, ExtractedField, FailureItem, ImportBatch, RecordCandidate, ValidationCase, User
from ..security import require_admin
from ..validation.rules import CHAT_REQUIRED, DOC_REQUIRED
from .common import err, jsonable, parse_uuid

router = APIRouter(prefix="/api/admin", tags=["sr-diagnostics"])

SNIP = 40
SNIP_FIELDS = ("visit_date", "hospital", "model", "serial")
TABLE_SOURCES = ("EXCEL", "PDF_TABLE")
REASON_KO = {
    "PAGE_SPLIT": "다쪽 원본 쪽 분할(모든 쪽에 SR 머리글)",
    "TRANSCRIPT_PAGES": "전산화본(PPT) 가져오기 — 쪽마다 후보",
    "WHOLE_AND_PAGES": "문서 전체 후보와 쪽별 후보가 함께 존재",
    "NEW_LINEAGE_AFTER_REJECT": "반려 후 재처리로 새 계보 생성",
    "MULTI_LIVE_VERSIONS": "같은 계보의 여러 버전이 함께 보임(승인 후 재처리 등)",
    "SAME_PAGE_MULTI_LINEAGE": "같은 쪽에 살아 있는 계보 2개 이상",
    "TABLE_ROWS": "표/Excel 원본 — 행마다 후보",
}
CODE_KO = {
    "EXT-01": "필수 항목 누락", "EXT-02": "방문일 날짜 해석 불가", "EXT-03": "QC/Cal 행 필수 값 누락", "EXT-04": "알 수 없는 QC 항목명",
    "ENT-01": "거래처 미식별/모호", "ENT-02": "장비 미식별(일련번호 없음·미등록)", "ENT-03": "일련번호가 다른 거래처 장비",
    "ENT-04": "모델·일련번호 등록 모델 불일치", "ENT-05": "유사도 매칭 — 관리자 확인 필요", "ENT-06": "거래처 지역 불일치",
    "ENT-07": "기준 데이터 승인 대기", "SRC-01": "출처 위치 없음/원문 미확인 수정값", "HAL-01": "원문에 없는 값", "NUM-01": "QC 수치 원본 불일치",
    "NUM-02": "단위 비정상", "CON-01": "확정 원인·결과 모순", "CON-02": "본문·QC 표 수치 모순", "CON-04": "미래 방문일", "DUP-01": "동일 정본 존재",
}
FIELD_KO = {f: lbl for f, lbl, _ in FIELD_SPECS["SERVICE_REPORT"]}


def _snip(v):
    if v in (None, ""):
        return None
    s = " ".join(str(v).split())
    return s if len(s) <= SNIP else s[:SNIP] + "…"


def _required(c: RecordCandidate) -> list[str]:
    if c.source_type == "CHAT":
        return CHAT_REQUIRED
    if c.source_type in TABLE_SOURCES:
        return [f for f, _, r in FIELD_SPECS["SERVICE_REPORT"] if r]
    return DOC_REQUIRED


def _page_key(doc: Document | None, c: RecordCandidate):
    if c.source_type in TABLE_SOURCES:
        return ("row", c.sheet_name, c.row_no)
    return ("page", svc._norm_page(doc, svc._cand_page(c)) if doc else None)


def _origin(c: RecordCandidate) -> str:
    if c.source_type in TABLE_SOURCES:
        return "TABLE"
    if c.source_type == "CHAT":
        return "CHAT"
    return svc.processing_origin(c)


def _is_discarded(c: RecordCandidate) -> bool:
    return c.status == "REJECTED" and (c.change_reason or "").startswith(svc.DISCARD_MARK)


def _doc_reasons(doc: Document, cands: list[RecordCandidate]) -> list[str]:
    """보이는 후보(SUPERSEDED·삭제 제외)가 2건 이상인 원본의 원인(코드 기준 분류)."""
    reasons: list[str] = []
    if any(c.source_type in TABLE_SOURCES for c in cands):
        reasons.append("TABLE_ROWS")
    by_lineage = defaultdict(list)
    for c in cands:
        by_lineage[c.lineage_id].append(c)
    multi_page = (doc.page_count or 1) > 1
    pages_of = {lid: {_page_key(doc, c) for c in cs} for lid, cs in by_lineage.items()}
    ocr_page_lineages = [lid for lid, cs in by_lineage.items()
                         if any(c.source_type == "DOCUMENT" and svc._cand_page(c) is not None and _origin(c) == "OCR" for c in cs)]
    if len(ocr_page_lineages) >= 2:
        reasons.append("PAGE_SPLIT")
    if any(_origin(c) == "TRANSCRIPT_PPT" for c in cands) and len(by_lineage) >= 2:
        reasons.append("TRANSCRIPT_PAGES")
    if multi_page:
        whole = any(c.source_type == "DOCUMENT" and svc._cand_page(c) is None for c in cands)
        paged = any(c.source_type == "DOCUMENT" and svc._cand_page(c) is not None for c in cands)
        if whole and paged:
            reasons.append("WHOLE_AND_PAGES")
    lineages_per_page = defaultdict(list)
    for lid, keys in pages_of.items():
        for k in keys:
            if k[0] == "page":
                lineages_per_page[k].append(lid)
    for k, lids in lineages_per_page.items():
        if len(lids) < 2:
            continue
        statuses = [{c.status for c in by_lineage[lid]} for lid in lids]
        if any(s == {"REJECTED"} for s in statuses):
            if "NEW_LINEAGE_AFTER_REJECT" not in reasons:
                reasons.append("NEW_LINEAGE_AFTER_REJECT")
        elif "SAME_PAGE_MULTI_LINEAGE" not in reasons:
            reasons.append("SAME_PAGE_MULTI_LINEAGE")
    if any(len(cs) >= 2 for cs in by_lineage.values()):
        reasons.append("MULTI_LIVE_VERSIONS")
    return reasons


def _day(v: str | None, end: bool):
    if not v:
        return None
    try:
        d = date.fromisoformat(v)
    except ValueError:
        raise err(422, "INVALID_DATE", f"날짜 형식 오류: {v} (YYYY-MM-DD)")
    return datetime.combine(d, time.max if end else time.min, tzinfo=timezone.utc)


@router.get("/sr-diagnostics")
def sr_diagnostics(status: str | None = Query(None, description="후보 상태(쉼표 구분) — 표에만 적용"),
                   date_from: str | None = None, date_to: str | None = None, batch_id: str | None = None,
                   include_superseded: bool = False, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    org = user.org_id
    t0, t1 = _day(date_from, False), _day(date_to, True)
    dq = select(Document).where(Document.org_id == org, Document.data_type == "SERVICE_REPORT")
    if batch_id:
        dq = dq.where(Document.batch_id == parse_uuid(batch_id, "배치"))
    if t0:
        dq = dq.where(Document.created_at >= t0)
    if t1:
        dq = dq.where(Document.created_at <= t1)
    docs = {d.document_id: d for d in db.scalars(dq.order_by(Document.created_at, Document.doc_no))}

    cq = select(RecordCandidate).where(RecordCandidate.org_id == org, RecordCandidate.record_type == "SERVICE_REPORT")
    all_cands = [c for c in db.scalars(cq.order_by(RecordCandidate.created_at))
                 if (c.document_id in docs) or (c.document_id is None and not batch_id
                                                and (not t0 or c.created_at >= t0) and (not t1 or c.created_at <= t1))]
    # 다른 유형으로 올린 원본에서 SR 후보가 나온 경우(예: 표 원본)도 원본을 함께 보인다
    extra_doc_ids = {c.document_id for c in all_cands if c.document_id and c.document_id not in docs}
    for d in db.scalars(select(Document).where(Document.document_id.in_(extra_doc_ids))) if extra_doc_ids else []:
        docs[d.document_id] = d

    ids = [c.candidate_id for c in all_cands]
    fields = defaultdict(dict)
    cases: dict = {}
    items = defaultdict(list)
    if ids:
        for f in db.scalars(select(ExtractedField).where(ExtractedField.candidate_id.in_(ids))):
            fields[f.candidate_id][f.field_name] = f
        for vc in db.scalars(select(ValidationCase).where(ValidationCase.candidate_id.in_(ids)).order_by(ValidationCase.case_no)):
            cases[vc.candidate_id] = vc  # 마지막(최신) 검증
        case_ids = [vc.case_id for vc in cases.values()]
        if case_ids:
            for it in db.scalars(select(FailureItem).where(FailureItem.case_id.in_(case_ids))):
                items[it.case_id].append(it)
    cust_ids = {c.customer_id for c in all_cands if c.customer_id}
    dev_ids = {c.device_id for c in all_cands if c.device_id}
    custs = {c.customer_id: c for c in db.scalars(select(Customer).where(Customer.customer_id.in_(cust_ids)))} if cust_ids else {}
    devs = {d.device_id: d for d in db.scalars(select(Device).where(Device.device_id.in_(dev_ids)))} if dev_ids else {}
    batch_ids = {d.batch_id for d in docs.values()}
    batches = {b.batch_id: b for b in db.scalars(select(ImportBatch).where(ImportBatch.batch_id.in_(batch_ids)))} if batch_ids else {}

    def visible(c):
        return (include_superseded or c.status != "SUPERSEDED") and not _is_discarded(c)

    def cand_out(c: RecordCandidate) -> dict:
        fl = fields.get(c.candidate_id, {})
        missing = [n for n in _required(c) if not ((fl.get(n) and (fl[n].normalized_value or fl[n].raw_value)))]
        unparsed = []
        vd = fl.get("visit_date")
        if vd is not None and vd.raw_value and not vd.normalized_value:
            unparsed.append("visit_date")
        ident = c.identification or {}
        ci, di = ident.get("customer") or {}, ident.get("device") or {}
        vc = cases.get(c.candidate_id)
        its = sorted(items.get(vc.case_id, []) if vc else [], key=lambda i: ({"CRITICAL": 0, "MAJOR": 1, "MINOR": 2}.get(i.severity, 3), i.code))
        cust = custs.get(c.customer_id)
        dev = devs.get(c.device_id)
        return {
            "candidate_id": str(c.candidate_id), "lineage_id": str(c.lineage_id), "version": c.version, "status": c.status,
            "source_type": c.source_type, "origin": _origin(c), "page_no": svc._cand_page(c),
            "sheet_name": c.sheet_name, "row_no": c.row_no, "created_at": jsonable(c.created_at),
            "split_review": ident.get("split_review"), "change_reason": _snip(c.change_reason),
            "missing_fields": missing, "unparsed_fields": unparsed,
            "values": {n: _snip((fl.get(n).normalized_value or fl.get(n).raw_value) if fl.get(n) else None) for n in SNIP_FIELDS},
            "customer": {"identified": bool(c.customer_id), "status": ci.get("status"), "method": ci.get("method"),
                         "pending_master": bool(ci.get("pending_master")), "confirmed": bool(ident.get("customer_confirmed")),
                         "name": cust.canonical_name if cust else None, "region": cust.region if cust else None},
            "device": {"identified": bool(c.device_id), "status": di.get("status"), "method": di.get("method"), "reason": di.get("reason"),
                       "pending_master": bool(di.get("pending_master")), "conflict": di.get("conflict"),
                       "model": dev.model if dev else None, "serial_no": dev.serial_no if dev else None},
            "validation": {"case_code": f"VF-{vc.case_no:03d}", "outcome": vc.outcome, "candidate_version": vc.candidate_version,
                           "stale": vc.candidate_version != c.version} if vc else None,
            "findings": [{"code": i.code, "severity": i.severity, "target": i.target, "message": i.message, "page_no": i.page_no} for i in its],
            "review_url": f"/review/{c.candidate_id}",
        }

    # ---- 요약(상태 필터와 무관하게 기간·배치 범위 전체)
    vis = [c for c in all_cands if visible(c)]
    by_doc = defaultdict(list)
    for c in vis:
        by_doc[c.document_id].append(c)
    status_counts = Counter(c.status for c in vis)
    per_doc = Counter(len(by_doc.get(did, [])) for did in docs)
    reasons_hist, codes_hist, missing_hist = Counter(), Counter(), Counter()
    no_reason = 0
    for c in vis:
        if c.status != "NEEDS_INPUT":
            continue
        vc = cases.get(c.candidate_id)
        blocking = [i for i in (items.get(vc.case_id, []) if vc else []) if i.severity in ("MAJOR", "CRITICAL")]
        if not blocking:
            no_reason += 1
        for i in {(i.code, i.target if i.code == "EXT-01" else None) for i in blocking}:
            codes_hist[i] += 1
        for n in cand_out(c)["missing_fields"]:
            missing_hist[n] += 1
    multi_docs = []
    doc_reasons = {}
    for did, cs in by_doc.items():
        if did is None or len(cs) < 2:
            continue
        rs = _doc_reasons(docs[did], cs)
        doc_reasons[did] = rs
        reasons_hist.update(rs)
        d = docs[did]
        multi_docs.append({"document_id": str(did), "code": f"DOC-{d.doc_no:04d}", "filename": d.filename, "page_count": d.page_count,
                           "candidates": len(cs), "lineages": len({c.lineage_id for c in cs}), "reasons": rs})
    # ---- 다른 원본 간 같은 장 의심(재스캔·이중 업로드): 같은 병원명+방문일 또는 같은 파일명
    groups = defaultdict(set)
    for c in vis:
        if c.document_id is None:
            continue
        fl = fields.get(c.candidate_id, {})
        h = fl.get("hospital")
        v = fl.get("visit_date")
        hv = norm_key((h.normalized_value or h.raw_value) if h else "")
        vv = (v.normalized_value or v.raw_value) if v else None
        if hv and vv:
            groups[("CONTENT", hv, norm_key(vv))].add(c.document_id)
    fname = defaultdict(set)
    for did, d in docs.items():
        fname[norm_key(d.filename.rsplit(".", 1)[0])].add(did)
    cross = []
    for k, dids in list(groups.items()) + [(("FILENAME", n), s) for n, s in fname.items()]:
        if len(dids) >= 2:
            cross.append({"kind": k[0], "documents": [{"document_id": str(i), "code": f"DOC-{docs[i].doc_no:04d}", "filename": docs[i].filename}
                                                      for i in sorted(dids, key=lambda x: docs[x].doc_no)]})

    summary = {
        "documents": len(docs), "pages": sum(d.page_count or 0 for d in docs.values()),
        "document_status": dict(Counter(d.status for d in docs.values())),
        "candidates": len(vis), "candidates_without_document": len(by_doc.get(None, [])),
        "candidate_status": dict(status_counts),
        "candidates_by_origin": dict(Counter(_origin(c) for c in vis)),
        "candidates_per_document": {str(k): v for k, v in sorted(per_doc.items())},
        "superseded_hidden": 0 if include_superseded else sum(1 for c in all_cands if c.status == "SUPERSEDED"),
        "discarded_hidden": sum(1 for c in all_cands if _is_discarded(c)),
        "needs_input_reasons": [{"code": code, "field": (t or "").removeprefix("field:") or None,
                                 "label": CODE_KO.get(code, code) + (f": {FIELD_KO.get((t or '').removeprefix('field:'), t)}" if t else ""), "count": n}
                                for (code, t), n in codes_hist.most_common()],
        "needs_input_without_blocking_item": no_reason,
        "needs_input_missing_fields": [{"field": f, "label": FIELD_KO.get(f, f), "count": n} for f, n in missing_hist.most_common()],
        "multi_candidate_documents": multi_docs,
        "multi_candidate_reasons": [{"reason": r, "label": REASON_KO[r], "documents": n} for r, n in reasons_hist.most_common()],
        "cross_document_suspects": cross,
    }

    # ---- 원본별 표(상태 필터 적용)
    want = set(status.split(",")) if status else None
    out_docs = []
    for did, d in docs.items():
        cs = [c for c in by_doc.get(did, [])]
        shown = [c for c in cs if not want or c.status in want]
        if want and not shown:
            continue
        b = batches.get(d.batch_id)
        out_docs.append({"document_id": str(did), "code": f"DOC-{d.doc_no:04d}", "filename": d.filename, "uploaded_at": jsonable(d.created_at),
                         "page_count": d.page_count, "status": d.status, "data_type": d.data_type, "mime": d.mime,
                         "last_error": _snip(d.last_error), "batch": {"batch_id": str(d.batch_id), "code": f"B-{b.batch_no:03d}" if b else None,
                                                                         "name": b.name if b else None},
                         "candidate_count": len(cs), "lineage_count": len({c.lineage_id for c in cs}),
                         "multi_reasons": doc_reasons.get(did, []),
                         "candidates": [cand_out(c) for c in sorted(shown, key=lambda c: ((svc._cand_page(c) or 0), c.row_no or 0, c.version))]})
    loose = [c for c in by_doc.get(None, []) if not want or c.status in want]
    return {"summary": summary, "documents": out_docs, "candidates_without_document": [cand_out(c) for c in loose],
            "filters": {"status": status, "date_from": date_from, "date_to": date_to, "batch_id": batch_id, "include_superseded": include_superseded},
            "reason_labels": REASON_KO, "read_only": True}


# ------------------------------------------------------------------ 보완 필요 SR 거래처 후보(Owner 2026-12-14 "남은 12건 거래처 후보 목록 정리")
@router.get("/sr/customer-suggestions")
def customer_suggestions(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """거래처 미정 SR 후보(각 계보 최신)마다 원문 병원명·모델·방문일과 거래처 후보 상위 5곳(점수·장비 수·모델 일치).
    추정만 보여 주며 연결은 사람이 고른다(거래처 자동 생성 없음)."""
    import difflib
    import re as _re
    from sqlalchemy import func as _f
    from ..candidates import fields_of, lenient
    from ..identify import devices_for, find_customer_mentions
    from ..ingest.extract import norm_key
    from ..models import Customer, CustomerAlias, Document, RecordCandidate
    from ..names import display_forms

    latest = select(RecordCandidate).where(
        RecordCandidate.org_id == admin.org_id, RecordCandidate.record_type == "SERVICE_REPORT",
        RecordCandidate.status.in_(("NEEDS_INPUT", "VERIFIED", "FAILED")), RecordCandidate.customer_id.is_(None))
    cands = [c for c in db.scalars(latest.order_by(RecordCandidate.created_at))
             if not db.scalar(select(_f.count()).select_from(RecordCandidate).where(RecordCandidate.lineage_id == c.lineage_id,
                                                                                    RecordCandidate.version > c.version))]
    custs = list(db.scalars(select(Customer).where(Customer.org_id == admin.org_id, Customer.active.is_(True))))
    keys: dict = {}
    for c in custs:
        for f in [c.canonical_name, *display_forms(c.canonical_name)]:
            keys.setdefault(norm_key(f), set()).add(c.customer_id)
    for a in db.scalars(select(CustomerAlias).where(CustomerAlias.org_id == admin.org_id)):
        keys.setdefault(a.normalized, set()).add(a.customer_id)
    by_id = {c.customer_id: c for c in custs}
    mk = lambda v: _re.sub(r"[^0-9A-Z가-힣]", "", (v or "").upper())   # noqa: E731
    items = []
    for c in cands:
        fs = {f.field_name: f for f in fields_of(db, c.candidate_id)}
        val = lambda k: (fs[k].normalized_value or fs[k].raw_value) if k in fs else None   # noqa: E731
        hosp, model = val("hospital"), val("model")
        q = norm_key(lenient(hosp) or "")
        score: dict = {}
        if q:
            for k, ids in keys.items():
                if not k:
                    continue
                r = difflib.SequenceMatcher(None, q, k).ratio()
                if q in k or k in q:
                    r = max(r, 0.85)
                if r >= 0.5:
                    for i in ids:
                        score[i] = max(score.get(i, 0), r)
            for m in find_customer_mentions(db, admin.org_id, lenient(hosp) or ""):
                for cu in m["customers"]:
                    score[cu.customer_id] = max(score.get(cu.customer_id, 0), 0.9)
        top = sorted(score.items(), key=lambda x: -x[1])[:5]
        sugg = []
        for cid, sc in top:
            devs = devices_for(db, cid)
            sugg.append({"customer_id": str(cid), "name": by_id[cid].canonical_name if cid in by_id else "?", "region": by_id[cid].region if cid in by_id else "",
                         "score": round(sc, 2), "devices": len(devs),
                         "model_match": bool(mk(lenient(model)) and any(mk(d.model) == mk(lenient(model)) for d in devs))})
        doc = db.get(Document, c.document_id) if c.document_id else None
        items.append({"candidate_id": str(c.candidate_id), "status": c.status, "source": c.source_type,
                      "document": f"DOC-{doc.doc_no:04d}" if doc else None, "page": (c.identification or {}).get("source_page"),
                      "hospital_raw": fs["hospital"].raw_value if "hospital" in fs else None, "hospital": hosp, "model": model,
                      "visit_date": val("visit_date"), "suggestions": sugg})
    return {"items": items, "count": len(items)}
