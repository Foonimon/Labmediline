"""Owner 2026-12-08 '에이전트 대화 중 특정 내용 DB화': 직원이 고른 대화 내용을 사내 공용 지식으로 저장.

- 저장소: memory_versions(subject_type=CHAT_KNOWLEDGE, migration 없음). 수정 = 새 버전(이전 보존), 삭제 = 삭제 표지 버전.
- 검색: search_shared_knowledge(같은 대상은 최신 버전만, 삭제 표지 제외)로 모든 직원 AI 가 찾는다.
- 수정·삭제: 관리자·실무 팀장, 또는 처음 저장한 직원(수정만). 모든 변경 감사.
- 웹검색 근거 답변은 여기로 저장하지 않는다(웹 자료는 '사내 DB로 저장할까요?' → Hermes 검수 흐름, 약관).
"""
import hashlib
import uuid

from sqlalchemy import and_, func, select

from .audit import audit
from .models import MemoryVersion, User

TYPE = "CHAT_KNOWLEDGE"
DELETED = "[삭제됨]"


def _latest_q(org_id):
    latest = select(MemoryVersion.subject_id, func.max(MemoryVersion.version).label("v")).where(
        MemoryVersion.org_id == org_id, MemoryVersion.subject_type == TYPE).group_by(MemoryVersion.subject_id).subquery()
    return select(MemoryVersion).join(latest, and_(latest.c.subject_id == MemoryVersion.subject_id, latest.c.v == MemoryVersion.version)).where(
        MemoryVersion.org_id == org_id, MemoryVersion.subject_type == TYPE)


def save(db, user, content: str, source_message_id=None, trace_id=None) -> MemoryVersion:
    text = (content or "").strip()
    key = uuid.uuid5(uuid.NAMESPACE_URL, f"chatknowledge:{user.org_id}:{source_message_id}:{hashlib.sha256(text.encode()).hexdigest()}")
    mv = db.scalar(select(MemoryVersion).where(MemoryVersion.subject_type == TYPE, MemoryVersion.subject_id == key, MemoryVersion.version == 1))
    if mv is None:   # 같은 메시지·같은 내용 재시도는 1건
        mv = MemoryVersion(org_id=user.org_id, subject_type=TYPE, subject_id=key, version=1, summary=text, approved_by=user.user_id)
        db.add(mv)
        db.flush()
        audit(db, org_id=user.org_id, actor_id=user.user_id, action="chat_knowledge.save", target_type="chat_knowledge", target_id=key,
              trace_id=trace_id, detail={"source_message_id": str(source_message_id) if source_message_id else None, "chars": len(text)})
    return mv


def creator(db, subject_id):
    return db.scalar(select(MemoryVersion.approved_by).where(MemoryVersion.subject_type == TYPE, MemoryVersion.subject_id == subject_id,
                                                            MemoryVersion.version == 1))


def item(db, mv: MemoryVersion) -> dict:
    first = creator(db, mv.subject_id)
    u = db.get(User, first) if first else None
    return {"knowledge_id": str(mv.subject_id), "version": mv.version, "content": mv.summary, "saved_by": u.name if u else None,
            "saved_by_id": str(first) if first else None, "updated_at": mv.created_at.isoformat(), "deleted": mv.summary.startswith(DELETED)}


def new_version(db, user, subject_id, content: str, expected_version: int, action: str) -> MemoryVersion:
    first = db.scalar(select(MemoryVersion).where(MemoryVersion.org_id == user.org_id, MemoryVersion.subject_type == TYPE,
                                                  MemoryVersion.subject_id == subject_id, MemoryVersion.version == 1).with_for_update())
    cur = db.scalar(_latest_q(user.org_id).where(MemoryVersion.subject_id == subject_id)) if first else None   # 1번 버전 잠금으로 동시 수정 직렬화
    if cur is None:
        raise LookupError("NOT_FOUND")
    if cur.version != expected_version:
        raise ValueError("STALE")
    mv = MemoryVersion(org_id=user.org_id, subject_type=TYPE, subject_id=subject_id, version=cur.version + 1, summary=content,
                       approved_by=user.user_id)
    db.add(mv)
    db.flush()
    audit(db, org_id=user.org_id, actor_id=user.user_id, action=action, target_type="chat_knowledge", target_id=subject_id,
          detail={"version": mv.version, "before": cur.summary[:2000], "after": content[:2000]})
    return mv
