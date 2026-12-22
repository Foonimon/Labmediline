"""1단계: 스캔 일괄 등록, 배치 대사, 문서 상태, 재시도, 원본/페이지 조회."""
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import get_db
from ..ingest import storage
from ..models import Document, ImportBatch, ImportEvent, JobLog, Page, RecordCandidate, User
from ..security import current_user, require_admin, require_data_manager, can_manage_data
from .common import Paging, err, jsonable, parse_uuid, row

router = APIRouter(tags=["imports"])
DOC_STATUSES = ["QUEUED", "PROCESSING", "NEEDS_REVIEW", "APPROVED", "REGISTERED", "FAILED", "REJECTED"]
MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_ZIP_BYTES = 300 * 1024 * 1024          # 압축파일 자체
MAX_ZIP_ENTRIES = 1000
MAX_ZIP_TOTAL = 2 * 1024 * 1024 * 1024     # 풀었을 때 합계(압축 폭탄 방지)


def expand_zip(name: str, data: bytes) -> tuple[list[tuple[str, bytes, str]], list[dict]]:
    """Owner 2026-12-09: 압축파일(.zip) 하나로 여러 원본 등록. 안의 파일을 꺼내 각각 일반 업로드와 같은 검사(형식·내용·중복)를 거친다.
    폴더 구조는 원본 경로 기록(origin_path)으로만 남기고 파일명은 마지막 이름만 쓴다. 숨김·시스템 파일·중첩 압축은 건너뛴다.
    반환: ([(파일명, 내용, 압축 안 경로)], [건너뛴 항목 사유])."""
    import io
    import zipfile
    out, skipped = [], []
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        return [], [{"filename": name, "outcome": "REJECTED", "detail": "압축파일을 열 수 없습니다(손상 또는 ZIP 아님)"}]
    infos = [i for i in zf.infolist() if not i.is_dir()]
    if len(infos) > MAX_ZIP_ENTRIES:
        return [], [{"filename": name, "outcome": "REJECTED", "detail": f"압축 안 파일 수 초과({MAX_ZIP_ENTRIES}개)"}]
    if sum(i.file_size for i in infos) > MAX_ZIP_TOTAL:
        return [], [{"filename": name, "outcome": "REJECTED", "detail": "압축을 푼 전체 크기 초과(2GB)"}]
    for i in infos:
        inner = i.filename
        if not (i.flag_bits & 0x800):                      # UTF-8 표시가 없으면 Windows 한글(CP949) 이름
            try:
                inner = inner.encode("cp437").decode("cp949")
            except (UnicodeEncodeError, UnicodeDecodeError):
                pass
        base = inner.replace("\\", "/").rsplit("/", 1)[-1]
        if not base or base.startswith((".", "~$")) or "__MACOSX/" in inner or base.lower() in ("thumbs.db", "desktop.ini"):
            continue                                       # 숨김·임시·시스템 파일은 조용히 건너뜀
        if i.flag_bits & 0x1:
            skipped.append({"filename": base, "outcome": "REJECTED", "detail": "암호가 걸린 압축 항목"})
            continue
        if base.lower().endswith((".zip", ".7z", ".rar", ".alz", ".egg")):
            skipped.append({"filename": base, "outcome": "REJECTED", "detail": "압축 안의 압축파일은 풀지 않습니다 — 따로 올려 주세요"})
            continue
        if i.file_size > MAX_FILE_BYTES:
            skipped.append({"filename": base, "outcome": "REJECTED", "detail": "파일 크기 초과(50MB)"})
            continue
        with zf.open(i) as f:
            body = f.read(MAX_FILE_BYTES + 1)              # 헤더 크기를 속인 항목 방지
        out.append((base[:300], body, f"zip:{name}/{inner}"[:500]))
    return out, skipped


def _doc_dict(d: Document) -> dict:
    out = row(d, "document_id", "doc_no", "batch_id", "filename", "data_type", "origin", "origin_path", "sha256", "size_bytes", "mime", "page_count", "status", "attempts",
              "checkpoint_page", "last_error", "created_at", "updated_at")
    out["code"] = f"DOC-{d.doc_no:04d}"
    return out


def reconcile(db: Session, org_id, batch_id=None) -> dict:
    q = select(Document.status, func.count()).where(Document.org_id == org_id)
    if batch_id:
        q = q.where(Document.batch_id == batch_id)
    counts = {s: 0 for s in DOC_STATUSES}
    for s, n in db.execute(q.group_by(Document.status)):
        counts[s] = n
    registered = sum(counts.values())
    ev = select(ImportEvent.outcome, func.count()).join(ImportBatch, ImportBatch.batch_id == ImportEvent.batch_id).where(ImportBatch.org_id == org_id)
    if batch_id:
        ev = ev.where(ImportEvent.batch_id == batch_id)
    events = {k: n for k, n in db.execute(ev.group_by(ImportEvent.outcome))}
    submitted = sum(events.values())
    ocr_done = db.scalar(select(func.count()).select_from(Document).where(
        Document.org_id == org_id, Document.status.in_(["NEEDS_REVIEW", "APPROVED", "REGISTERED", "REJECTED"]), *( [Document.batch_id == batch_id] if batch_id else [])))
    reg_ev, dup, rej = events.get("REGISTERED", 0), events.get("DUPLICATE", 0), events.get("REJECTED", 0)
    return {"submitted": submitted, "registered": registered, "duplicates": dup, "rejected_files": rej,
            "status_counts": counts, "ocr_completed": ocr_done, "registered_events": reg_ev,
            # 대사: 제출 = 등록 + 중복 + 거부, 등록 이벤트 = 문서 수 = 상태별(상호배타) 합계
            "reconciled": submitted == reg_ev + dup + rej and reg_ev == registered}


def register_file(db: Session, user: User, batch: ImportBatch, name: str, data: bytes, data_type: str, origin: str = "UPLOAD", origin_path: str | None = None) -> dict:
    """원본 1건 등록: 형식·해시 검사 → 중복 차단 → 원본 보존(읽기 전용) → QUEUED. 모든 제출은 import_events 로 대사된다."""
    from ..datatypes import DATA_TYPES

    if len(data) > MAX_FILE_BYTES:
        db.add(ImportEvent(batch_id=batch.batch_id, filename=name, outcome="REJECTED", detail="파일 크기 초과(50MB)"))
        return {"filename": name, "outcome": "REJECTED", "detail": "파일 크기 초과"}
    mime = storage.detect_mime(name, data)
    sha = storage.sha256_bytes(data)
    ext = Path(name).suffix.lower().lstrip(".").replace("jpeg", "jpg")
    from ..ingest import office

    if not mime or ext not in DATA_TYPES[data_type]["formats"] or (mime in office.OFFICE_MIMES and not office.sniff(mime, data)):
        allowed = "/".join(DATA_TYPES[data_type]["formats"]).upper()
        db.add(ImportEvent(batch_id=batch.batch_id, filename=name, sha256=sha, outcome="REJECTED", detail=f"지원하지 않는 형식 또는 내용 불일치 ({allowed})"))
        return {"filename": name, "outcome": "REJECTED", "detail": f"지원 형식: {allowed}"}
    dup = db.scalar(select(Document).where(Document.org_id == user.org_id, Document.sha256 == sha))
    if dup:
        db.add(ImportEvent(batch_id=batch.batch_id, filename=name, sha256=sha, outcome="DUPLICATE", document_id=dup.document_id, detail=f"동일 해시 기존 문서 DOC-{dup.doc_no:04d}"))
        return {"filename": name, "outcome": "DUPLICATE", "document_id": str(dup.document_id), "detail": f"기존 DOC-{dup.doc_no:04d}"}
    key = storage.originals_key(sha, name)
    storage.save_original(key, data)
    doc = Document(org_id=user.org_id, batch_id=batch.batch_id, filename=name, storage_key=key, sha256=sha, size_bytes=len(data), mime=mime,
                   status="QUEUED", data_type=data_type, origin=origin, origin_path=origin_path)
    db.add(doc)
    db.flush()
    db.add(ImportEvent(batch_id=batch.batch_id, filename=name, sha256=sha, outcome="REGISTERED", document_id=doc.document_id))
    return {"filename": name, "outcome": "REGISTERED", "document_id": str(doc.document_id)}


def finish_batch(db: Session, user: User, batch: ImportBatch, results: list, attested: bool) -> dict:
    batch.submitted_count = len(results)
    batch.duplicate_count = sum(1 for r in results if r["outcome"] == "DUPLICATE")
    batch.rejected_count = sum(1 for r in results if r["outcome"] == "REJECTED")
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="import.upload", target_type="batch", target_id=batch.batch_id,
          detail={"submitted": len(results), "duplicates": batch.duplicate_count, "rejected": batch.rejected_count, "data_use_attested": attested})
    db.commit()
    return {"batch_id": str(batch.batch_id), "batch_code": f"B-{batch.batch_no:03d}", "results": results, "reconciliation": reconcile(db, user.org_id, batch.batch_id)}


@router.post("/api/imports")
async def upload(files: list[UploadFile] = File(...), batch_name: str = Form("배치"), data_type: str = Form("SERVICE_REPORT"),
                 attested: bool = Form(False), user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    from ..datatypes import DATA_TYPES

    if data_type not in DATA_TYPES or DATA_TYPES[data_type].get("internal"):
        raise err(422, "INVALID_DATA_TYPE", f"데이터 유형 오류: {data_type}")
    if not attested:
        raise err(422, "ATTESTATION_REQUIRED", "합성 데이터 또는 사용 승인된 자료임을 확인해야 업로드할 수 있습니다")
    if not files:
        raise err(422, "NO_FILES", "파일이 없습니다")
    batch = ImportBatch(org_id=user.org_id, name=f"[{DATA_TYPES[data_type]['label']}] {batch_name}"[:200], created_by=user.user_id)
    db.add(batch)
    db.flush()
    results = []
    for uf in files:
        name = Path(uf.filename or "unnamed").name[:300]
        if name.lower().endswith(".zip"):
            data = await uf.read(MAX_ZIP_BYTES + 1)
            if len(data) > MAX_ZIP_BYTES:
                db.add(ImportEvent(batch_id=batch.batch_id, filename=name, outcome="REJECTED", detail="압축파일 크기 초과(300MB)"))
                results.append({"filename": name, "outcome": "REJECTED", "detail": "압축파일 크기 초과(300MB) — 나눠서 올려 주세요"})
                continue
            entries, skipped = expand_zip(name, data)
            for sk in skipped:
                db.add(ImportEvent(batch_id=batch.batch_id, filename=sk["filename"], outcome="REJECTED", detail=sk["detail"]))
            results.extend(skipped)
            for ename, body, opath in entries:
                results.append(register_file(db, user, batch, ename, body, data_type, origin="UPLOAD", origin_path=opath))
            continue
        data = await uf.read()
        results.append(register_file(db, user, batch, name, data, data_type))
    return finish_batch(db, user, batch, results, attested)


@router.get("/api/imports")
def list_batches(user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    batches = db.scalars(select(ImportBatch).where(ImportBatch.org_id == user.org_id).order_by(ImportBatch.batch_no.desc())).all()
    items = []
    for b in batches:
        d = row(b, "batch_id", "batch_no", "name", "submitted_count", "duplicate_count", "rejected_count", "created_at")
        d["code"] = f"B-{b.batch_no:03d}"
        d["reconciliation"] = reconcile(db, user.org_id, b.batch_id)
        items.append(d)
    return {"items": items, "overall": reconcile(db, user.org_id)}


@router.get("/api/imports/{batch_id}")
def batch_detail(batch_id: str, user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    b = db.get(ImportBatch, parse_uuid(batch_id))
    if not b or b.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "배치 없음")
    events = db.scalars(select(ImportEvent).where(ImportEvent.batch_id == b.batch_id).order_by(ImportEvent.created_at)).all()
    return {"batch": row(b, "batch_id", "batch_no", "name", "created_at") | {"code": f"B-{b.batch_no:03d}"},
            "events": [row(e, "filename", "sha256", "outcome", "document_id", "detail", "created_at") for e in events],
            "reconciliation": reconcile(db, user.org_id, b.batch_id)}


@router.get("/api/documents")
def list_documents(status: str | None = None, batch_id: str | None = None, q: str | None = None, paging: Paging = Depends(),
                   user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    base = select(Document).where(Document.org_id == user.org_id)
    if status:
        base = base.where(Document.status.in_(status.split(",")))
    if batch_id:
        base = base.where(Document.batch_id == parse_uuid(batch_id))
    if q:
        base = base.where(Document.filename.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    docs = db.scalars(base.order_by(Document.doc_no).offset(paging.offset).limit(paging.page_size)).all()
    items = []
    for d in docs:
        x = _doc_dict(d)
        cand = db.scalar(select(RecordCandidate).where(RecordCandidate.document_id == d.document_id).order_by(RecordCandidate.version.desc()).limit(1))
        x["candidate"] = {"candidate_id": str(cand.candidate_id), "version": cand.version, "status": cand.status} if cand else None
        items.append(x)
    return paging.wrap(items, total)


def _get_doc(db, user, document_id) -> Document:
    d = db.get(Document, parse_uuid(document_id))
    if not d or d.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "문서 없음")
    return d


@router.get("/api/documents/{document_id}")
def document_detail(document_id: str, user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    d = _get_doc(db, user, document_id)
    pages = db.scalars(select(Page).where(Page.document_id == d.document_id).order_by(Page.page_no)).all()
    logs = db.scalars(select(JobLog).where(JobLog.document_id == d.document_id).order_by(JobLog.log_id)).all()
    cands = db.scalars(select(RecordCandidate).where(RecordCandidate.document_id == d.document_id).order_by(RecordCandidate.version)).all()
    return {"document": _doc_dict(d),
            "pages": [row(p, "page_no", "status", "text_source", "ocr_text", "width", "height", "ocr_engine", "engine_version", "confidence", "error", "processed_at")
                      | {"rotation_deg": (p.rotation or 0) / 10} for p in pages],
            "logs": [row(lg, "attempt", "worker", "event", "detail", "created_at") for lg in logs],
            "candidates": [row(c, "candidate_id", "version", "status", "created_at", "change_reason") for c in cands]}


@router.post("/api/imports/documents/{document_id}/reprocess")
def reprocess(document_id: str, user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    """SR 원본 OCR 재처리(관리자) — 같은 원본·같은 쪽 계보의 새 OCR 처리 버전을 만든다. 정본은 승인 시 개정(새 정본 없음, S3).
    전산화본 가져오기만 된 원본은 실제 OCR 을 수행해 대조 버전을 만든다. 원본 파일·기존 후보는 바꾸지 않는다."""
    d = _get_doc(db, user, document_id)
    if d.data_type != "SERVICE_REPORT":
        raise err(409, "NOT_SR", "서비스 리포트 원본만 재처리할 수 있습니다")
    if d.status in ("QUEUED", "PROCESSING"):
        raise err(409, "IN_PROGRESS", f"이미 처리 중입니다 (현재 {d.status})")
    d.status, d.attempts, d.last_error, d.locked_by, d.lease_until = "QUEUED", 0, None, None, None
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="import.reprocess", target_type="document", target_id=d.document_id)
    db.commit()
    return _doc_dict(d)


@router.post("/api/imports/documents/{document_id}/retry")
def retry(document_id: str, user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    d = _get_doc(db, user, document_id)
    if d.status != "FAILED":
        raise err(409, "NOT_FAILED", f"FAILED 문서만 재시도 가능 (현재 {d.status})")
    d.status, d.attempts, d.last_error, d.locked_by, d.lease_until = "QUEUED", 0, None, None, None
    for p in db.scalars(select(Page).where(Page.document_id == d.document_id, Page.status == "FAILED")):
        p.status, p.error = "PENDING", None
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="import.retry", target_type="document", target_id=d.document_id)
    db.commit()
    return _doc_dict(d)


@router.get("/api/sources/documents/{document_id}/original")
def original(document_id: str, user: User = Depends(require_data_manager), db: Session = Depends(get_db)):
    d = _get_doc(db, user, document_id)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="source.view_original", target_type="document", target_id=d.document_id)
    db.commit()
    return FileResponse(storage.original_path(d.storage_key), media_type=d.mime, filename=d.filename, content_disposition_type="inline")


@router.get("/api/sources/documents/{document_id}/pages/{page_no}/image")
def page_image(document_id: str, page_no: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = _get_doc_any_role(db, user, document_id)
    p = storage.derived_dir(str(d.document_id)) / f"view-{page_no}.png"
    if not p.exists():
        raise err(404, "NOT_FOUND", "페이지 이미지 없음(OCR 미완료)")
    return FileResponse(p, media_type="image/png")


def _get_doc_any_role(db, user, document_id) -> Document:
    """직원은 승인된 정본의 출처 문서만 열람 가능(권한 범위 내)."""
    d = db.get(Document, parse_uuid(document_id))
    if not d or d.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "문서 없음")
    if can_manage_data(user):   # 관리자·(설정 시) 데이터 통합 관리 직원: 검수 대상 원본 쪽 열람
        return d
    from ..sr_transcript import is_reviewer

    if any(is_reviewer(c, user) for c in db.scalars(select(RecordCandidate).where(RecordCandidate.document_id == d.document_id))):
        return d  # 전산화본 지정 검토자: 검수 대상 원본 쪽 열람
    if d.data_type == "MANUAL":   # 장비 매뉴얼·파라미터(Owner 2026-12-18): 등록된 매뉴얼은 회사 공용 지식 — 전 직원 열람, 올린 직원은 등록 전에도 열람
        from ..models import KnowledgeDocument
        if db.scalar(select(KnowledgeDocument.knowledge_id).where(KnowledgeDocument.org_id == d.org_id, KnowledgeDocument.source_document_id == d.document_id).limit(1)) \
                or db.scalar(select(ImportBatch.created_by).where(ImportBatch.batch_id == d.batch_id)) == user.user_id:
            return d
    from ..harness.material_tools import is_shared_source
    if is_shared_source(db, d):   # Hermes 가 공용 지식으로 정리한 자료의 원본 쪽(전 직원 공유)
        return d
    from ..models import ServiceReport
    from ..security import allowed_customer_ids

    rep = db.scalar(select(ServiceReport).where(ServiceReport.source_document_id == d.document_id))
    if not rep or rep.customer_id not in allowed_customer_ids(db, user):
        audit(db, org_id=user.org_id, actor_id=user.user_id, action="source.view_page", target_type="document", target_id=d.document_id, status="DENIED")
        db.commit()
        raise err(403, "DENIED", "승인된 정본의 출처만 열람할 수 있습니다")
    return d


@router.get("/api/sources/documents/{document_id}/pages/{page_no}")
def page_text(document_id: str, page_no: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = _get_doc_any_role(db, user, document_id)
    p = db.scalar(select(Page).where(Page.document_id == d.document_id, Page.page_no == page_no))
    if not p:
        raise err(404, "NOT_FOUND", "페이지 없음")
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="source.view_page", target_type="document", target_id=d.document_id, detail={"page": page_no})
    db.commit()
    return {"document": _doc_dict(d), "page": jsonable(row(p, "page_no", "text_source", "ocr_text", "confidence", "engine_version", "width", "height"))}
