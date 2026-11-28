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


TYPE_RULES = [  # (유형, 메시지·파일명 단서) — 앞에서부터 우선
    ("QC_CAL", r"\bcal\b|cal\s*결과|calibration|캘리|켈리|보정|교정|\bqc\b|큐씨|정도\s*관리|control"),
    ("CONSULTATION", r"상담|통화|문의\s*내용|consult"),
    ("MANUAL", r"매뉴얼|manual|\bsop\b|설명서|사용법\s*문서"),
    ("SERVICE_REPORT", r"서비스\s*리포트|서비스\s*보고|리포트|보고서|점검|수리|방문|as\b|a/s|출장"),
]


def type_from_text(text: str | None) -> str | None:
    t = (text or "").lower()
    for dt, rx in TYPE_RULES:
        if re.search(rx, t, re.I):
            return dt
    return None


def guess_type(name: str, hint: str | None = None) -> str:
    """유형 자동 판별: 함께 보낸 메시지 → 파일 이름 → 형식(엑셀=QC·Cal, 사진·PDF=서비스리포트) 순."""
    dt = type_from_text(hint) or type_from_text(name)
    if dt:
        return dt
    return "QC_CAL" if (name or "").lower().endswith((".xlsx", ".xls")) else "SERVICE_REPORT"


def _status(db: Session, doc: Document) -> dict:
    counts = dict(db.execute(select(RecordCandidate.status, func.count()).where(RecordCandidate.document_id == doc.document_id,
                                                                                RecordCandidate.status != "SUPERSEDED").group_by(RecordCandidate.status)).all())
    return {"document_id": str(doc.document_id), "code": f"DOC-{doc.doc_no:04d}", "filename": doc.filename, "data_type": doc.data_type,
            "data_type_label": LABEL.get(doc.data_type, doc.data_type), "status": doc.status, "error": doc.last_error,
            "candidates": counts, "total": sum(counts.values())}


@router.post("/api/sessions/{session_id}/attachments")
async def attach(session_id: str, files: list[UploadFile] = File(...), data_type: str = Form("AUTO"), hint: str = Form(""),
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
        dt = guess_type(name, hint) if data_type == "AUTO" else data_type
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


def session_attachments_evidence(db: Session, session_id, limit: int = 5) -> list[dict]:
    """세션의 최근 첨부 처리 결과 — AI 근거(ATTACHMENTS). OCR 로 읽힌 필드·QC/Cal 행 수·검증 문제·처리 상태."""
    from ..models import CandidateQcRow, ExtractedField, FailureItem, ValidationCase

    msgs = db.scalars(select(Message).where(Message.session_id == session_id, Message.content_blocks["kind"].astext == "attachment")
                      .order_by(Message.seq.desc()).limit(limit)).all()
    out = []
    for m in msgs:
        doc = db.get(Document, uuid_of(m.content_blocks.get("document_id")))
        if not doc:
            continue
        st = _status(db, doc)
        cands = db.scalars(select(RecordCandidate).where(RecordCandidate.document_id == doc.document_id, RecordCandidate.status != "SUPERSEDED")
                           .order_by(RecordCandidate.row_no).limit(5)).all()
        items = []
        for c in cands:
            fields = {f.field_name: f.normalized_value for f in db.scalars(select(ExtractedField).where(ExtractedField.candidate_id == c.candidate_id)) if f.normalized_value}
            rows = db.scalar(select(func.count()).select_from(CandidateQcRow).where(CandidateQcRow.candidate_id == c.candidate_id)) or 0
            case = db.scalar(select(ValidationCase).where(ValidationCase.candidate_id == c.candidate_id).order_by(ValidationCase.case_no.desc()).limit(1))
            problems = [f"{i.code} {i.message}"[:120] for i in db.scalars(select(FailureItem).where(FailureItem.case_id == case.case_id))][:5] if case else []
            items.append({"record_type": c.record_type, "status": c.status, "fields": fields, "qc_cal_rows": rows, "problems": problems})
        out.append({"filename": st["filename"], "type": st["data_type_label"], "processing": st["status"], "candidates": st["candidates"],
                    "records": items, "note": "서버가 OCR 로 읽어 후보로 만든 것. 정본(DB) 반영은 관리자 '원본 비교 검수' 승인 후"})
    return out


def uuid_of(v):
    import uuid as _u

    try:
        return _u.UUID(str(v))
    except (ValueError, TypeError):
        return None


from pydantic import BaseModel  # noqa: E402


class RetypeIn(BaseModel):
    data_type: str


@router.post("/api/sessions/{session_id}/attachments/{document_id}/retype")
def retype(session_id: str, document_id: str, body: RetypeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """잘못 분류된 첨부(예: CAL 사진이 서비스리포트로)를 다른 유형으로 다시 처리. OCR 한 페이지는 재사용, 미승인 후보는 반려(사유 기록)."""
    from .. import candidates as svc
    from ..audit import audit
    from ..models import SourceRow

    s = _own_session(db, user, session_id)
    if body.data_type not in CHAT_TYPES:
        raise err(422, "INVALID", "첨부 유형 오류")
    doc = db.get(Document, parse_uuid(document_id, "문서"))
    linked = doc and db.scalar(select(Message.message_id).where(Message.session_id == s.session_id,
                                                               Message.content_blocks["document_id"].astext == str(doc.document_id)).limit(1))
    if not doc or doc.org_id != user.org_id or not linked:
        raise err(404, "NOT_FOUND", "첨부 없음")
    return _retype(db, user, s, doc, body.data_type)


def _retype(db: Session, user: User, s, doc: Document, data_type: str, auto: bool = False) -> dict:
    from .. import candidates as svc
    from ..audit import audit
    from ..models import SourceRow

    if doc.status in ("QUEUED", "PROCESSING"):
        raise err(409, "BUSY", "처리 중입니다 — 끝난 뒤 바꿔 주세요")
    if db.scalar(select(RecordCandidate).where(RecordCandidate.document_id == doc.document_id, RecordCandidate.status == "APPROVED").limit(1)):
        raise err(409, "APPROVED", "이미 승인된 후보가 있어 유형을 바꿀 수 없습니다")
    if db.scalar(select(SourceRow).where(SourceRow.document_id == doc.document_id).limit(1)):
        raise err(409, "TABLE_DONE", "이미 표로 처리된 파일이라 유형을 바꿀 수 없습니다 — 관리자 '원본 비교 검수'에서 정정하세요")
    for c in db.scalars(select(RecordCandidate).where(RecordCandidate.document_id == doc.document_id,
                                                      RecordCandidate.status.in_(("VERIFIED", "NEEDS_INPUT", "FAILED", "VALIDATING")))).all():
        svc.reject(db, c, user=user, reason=f"첨부 유형 변경 → {LABEL[data_type]}")
    old = doc.data_type
    doc.data_type, doc.status, doc.attempts, doc.lease_until, doc.locked_by, doc.last_error = data_type, "QUEUED", 0, None, None, None
    seq = (db.scalar(select(func.max(Message.seq)).where(Message.session_id == s.session_id)) or 0) + 1
    db.add(Message(session_id=s.session_id, seq=seq, role="system", content=f"📎 {doc.filename} · {LABEL[data_type]}(으)로 {'자동 ' if auto else ''}다시 처리",
                   content_blocks={"kind": "attachment", "document_id": str(doc.document_id), "filename": doc.filename, "data_type": data_type, "outcome": "RETYPED"}))
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="attachment.retype", target_type="document", target_id=doc.document_id,
          detail={"from": old, "to": data_type, "auto": auto})
    db.commit()
    return _status(db, doc)


def auto_retype_from_message(db: Session, user: User, s, text: str) -> str | None:
    """메시지가 첨부 유형을 말하면(예: 'CAL 결과야') 최근 첨부 중 다른 유형으로 처리된 것을 자동으로 다시 처리."""
    dt = type_from_text(text)
    if not dt:
        return None
    m = db.scalar(select(Message).where(Message.session_id == s.session_id, Message.content_blocks["kind"].astext == "attachment")
                  .order_by(Message.seq.desc()).limit(1))
    if not m:
        return None
    doc = db.get(Document, uuid_of(m.content_blocks.get("document_id")))
    if not doc or doc.data_type == dt:
        return None
    try:
        _retype(db, user, s, doc, dt, auto=True)
        return dt
    except Exception:  # 처리 중·승인됨·표 처리됨 등은 그대로 둔다
        db.rollback()
        return None
