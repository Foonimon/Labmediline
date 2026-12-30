"""맡은 온라인 접수의 진행 안내(Owner 2026-12-23): 일정을 등록하고 나면 '오늘' 화면이 지금 할 일을 먼저 알려 준다.

- 신청(service_requests)·콜(practical_tasks)·방문 일정(team_events)·선제 조치 메모(ai_note)를 읽어 규칙으로 정한다. 새 표·모델 호출 없음.
- '지금 할 일'은 서버 사실로만 정하고, 구체적인 조치는 Hermes 메모(근거 표시 포함)를 그대로 보여 준다.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import or_, select

from . import calls, request_precheck
from . import service_requests as sr
from .harness import practical
from .models import Customer, PracticalTask, PracticalTaskLink, ServiceRequest, TeamEvent

LIMIT = 20


def visit_event(db, r: ServiceRequest) -> TeamEvent | None:
    """이 신청의 방문 일정. 접수할 때 남긴 연결로 찾고, 연결 전에 접수한 건은 일정 메모의 신청 번호로 찾는다."""
    q = select(TeamEvent).where(TeamEvent.org_id == r.org_id, TeamEvent.active.is_(True), TeamEvent.kind == "VISIT").order_by(TeamEvent.start_date.desc().nulls_last())
    e = db.scalar(q.join(PracticalTaskLink, PracticalTaskLink.event_id == TeamEvent.event_id).where(PracticalTaskLink.task_id == r.call_id).limit(1))
    return e or db.scalar(q.where(TeamEvent.note.startswith(f"온라인 신청 {r.request_no}번:")).limit(1))


def link_visit(db, user, r: ServiceRequest) -> None:
    """연결 없이 접수된 예전 건도 캘린더에 입고수리로 보이게 방문 일정을 이어 둔다."""
    e = visit_event(db, r)
    if e and not db.scalar(select(PracticalTaskLink.link_id).where(PracticalTaskLink.event_id == e.event_id)):
        db.add(PracticalTaskLink(task_id=r.call_id, event_id=e.event_id, created_by=user.user_id))


def event_tags(db, event_ids: list) -> dict:
    """온라인 접수에서 온 방문 일정의 표시(캘린더용): 설치 요청·AS 요청, 입고수리."""
    if not event_ids:
        return {}
    rows = db.execute(select(PracticalTaskLink.event_id, ServiceRequest.category, ServiceRequest.repair_in_at).join(ServiceRequest, ServiceRequest.call_id == PracticalTaskLink.task_id)
                      .where(PracticalTaskLink.event_id.in_(event_ids)))
    return {e: {"request_type": sr.type_of(c), "request_type_label": sr.TYPES[sr.type_of(c)], "repair_in": at is not None} for e, c, at in rows}


REPAIR = "입고수리 건입니다. 장비를 회사로 옮길 방법과 날짜를 신청자와 정하세요. "


def _next(status: str, day: date | None, today: date, visited: bool, left: int, memo: str | None, follow_up: str, ask: str = "증상") -> tuple[str, str]:
    """(지금 단계, 지금 할 일)."""
    if status == "FOLLOW_UP":
        return "RESULT", "후속 업무가 남았습니다" + (f": {follow_up[:120]}" if follow_up else "") + ". 끝나면 결과를 적고 종결하세요."
    if status == "WAITING":
        return "RESULT", "부품이나 회신을 기다리는 건입니다. 도착했는지 확인하고, 끝났으면 결과를 적고 종결하세요."
    if status == "IN_PROGRESS" or visited:
        return "RESULT", "처리가 끝나면 한 일과 해결 여부를 적고 종결하세요."
    prep = f"먼저 처리할 일 {left}가지를 확인하세요." if left else f"AI가 메모를 만들고 있습니다. 신청자에게 전화해 {ask}부터 확인하세요." if memo == "WAIT" else ""
    if day is None:
        return "PREP" if left else "WORK", " ".join(x for x in ("방문 일정이 없는 건입니다. 전화로 확인하고, 방문이 필요하면 캘린더에서 날짜를 정하세요.", prep) if x)
    n = (day - today).days
    if n < 0:
        return "WORK", "방문일이 지났습니다. 다녀왔으면 '처리 시작'을 누르고 결과를 적으세요. 못 갔으면 캘린더에서 날짜를 바꾸세요."
    if n == 0:
        return "PREP" if left else "WORK", " ".join(x for x in ("오늘 방문입니다.", prep or "챙길 것을 확인하고, 도착하면 '처리 시작'을 누르세요.") if x)
    when = "내일" if n == 1 else f"{n}일 뒤"
    return ("PREP", f"{when} 방문입니다. {prep}") if prep else ("WORK", f"{when} 방문입니다. 방문 전 준비를 마쳤으면 방문일에 '처리 시작'을 누르세요.")


def plans(db, user, today: date | None = None) -> list[dict]:
    """내가 맡아 아직 끝나지 않은 온라인 접수. 급한 순서(일정 미등록·방문일 지남·가까운 방문)."""
    today = today or practical.today()
    co, out = ServiceRequest.co_handlers.contains([str(user.user_id)]), []   # 공동 담당인 건도 보인다
    for r in db.scalars(select(ServiceRequest).where(ServiceRequest.org_id == user.org_id, ServiceRequest.status == "CLAIMED", or_(ServiceRequest.handled_by == user.user_id, co))
                        .order_by(ServiceRequest.visit1_date).limit(LIMIT)):
        out.append({"request": sr.as_dict(db, user, r), "call": None, "visit": None, "customer_id": None, "customer": None, "stage": "SCHEDULE", "prep_left": 0,
                    "next": "입고수리 건입니다. 거래처를 확인하고 장비를 가지러 갈 날짜를 등록하세요." if r.repair_in_at else "거래처를 확인하고 방문 일정을 등록하세요.", "sort": r.visit1_date})
    for t, r in db.execute(select(PracticalTask, ServiceRequest).join(ServiceRequest, ServiceRequest.call_id == PracticalTask.task_id)
                           .where(PracticalTask.org_id == user.org_id, or_(PracticalTask.assignee_id == user.user_id, co), PracticalTask.status.not_in(("COMPLETED", "CANCELLED")))
                           .order_by(PracticalTask.created_at.desc()).limit(LIMIT)):
        e = visit_event(db, r)
        day = e.start_date if e else None
        acts = (r.ai_note or {}).get("actions") or []
        left = sum(not a.get("done_by") for a in acts)
        stage, text = _next(t.status, day, today, bool(e and e.status == "DONE"), left, request_precheck.status(r), t.follow_up or "", "설치할 자리와 날짜" if sr.type_of(r.category) == "INSTALL" else "증상")
        if r.repair_in_at:
            text = ("입고수리 건입니다. " if stage == "RESULT" else REPAIR) + text
        cust = db.get(Customer, t.customer_id) if t.customer_id else None
        out.append({"request": sr.as_dict(db, user, r), "call": {"call_id": str(t.task_id), "revision": t.revision, "status": t.status, "status_label": calls.STATUS[t.status], "title": t.title, "result": t.result or ""},
                    "visit": {"date": day.isoformat(), "time": e.start_time or "", "days": (day - today).days} if day else None, "customer_id": t.customer_id, "customer": cust.canonical_name if cust else None,
                    "stage": stage, "prep_left": left, "next": text, "sort": day or today})
    out.sort(key=lambda p: (p["stage"] != "SCHEDULE", p.pop("sort"), p["request"]["no"]))
    return out
