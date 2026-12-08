"""날짜 미정 일정 → 캘린더 끌어 놓기(Owner 2026-12-08).

새 검증 로직을 만들지 않고 기존 서버 경로를 그대로 쓴다.
- 잠금: schedule_runtime.calendar_lock (조직 단위 캘린더 쓰기 직렬화)
- 동시 변경: schedule_runtime.fingerprint (목록 조회 시점과 다르면 거절)
- 방문 조건·업무 기한·같은 담당자 같은 날 충돌: schedule_mutations._guard_destination
  (check_visit · TASK_DEADLINE · destination_conflict)
- 기록·알림·되돌리기: schedule_mutations._record (AuditLog 변경 이력 + 다른 담당자 개인 에이전트 알림,
  /api/team/events/changes/{id}/undo 로 되돌리기)

권한은 기존 팀 캘린더 규칙과 같다: 같은 조직·활성 일정·본인 거래처 범위 안(팀 공유 일정).
완료(DONE)·휴가(LEAVE) 일정은 끌어 놓기로 바꾸지 않는다(AI 경로에서도 별도 확인 대상).
"""
from datetime import date
from uuid import UUID

from sqlalchemy import select

from ..audit import audit
from ..models import Agent, EventPlanning, TeamMember, User
from ..security import allowed_customer_ids
from . import practical, schedule_mutations as mut, schedule_runtime as cal

REQUEST = "캘린더 끌어 놓기 — 날짜 미정 일정 날짜 지정"


def _recipients(db, actor, event):
    """다른 담당자 개인 에이전트 알림 대상. 계정이 연결되지 않은 명단 담당자는 알림만 생략한다
    (기존 대시보드 수정과 동일하게 날짜 지정 자체는 허용). 거래처 범위 밖 직원에게는 알리지 않는다."""
    ids = [UUID(i) for i in (event.assignee_ids or [])]
    if ids:
        rows = db.execute(
            select(User, Agent).join(TeamMember, TeamMember.user_id == User.user_id)
            .join(Agent, (Agent.user_id == User.user_id) & (Agent.org_id == event.org_id))
            .where(TeamMember.org_id == event.org_id, TeamMember.active.is_(True), TeamMember.member_id.in_(ids),
                   User.org_id == event.org_id, User.active.is_(True))
        ).all()
    else:
        rows = db.execute(
            select(User, Agent).join(Agent, (Agent.user_id == User.user_id) & (Agent.org_id == event.org_id))
            .where(User.user_id == event.created_by, User.org_id == event.org_id, User.active.is_(True))
        ).all()
    out = {}
    for u, a in rows:
        if u.user_id == actor.user_id:
            continue
        if event.customer_id and event.customer_id not in allowed_customer_ids(db, u):
            continue
        out[u.user_id] = a
    return list(out.values())


def assign_date(db, actor, event_id: UUID, start: date, start_time: str | None, expected_fingerprint: str) -> dict:
    """날짜 미정 일정에 날짜(선택: 시간)를 지정한다. 실패 시 ValueError(코드) — 아무것도 바꾸지 않는다."""
    cal.calendar_lock(db, actor.org_id)
    event = mut._row(db, actor, event_id)
    if not event or not event.active or (event.customer_id and event.customer_id not in allowed_customer_ids(db, actor)):
        raise ValueError("EVENT_DENIED")
    mut._customer(db, actor, event.customer_id)  # 비활성·범위 밖 거래처 일정은 SCHEDULE_CUSTOMER_DENIED
    if cal.fingerprint(event) != expected_fingerprint:
        raise ValueError("EVENT_CHANGED_REQUERY_REQUIRED")
    if event.start_date is not None:
        raise ValueError("ALREADY_SCHEDULED")
    if event.status == "DONE" or event.kind == "LEAVE":
        raise ValueError("EVENT_PROTECTED")
    if start < practical.today():
        raise ValueError("DESTINATION_PAST")
    hhmm = start_time if start_time else event.start_time
    before = cal.event_snapshot(event)
    proposed = mut._state_for_changes(event, start_date=start, end_date=None, start_time=hhmm or "")
    meta = db.get(EventPlanning, event.event_id, populate_existing=True)
    # 날짜가 없던 일정이라 '확정 약속 보호'(기존 날짜 유지)는 해당 없음 — 방문 조건·기한·충돌만 확인한다.
    mut._guard_destination(db, actor, proposed, start, None, proposed.start_time, meta)
    after = cal.event_snapshot(proposed)
    change = mut.Change(event, before, after, "UPDATE", False, _recipients(db, actor, event))
    row = mut._record(db, actor, change, None, REQUEST)
    audit(db, org_id=actor.org_id, actor_id=actor.user_id, action="team_event.undated_drop",
          target_type="team_event", target_id=event.event_id,
          detail={"change_id": row["change_id"], "start_date": after["start_date"], "start_time": after["start_time"],
                  "notified": len(change.recipients)})
    return row
