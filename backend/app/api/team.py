"""팀 대시보드: 담당자 명단 + 공유 일정·할 일 (Owner 2026-11-28).

- 같은 조직 직원 누구나 일정 조회·생성·수정(팀 공유). 명단 관리는 관리자.
- 삭제는 비활성화(이력 보존). 날짜 없는 일정 = '날짜 미정'(캘린더로 끌어다 놓아 날짜 지정).
"""
import re
import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, Field
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import get_db
from ..models import Customer, TeamEvent, TeamMember, User
from ..security import current_user, require_admin, allowed_customer_ids
from .common import err, parse_uuid
from .schedule_opt import PlanningIn, save_planning

router = APIRouter(tags=["team"])
KINDS = {"VISIT", "CONTACT", "ETC", "TASK", "MEETING", "LEAVE"}  # 화면 선택지: 방문·연락·기타 (나머지는 이전 데이터 호환)
PALETTE = ["#d97757", "#4f7cac", "#5a9e6f", "#b07cc6", "#c9a227", "#3aa3a3", "#c65d7b", "#7a8a99", "#8c6d4f", "#5e60ce"]
TITLES = ("부장", "차장", "과장", "대리", "주임", "사원", "팀장", "실장", "이사", "상무", "전무", "대표", "본부장", "매니저", "선임", "책임", "수석")


def _m(m: TeamMember) -> dict:
    return {"member_id": str(m.member_id), "name": m.name, "title": m.title, "color": m.color, "user_id": str(m.user_id) if m.user_id else None,
            "sort_order": m.sort_order, "active": m.active}


def _e(e: TeamEvent, cname: str | None = None) -> dict:
    return {"event_id": str(e.event_id), "title": e.title, "note": re.sub(r"\s*\[msg:[^\]]+\]", "", e.note or ""), "kind": e.kind, "start_date": e.start_date.isoformat() if e.start_date else None,
            "end_date": e.end_date.isoformat() if e.end_date else None, "start_time": e.start_time, "assignee_ids": e.assignee_ids or [],
            "customer_id": str(e.customer_id) if e.customer_id else None, "customer_name": cname, "status": e.status,
            "created_by": str(e.created_by), "created_at": e.created_at.isoformat() if e.created_at else None}


def parse_roster(text: str) -> list[tuple[str, str]]:
    """'김OO 부장 / 이OO 차장' 또는 줄바꿈·쉼표 구분 → [(이름, 직급)]"""
    out = []
    for part in re.split(r"[/\n,;]+", text):
        toks = part.strip().strip("()（）").split()
        if not toks:
            continue
        title = toks[-1] if len(toks) > 1 and toks[-1] in TITLES else ""
        name = " ".join(toks[:-1] if title else toks)
        if name:
            out.append((name[:100], title))
    return out


@router.get("/api/team/members")
def members(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(TeamMember).where(TeamMember.org_id == user.org_id).order_by(TeamMember.sort_order, TeamMember.created_at)).all()
    # 업무 현황 팀원 행 그룹용: 연결된 계정의 부서(같은 조직만). 계정 미연결이면 null.
    ids = [m.user_id for m in rows if m.user_id]
    dept = dict(db.execute(select(User.user_id, User.department).where(User.user_id.in_(ids), User.org_id == user.org_id)).all()) if ids else {}
    return {"items": [_m(m) | {"department": dept.get(m.user_id)} for m in rows]}


class RosterIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


@router.post("/api/team/members/bulk")
def add_members(body: RosterIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    existing = {(m.name, m.title): m for m in db.scalars(select(TeamMember).where(TeamMember.org_id == user.org_id))}
    n = len(existing)
    added = 0
    for name, title in parse_roster(body.text):
        m = existing.get((name, title))
        if m:
            m.active = True
            continue
        db.add(TeamMember(org_id=user.org_id, name=name, title=title, color=PALETTE[n % len(PALETTE)], sort_order=n))
        n += 1
        added += 1
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="team_member.bulk_add", detail={"added": added})
    db.commit()
    return {"added": added, **members(user, db)}


class MemberPatch(BaseModel):
    name: str | None = Field(default=None, max_length=100)
    title: str | None = Field(default=None, max_length=50)
    color: str | None = Field(default=None, max_length=20)
    user_id: str | None = None
    active: bool | None = None
    sort_order: int | None = None


@router.patch("/api/team/members/{member_id}")
def patch_member(member_id: str, body: MemberPatch, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    m = db.get(TeamMember, parse_uuid(member_id))
    if not m or m.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "담당자를 찾을 수 없습니다")
    d = body.model_dump(exclude_unset=True)
    if "user_id" in d:
        u = db.get(User, parse_uuid(d.pop("user_id"))) if body.user_id else None
        if body.user_id and (not u or u.org_id != user.org_id):
            raise err(400, "BAD_USER", "같은 조직 계정만 연결할 수 있습니다")
        m.user_id = u.user_id if u else None
    for k, v in d.items():
        setattr(m, k, v)
    db.commit()
    return _m(m)


@router.get("/api/team/events")
def events(start: date, end: date, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """기간과 겹치는 일정 + 날짜 미정 일정."""
    q = select(TeamEvent, Customer.canonical_name).outerjoin(Customer, Customer.customer_id == TeamEvent.customer_id).where(
        TeamEvent.org_id == user.org_id, TeamEvent.active.is_(True),
        or_(TeamEvent.customer_id.is_(None), TeamEvent.customer_id.in_(allowed_customer_ids(db,user))),
        or_(TeamEvent.start_date.is_(None),
            and_(TeamEvent.start_date <= end, or_(and_(TeamEvent.end_date.is_(None), TeamEvent.start_date >= start), TeamEvent.end_date >= start))))
    rows = db.execute(q.order_by(TeamEvent.start_date.nulls_first(), TeamEvent.start_time, TeamEvent.created_at)).all()
    from ..harness.practical import event_dict
    from ..harness.schedule_mutations import dashboard_changes

    changes = dashboard_changes(db, user, [e for e, _ in rows])
    return {"items": [_e(e, c) | {"task_id": event_dict(db, e, user)["task_id"],
                                 "changed_by_other": changes.get(str(e.event_id))} for e, c in rows]}


class EventIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=4000)
    kind: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    start_time: str | None = Field(default=None, max_length=5)
    assignee_ids: list[str] | None = None
    customer_id: str | None = None
    status: str | None = None
    planning: PlanningIn | None = None


def _apply(db: Session, user: User, e: TeamEvent, body: EventIn) -> None:
    d = body.model_dump(exclude_unset=True,exclude={"planning"})
    if "kind" in d and d["kind"] not in KINDS:
        raise err(400, "BAD_KIND", "유형 오류")
    if "status" in d and d["status"] not in ("TODO", "DONE"):
        raise err(400, "BAD_STATUS", "상태 오류")
    if "start_time" in d and d["start_time"] and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", d["start_time"]):
        raise err(400, "BAD_TIME", "시간은 HH:MM")
    if "assignee_ids" in d:
        ok = {str(m) for m in db.scalars(select(TeamMember.member_id).where(TeamMember.org_id == user.org_id))}
        d["assignee_ids"] = [a for a in dict.fromkeys(d["assignee_ids"] or []) if a in ok]
    if "customer_id" in d:
        d["customer_id"] = parse_uuid(d["customer_id"]) if d["customer_id"] else None
        if d["customer_id"]:  # 제목 = 선택한 거래처명(병원명만), 권한 범위 확인
            from ..security import allowed_customer_ids

            c = db.get(Customer, d["customer_id"])
            if not c or c.org_id != user.org_id or c.customer_id not in allowed_customer_ids(db, user):
                raise err(400, "BAD_CUSTOMER", "선택할 수 없는 거래처입니다")
            d["title"] = c.canonical_name
    for k, v in d.items():
        setattr(e, k, v if v is not None or k in ("start_date", "end_date", "customer_id") else getattr(e, k))
    if e.end_date and e.start_date and e.end_date < e.start_date:
        e.end_date = None
    if not e.start_date or e.kind == "VISIT":  # 방문은 당일 일정
        e.end_date = None


@router.post("/api/team/events")
def create_event(body: EventIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not body.customer_id and not (body.title or "").strip():
        raise err(400, "CUSTOMER_REQUIRED", "병원을 선택하세요")
    from ..harness.schedule_runtime import calendar_lock
    calendar_lock(db,user.org_id)
    e = TeamEvent(org_id=user.org_id, title=(body.title or "").strip() or "-", created_by=user.user_id, assignee_ids=[])
    _apply(db, user, e, body)
    if e.kind=="VISIT" and e.customer_id:
        from ..harness.schedule_optimize import check_visit
        _,reason=check_visit(db,user,e.customer_id,e.start_date,e.start_time,body.planning.duration_minutes if body.planning else None)
        if reason:raise err(409,reason,"방문 조건을 확인해 주세요")
    db.add(e)
    db.flush()
    if body.planning:save_planning(db,user,e,body.planning)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="team_event.create", target_type="team_event", target_id=e.event_id)
    db.commit()
    return _e(e)


def _get(db: Session, user: User, event_id: str) -> TeamEvent:
    e = db.get(TeamEvent, parse_uuid(event_id))
    if not e or e.org_id != user.org_id or not e.active or (e.customer_id and e.customer_id not in allowed_customer_ids(db,user)):
        raise err(404, "NOT_FOUND", "일정을 찾을 수 없습니다")
    return e


@router.patch("/api/team/events/{event_id}")
def update_event(event_id: str, body: EventIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from ..harness.schedule_runtime import calendar_lock
    calendar_lock(db,user.org_id)
    e = _get(db, user, event_id)
    if "planning" in body.model_fields_set:
        raise err(400,"PLANNING_SEPARATE","기존 일정 계획은 전용 API에서 변경해 주세요")
    _apply(db, user, e, body)
    if e.kind=="VISIT" and e.customer_id and set(body.model_fields_set)&{"start_date","start_time","end_date","customer_id","kind"}:
        from ..harness.schedule_optimize import check_visit
        from ..models import EventPlanning
        meta=db.get(EventPlanning,e.event_id,populate_existing=True)
        _,reason=check_visit(db,user,e.customer_id,e.start_date,e.start_time,meta.duration_minutes if meta else None)
        if reason:raise err(409,reason,"방문 조건을 확인해 주세요")
    e.updated_at = datetime.now(timezone.utc)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="team_event.update", target_type="team_event", target_id=e.event_id)
    db.commit()
    return _e(e)


@router.delete("/api/team/events/{event_id}")
def delete_event(event_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from ..harness.schedule_runtime import calendar_lock
    calendar_lock(db,user.org_id)
    e = _get(db, user, event_id)
    e.active = False
    e.updated_at = datetime.now(timezone.utc)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="team_event.delete", target_type="team_event", target_id=e.event_id)
    db.commit()
    return {"ok": True}


@router.post("/api/team/events/changes/{change_id}/undo")
def undo_schedule_change(change_id: int = Path(ge=1, le=2**63 - 1), user: User = Depends(current_user),
                         db: Session = Depends(get_db)):
    from ..harness import schedule_mutations

    try:
        result = schedule_mutations.undo(db, user, change_id)
    except ValueError as exc:
        code = str(exc)
        if code == "SCHEDULE_CHANGE_NOT_FOUND":
            raise err(404, code, "일정 변경 이력을 찾을 수 없습니다.") from exc
        raise err(409, code, "현재 일정 또는 권한이 변경되어 되돌릴 수 없습니다.") from exc
    db.commit()
    return {"change_id": result["change_id"], "event_id": result["event_id"], "status": result["status"]}
