"""채팅 첨부(사진·파일·클립보드 붙여넣기) → 원본 등록 → OCR·추출 → 검수 대기 (Owner 2026-11-28 A16).

- 직원·관리자 모두 본인 세션에 첨부할 수 있다. 첨부는 원본 보존 후 기존 수입 파이프라인(해시 중복 차단·OCR·검증)으로 처리되고,
  정본 반영은 관리자 승인 후에만 된다(원본 비교 검수).
- 첨부 기록은 세션 메시지(kind=attachment)로 남아 대화 흐름 안에서 처리 상태를 볼 수 있다.
- 유형: SERVICE_REPORT(서비스리포트) · QC_CAL(QC·Cal) · CONSULTATION(상담) · MANUAL(매뉴얼). 'AUTO' 는 파일 이름·형식으로 추정.
"""
import re

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..datatypes import DATA_TYPES
from ..db import get_db
from ..models import Document, ImportBatch, Message, RecordCandidate, User
from ..security import current_user
from .common import err, parse_uuid
from .imports import MAX_FILE_BYTES, finish_batch, register_file
from .sessions import _own_session

router = APIRouter(tags=["attachments"])
CHAT_TYPES = ("SERVICE_REPORT", "QC_CAL", "CONSULTATION", "MANUAL")
LABEL = {k: DATA_TYPES[k]["label"] for k in CHAT_TYPES}


def guess_type(name: str) -> str:
    n = (name or "").lower()
    if re.search(r"qc|cal|정도관리|보정|교정|캘리", n):
        return "QC_CAL"
    if re.search(r"상담|통화|consult", n):
        return "CONSULTATION"
    if re.search(r"매뉴얼|manual|sop|설명서", n):
        return "MANUAL"
    if n.endswith((".xlsx", ".xls")):
        return "QC_CAL"
    return "SERVICE_REPORT"  # 사진·PDF 기본: 서비스리포트


def _status(db: Session, doc: Document) -> dict:
    counts = dict(db.execute(select(RecordCandidate.status, func.count()).where(RecordCandidate.document_id == doc.document_id,
                                                                                RecordCandidate.status != "SUPERSEDED").group_by(RecordCandidate.status)).all())
    return {"document_id": str(doc.document_id), "code": f"DOC-{doc.doc_no:04d}", "filename": doc.filename, "data_type": doc.data_type,
            "data_type_label": LABEL.get(doc.data_type, doc.data_type), "status": doc.status, "error": doc.last_error,
            "candidates": counts, "total": sum(counts.values())}


@router.post("/api/sessions/{session_id}/attachments")
async def attach(session_id: str, files: list[UploadFile] = File(...), data_type: str = Form("AUTO"),
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _own_session(db, user, session_id)
    if data_type != "AUTO" and data_type not in CHAT_TYPES:
        raise err(422, "INVALID", "첨부 유형 오류")
    if not files or len(files) > 10:
        raise err(422, "INVALID", "한 번에 1~10개 파일")
    batch = ImportBatch(org_id=user.org_id, name=f"[채팅 첨부] S-{s.session_no:03d}", created_by=user.user_id)
    db.add(batch)
    db.flush()
    out = []
    for f in files:
        data = await f.read()
        if len(data) > MAX_FILE_BYTES:
            out.append({"filename": f.filename, "outcome": "REJECTED", "detail": "파일 크기 초과(50MB)"})
            continue
        name = f.filename or "첨부"
        dt = guess_type(name) if data_type == "AUTO" else data_type
        r = register_file(db, user, batch, name, data, dt, origin="UPLOAD", origin_path=f"chat/S-{s.session_no:03d}")
        r["data_type"] = dt
        out.append(r)
        if r.get("document_id"):
            seq = (db.scalar(select(func.max(Message.seq)).where(Message.session_id == s.session_id)) or 0) + 1
            note = {"REGISTERED": "등록 — 처리 중", "DUPLICATE": "이미 등록된 파일(기존 문서 사용)"}.get(r["outcome"], r["outcome"])
            db.add(Message(session_id=s.session_id, seq=seq, role="user", content=f"📎 {name} · {LABEL[dt]} · {note}",
                           content_blocks={"kind": "attachment", "document_id": r["document_id"], "filename": name, "data_type": dt, "outcome": r["outcome"]}))
            db.flush()
    finish_batch(db, user, batch, [x for x in out if "outcome" in x], attested=True)
    db.commit()
    return {"items": out}


@router.get("/api/sessions/{session_id}/attachments/{document_id}")
def attachment_status(session_id: str, document_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _own_session(db, user, session_id)
    doc = db.get(Document, parse_uuid(document_id, "문서"))
    linked = doc and db.scalar(select(Message.message_id).where(Message.session_id == s.session_id,
                                                               Message.content_blocks["document_id"].astext == str(doc.document_id)).limit(1))
    if not doc or doc.org_id != user.org_id or not linked:
        raise err(404, "NOT_FOUND", "첨부 없음")
    return _status(db, doc)
