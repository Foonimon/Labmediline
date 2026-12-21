"""매뉴얼 자동 등록(Owner 2026-12-21): 직원이 올린 매뉴얼·SOP·시약 파라미터가 자동 검수를 통과(VERIFIED)하면 사람 클릭 없이 회사 공용 매뉴얼로 등록한다.
- 등록되면 KnowledgeDocument + 쪽별 검색 조각이 생겨 Gemini(search_manuals·read_manual_page)가 바로 찾아 읽는다.
- 검수 소견(NEEDS_INPUT·FAILED)이면 Hermes 판독(hermes_reader, 설정 시)이 표지·쪽 이미지를 읽어 고친 새 버전을 만들고, 그 버전이 통과하면 여기서 등록한다.
- 그래도 통과하지 못한 건은 데이터 통합 관리(검수 화면)에 남는다. 설정(manual_auto_register)이 꺼져 있으면 아무것도 하지 않는다.
- 승인자는 올린 직원(감사 기록 via=worker|hermes_read). 고객사 관리자·비활성 계정이 올린 건은 자동 등록하지 않는다.
"""
import logging

from sqlalchemy import select

from .audit import audit
from .config import get_settings
from .models import Document, ImportBatch, KnowledgeDocument, RecordCandidate, User

log = logging.getLogger("labmediline.manual_autoreg")


def maybe_register(db, cand: RecordCandidate, *, via: str) -> str | None:
    """조건이 맞으면 등록하고 knowledge_id 를 돌려준다. 실패해도 예외를 올리지 않는다(업로드 처리를 막지 않음)."""
    if not get_settings().manual_auto_register or cand is None or cand.record_type != "MANUAL" or cand.status != "VERIFIED" or not cand.document_id:
        return None
    from . import candidates as svc
    doc = db.get(Document, cand.document_id)
    uploader = db.get(User, db.scalar(select(ImportBatch.created_by).where(ImportBatch.batch_id == doc.batch_id))) if doc else None
    if not uploader or not uploader.active or uploader.role not in ("STAFF", "ADMIN"):
        return None
    try:
        with db.begin_nested():
            svc.approve(db, cand.candidate_id, user=uploader)
    except svc.CandidateError as e:
        log.info("manual auto-register skipped candidate=%s code=%s", cand.candidate_id, e.code)
        return None
    k = db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.source_document_id == doc.document_id).limit(1))
    audit(db, org_id=doc.org_id, actor_id=uploader.user_id, action="manual.auto_register", target_type="document", target_id=doc.document_id,
          detail={"via": via, "candidate_id": str(cand.candidate_id), "knowledge_id": str(k.knowledge_id) if k else None, "kind": k.doc_kind if k else None})
    return str(k.knowledge_id) if k else None


def register_document(db, doc: Document, *, via: str) -> list[str]:
    db.flush()   # 세션 autoflush 가 꺼져 있다 — 같은 처리에서 막 검수된 상태(VERIFIED)를 조회에 반영
    out = []
    for c in db.scalars(select(RecordCandidate).where(RecordCandidate.document_id == doc.document_id, RecordCandidate.record_type == "MANUAL",
                                                      RecordCandidate.status == "VERIFIED")):
        kid = maybe_register(db, c, via=via)
        if kid:
            out.append(kid)
    return out
