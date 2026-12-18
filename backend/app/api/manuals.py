"""장비 매뉴얼·SOP·시약 파라미터 — 전 직원 등록(Owner 2026-12-18).

직원이 올림 → worker 가 글자 추출(PDF OCR·DOCX/HWP 본문·엑셀은 시트별 캡처 이미지+셀 글자) → 자동 검수
→ 검수 통과(VERIFIED)면 올린 직원이 '등록 확정' → 회사 공용 매뉴얼(AI 매뉴얼 검색에 바로 나옴).
검수 소견(NEEDS_INPUT·FAILED)이 있는 건은 관리자가 기존 검수 화면에서 처리한다. 관리자 경로(/api/imports)는 그대로.
"""
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import candidates as svc
from ..audit import audit
from ..db import get_db
from ..ingest import storage
from ..models import Document, ImportBatch, KnowledgeDocument, RecordCandidate, User
from ..security import current_user
from .common import err, parse_uuid
from .imports import finish_batch, register_file

router = APIRouter(tags=["manuals"])
KIND_LABEL = {"MANUAL": "매뉴얼", "SOP": "SOP", "PARAMETER": "시약 파라미터"}
MAX_FILES = 20


def _names(db, ids) -> dict:
    ids = {i for i in ids if i}
    return {u.user_id: u.name for u in db.scalars(select(User).where(User.user_id.in_(ids)))} if ids else {}


@router.get("/api/manuals")
def list_manuals(user: User = Depends(current_user), db: Session = Depends(get_db)):
    ks = db.scalars(select(KnowledgeDocument).where(KnowledgeDocument.org_id == user.org_id)
                    .order_by(KnowledgeDocument.approved_at.desc())).all()
    docs = {d.document_id: d for d in db.scalars(select(Document).where(Document.document_id.in_([k.source_document_id for k in ks])))} if ks else {}
    names = _names(db, [k.approved_by for k in ks])
    items = [{"knowledge_id": str(k.knowledge_id), "title": k.title, "kind": k.doc_kind or "MANUAL", "kind_label": KIND_LABEL.get(k.doc_kind or "MANUAL", k.doc_kind),
              "models": k.models or [], "doc_version": k.doc_version, "manufacturer": k.manufacturer, "validity_status": k.validity_status,
              "approved_at": k.approved_at.isoformat() if k.approved_at else None, "registered_by": names.get(k.approved_by),
              "document_id": str(k.source_document_id), "filename": docs[k.source_document_id].filename if k.source_document_id in docs else None,
              "page_count": docs[k.source_document_id].page_count if k.source_document_id in docs else None,
              "is_excel": bool(k.source_document_id in docs and docs[k.source_document_id].mime in storage.EXCEL_MIMES)} for k in ks]
    # 내가 올린 것(처리 상태·검수 결과)
    mine = []
    q = (select(Document, ImportBatch).join(ImportBatch, ImportBatch.batch_id == Document.batch_id)
         .where(Document.org_id == user.org_id, Document.data_type == "MANUAL", ImportBatch.created_by == user.user_id)
         .order_by(Document.created_at.desc()).limit(100))
    for d, _b in db.execute(q):
        c = db.scalar(select(RecordCandidate).where(RecordCandidate.document_id == d.document_id, RecordCandidate.record_type == "MANUAL",
                                                    RecordCandidate.status != "SUPERSEDED").order_by(RecordCandidate.created_at.desc()).limit(1))
        k = db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.source_document_id == d.document_id).limit(1))
        state = ("REGISTERED" if k else "FAILED" if d.status == "FAILED" else "PROCESSING" if not c else
                 "READY" if c.status == "VERIFIED" else "NEEDS_ADMIN" if c.status in ("NEEDS_INPUT", "FAILED") else c.status)
        mine.append({"document_id": str(d.document_id), "filename": d.filename, "uploaded_at": d.created_at.isoformat(), "doc_status": d.status,
                     "page_count": d.page_count, "state": state, "error": (d.last_error or "")[:200] if d.status == "FAILED" else None,
                     "candidate_id": str(c.candidate_id) if c else None, "candidate_version": c.version if c else None,
                     "knowledge_id": str(k.knowledge_id) if k else None, "is_excel": d.mime in storage.EXCEL_MIMES})
    return {"items": items, "mine": mine, "kind_labels": KIND_LABEL,
            "formats": ["pdf", "docx", "hwp", "xlsx", "xls"], "note": "엑셀은 시트(탭)마다 캡처한 것 같은 이미지로 보이고, 셀 글자는 AI 검색에 쓰입니다."}


@router.post("/api/manuals")
async def upload(files: list[UploadFile] = File(...), attested: bool = Form(False), user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not attested:
        raise err(422, "ATTESTATION_REQUIRED", "회사에서 사용이 허락된 자료인지 확인해 주세요")
    if not files:
        raise err(422, "NO_FILES", "파일이 없습니다")
    if len(files) > MAX_FILES:
        raise err(422, "TOO_MANY_FILES", f"한 번에 {MAX_FILES}개까지 올릴 수 있습니다")
    batch = ImportBatch(org_id=user.org_id, name="[장비 매뉴얼·파라미터] 직원 등록", created_by=user.user_id)
    db.add(batch)
    db.flush()
    results = []
    for uf in files:
        name = Path(uf.filename or "unnamed").name[:300]
        if name.lower().endswith(".zip"):
            results.append({"filename": name, "outcome": "REJECTED", "detail": "압축파일은 관리자 화면에서 올려 주세요"})
            continue
        results.append(register_file(db, user, batch, name, await uf.read(), "MANUAL"))
    return finish_batch(db, user, batch, results, attested)


@router.post("/api/manuals/{document_id}/register")
def register(document_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """올린 직원(또는 관리자)이 검수 통과한 매뉴얼을 등록 확정. 검수 소견이 있으면 막힌다(관리자 검수 화면)."""
    d = db.get(Document, parse_uuid(document_id))
    if not d or d.org_id != user.org_id or d.data_type != "MANUAL":
        raise err(404, "NOT_FOUND", "매뉴얼 문서 없음")
    owner = db.scalar(select(ImportBatch.created_by).where(ImportBatch.batch_id == d.batch_id))
    if owner != user.user_id and user.role != "ADMIN":
        raise err(403, "DENIED", "직접 올린 매뉴얼만 등록할 수 있습니다")
    c = db.scalar(select(RecordCandidate).where(RecordCandidate.document_id == d.document_id, RecordCandidate.record_type == "MANUAL",
                                                RecordCandidate.status != "SUPERSEDED").order_by(RecordCandidate.created_at.desc()).limit(1))
    if not c:
        raise err(409, "NOT_READY", "아직 글자 추출·검수 중입니다. 잠시 뒤 다시 시도해 주세요")
    try:
        res = svc.approve(db, c.candidate_id, user=user)
        db.commit()
    except svc.CandidateError as e:
        db.rollback()
        if e.code == "VALIDATION_BLOCKED":
            svc.record_block(db, c.candidate_id, user)
            db.commit()
        msg = e.message if e.code != "NOT_VERIFIED" else "검수에서 확인이 필요한 항목이 있어 관리자가 검수 화면에서 처리합니다"
        raise err(e.status, e.code, msg)
    k = db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.source_document_id == d.document_id).limit(1))
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="manual.register", target_type="document", target_id=d.document_id,
          detail={"knowledge_id": str(k.knowledge_id) if k else None, "kind": k.doc_kind if k else None})
    db.commit()
    return {"ok": True, "knowledge_id": str(k.knowledge_id) if k else None, "title": k.title if k else None, "result": {kk: v for kk, v in res.items() if isinstance(v, str)}}


@router.get("/api/manuals/{knowledge_id}/original")
def original(knowledge_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """등록된 매뉴얼 원본 파일(PDF·엑셀 등) 내려받기 — 회사 공용 지식이므로 전 직원."""
    k = db.get(KnowledgeDocument, parse_uuid(knowledge_id))
    if not k or k.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "매뉴얼 없음")
    d = db.get(Document, k.source_document_id)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="manual.view_original", target_type="document", target_id=d.document_id)
    db.commit()
    return FileResponse(storage.original_path(d.storage_key), media_type=d.mime, filename=d.filename, content_disposition_type="inline")
