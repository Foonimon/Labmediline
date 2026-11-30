"""0018 (A33 §11·§13): 실무 팀장 역할과 공용 메모리(거래처 특이사항) 승인.

- 팀장은 ADMIN 과 독립된 역할 이력(user_practice_roles). 매 요청 revoked_at IS NULL 을 다시 확인한다.
- 신규 메모는 PROPOSED: 작성자 본인에게만 '승인 대기'로 보이고, 팀장(또는 관리자) 승인 후 모두에게 공유된다.
  기존 메모(LEGACY_ACTIVE)는 지금처럼 계속 보인다. 본인 제안은 본인이 승인할 수 없다.
"""
from datetime import date

from sqlalchemy import and_, or_, select

from .models import CustomerNote, User, UserPracticeRole

SHARED = ("APPROVED", "LEGACY_ACTIVE")


def team_lead_role(db, user) -> UserPracticeRole | None:
    if not user or not user.active:
        return None
    return db.scalar(select(UserPracticeRole).where(UserPracticeRole.org_id == user.org_id, UserPracticeRole.user_id == user.user_id,
                                                    UserPracticeRole.role == "TEAM_LEAD", UserPracticeRole.revoked_at.is_(None)).limit(1))


def can_review(db, user, note: CustomerNote) -> bool:
    """팀장(담당 부서 범위) 또는 관리자. 본인 제안은 불가."""
    if not user or not user.active or note.org_id != user.org_id or note.created_by == user.user_id:
        return False
    if user.role == "ADMIN":
        return True
    role = team_lead_role(db, user)
    if not role:
        return False
    if role.department_scope:
        author = db.get(User, note.created_by)
        return bool(author and (author.department or "") == role.department_scope)
    return True


def visible_notes_clause(user):
    """사용자에게 보이는 메모: 공유(승인·기존) + 유효기간 내, 또는 본인이 제안한 승인 대기 메모."""
    today = date.today()
    shared = and_(CustomerNote.status.in_(SHARED), or_(CustomerNote.valid_until.is_(None), CustomerNote.valid_until >= today))
    own = and_(CustomerNote.status == "PROPOSED", CustomerNote.created_by == user.user_id)
    return and_(CustomerNote.active.is_(True), CustomerNote.org_id == user.org_id, or_(shared, own))


def note_label(n: CustomerNote) -> str:
    return {"PROPOSED": "승인 대기(본인만 보임)", "APPROVED": "팀장 승인", "LEGACY_ACTIVE": "기존 공용"}.get(n.status, n.status)
