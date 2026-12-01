"""C16 (A33-DOT-01~05): Dot 개인 비서 화면 데이터 — 요청 시 DB 에서 계산(LLM 폴링 없음).

- 진행 중 / 다음 할 일(기한 지남 → 오늘 기한 → 긴급 → 가까운 기한) / 오늘 방문 준비(prepare_visit 와 같은 실제 조회)
- 이벤트 알림(DOT-02): 기한 지남·오늘 기한·긴급·새로 배정된 업무·메모 승인/반려·미확인 활동 초안·읽지 않은 브리핑
- 아무것도 자동 변경하지 않는다(DOT-05): 제안·알림만, 일정·업무·배정 변경은 사용자가 직접.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from ..models import CustomerNote, PersonalBriefing, User, WorkActivity
from . import practical, tools as _tools, visit_prep

PRIORITY = {"URGENT": 0, "HIGH": 1, "NORMAL": 2, "LOW": 3}


def _task(t, why=None):
    return {"task_id": str(t.task_id), "title": t.title, "status": t.status, "priority": t.priority,
            "due_date": t.due_date.isoformat() if t.due_date else None, **({"why": why} if why else {})}


def build(db, user, agent_id) -> dict:
    day = practical.today()
    tasks = practical.own_tasks(db, user)
    open_ = [t for t in tasks if t.status not in practical.TERMINAL]

    def why(t):
        if t.due_date and t.due_date < day:
            return "기한 지남"
        if t.due_date == day:
            return "오늘 기한"
        if t.priority == "URGENT":
            return "긴급"
        return None
    ranked = sorted(open_, key=lambda t: (0 if why(t) == "기한 지남" else 1 if why(t) == "오늘 기한" else 2,
                                           PRIORITY.get(t.priority, 2), t.due_date or day + timedelta(days=3650)))
    in_progress = [_task(t) for t in open_ if t.status == "IN_PROGRESS"]
    nxt = [_task(t, why(t)) for t in ranked if t.status != "IN_PROGRESS"][:5]

    # 오늘 방문 준비: 내 오늘 일정 중 거래처가 있는 방문(최대 3건)
    from ..security import allowed_customer_ids
    scope = allowed_customer_ids(db, user)
    ctx = _tools.ToolContext(db=db, user=user, allowed=scope, trace_id="dot")
    prep = []
    for e in practical.own_events(db, user, day, day):
        if e.customer_id and e.kind == "VISIT" and len(prep) < 3:
            p = visit_prep.prepare(ctx, e.customer_id, day)
            prep.append({"event_id": str(e.event_id), "title": e.title, "start_time": e.start_time, "customer_id": str(e.customer_id),
                         "status": p.get("status", "OK"), "checklist": p.get("checklist", []),
                         "similar_cases": len(p.get("similar_cases", [])), "open_tasks": len(p.get("open_tasks", [])),
                         "sections": p.get("sections", {})})

    # 이벤트 알림(DOT-02) — 상태에서 계산, 자동 실행 없음
    since = datetime.now(timezone.utc) - timedelta(days=1)
    alerts = []
    for t in open_:
        w = why(t)
        if w:
            alerts.append({"kind": {"기한 지남": "OVERDUE", "오늘 기한": "DUE_TODAY", "긴급": "URGENT"}[w], "text": f"{w}: {t.title}",
                           "task_id": str(t.task_id)})
        if t.created_by != user.user_id and t.created_at and t.created_at >= since:
            by = db.get(User, t.created_by)
            alerts.append({"kind": "NEW_ASSIGNMENT", "text": f"새로 배정된 업무: {t.title}" + (f" ({by.name})" if by else ""), "task_id": str(t.task_id)})
    week = datetime.now(timezone.utc) - timedelta(days=7)
    for n in db.scalars(select(CustomerNote).where(CustomerNote.created_by == user.user_id, CustomerNote.reviewed_at >= week,
                                                   CustomerNote.status.in_(("APPROVED", "REJECTED")))):
        alerts.append({"kind": f"NOTE_{n.status}", "text": ("공용 메모 승인됨: " if n.status == "APPROVED" else f"공용 메모 반려됨({n.review_reason or '사유 없음'}): ") + n.content[:60]})
    drafts = db.scalar(select(func.count()).select_from(WorkActivity).where(WorkActivity.performer_user_id == user.user_id,
                                                                           WorkActivity.confirmation_status == "DRAFT")) or 0
    if drafts:
        alerts.append({"kind": "ACTIVITY_DRAFT", "text": f"확인하지 않은 업무 활동 초안 {drafts}건", "href": "/activities"})
    unread = db.scalar(select(func.count()).select_from(PersonalBriefing).where(PersonalBriefing.user_id == user.user_id,
                                                                               PersonalBriefing.agent_id == agent_id,
                                                                               PersonalBriefing.read_at.is_(None))) or 0
    if unread:
        alerts.append({"kind": "BRIEFING_UNREAD", "text": f"읽지 않은 브리핑 {unread}건"})
    pending_notes = db.scalar(select(func.count()).select_from(CustomerNote).where(CustomerNote.created_by == user.user_id,
                                                                                  CustomerNote.status == "PROPOSED", CustomerNote.active.is_(True))) or 0
    return {"in_progress": in_progress, "next": nxt, "prep": prep, "alerts": alerts[:20],
            "memory": {"pending_notes": pending_notes}, "auto_changes": "NONE — 제안·알림만, 변경은 사용자가 직접"}
