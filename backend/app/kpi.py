"""C17 (A34-KPI-01~03): 확정 업무 활동 SQL 집계. 가중치·목표·평가 산식·순위는 만들지 않는다(A34-KPI-04 PROPOSED).

- 집계 단위는 activity_id 1건(같은 사건의 연결 기록을 중복 집계하지 않음). 날짜 기준은 occurred_on(KST 업무일).
- 시간은 기록된 값만 합산하고, 몇 건에 시간이 있는지(분모)를 함께 공개한다. NULL 을 0 으로 계산하지 않는다.
- 확정(CONFIRMED)만 실적으로 집계하고, 미확인(DRAFT)·독립 검수 대기는 커버리지로 따로 보여 준다.
"""
from datetime import date

from sqlalchemy import case, func, select

from . import practice as pr
from .models import User, WorkActivity

GROUPS = {"day": "day", "week": "week", "month": "month", "quarter": "quarter", "year": "year"}
DEFINITIONS = {
    "unit": "업무 활동 1건(activity_id) — 같은 사건의 일정·SR·통화 연결은 1회만 집계",
    "date_basis": "occurred_on(KST 업무일)",
    "counted": "직원이 확인한 활동(CONFIRMED)만 실적으로 집계",
    "excluded": "작성 중(DRAFT)·취소(CANCELLED)는 실적 제외 — coverage 에 별도 표시",
    "time": "duration_min·travel_min 은 기록된 건만 합산, with_* 가 분모(NULL 을 0 으로 보지 않음)",
    "review": "독립 검수(review_status) 대기 건수는 coverage.pending_review — 확인 ≠ 검수",
    "not_included": "가중치·목표·평가 점수·순위는 산출하지 않음(Owner 확정 전 PROPOSED)",
}


def scope_filter(db, user, scope: str):
    """mine: 본인 / team: 팀장 담당 부서(관리자는 전체) / org: 관리자만."""
    if scope == "mine":
        return [WorkActivity.performer_user_id == user.user_id]
    if user.role == "ADMIN":
        return []
    role = pr.team_lead_role(db, user)
    if scope == "team" and role:
        return [WorkActivity.performer_department == role.department_scope] if role.department_scope else []
    return None  # 권한 없음


def aggregate(db, user, *, start: date, end: date, group: str = "month", scope: str = "mine", by_performer: bool = False) -> dict | None:
    flt = scope_filter(db, user, scope)
    if flt is None:
        return None
    base = [WorkActivity.org_id == user.org_id, WorkActivity.occurred_on >= start, WorkActivity.occurred_on <= end, *flt]
    period = func.date_trunc(GROUPS.get(group, "month"), WorkActivity.occurred_on).label("period")
    keys = [period, WorkActivity.activity_type] + ([WorkActivity.performer_user_id] if by_performer else [])
    confirmed = base + [WorkActivity.confirmation_status == "CONFIRMED"]
    rows = db.execute(select(*keys, func.count().label("n"),
                             func.count(case((WorkActivity.face_to_face.is_(True), 1))).label("face"),
                             func.count(case((WorkActivity.face_to_face.is_(False), 1))).label("remote"),
                             func.count(case((WorkActivity.resolution_status == "RESOLVED", 1))).label("resolved"),
                             func.count(case((WorkActivity.resolution_status == "UNRESOLVED", 1))).label("unresolved"),
                             func.count(case((WorkActivity.follow_up.is_not(None), 1))).label("follow_up"),
                             func.count(WorkActivity.duration_min).label("with_duration"), func.sum(WorkActivity.duration_min).label("duration_sum"),
                             func.count(WorkActivity.travel_min).label("with_travel"), func.sum(WorkActivity.travel_min).label("travel_sum"))
                      .where(*confirmed).group_by(*keys).order_by(period, WorkActivity.activity_type)).all()
    names = {}
    if by_performer:
        ids = {r.performer_user_id for r in rows}
        names = {u.user_id: u.name for u in db.scalars(select(User).where(User.user_id.in_(ids)))} if ids else {}
    items = [{"period": r.period.date().isoformat(), "activity_type": r.activity_type, "count": r.n,
              "face_to_face": r.face, "non_face_to_face": r.remote, "face_unknown": r.n - r.face - r.remote,
              "resolved": r.resolved, "unresolved": r.unresolved, "resolution_unknown": r.n - r.resolved - r.unresolved,
              "with_follow_up": r.follow_up, "with_duration": r.with_duration, "duration_min_sum": int(r.duration_sum or 0) if r.with_duration else None,
              "with_travel": r.with_travel, "travel_min_sum": int(r.travel_sum or 0) if r.with_travel else None,
              **({"performer": names.get(r.performer_user_id), "performer_user_id": str(r.performer_user_id)} if by_performer else {})}
             for r in rows]
    cov = db.execute(select(func.count(case((WorkActivity.confirmation_status == "CONFIRMED", 1))).label("confirmed"),
                            func.count(case((WorkActivity.confirmation_status == "DRAFT", 1))).label("draft"),
                            func.count(case(((WorkActivity.confirmation_status == "CONFIRMED") & (WorkActivity.review_status == "PENDING_AI"), 1))).label("pending"),
                            func.count(case(((WorkActivity.confirmation_status == "CONFIRMED") & (WorkActivity.review_status == "FLAGGED"), 1))).label("flagged"))
                     .where(*base)).one()
    return {"start": start.isoformat(), "end": end.isoformat(), "group": group, "scope": scope, "items": items,
            "totals": {"confirmed": cov.confirmed},
            "coverage": {"draft_not_counted": cov.draft, "pending_review": cov.pending, "flagged_by_review": cov.flagged},
            "definitions": DEFINITIONS}
