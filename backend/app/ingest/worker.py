"""수입 worker: QUEUED 문서를 lease 기반으로 점유해 페이지별 OCR → 필드 추출 → 후보 생성.

- FOR UPDATE SKIP LOCKED 로 다중 worker 안전.
- 페이지 단위 체크포인트: 재시작 시 DONE 페이지는 건너뛴다.
- lease 만료된 PROCESSING 문서는 다른 worker 가 회수(재시작 복구).
- 실행: python -m app.ingest.worker [--once]
"""
import os
import signal
import socket
import sys
import time
import traceback
import uuid
from datetime import datetime, timezone

from sqlalchemy import select, text

from .. import candidates, integration
from ..audit import audit
from ..config import get_settings
from ..db import SessionLocal
from ..models import Document, JobLog, Page
from . import ocr, office, storage
from .extract import extract

WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"
_stop = False


def _log(db, doc: Document, event: str, detail: str | None = None):
    db.add(JobLog(document_id=doc.document_id, attempt=doc.attempts, worker=WORKER_ID, event=event, detail=detail))


def claim(db) -> uuid.UUID | None:
    s = get_settings()
    row = db.execute(text(
        """
        UPDATE documents SET status='PROCESSING', locked_by=:w, attempts=attempts+1,
               lease_until=now() + make_interval(secs => :lease), updated_at=now()
        WHERE document_id = (
            SELECT document_id FROM documents
            WHERE status='QUEUED' OR (status='PROCESSING' AND lease_until < now())
            ORDER BY doc_no
            FOR UPDATE SKIP LOCKED LIMIT 1)
        RETURNING document_id
        """), {"w": WORKER_ID, "lease": s.worker_lease_seconds}).first()
    db.commit()
    return row[0] if row else None


def _renew(db, doc: Document):
    s = get_settings()
    db.execute(text("UPDATE documents SET lease_until = now() + make_interval(secs => :l) WHERE document_id=:d AND locked_by=:w"),
               {"l": s.worker_lease_seconds, "d": doc.document_id, "w": WORKER_ID})


def _fail(db, doc: Document, msg: str, retryable: bool):
    s = get_settings()
    doc.last_error = msg[:2000]
    doc.locked_by, doc.lease_until = None, None
    if retryable and doc.attempts < s.worker_max_attempts:
        doc.status = "QUEUED"
        _log(db, doc, "RETRY_SCHEDULED", msg[:500])
    else:
        doc.status = "FAILED"
        _log(db, doc, "FAILED", msg[:500])
        audit(db, org_id=doc.org_id, actor_id=None, action="import.failed", target_type="document", target_id=doc.document_id, status="FAILED",
              detail={"error": msg[:300], "attempts": doc.attempts})
    db.commit()


def _extract_office_pages(db, doc: Document, path) -> list | None:
    """DOCX·HWP: 원문 텍스트를 직접 추출해 '구간'을 pages 로 저장(OCR·이미지 없음). 형식 문제는 재시도 없이 실패 처리하고 None."""
    try:
        res = office.extract(path.read_bytes(), doc.mime)
    except office.OfficeError as e:
        _fail(db, doc, str(e), retryable=False)
        return None
    if not res.blocks:
        _fail(db, doc, "NO_TEXT: 추출된 본문 텍스트가 없습니다(이미지로만 된 문서일 수 있음)", retryable=False)
        return None
    existing = {p.page_no: p for p in db.scalars(select(Page).where(Page.document_id == doc.document_id))}
    now = datetime.now(timezone.utc)
    for i, text_ in enumerate(res.blocks, 1):
        p = existing.get(i)
        if p is None:
            p = Page(document_id=doc.document_id, page_no=i)
            db.add(p)
        p.status, p.text_source, p.ocr_text, p.words = "DONE", res.source, text_, None
        p.width = p.height = p.rotation = p.confidence = None
        p.ocr_engine, p.engine_version, p.error, p.processed_at = "office-extract", office.VERSION, None, now
    for no, p in existing.items():
        if no > len(res.blocks):  # 재처리로 구간 수가 줄면 남는 구간 삭제(후보 필드는 page_no 숫자만 참조)
            db.delete(p)
    doc.page_count = len(res.blocks)
    doc.checkpoint_page = len(res.blocks)
    _log(db, doc, "OFFICE_EXTRACTED", f"format={res.source} {res.stats}")
    db.commit()
    return list(db.scalars(select(Page).where(Page.document_id == doc.document_id).order_by(Page.page_no)))


def _excel_sheet_pages(db, doc: Document, path) -> list | None:
    """엑셀(매뉴얼·파라미터 표): 시트·행 묶음마다 페이지 1개 = 캡처 같은 PNG(view-N.png) + 모든 셀 글자. OCR 없음."""
    from . import sheet_render
    try:
        res = sheet_render.render_workbook(path, doc.mime, doc.filename)
    except Exception as e:  # noqa: BLE001 — 손상·암호화 통합 문서는 재시도해도 같다
        _fail(db, doc, f"INVALID_FILE: Excel 읽기 실패 ({type(e).__name__}: {e})", retryable=False)
        return None
    if not res:
        _fail(db, doc, "NO_TEXT: 내용이 있는 시트가 없습니다", retryable=False)
        return None
    store_sheet_pages(db, doc, res)
    db.commit()
    return list(db.scalars(select(Page).where(Page.document_id == doc.document_id).order_by(Page.page_no)))


def store_sheet_pages(db, doc: Document, res: list) -> None:
    from . import sheet_render
    ddir = storage.derived_dir(str(doc.document_id))
    existing = {p.page_no: p for p in db.scalars(select(Page).where(Page.document_id == doc.document_id))}
    now = datetime.now(timezone.utc)
    for i, sp in enumerate(res, 1):
        (ddir / f"view-{i}.png").write_bytes(sp.png)
        p = existing.get(i)
        if p is None:
            p = Page(document_id=doc.document_id, page_no=i)
            db.add(p)
        p.status, p.text_source, p.ocr_text, p.words = "DONE", "EXCEL_SHEET", sp.text, None
        p.width, p.height, p.rotation, p.confidence = sp.width, sp.height, None, None
        p.ocr_engine, p.engine_version, p.error, p.processed_at = "sheet-office" if sp.exact else "sheet-render", sheet_render.VERSION, None, now
    for no, p in existing.items():
        if no > len(res):
            db.delete(p)
    doc.page_count = doc.checkpoint_page = len(res)
    _log(db, doc, "SHEETS_RENDERED", f"sheets={res[-1].sheet_count} images={len(res)}")
    db.flush()


def share_requested_sheets() -> None:
    """Owner 가 지정한 엑셀 문서(SHEET_IMAGE_DOCS="65,67")를 worker 시작 때 한 번 이미지로 저장·공유한다(이미 끝난 문서는 건너뜀)."""
    from .. import hermes_owner_actions as oa
    from ..models import AuditLog, User
    from . import sheet_render
    s = get_settings()
    nums = [int(x) for x in s.sheet_image_docs.replace(" ", "").split(",") if x.isdigit()]
    if not nums:
        return
    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.email == (s.hermes_owner_email or "").strip().lower(), User.role == "ADMIN", User.active.is_(True)))
        for n in nums if owner else []:
            try:
                key = f"{sheet_render.VERSION}:{n}"
                if db.scalar(select(AuditLog.target_id).where(AuditLog.org_id == owner.org_id, AuditLog.action == "sheet_images.requested", AuditLog.target_id == key).limit(1)):
                    continue
                r = oa.make_sheet_images(db, owner, {"document_code": str(n)})
                audit(db, org_id=owner.org_id, actor_id=owner.user_id, action="sheet_images.requested", target_type="document", target_id=key,
                      status="ERROR" if r.get("error") else "OK", detail={k: r[k] for k in ("error", "status", "images") if k in r})
                db.commit()
                print(f"[worker] sheet images doc={n} images={r.get('images')} status={r.get('status')} error={r.get('error')}", flush=True)
            except Exception as e:  # noqa: BLE001 — 한 문서 실패가 worker 시작을 막지 않게
                db.rollback()
                print(f"[worker] sheet images doc={n} skip — {type(e).__name__}", flush=True)


def _ocr_pages(db, doc: Document, path) -> list | None:
    """PDF·이미지: 쪽별 텍스트 레이어/OCR. 실패하면 _fail 로 처리하고 None."""
    try:
        n = ocr.page_count(path, doc.mime)
    except Exception as e:  # 손상 파일: 재시도해도 동일 → 즉시 실패
        _fail(db, doc, f"INVALID_FILE: {e}", retryable=False)
        return None
    doc.page_count = n
    existing = {p.page_no: p for p in db.scalars(select(Page).where(Page.document_id == doc.document_id))}
    for i in range(1, n + 1):
        if i not in existing:
            p = Page(document_id=doc.document_id, page_no=i, status="PENDING")
            db.add(p)
            existing[i] = p
    db.commit()
    _keep_transcript_text(db, doc, existing)
    workdir = storage.derived_dir(str(doc.document_id))
    failed = []
    for i in range(1, n + 1):
        p = existing[i]
        if p.status == "DONE" and p.text_source != "TRANSCRIPT":
            continue  # 체크포인트: 처리 완료 페이지는 재처리하지 않음(전산화본 텍스트만 있는 쪽은 실제 OCR 필요, S3)
        if _stop:
            raise KeyboardInterrupt
        try:
            r = ocr.process_page(path, doc.mime, i, workdir)
            if not r.text.strip() and r.text_source != "BLANK":  # 실제 빈 페이지(BLANK)만 허용 — 글자가 있는데 못 읽은 쪽은 계속 실패 처리
                raise ocr.OcrError("NO_TEXT: 인식된 텍스트 없음")
            p.status, p.text_source, p.ocr_text, p.words = "DONE", r.text_source, r.text, r.words
            p.width, p.height, p.rotation = r.width, r.height, int(round(r.rotation * 10))
            p.ocr_engine, p.engine_version = r.engine, r.engine_version
            p.confidence = round(r.confidence, 2) if r.confidence is not None else None
            p.error, p.processed_at = None, datetime.now(timezone.utc)
            doc.checkpoint_page = i
            _log(db, doc, "PAGE_DONE", f"page={i} source={r.text_source} conf={p.confidence}")
        except Exception as e:
            p.status, p.error = "FAILED", str(e)[:1000]
            failed.append(i)
            _log(db, doc, "PAGE_FAILED", f"page={i} {e}")
        _renew(db, doc)
        db.commit()
        if os.environ.get("WORKER_TEST_SLEEP_PER_PAGE"):
            time.sleep(float(os.environ["WORKER_TEST_SLEEP_PER_PAGE"]))
    if failed:
        _fail(db, doc, f"OCR 실패 페이지: {failed}", retryable=True)
        return None
    pages = list(db.scalars(select(Page).where(Page.document_id == doc.document_id).order_by(Page.page_no)))
    if pages and all(p.text_source == "BLANK" for p in pages):  # 모든 쪽이 빈 페이지면 처리할 내용이 없다 — 재시도 무의미
        _fail(db, doc, "NO_TEXT: 모든 페이지가 빈 페이지", retryable=False)
        return None
    return pages


def process(document_id: uuid.UUID) -> None:
    s = get_settings()
    db = SessionLocal()
    try:
        doc = db.get(Document, document_id)
        if doc.attempts > s.worker_max_attempts:
            _fail(db, doc, f"최대 재시도 초과({s.worker_max_attempts})", retryable=False)
            return
        _log(db, doc, "STARTED", f"checkpoint_page={doc.checkpoint_page}")
        db.commit()
        path = storage.original_path(doc.storage_key)
        if doc.mime in storage.EXCEL_MIMES and doc.data_type != "MANUAL":
            try:
                stats = integration.process_excel(db, doc, path)
            except Exception as e:  # 손상/암호화 등 읽기 불가 Excel → 재시도 무의미
                db.rollback()
                doc = db.get(Document, document_id)
                _fail(db, doc, f"INVALID_FILE: Excel 읽기 실패 ({e})", retryable=False)
                return
            doc.status = "NEEDS_REVIEW"
            doc.locked_by, doc.lease_until, doc.last_error = None, None, None
            _log(db, doc, "EXTRACTED", f"excel sheets={stats['sheets']} rows={stats['rows']} candidates={stats['candidates']} incomplete={stats['incomplete_mappings']}")
            audit(db, org_id=doc.org_id, actor_id=None, action="import.processed", target_type="document", target_id=doc.document_id, detail=stats)
            from ..direct_records import register_uploaded_document
            register_uploaded_document(db,doc)
            db.commit()
            return
        if doc.mime in storage.EXCEL_MIMES:   # 엑셀 매뉴얼·시약 파라미터: 시트(탭)별 캡처 이미지 + 원문 글자(Owner 2026-12-18)
            pages = _excel_sheet_pages(db, doc, path)
        else:
            pages = _extract_office_pages(db, doc, path) if doc.mime in storage.OFFICE_MIMES else _ocr_pages(db, doc, path)
        if pages is None:  # 실패 처리(_fail)가 끝난 경우
            return
        n = len(pages)
        if doc.data_type == "CHAT_FILE":  # AI 대화 첨부: OCR 원문 보존 → Hermes 가 바로 판독·구조화(Owner 2026-12-14, K3 해제)
            doc.status, doc.locked_by, doc.lease_until, doc.last_error = "OCR_DONE", None, None, None
            _log(db, doc, "OCR_DONE", f"pages={n}")
            db.commit()
            try:
                from .. import hermes_bridge
                if hermes_bridge.enqueue_doc_triage(db, doc) == "enqueued":
                    db.commit()
            except Exception as e:  # noqa: BLE001 — 판독 접수 실패가 업로드 처리를 막지 않게(자동 점검이 다시 잡음)
                db.rollback()
                print(f"[worker] hermes triage skip — {type(e).__name__}", flush=True)
            return
        if doc.data_type == "SERVICE_REPORT":
            detail = candidates.create_from_pages(db, doc, [(p.page_no, p.ocr_text, p.words) for p in pages])  # D-6 쪽 분할(P1-T8)
        elif doc.data_type in ("MANUAL", "CONSULTATION"):
            detail = integration.process_pdf_document(db, doc, pages)
            for c in db.scalars(select(candidates.RecordCandidate).where(candidates.RecordCandidate.document_id == doc.document_id,
                                                                        candidates.RecordCandidate.status.not_in(("APPROVED", "REGISTERED", "REJECTED", "SUPERSEDED")))):   # 끝난 후보를 되돌리지 않는다
                candidates.validate(db, c)
        else:
            detail = integration.process_pdf_tables(db, doc, pages)
        doc.status = "NEEDS_REVIEW"
        doc.locked_by, doc.lease_until, doc.last_error = None, None, None
        _log(db, doc, "EXTRACTED", str(detail))
        audit(db, org_id=doc.org_id, actor_id=None, action="import.processed", target_type="document", target_id=doc.document_id, detail=detail)
        from ..direct_records import register_uploaded_document
        register_uploaded_document(db,doc)
        if doc.data_type == "MANUAL":   # Owner 2026-12-21: 검수 통과 매뉴얼은 자동 등록(설정 시) → Gemini 매뉴얼 검색 대상
            from .. import manual_autoreg
            manual_autoreg.register_document(db, doc, via="worker")
        from .. import hermes_reader   # Owner 2026-12-09: 자동 추출이 부족한 후보는 Hermes 가 이미지·글자를 보고 판독
        hermes_reader.auto_after_extract(db, doc)
        db.commit()
    except KeyboardInterrupt:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        doc = db.get(Document, document_id)
        _fail(db, doc, f"SYS: {e}\n{traceback.format_exc()[-800:]}", retryable=True)
    finally:
        db.close()


def _keep_transcript_text(db, doc, pages: dict) -> None:
    """전산화본 텍스트만 있는 쪽을 OCR 하기 전에, 그 텍스트를 근거로 쓰는 전산화본 후보에 보존한다(S3 이전 가져오기 호환)."""
    from sqlalchemy.orm.attributes import flag_modified
    tx = {i: p.ocr_text for i, p in pages.items() if p.text_source == "TRANSCRIPT" and p.ocr_text}
    if not tx:
        return
    for c in db.scalars(select(candidates.RecordCandidate).where(candidates.RecordCandidate.document_id == doc.document_id,
                                                                 candidates.RecordCandidate.extractor_version == candidates.TRANSCRIPT_EXTRACTOR)):
        t = dict((c.identification or {}).get("transcript") or {})
        if t.get("slide") in tx and t.get("page_text") is None:
            t["page_text"] = tx[t["slide"]]
            c.identification = {**(c.identification or {}), "transcript": t}
            flag_modified(c, "identification")
    db.commit()


def run(once: bool = False):
    s = get_settings()

    def _sig(*_):
        global _stop
        _stop = True

    signal.signal(signal.SIGTERM, _sig)
    print(f"[worker {WORKER_ID}] started, langs={s.ocr_langs}, {ocr.tesseract_version()}", flush=True)
    try:
        share_requested_sheets()
    except Exception as e:  # noqa: BLE001
        print(f"[worker] sheet images skip — {type(e).__name__}", flush=True)
    while not _stop:
        db = SessionLocal()
        try:
            doc_id = claim(db)
        except Exception as e:  # DB 일시 장애·재시작 시 worker 가 종료되지 않도록 대기 후 재시도
            print(f"[worker] DB 오류 — {type(e).__name__}: {str(e)[:120]} · 5초 후 재시도", flush=True)
            db.close()
            time.sleep(5)
            continue
        finally:
            db.close()
        if doc_id is None:
            if once:
                return
            time.sleep(s.worker_poll_seconds)
            continue
        t0 = time.time()
        process(doc_id)
        print(f"[worker] processed {doc_id} in {time.time() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    run(once="--once" in sys.argv)
