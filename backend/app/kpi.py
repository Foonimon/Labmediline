"""C17 (A34-KPI-01~03): 확정 업무 활동 SQL 집계. 가중치·목표·평가 산식·순위는 만들지 않는다(A34-KPI-04 PROPOSED).

- 집계 단위는 activity_id 1건(같은 사건의 연결 기록을 중복 집계하지 않음). 날짜 기준은 occurred_on(KST 업무일).
- 시간은 기록된 값만 합산하고, 몇 건에 시간이 있는지(분모)를 함께 공개한다. NULL 을 0 으로 계산하지 않는다.
- 확정(CONFIRMED)만 실적으로 집계하고, 미확인(DRAFT)·독립 검수 대기는 커버리지로 따로 보여 준다.
"""
import uuid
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
    "co_performance": "공동 수행(인터뷰 15): 개인별(mine·by_performer)은 주담당자·공동 수행자 각자 1건, 팀·전사 합계는 고유 activity_id 1건 — "
                      "개인별 합계가 팀 고유 건수보다 클 수 있음(totals.participant_credits ≥ totals.confirmed)",
    "team_basis": "팀 범위 = 기록 당시 부서(주담당자 또는 공동 수행자 중 한 명이라도 그 부서) — 이후 부서 이동은 과거 집계를 바꾸지 않음",
    "incidents": "장애 사건 수 = 확정 활동의 incident_ref 고유 개수(같은 사건 여러 방문은 사건 1건, 방문은 각각 활동 1건)",
}


def scope_filter(db, user, scope: str):
    """mine: 본인 / team: 팀장 담당 부서(관리자는 전체) / org: 관리자만."""
    from . import activity_participants as ap
    if scope == "mine":
        return [ap.participant_clause(user.user_id)]   # 주담당·공동 수행 모두 본인 1건
    if user.role == "ADMIN":
        return []
    role = pr.team_lead_role(db, user)
    if scope == "team" and role:
        return [ap.department_clause(role.department_scope)] if role.department_scope else []
    return None  # 권한 없음


def _team_dept(db, user, scope):
    if scope != "team" or user.role == "ADMIN":
        return None
    role = pr.team_lead_role(db, user)
    return role.department_scope if role else None


def _by_participant(db, rows, group: str, dept: str | None) -> list[dict]:
    """개인별 집계: 활동마다 참여자(주담당+공동 수행) 각 1건. 팀 범위면 그 부서(기록 당시) 참여자만. 시간은 기록된 건만."""
    from . import activity_participants as ap
    acc: dict = {}
    for a in rows:
        d = a.occurred_on
        period = {"day": d, "week": d.fromordinal(d.toordinal() - d.weekday()), "month": d.replace(day=1),
                  "quarter": d.replace(month=(d.month - 1) // 3 * 3 + 1, day=1), "year": d.replace(month=1, day=1)}[group if group in GROUPS else "month"]
        for p in ap.participants(a):
            if dept and p["department"] != dept:
                continue
            k = (period, a.activity_type, p["user_id"])
            r = acc.setdefault(k, {"n": 0, "face": 0, "remote": 0, "resolved": 0, "unresolved": 0, "follow_up": 0,
                                   "with_duration": 0, "duration_sum": 0, "with_travel": 0, "travel_sum": 0, "co": 0})
            r["n"] += 1
            r["co"] += p["role"] == "CO"
            r["face"] += a.face_to_face is True
            r["remote"] += a.face_to_face is False
            r["resolved"] += a.resolution_status == "RESOLVED"
            r["unresolved"] += a.resolution_status == "UNRESOLVED"
            r["follow_up"] += a.follow_up is not None
            if a.duration_min is not None:
                r["with_duration"] += 1; r["duration_sum"] += a.duration_min
            if a.travel_min is not None:
                r["with_travel"] += 1; r["travel_sum"] += a.travel_min
    ids = {uuid.UUID(k[2]) for k in acc}
    names = {str(u.user_id): u.name for u in db.scalars(select(User).where(User.user_id.in_(ids)))} if ids else {}
    out = []
    for (period, typ, uid), r in sorted(acc.items(), key=lambda kv: (kv[0][0], kv[0][1], names.get(kv[0][2]) or "")):
        out.append({"period": period.isoformat(), "activity_type": typ, "count": r["n"], "as_co_performer": r["co"],
                    "face_to_face": r["face"], "non_face_to_face": r["remote"], "face_unknown": r["n"] - r["face"] - r["remote"],
                    "resolved": r["resolved"], "unresolved": r["unresolved"], "resolution_unknown": r["n"] - r["resolved"] - r["unresolved"],
                    "with_follow_up": r["follow_up"], "with_duration": r["with_duration"],
                    "duration_min_sum": r["duration_sum"] if r["with_duration"] else None, "with_travel": r["with_travel"],
                    "travel_min_sum": r["travel_sum"] if r["with_travel"] else None, "performer": names.get(uid), "performer_user_id": uid})
    return out


def aggregate(db, user, *, start: date, end: date, group: str = "month", scope: str = "mine", by_performer: bool = False) -> dict | None:
    flt = scope_filter(db, user, scope)
    if flt is None:
        return None
    base = [WorkActivity.org_id == user.org_id, WorkActivity.occurred_on >= start, WorkActivity.occurred_on <= end, *flt]
    period = func.date_trunc(GROUPS.get(group, "month"), WorkActivity.occurred_on).label("period")
    keys = [period, WorkActivity.activity_type] + ([WorkActivity.performer_user_id] if by_performer else [])
    confirmed = base + [WorkActivity.confirmation_status == "CONFIRMED"]
    if by_performer:   # REC-05: 참여자별(주담당·공동 수행 각 1건)
        acts = list(db.scalars(select(WorkActivity).where(*confirmed)))
        items = _by_participant(db, acts, group, _team_dept(db, user, scope))
        rows = []
    else:
        items = None
    rows = rows if by_performer else db.execute(select(*keys, func.count().label("n"),
                             func.count(case((WorkActivity.face_to_face.is_(True), 1))).label("face"),
                             func.count(case((WorkActivity.face_to_face.is_(False), 1))).label("remote"),
                             func.count(case((WorkActivity.resolution_status == "RESOLVED", 1))).label("resolved"),
                             func.count(case((WorkActivity.resolution_status == "UNRESOLVED", 1))).label("unresolved"),
                             func.count(case((WorkActivity.follow_up.is_not(None), 1))).label("follow_up"),
                             func.count(WorkActivity.duration_min).label("with_duration"), func.sum(WorkActivity.duration_min).label("duration_sum"),
                             func.count(WorkActivity.travel_min).label("with_travel"), func.sum(WorkActivity.travel_min).label("travel_sum"))
                      .where(*confirmed).group_by(*keys).order_by(period, WorkActivity.activity_type)).all()
    names = {}
    items = items if items is not None else [{"period": r.period.date().isoformat(), "activity_type": r.activity_type, "count": r.n,
              "face_to_face": r.face, "non_face_to_face": r.remote, "face_unknown": r.n - r.face - r.remote,
              "resolved": r.resolved, "unresolved": r.unresolved, "resolution_unknown": r.n - r.resolved - r.unresolved,
              "with_follow_up": r.follow_up, "with_duration": r.with_duration, "duration_min_sum": int(r.duration_sum or 0) if r.with_duration else None,
              "with_travel": r.with_travel, "travel_min_sum": int(r.travel_sum or 0) if r.with_travel else None,
              }
             for r in rows]
    cov = db.execute(select(func.count(case((WorkActivity.confirmation_status == "CONFIRMED", 1))).label("confirmed"),
                            func.count(case((WorkActivity.confirmation_status == "DRAFT", 1))).label("draft"),
                            func.count(case(((WorkActivity.confirmation_status == "CONFIRMED") & (WorkActivity.review_status == "PENDING_AI") & (WorkActivity.source_message_ids != []), 1))).label("pending"),
                            func.count(case(((WorkActivity.confirmation_status == "CONFIRMED") & (WorkActivity.review_status == "FLAGGED"), 1))).label("flagged"))
                     .where(*base)).one()
    from . import activity_participants as ap
    conf = list(db.scalars(select(WorkActivity).where(*confirmed)))
    dept = _team_dept(db, user, scope)
    credits = sum(1 for a in conf for p in ap.participants(a) if not dept or p["department"] == dept) if scope != "mine" else cov.confirmed
    incidents = len({(a.incident_ref_type, a.incident_ref_id) for a in conf if a.incident_ref_id})
    return {"start": start.isoformat(), "end": end.isoformat(), "group": group, "scope": scope, "items": items,
            "totals": {"confirmed": cov.confirmed, "participant_credits": credits, "incidents": incidents,
                       "activities_with_incident": sum(1 for a in conf if a.incident_ref_id)},
            "coverage": {"draft_not_counted": cov.draft, "pending_review": cov.pending, "flagged_by_review": cov.flagged},
            "definitions": DEFINITIONS}
