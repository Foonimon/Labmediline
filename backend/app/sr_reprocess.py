"""서비스리포트 OCR 재분석(관리자 실행, Owner 2026-12-08).

이미 업로드된 SR 원본(운영 볼륨)을 서버 안에서 강화 OCR 로 다시 판독하고 같은 계보의 새 후보 버전을 만든 뒤,
기본 검증을 통과(VERIFIED)했고 아직 사내 DB 기록이 없는 후보는 기존 직접 등록 경로(direct_records.register)로 바로 등록한다.

원칙
- 외부 AI/서비스 호출 없음(로컬 poppler·tesseract·Pillow). 값을 만들지 않는다 — 누락 필드는 NEEDS_INPUT 으로 남아 사람이 보완.
- 같은 원본·같은 쪽의 재판독 = 같은 계보의 새 버전(새 계보·두 번째 정본 없음, R2).
- 이미 정본(승인·등록 리포트)이 있는 계보의 새 버전은 검토 대기로만 남긴다 — 정본을 조용히 덮어쓰지 않는다.
- 쪽 OCR 은 기존 판독보다 나을 때만(SR 필드 인식 수·평균 신뢰도) 교체하고, 이전 판독 원문은 업무 checkpoint 와 이전 view 이미지로 보존.
- 영속 업무 큐(work_jobs, kind=SR_REPROCESS)로 실행: 쪽별 OCR 결과를 checkpoint 에 저장(재시도 시 재사용),
  후보 생성·등록·완료 표시는 한 트랜잭션 → 장애 후 재시도해도 버전·등록이 중복되지 않는다.
"""
import shutil
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from . import candidates as cands
from . import jobs
from .audit import audit
from .config import get_settings
from .ingest import ocr, storage
from .ingest.extract import extract, is_sr_header_page
from .models import Document, Page, RecordCandidate, RecordRegistration, ServiceReport, User, WorkJob

KIND = "SR_REPROCESS"
OCR_MIMES = ("application/pdf", "image/png", "image/jpeg", "image/tiff")
BUSY = ("QUEUED", "PROCESSING")
FILTERS = ("NEEDS_INPUT", "FAILED", "VERIFIED", "ALL")


class ReprocessError(Exception):
    pass


# ------------------------------------------------------------------ 대상 선택·실행 요청
def _latest_live(db: Session, doc_id) -> list[RecordCandidate]:
    """문서의 계보별 최신(반려·이전 버전 제외) SR 후보."""
    rows = db.scalars(select(RecordCandidate).where(RecordCandidate.document_id == doc_id, RecordCandidate.record_type == "SERVICE_REPORT",
                                                    RecordCandidate.source_type == "DOCUMENT").order_by(RecordCandidate.version.desc())).all()
    out: dict = {}
    for c in rows:
        out.setdefault(c.lineage_id, c)
    return [c for c in out.values() if c.status not in ("REJECTED", "SUPERSEDED")]


def select_documents(db: Session, org_id, document_ids=None, status_filter: str = "NEEDS_INPUT") -> list[Document]:
    q = select(Document).where(Document.org_id == org_id, Document.data_type == "SERVICE_REPORT", Document.mime.in_(OCR_MIMES),
                               Document.status.not_in(BUSY))
    if document_ids is not None:
        return list(db.scalars(q.where(Document.document_id.in_(document_ids)).order_by(Document.doc_no)))
    docs = list(db.scalars(q.order_by(Document.doc_no)))
    if status_filter == "ALL":
        return docs
    return [d for d in docs if any(c.status == status_filter for c in _latest_live(db, d.document_id))
            or (status_filter == "FAILED" and d.status == "FAILED")]


def start(db: Session, user: User, document_ids=None, status_filter: str = "NEEDS_INPUT") -> dict:
    """선택 문서마다 SR_REPROCESS 업무 1건(멱등 키 = 문서 + 실행 번호). 이미 대기·실행 중인 문서는 건너뛴다. 커밋은 호출자."""
    if status_filter not in FILTERS:
        raise ReprocessError(f"status_filter 는 {', '.join(FILTERS)} 중 하나")
    docs = select_documents(db, user.org_id, document_ids, status_filter)
    run_id = uuid.uuid4().hex[:12]
    active = set(db.scalars(select(WorkJob.ref_id).where(WorkJob.org_id == user.org_id, WorkJob.kind == KIND,
                                                         WorkJob.status.in_(("QUEUED", "RUNNING")))))
    queued, skipped = [], []
    for d in docs:
        if d.document_id in active:
            skipped.append(str(d.document_id))
            continue
        j = jobs.enqueue(db, org_id=user.org_id, kind=KIND, ref_id=d.document_id, key=f"sr-reprocess:{d.document_id}:{run_id}",
                         user_id=user.user_id, timeout_seconds=get_settings().sr_reprocess_job_timeout_seconds)
        j.checkpoint = {"steps_done": [], "run_id": run_id, "filename": d.filename}
        queued.append(str(d.document_id))
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="sr.reprocess.start", target_type="org", target_id=user.org_id,
          detail={"run_id": run_id, "status_filter": status_filter, "explicit": document_ids is not None, "queued": len(queued),
                  "skipped_active": len(skipped)})
    db.flush()
    return {"run_id": run_id, "queued": len(queued), "skipped_active": len(skipped), "document_ids": queued}


def status(db: Session, org_id, run_id: str | None = None) -> dict:
    q = select(WorkJob).where(WorkJob.org_id == org_id, WorkJob.kind == KIND)
    if not run_id:
        last = db.scalar(q.order_by(WorkJob.job_no.desc()).limit(1))
        if last is None:
            return {"run_id": None, "jobs": 0, "items": [], "state": "IDLE", "counts": {}}
        run_id = (last.checkpoint or {}).get("run_id")
    rows = list(db.scalars(q.where(WorkJob.checkpoint["run_id"].astext == run_id).order_by(WorkJob.job_no)))
    counts = {"queued": 0, "processing": 0, "done": 0, "failed": 0, "registered": 0, "needs_input": 0, "verified_not_registered": 0,
              "revision_review": 0, "validation_failed": 0, "pages_improved": 0, "unchanged": 0}
    items = []
    for j in rows:
        st = {"QUEUED": "queued", "RUNNING": "processing", "SUCCEEDED": "done"}.get(j.status, "failed")
        counts[st] += 1
        res = (j.checkpoint or {}).get("result") or {}
        for k in ("registered", "needs_input", "verified_not_registered", "revision_review", "validation_failed", "pages_improved"):
            counts[k] += res.get(k, 0)
        if res and not res.get("pages_improved"):
            counts["unchanged"] += 1
        items.append({"job_id": str(j.job_id), "document_id": str(j.ref_id), "filename": (j.checkpoint or {}).get("filename"),
                      "status": j.status, "attempts": j.attempts, "error": (j.last_error or "")[:300] or None, "result": res or None,
                      "finished_at": j.finished_at.isoformat() if j.finished_at else None})
    state = "RUNNING" if counts["queued"] or counts["processing"] else "DONE"
    return {"run_id": run_id, "jobs": len(rows), "state": state, "counts": counts, "items": items}


# ------------------------------------------------------------------ 업무 실행
def _beat(db: Session):
    def beat():
        jobs.renew(db)
        db.commit()
    return beat


def _ocr_pages(db: Session, j: WorkJob, doc: Document, pages: list[Page]) -> dict:
    """쪽별 강화 OCR(checkpoint 재사용). 반환 {page_no: dict}."""
    path = storage.original_path(doc.storage_key)
    workdir = storage.derived_dir(str(doc.document_id)) / "reprocess"
    workdir.mkdir(parents=True, exist_ok=True)
    out = {}
    for p in pages:
        step = f"page:{p.page_no}"
        cached = jobs.checkpoint_data(db, step)
        if cached is not None:
            out[p.page_no] = cached
            continue
        if p.text_source in ("TEXT_LAYER", "TRANSCRIPT"):  # 텍스트 레이어·전산화본 쪽은 OCR 대상이 아님
            data = {"skip": p.text_source}
        else:
            r = ocr.process_page_enhanced(path, doc.mime, p.page_no, workdir, heartbeat=_beat(db))
            new_score = ocr.score_text(r.text, r.words, r.confidence)
            old_score = ocr.score_text(p.ocr_text or "", p.words, float(p.confidence) if p.confidence is not None else None) \
                if p.status == "DONE" else (0, 0, 0.0)
            better = bool(r.text.strip()) and tuple(new_score) > tuple(old_score)
            data = {"better": better, "old_score": list(old_score), "new_score": list(new_score), "engine": r.engine,
                    "engine_version": r.engine_version, "confidence": r.confidence, "width": r.width, "height": r.height,
                    "rotation": r.rotation, "text": r.text if better else None, "words": r.words if better else None,
                    "view": r.view_image.name if r.view_image else None}
        jobs.checkpoint(db, step, data)
        db.commit()
        out[p.page_no] = data
    return out


def _apply_page(db: Session, j: WorkJob, doc: Document, p: Page, data: dict) -> None:
    """나은 판독만 쪽에 반영. 이전 판독 원문·엔진은 checkpoint(previous)·이전 view 이미지로 보존."""
    prev = {"ocr_text": p.ocr_text, "ocr_engine": p.ocr_engine, "confidence": str(p.confidence) if p.confidence is not None else None,
            "width": p.width, "height": p.height, "status": p.status}
    cp = dict(j.checkpoint or {})
    cp.setdefault("previous_pages", {})[str(p.page_no)] = prev
    j.checkpoint = cp
    flag_modified(j, "checkpoint")
    ddir = storage.derived_dir(str(doc.document_id))
    run = cp.get("run_id") or "run"
    old_view = ddir / f"view-{p.page_no}.png"
    keep = ddir / "reprocess" / f"prev-view-{p.page_no}-{run}.png"
    if old_view.exists() and not keep.exists():  # 재시도에서도 최초(이전 판독) 이미지만 보존
        shutil.copyfile(old_view, keep)
    if data.get("view") and (ddir / "reprocess" / data["view"]).exists():
        shutil.copyfile(ddir / "reprocess" / data["view"], old_view)
    p.status, p.text_source, p.ocr_text, p.words = "DONE", "OCR", data["text"], data["words"]
    p.width, p.height, p.rotation = data["width"], data["height"], int(round((data["rotation"] or 0) * 10))
    p.ocr_engine, p.engine_version = data["engine"][:100], (data["engine_version"] or "")[:100]
    p.confidence = round(data["confidence"], 2) if data.get("confidence") is not None else None
    p.error, p.processed_at = None, datetime.now(timezone.utc)


def _new_versions(db: Session, doc: Document, pages: list[Page], changed: list[int]) -> int:
    """바뀐 쪽만 같은 계보의 새 버전. 쪽 분할된 문서는 쪽 단위, 아니면 문서 전체(create_from_pages 규칙 그대로)."""
    live = [c for c in cands._doc_candidates(db, doc) if c.status != "REJECTED"]
    if any(cands._cand_page(c) is not None for c in live):
        n = 0
        for p in pages:
            if p.page_no in changed:
                review = None if is_sr_header_page(p.ocr_text) else "HEADER_MISSING_ON_REPROCESS"
                cands.create_from_extraction(db, doc, extract([(p.page_no, p.ocr_text, p.words)]), source_page=p.page_no, split_review=review)
                n += 1
        return n
    return cands.create_from_pages(db, doc, [(p.page_no, p.ocr_text, p.words) for p in pages])["candidates"]


def _register_verified(db: Session, doc: Document, admin: User) -> dict:
    """VERIFIED 이고 계보에 정본이 없는 후보 → 기존 직접 등록 경로(관리자 실행자). 정본이 있는 계보의 새 버전은 검토 대기."""
    from . import direct_records

    res = {"registered": 0, "needs_input": 0, "verified_not_registered": 0, "revision_review": 0, "validation_failed": 0, "codes": []}
    db.flush()
    for c in _latest_live(db, doc.document_id):
        if c.status == "NEEDS_INPUT":
            res["needs_input"] += 1
            continue
        if c.status == "FAILED":
            res["validation_failed"] += 1
            continue
        if c.status != "VERIFIED":
            continue  # APPROVED/REGISTERED = 이미 정본
        lineage = select(RecordCandidate.candidate_id).where(RecordCandidate.lineage_id == c.lineage_id)
        if db.scalar(select(ServiceReport.report_id).where(ServiceReport.candidate_id.in_(lineage)).limit(1)) or \
                db.scalar(select(RecordRegistration.candidate_id).where(RecordRegistration.candidate_id.in_(lineage)).limit(1)):
            res["revision_review"] += 1  # 정본 개정은 원본 비교 검수에서만
            continue
        try:
            with db.begin_nested():
                direct_records.register(db, admin, c.candidate_id, c.version, org_admin=True)
            res["registered"] += 1
        except cands.CandidateError as e:
            res["verified_not_registered"] += 1
            res["codes"].append(e.code)
    return res


def execute(db: Session, j: WorkJob) -> None:
    doc = db.get(Document, j.ref_id)
    admin = db.get(User, j.user_id) if j.user_id else None
    if doc is None or doc.org_id != j.org_id or doc.data_type != "SERVICE_REPORT":
        raise ReprocessError("대상 문서 없음")
    if admin is None or admin.role != "ADMIN" or not admin.active or admin.org_id != j.org_id:
        jobs.complete_in_tx(db, "FAILED", error="ADMIN_REQUIRED")
        db.commit()
        return
    if doc.status in BUSY:
        raise ReprocessError("문서가 업로드 처리 중 — 잠시 후 재시도")
    n = ocr.page_count(storage.original_path(doc.storage_key), doc.mime)
    pages = {p.page_no: p for p in db.scalars(select(Page).where(Page.document_id == doc.document_id))}
    for i in range(1, n + 1):
        if i not in pages:
            pages[i] = Page(document_id=doc.document_id, page_no=i, status="PENDING")
            db.add(pages[i])
    db.flush()
    ordered = [pages[i] for i in sorted(pages)]
    results = _ocr_pages(db, j, doc, ordered)
    # ---- 결과 반영(한 트랜잭션: 쪽 교체 + 새 버전 + 등록 + 완료 표시)
    j = jobs.fenced_job(db)
    doc = db.get(Document, doc.document_id)
    ordered = list(db.scalars(select(Page).where(Page.document_id == doc.document_id).order_by(Page.page_no)))
    changed = []
    for p in ordered:
        data = results.get(p.page_no) or {}
        if data.get("better"):
            _apply_page(db, j, doc, p, data)
            changed.append(p.page_no)
    db.flush()
    cands.lock_document(db, doc.document_id)
    new_versions = 0
    usable = [p for p in ordered if p.status == "DONE" and (p.ocr_text or "").strip()]
    if changed and len(usable) == len(ordered):
        new_versions = _new_versions(db, doc, ordered, changed)
    status_before = doc.status
    if doc.status in ("FAILED", "APPROVED", "REGISTERED", "REJECTED") and any(
            c.status not in ("APPROVED", "REGISTERED") for c in _latest_live(db, doc.document_id)):
        doc.status, doc.last_error = "NEEDS_REVIEW", None  # 새 버전 검토 대기(원래 문서 상태는 결과 document_status_before 에 기록)
    reg = _register_verified(db, doc, admin)
    from .integration import refresh_document_status
    refresh_document_status(db, doc.document_id)
    result = {"pages": len(ordered), "pages_improved": len(changed), "improved_pages": changed, "new_versions": new_versions,
              "document_status_before": status_before,
              "scores": {str(k): {"old": v.get("old_score"), "new": v.get("new_score"), "engine": v.get("engine")} for k, v in results.items() if "new_score" in v},
              **reg}
    cp = dict(j.checkpoint or {})
    cp["result"] = result
    j.checkpoint = cp
    flag_modified(j, "checkpoint")
    audit(db, org_id=doc.org_id, actor_id=admin.user_id, action="sr.reprocess.document", target_type="document", target_id=doc.document_id,
          detail={k: v for k, v in result.items() if k != "scores"} | {"run_id": cp.get("run_id")})
    jobs.complete_in_tx(db)
    jobs.fault("sr_reprocess_before_commit")
    db.commit()
