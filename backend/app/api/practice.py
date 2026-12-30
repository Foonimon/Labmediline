"""0018 API: 실무 팀장 역할(C11), 공용 메모리 승인(C11), 공통 업무 활동(C14)."""
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import practice as pr
from ..audit import audit
from ..db import get_db
from ..models import Customer, CustomerNote, User, UserPracticeRole, WorkActivity, WorkActivityLink, WorkActivityRevision
from ..security import current_user, require_admin
from .common import err, parse_uuid

router = APIRouter(tags=["practice"])


# ------------------------------------------------------------------ 팀장 역할(관리자 전용, 정확한 계정 선택)
class RoleIn(BaseModel):
    user_id: str
    department_scope: str | None = Field(default=None, max_length=100)
    reason: str = Field(min_length=2, max_length=500)


def _role_dict(db, r):
    u = db.get(User, r.user_id)
    return {"role_id": str(r.role_id), "user_id": str(r.user_id), "name": u.name if u else None, "email": u.email if u else None,
            "role": r.role, "department_scope": r.department_scope, "granted_at": r.granted_at.isoformat() if r.granted_at else None,
            "revoked_at": r.revoked_at.isoformat() if r.revoked_at else None, "reason": r.reason}


@router.get("/api/admin/practice-roles")
def list_roles(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.scalars(select(UserPracticeRole).where(UserPracticeRole.org_id == user.org_id).order_by(UserPracticeRole.granted_at.desc()))
    return {"items": [_role_dict(db, r) for r in rows]}


@router.post("/api/admin/practice-roles")
def grant_role(body: RoleIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    target = db.get(User, parse_uuid(body.user_id, "직원"))
    if not target or target.org_id != user.org_id or not target.active:
        raise err(404, "NOT_FOUND", "직원 계정 없음")
    if pr.team_lead_role(db, target):
        raise err(409, "ALREADY", "이미 실무 팀장입니다")
    r = UserPracticeRole(org_id=user.org_id, user_id=target.user_id, role="TEAM_LEAD", department_scope=(body.department_scope or "").strip() or None,
                         granted_by=user.user_id, reason=body.reason.strip())
    db.add(r)
    db.flush()
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="practice_role.grant", target_type="user", target_id=target.user_id,
          detail={"department_scope": r.department_scope})
    db.commit()
    return _role_dict(db, r)


@router.post("/api/admin/practice-roles/{role_id}/revoke")
def revoke_role(role_id: str, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    r = db.get(UserPracticeRole, parse_uuid(role_id))
    if not r or r.org_id != user.org_id or r.revoked_at:
        raise err(404, "NOT_FOUND", "유효한 역할 없음")
    r.revoked_at, r.revoked_by = datetime.now(timezone.utc), user.user_id
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="practice_role.revoke", target_type="user", target_id=r.user_id)
    db.commit()
    return _role_dict(db, r)


# ------------------------------------------------------------------ 공용 메모리 승인
def _note_dict(db, n):
    u = db.get(User, n.created_by)
    c = db.get(Customer, n.customer_id)
    return {"note_id": str(n.note_id), "customer_id": str(n.customer_id), "customer": c.canonical_name if c else None,
            "content": n.content, "author": u.name if u else None, "author_department": u.department if u else None,
            "status": n.status, "status_label": pr.note_label(n), "created_at": n.created_at.isoformat(),
            "reviewed_at": n.reviewed_at.isoformat() if n.reviewed_at else None, "review_reason": n.review_reason,
            "valid_until": n.valid_until.isoformat() if n.valid_until else None}


@router.get("/api/customer-notes/pending")
def pending_notes(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role != "ADMIN" and not pr.team_lead_role(db, user):
        raise err(403, "FORBIDDEN", "실무 팀장 또는 관리자만")
    rows = db.scalars(select(CustomerNote).where(CustomerNote.org_id == user.org_id, CustomerNote.status == "PROPOSED",
                                                 CustomerNote.active.is_(True)).order_by(CustomerNote.created_at))
    return {"items": [_note_dict(db, n) for n in rows if pr.can_review(db, user, n)]}


class ReviewIn(BaseModel):
    decision: str = Field(pattern="^(APPROVE|REJECT)$")
    reason: str | None = Field(default=None, max_length=500)
    valid_until: date | None = None


@router.post("/api/customer-notes/{note_id}/review")
def review_note(note_id: str, body: ReviewIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    n = db.get(CustomerNote, parse_uuid(note_id), populate_existing=True)
    if not n or n.org_id != user.org_id or not n.active:
        raise err(404, "NOT_FOUND", "메모 없음")
    if n.status != "PROPOSED":
        raise err(409, "NOT_PENDING", "승인 대기 메모가 아닙니다")
    if not pr.can_review(db, user, n):
        raise err(403, "FORBIDDEN", "승인 권한 없음(본인 제안·담당 부서 밖·팀장 아님)")
    if body.decision == "REJECT" and not (body.reason or "").strip():
        raise err(422, "REASON_REQUIRED", "반려 사유를 입력하세요")
    n.status = "APPROVED" if body.decision == "APPROVE" else "REJECTED"
    n.reviewed_by, n.reviewed_at, n.review_reason, n.valid_until = user.user_id, datetime.now(timezone.utc), (body.reason or "").strip() or None, body.valid_until
    audit(db, org_id=user.org_id, actor_id=user.user_id, action=f"customer_note.{n.status.lower()}", target_type="customer_note",
          target_id=n.note_id, detail={"reason": n.review_reason})
    db.commit()
    return _note_dict(db, n)


# ------------------------------------------------------------------ 공통 업무 활동(A34)
def activity_dict(db, a: WorkActivity) -> dict:
    c = db.get(Customer, a.customer_id) if a.customer_id else None
    u = db.get(User, a.performer_user_id)
    return {"activity_id": str(a.activity_id), "occurred_on": a.occurred_on.isoformat(), "activity_type": a.activity_type,
            "performer": u.name if u else None, "performer_user_id": str(a.performer_user_id), "performer_department": a.performer_department,
            "customer_id": str(a.customer_id) if a.customer_id else None, "customer": c.canonical_name if c else None,
            "start_at": a.start_at.isoformat() if a.start_at else None, "end_at": a.end_at.isoformat() if a.end_at else None,
            "duration_min": a.duration_min, "travel_min": a.travel_min, "face_to_face": a.face_to_face, "purpose": a.purpose,
            "detail": a.detail, "action": a.action, "result": a.result, "follow_up": a.follow_up,
            "progress_status": a.progress_status, "resolution_status": a.resolution_status,
            "confirmation_status": a.confirmation_status, "version": a.version,
            "review_status": a.review_status if a.source_message_ids or a.review_status != "PENDING_AI" else "NOT_NEEDED",   # 대화 원문이 없으면 독립 검수 대상이 아님(표시만)
            "co_performers": _co(a), "incident_ref": {"type": a.incident_ref_type, "id": str(a.incident_ref_id)} if a.incident_ref_id else None,
            "links": [{"target_type": l.target_type, "target_id": str(l.target_id)} for l in db.scalars(
                select(WorkActivityLink).where(WorkActivityLink.activity_id == a.activity_id).order_by(WorkActivityLink.target_type))]}


def _co(a):
    from .. import activity_participants as ap
    return [{"user_id": x["user_id"], "name": x.get("name"), "department": x.get("department")} for x in ap.co_list(a)]


def _activity_visible(db, user, a) -> bool:
    if a.org_id != user.org_id:
        return False
    from .. import activity_participants as ap
    if a.performer_user_id == user.user_id or user.role == "ADMIN" or str(user.user_id) in ap.co_ids(a):   # 공동 수행자도 열람
        return True
    role = pr.team_lead_role(db, user)
    return bool(role and (not role.department_scope or role.department_scope == a.performer_department
                          or role.department_scope in {x.get("department") for x in ap.co_list(a)}))


@router.get("/api/activities")
def list_activities(start: date | None = None, end: date | None = None, mine: bool = True,
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(WorkActivity).where(WorkActivity.org_id == user.org_id, WorkActivity.confirmation_status != "CANCELLED")
    if mine:
        from .. import activity_participants as ap
        q = q.where(ap.participant_clause(user.user_id))   # REC-05: 공동 수행 활동 포함
    if start:
        q = q.where(WorkActivity.occurred_on >= start)
    if end:
        q = q.where(WorkActivity.occurred_on <= end)
    rows = [a for a in db.scalars(q.order_by(WorkActivity.occurred_on.desc(), WorkActivity.created_at.desc()).limit(500)) if _activity_visible(db, user, a)]
    return {"items": [activity_dict(db, a) for a in rows]}


@router.get("/api/activities/kpi")
def activity_kpi(start: date, end: date, group: str = "month", scope: str = "mine", by_performer: bool = False,
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    """C17: 확정 활동 SQL 집계(가중치·목표·순위 없음). scope=mine|team(팀장·관리자)|org(관리자)."""
    from .. import kpi
    if end < start or (end - start).days > 400:
        raise err(422, "INVALID_RANGE", "기간은 시작≤종료, 최대 400일")
    if group not in kpi.GROUPS:
        raise err(422, "INVALID_GROUP", "group: day|week|month|quarter|year")
    out = kpi.aggregate(db, user, start=start, end=end, group=group, scope=scope, by_performer=by_performer and scope != "mine")
    if out is None:
        raise err(403, "FORBIDDEN", "팀 집계는 실무 팀장, 전사 집계는 관리자만")
    return out


@router.get("/api/activities/review/flagged")
def flagged_activities(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """C18: 독립 검수 이상 표시 활동(실무 팀장 담당 범위·관리자)."""
    from .. import reviewer
    if user.role != "ADMIN" and not pr.team_lead_role(db, user):
        raise err(403, "FORBIDDEN", "실무 팀장 또는 관리자만")
    return {"enabled": reviewer.enabled(), "items": reviewer.flagged(db, user)}


@router.get("/api/activities/{activity_id}")
def get_activity(activity_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = db.get(WorkActivity, parse_uuid(activity_id))
    if not a or not _activity_visible(db, user, a):
        raise err(404, "NOT_FOUND", "활동 없음")
    return activity_dict(db, a)


class ParticipantsIn(BaseModel):
    co_performer_user_ids: list[str] = []
    note: str | None = None


@router.put("/api/activities/{activity_id}/participants")
def set_participants(activity_id: str, body: ParticipantsIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """REC-05: 공동 수행자 정정(주담당자 본인·관리자). 새 버전 + 이전 참여자 이력 보존. 취소된 활동은 정정 불가."""
    from .. import activity_participants as ap
    a = db.get(WorkActivity, parse_uuid(activity_id), populate_existing=True, with_for_update=True)
    if not a or a.org_id != user.org_id or (a.performer_user_id != user.user_id and user.role != "ADMIN"):
        raise err(404, "NOT_FOUND", "정정할 수 있는 활동 없음(주담당자·관리자)")
    if a.confirmation_status == "CANCELLED":
        raise err(409, "CANCELLED", "취소된 활동")
    performer = db.get(User, a.performer_user_id)
    try:
        ids = [parse_uuid(x) for x in body.co_performer_user_ids]
    except Exception:
        raise err(422, "INVALID_ID", "user_id 형식 오류")
    co, code = ap.resolve(db, performer, ids)
    if code:
        raise err(422, code, "같은 회사의 활성 직원만 공동 수행자로 지정할 수 있습니다")
    keep = {x["user_id"]: x for x in ap.co_list(a)}   # 기존 참여자는 기록 당시 부서 스냅샷 유지
    co = [keep.get(x["user_id"], x) for x in co]
    if [x["user_id"] for x in co] == ap.co_ids(a):
        return activity_dict(db, a)   # 변경 없음(재시도 멱등)
    before = activity_dict(db, a)
    a.co_performer_ids = co
    a.version += 1
    a.updated_at = datetime.now(timezone.utc)
    db.add(WorkActivityRevision(activity_id=a.activity_id, version=a.version, actor_id=user.user_id, before=before,
                                after=activity_dict(db, a), note=(body.note or "공동 수행자 정정")[:500]))
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="work_activity.participants", target_type="work_activity",
          target_id=a.activity_id, detail={"before": [x["user_id"] for x in before["co_performers"]], "after": [x["user_id"] for x in co]})
    db.commit()
    return activity_dict(db, a)


@router.post("/api/activities/{activity_id}/confirm")
def confirm_activity(activity_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """직원 본인 확인(관리자 사전 승인 없음, A34). 확인 ≠ 독립 검수(review_status 는 그대로)."""
    a = db.get(WorkActivity, parse_uuid(activity_id), populate_existing=True)
    if not a or a.org_id != user.org_id or a.performer_user_id != user.user_id:
        raise err(404, "NOT_FOUND", "본인 활동 없음")
    if a.confirmation_status != "DRAFT":
        raise err(409, "NOT_DRAFT", "작성 중 활동만 확인할 수 있습니다")
    before = activity_dict(db, a)
    a.confirmation_status, a.confirmed_by, a.confirmed_at = "CONFIRMED", user.user_id, datetime.now(timezone.utc)
    a.version += 1
    a.updated_at = datetime.now(timezone.utc)
    db.add(WorkActivityRevision(activity_id=a.activity_id, version=a.version, actor_id=user.user_id, before=before,
                                after=activity_dict(db, a), note="직원 확인"))
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="work_activity.confirm", target_type="work_activity", target_id=a.activity_id)
    from .. import reviewer
    if a.source_message_ids:   # 화면·Hermes 로 만든 세팅 활동은 대조할 원문 대화가 없다
        reviewer.enqueue_activity(db, a)  # 독립 검수(켜져 있을 때만, 작업 큐가 처리). 꺼져 있으면 PENDING_AI 유지
    db.commit()
    return activity_dict(db, a)
