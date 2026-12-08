"""대화 내용 사내 DB 저장(Owner 2026-12-08) — 목록·저장·수정·삭제. 규칙은 app/chat_knowledge.py."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from .. import chat_knowledge as ck
from ..db import get_db
from ..models import ChatSession, MemoryVersion, Message, User
from ..security import current_user
from .common import err, parse_uuid

router = APIRouter(tags=["knowledge"])


class FromMessageIn(BaseModel):
    message_id: str
    content: str | None = Field(default=None, max_length=4000)


class EditIn(BaseModel):
    content: str = Field(min_length=2, max_length=4000)
    expected_version: int


def _manager(db, user) -> bool:
    from .. import practice as pr
    return user.role == "ADMIN" or bool(pr.team_lead_role(db, user))


@router.post("/api/knowledge/from-message")
def from_message(body: FromMessageIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from ..harness import grounding_guard
    m = db.get(Message, parse_uuid(body.message_id))
    s = db.get(ChatSession, m.session_id) if m else None
    if not m or not s or s.user_id != user.user_id or s.org_id != user.org_id or s.archived:
        raise err(404, "NOT_FOUND", "본인 대화의 메시지만 저장할 수 있습니다")
    if m.role == "assistant" and grounding_guard.is_grounded(m.content_blocks):
        raise err(409, "WEB_GROUNDED", "웹검색 근거 답변은 '사내 DB로 저장할까요?'에 승인하는 방식으로 저장합니다(Hermes 검수 후 반영)")
    text = (body.content or m.content or "").strip()
    if len(text) < 2:
        raise err(422, "EMPTY", "저장할 내용이 없습니다")
    mv = ck.save(db, user, text, m.message_id)
    db.commit()
    return ck.item(db, mv)


@router.get("/api/knowledge")
def list_knowledge(q: str | None = None, include_deleted: bool = False, user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = ck._latest_q(user.org_id)
    for t in [w for w in (q or "").split() if len(w) >= 2][:5]:
        query = query.where(MemoryVersion.summary.ilike(f"%{t}%"))
    rows = [ck.item(db, mv) for mv in db.scalars(query.order_by(MemoryVersion.created_at.desc()).limit(200))]
    return {"items": [r for r in rows if include_deleted or not r["deleted"]], "can_manage": _manager(db, user)}


@router.put("/api/knowledge/{knowledge_id}")
def edit_knowledge(knowledge_id: str, body: EditIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    sid = parse_uuid(knowledge_id)
    if not _manager(db, user) and ck.creator(db, sid) != user.user_id:
        raise err(403, "FORBIDDEN", "관리자·실무 팀장 또는 저장한 직원만 수정할 수 있습니다")
    try:
        mv = ck.new_version(db, user, sid, body.content.strip(), body.expected_version, "chat_knowledge.edit")
    except LookupError:
        raise err(404, "NOT_FOUND", "항목 없음")
    except ValueError:
        raise err(409, "STALE", "다른 사람이 먼저 수정했습니다. 새로 고친 뒤 다시 수정하세요")
    db.commit()
    return ck.item(db, mv)


@router.delete("/api/knowledge/{knowledge_id}")
def delete_knowledge(knowledge_id: str, expected_version: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not _manager(db, user):
        raise err(403, "FORBIDDEN", "삭제는 관리자·실무 팀장만")
    try:
        mv = ck.new_version(db, user, parse_uuid(knowledge_id), ck.DELETED, expected_version, "chat_knowledge.delete")
    except LookupError:
        raise err(404, "NOT_FOUND", "항목 없음")
    except ValueError:
        raise err(409, "STALE", "다른 사람이 먼저 수정했습니다")
    db.commit()
    return {"deleted": True, "version": mv.version}
