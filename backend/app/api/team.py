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
    from ..harness.schedule_runtime import fingerprint  # 끌어 놓기 동시 변경 확인용(조회 시점 상태)

    return {"fingerprint": fingerprint(e), "event_id": str(e.event_id), "title": e.title, "note": re.sub(r"\s*\[msg:[^\]]+\]", "", e.note or ""), "kind": e.kind, "start_date": e.start_date.isoformat() if e.start_date else None,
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
    from ..request_plan import repair_event_ids

    changes = dashboard_changes(db, user, [e for e, _ in rows])
    repair = repair_event_ids(db, [e.event_id for e, _ in rows])
    return {"items": [_e(e, c) | {"task_id": event_dict(db, e, user)["task_id"],
                                 "changed_by_other": changes.get(str(e.event_id)), "repair_in": e.event_id in repair} for e, c in rows]}


STATUS_OF = {"VISIT": "외근", "LEAVE": "휴가"}   # v2.4: 일반 팀원에게 보이는 상태는 이 둘뿐(Owner 12-15 '외근 휴가 정도만')


@router.get("/api/team/week")
def team_week(start: date | None = None, days: int = 7, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """업무 현황 '팀 전체 일정 한눈에'(기획서 v2.4 §2·C21, Owner 2026-12-15). 누구나 열람.
    일반 팀원: 팀원·날짜별 '외근'·'휴가' 상태만(병원·사유·메모·시간 없음 — 서버에서 뺌).
    관리자·실무 팀장(담당 부서 팀원): 상세(제목·거래처·시간)까지. 변경 권한은 기존 캘린더 규칙 그대로(여기는 읽기 전용)."""
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    from .. import practice as _pr
    days = max(1, min(14, days))
    if start is None:
        t = datetime.now(ZoneInfo("Asia/Seoul")).date()
        start = t - timedelta(days=t.weekday())   # 이번 주 월요일
    end = start + timedelta(days=days - 1)
    lead = _pr.team_lead_role(db, user)
    dept_of = dict(db.execute(select(User.user_id, User.department).where(User.org_id == user.org_id)).all())
    members = list(db.scalars(select(TeamMember).where(TeamMember.org_id == user.org_id, TeamMember.active.is_(True))
                              .order_by(TeamMember.sort_order, TeamMember.name)))

    def detail_ok(m) -> bool:
        if user.role == "ADMIN":
            return True
        if lead:
            scope = (lead.department_scope or "").strip()
            return not scope or dept_of.get(m.user_id) == scope
        return False
    allowed = allowed_customer_ids(db, user)
    rows = db.execute(select(TeamEvent, Customer.canonical_name).outerjoin(Customer, Customer.customer_id == TeamEvent.customer_id).where(
        TeamEvent.org_id == user.org_id, TeamEvent.active.is_(True), TeamEvent.start_date.is_not(None), TeamEvent.start_date <= end,
        or_(and_(TeamEvent.end_date.is_(None), TeamEvent.start_date >= start), TeamEvent.end_date >= start))
        .order_by(TeamEvent.start_date, TeamEvent.start_time)).all()
    dates = [(start + timedelta(days=i)) for i in range(days)]
    out = []
    for m in members:
        full = detail_ok(m)
        cells = []
        for d in dates:
            evs = [(e, c) for e, c in rows if str(m.member_id) in (e.assignee_ids or []) and e.start_date <= d <= (e.end_date or e.start_date)]
            status = sorted({STATUS_OF[e.kind] for e, _ in evs if e.kind in STATUS_OF}, key=lambda x: 0 if x == "휴가" else 1)
            cell = {"date": d.isoformat(), "status": status}
            if full:
                cell["events"] = [{"kind": e.kind, "title": e.title, "time": e.start_time or None, "done": e.status == "DONE",
                                   "customer": (c if e.customer_id in allowed else "권한 밖 거래처") if e.customer_id else None} for e, c in evs]
            cells.append(cell)
        out.append({"member_id": str(m.member_id), "name": m.name, "title": m.title, "color": m.color,
                    "department": dept_of.get(m.user_id), "detail": full, "days": cells})
    return {"start": start.isoformat(), "days": [d.isoformat() for d in dates], "members": out,
            "view": "ADMIN" if user.role == "ADMIN" else ("TEAM_LEAD" if lead else "STATUS_ONLY"),
            "rule": "일반 팀원에게는 외근·휴가 상태만 보입니다(사유·병원·메모 비공개). 변경은 캘린더에서 기존 권한대로."}


@router.get("/api/team/events/{event_id}/recommend")
def recommend_engineers(event_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """엔지니어 배정 추천 보기(v2.4 §18.6) — 관리자·실무 팀장·배정 담당. 읽기 전용(배정은 캘린더에서)."""
    from .. import assignment as asg
    from .. import practice as _pr
    if user.role != "ADMIN" and not _pr.team_lead_role(db, user) and user.user_id not in {u.user_id for u in asg.managers(db, user.org_id)}:
        raise err(403, "FORBIDDEN", "배정 담당 관리자·팀장만 볼 수 있습니다")
    try:
        return asg.recommend(db, asg.get_event(db, user.org_id, event_id))
    except asg.AssignError as e:
        raise err(400, "ASSIGN", str(e))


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


class ScheduleDropIn(BaseModel):
    start_date: date
    start_time: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    expected_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")


# 날짜 미정 일정 끌어 놓기 실패 사유 — 화면에 그대로 보이는 한국어 안내
DROP_ERRORS = {
    "EVENT_DENIED": (404, "일정을 찾을 수 없거나 볼 수 있는 권한이 없습니다."),
    "SCHEDULE_CUSTOMER_DENIED": (403, "이 거래처 일정의 날짜를 지정할 권한이 없습니다."),
    "EVENT_CHANGED_REQUERY_REQUIRED": (409, "다른 사람이 먼저 이 일정을 바꿨습니다. 목록을 새로 불러왔으니 다시 놓아 주세요."),
    "ALREADY_SCHEDULED": (409, "이미 다른 사람이 날짜를 정한 일정입니다. 목록을 새로 불러왔습니다."),
    "EVENT_PROTECTED": (409, "완료되었거나 휴가·부재 일정은 끌어 놓기로 날짜를 정할 수 없습니다. 일정 수정 창에서 확인해 주세요."),
    "DESTINATION_PAST": (400, "지난 날짜에는 일정을 놓을 수 없습니다."),
    "DESTINATION_CONFLICT": (409, "같은 담당자의 다른 일정이 그 날짜에 있어 놓지 않았습니다. 다른 날짜를 고르거나 일정 수정 창에서 조정해 주세요."),
    "TASK_DEADLINE": (409, "연결된 업무의 처리 기한보다 늦은 날짜입니다. 기한 안의 날짜를 골라 주세요."),
    "VISIT_TIME_UNKNOWN": (409, "이 병원은 방문 가능 시간 조건이 있어 시간이 필요합니다. ‘날짜 지정’에서 시간을 함께 입력해 주세요."),
    "VISIT_DURATION_UNKNOWN": (409, "오후 방문 제한이 있어 예상 소요시간이 필요합니다. 일정 수정 창에서 소요시간을 먼저 입력해 주세요."),
    "VISIT_DURATION_CROSSES_DAY": (409, "예상 소요시간이 자정을 넘깁니다. 시간을 다시 골라 주세요."),
    "VISIT_RULE_CONFLICT": (409, "그 날짜·시간은 이 병원의 방문 제한 조건에 걸립니다. 다른 날짜나 시간을 골라 주세요."),
    "VISIT_RULE_UNVERIFIED": (409, "이 병원의 방문 조건이 아직 확인되지 않아 자동으로 날짜를 정할 수 없습니다."),
    "VISIT_DATE_AND_CUSTOMER_REQUIRED": (409, "방문 일정은 거래처와 하루 날짜가 필요합니다."),
}


@router.post("/api/team/events/{event_id}/schedule")
def schedule_undated(event_id: str, body: ScheduleDropIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """날짜 미정 일정을 캘린더 날짜(선택: 시간)에 놓는다. 기존 서버 검증(권한·fingerprint·방문 조건·기한·충돌)·
    변경 이력·담당자 알림·되돌리기를 그대로 쓴다. 실패 시 아무것도 바꾸지 않는다."""
    from ..harness.undated_schedule import assign_date

    try:
        row = assign_date(db, user, parse_uuid(event_id), body.start_date, body.start_time, body.expected_fingerprint)
    except ValueError as exc:
        db.rollback()
        code = str(exc)
        status, msg = DROP_ERRORS.get(code, (409, "일정 날짜를 지정하지 못했습니다. 목록을 새로 불러와 다시 시도해 주세요."))
        raise err(status, code, msg) from exc
    db.commit()
    e = db.get(TeamEvent, parse_uuid(event_id))
    c = db.get(Customer, e.customer_id) if e.customer_id else None
    return {"event": _e(e, c.canonical_name if c else None), "change_id": row["change_id"]}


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
