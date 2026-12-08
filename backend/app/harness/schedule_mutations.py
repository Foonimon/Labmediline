"""Server-validated calendar changes selected by the live Gemini planner."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on

from .. import jobs
from ..models import (
    Agent, AgentRun, AuditLog, ChatSession, Customer, EventPlanning, Message,
    Outbox, PracticalTask, PracticalTaskLink, TeamEvent, TeamMember, User,
)
from ..security import allowed_customer_ids
from . import practical, schedule_optimize, schedule_runtime as cal

CHANGE = "team_event.gemini_change"
UNDO = "team_event.gemini_undo"
NOTICE = "PERSONAL_SCHEDULE_CHANGED"
PENDING = "pending_schedule_mutation"
TTL_SECONDS = 600


class MutationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["CREATE", "UPDATE", "CANCEL"]
    event_id: UUID | None = None
    expected_fingerprint: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    customer_id: UUID | None = None
    member_id: UUID | None = None
    kind: Literal["VISIT", "CONTACT", "ETC"] | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    note: str | None = Field(default=None, min_length=1, max_length=1000)
    start_date: date | None = None
    start_time: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")

    @model_validator(mode="after")
    def validate_operation(self):
        existing = self.event_id is not None and self.expected_fingerprint is not None
        changes = (self.member_id, self.title, self.note, self.start_date, self.start_time)
        if self.operation == "CREATE":
            if (self.event_id or self.expected_fingerprint or not self.start_date or not self.kind
                    or not (self.customer_id or (self.title or "").strip())):
                raise ValueError("CREATE_CONTRACT")
            if self.kind == "VISIT" and not self.customer_id:
                raise ValueError("VISIT_CUSTOMER_REQUIRED")
        elif not existing or self.customer_id or self.kind:
            raise ValueError("EXISTING_EVENT_CONTRACT")
        elif self.operation == "CANCEL" and any(x is not None for x in changes):
            raise ValueError("CANCEL_CONTRACT")
        elif self.operation == "UPDATE" and all(x is None for x in changes):
            raise ValueError("UPDATE_DESTINATION_REQUIRED")
        return self


class ApplyScheduleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operations: list[MutationIn] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def unique_events(self):
        ids = [x.event_id for x in self.operations if x.event_id]
        if len(ids) != len(set(ids)):
            raise ValueError("DUPLICATE_SCHEDULE_EVENT")
        return self


@dataclass
class Change:
    event: TeamEvent
    before: dict | None
    after: dict
    operation: str
    protected: bool
    recipients: list[Agent]


def _agents_for_members(db, actor, event, ids):
    # Assignment is bound to current roster IDs, active accounts and agent IDs.
    if ids:
        rows = db.execute(
            select(TeamMember, User, Agent)
            .outerjoin(User, User.user_id == TeamMember.user_id)
            .outerjoin(Agent, (Agent.user_id == User.user_id) & (Agent.org_id == event.org_id))
            .where(TeamMember.org_id == event.org_id, TeamMember.active.is_(True),
                   TeamMember.member_id.in_([UUID(v) for v in ids]))
        ).all()
        if len(rows) != len(ids) or any(not u or not u.active or u.org_id != event.org_id or not a for _, u, a in rows):
            raise ValueError("SCHEDULE_MEMBER_AGENT_UNAVAILABLE")
        recipients = {u.user_id: (u, a) for _, u, a in rows}
    elif event.created_by != actor.user_id:
        u, a = db.execute(select(User, Agent).join(Agent, Agent.user_id == User.user_id).where(
            User.user_id == event.created_by, User.org_id == event.org_id, User.active.is_(True),
            Agent.org_id == event.org_id,
        )).one_or_none() or (None, None)
        if not a:
            raise ValueError("SCHEDULE_MEMBER_AGENT_UNAVAILABLE")
        recipients = {u.user_id: (u, a)}
    else:
        recipients = {}
    recipients.pop(actor.user_id, None)
    if event.customer_id and any(event.customer_id not in allowed_customer_ids(db, u) for u, _ in recipients.values()):
        raise ValueError("SCHEDULE_RECIPIENT_SCOPE_DENIED")
    return [a for _, a in recipients.values()]


def _guard_destination(db, actor, event, start, end, hhmm, meta=None):
    if event.kind == "VISIT":
        if not event.customer_id or not start or (end and end != start):
            raise ValueError("VISIT_DATE_AND_CUSTOMER_REQUIRED")
        _, reason = schedule_optimize.check_visit(
            db, actor, event.customer_id, start, hhmm, meta.duration_minutes if meta else None
        )
        if reason:
            raise ValueError(reason)
    link = db.scalar(select(PracticalTaskLink).where(PracticalTaskLink.event_id == event.event_id))
    task = db.get(PracticalTask, link.task_id) if link else None
    if task and task.org_id == actor.org_id and task.due_date and start and start > task.due_date:
        raise ValueError("TASK_DEADLINE")
    if cal.destination_conflict(db, event, start, end, hhmm):
        raise ValueError("DESTINATION_CONFLICT")


def _row(db, actor, event_id):
    return db.scalar(
        select(TeamEvent).where(TeamEvent.event_id == event_id, TeamEvent.org_id == actor.org_id)
        .with_for_update().execution_options(populate_existing=True)
    )


def _customer(db, actor, customer_id):
    c = db.get(Customer, customer_id, populate_existing=True) if customer_id else None
    if customer_id and (not c or not c.active or c.org_id != actor.org_id
                        or customer_id not in allowed_customer_ids(db, actor)):
        raise ValueError("SCHEDULE_CUSTOMER_DENIED")
    return c


def _new_assignee(db, actor, member_id):
    """담당자 지정: 같은 조직의 활성 팀원만(요청 해석은 AI 몫)."""
    if not member_id:
        return None
    m = db.get(TeamMember, member_id, populate_existing=True)
    if not m or not m.active or m.org_id != actor.org_id:
        raise ValueError("SCHEDULE_MEMBER_DENIED")
    return str(m.member_id)


def _state_for_changes(event, **values):
    # Keep the managed row immutable until the entire set is validated.
    fields = {k: getattr(event, k) for k in cal.event_snapshot(event)}
    return TeamEvent(org_id=event.org_id, **(fields | values))


def _prepare(db, actor, a, message, today, new_id=None):
    # Owner 2026-12-01: AI 직접 대화에서는 요청 해석(동사·날짜·이름이 원문에 있는지 정규식 대조)을 AI 가 맡는다.
    # 서버는 권한·거래처 범위·과거 날짜·동시 변경(fingerprint)·완료/휴가 확인만 강제한다. planner 롤백 경로는 기존 대조 유지.
    if a.start_date and a.start_date < practical.today():
        raise ValueError("DESTINATION_PAST")
    member_id = _new_assignee(db, actor, a.member_id)
    meta = None
    if a.operation == "CREATE":
        customer = _customer(db, actor, a.customer_id)
        event = TeamEvent(
            event_id=new_id or uuid4(), org_id=actor.org_id, created_by=actor.user_id,
            title=customer.canonical_name if customer else a.title.strip(), note=a.note or "",
            kind=a.kind, start_date=a.start_date, start_time=a.start_time or "", end_date=None,
            assignee_ids=[member_id] if member_id else [], customer_id=a.customer_id,
            status="TODO", active=True,
        )
        proposed, before = event, None
    else:
        event = _row(db, actor, a.event_id)
        if not event or not event.active:
            raise ValueError("EVENT_DENIED")
        customer = _customer(db, actor, event.customer_id)
        if cal.fingerprint(event) != a.expected_fingerprint:
            raise ValueError("EVENT_CHANGED_REQUERY_REQUIRED")
        before = cal.event_snapshot(event)
        meta = db.get(EventPlanning, event.event_id, populate_existing=True)
        if a.operation == "CANCEL":
            proposed = _state_for_changes(event, active=False)
        else:
            end = event.end_date
            if end and a.start_date and event.start_date:
                end += a.start_date - event.start_date
            proposed = _state_for_changes(
                event, start_date=a.start_date or event.start_date, end_date=end,
                start_time=a.start_time or event.start_time, title=a.title or event.title,
                note=a.note if a.note is not None else event.note,
                assignee_ids=[member_id] if member_id else event.assignee_ids,
            )
    if proposed.active:
        _guard_destination(db, actor, proposed, proposed.start_date, proposed.end_date, proposed.start_time, meta)
    after = cal.event_snapshot(proposed)
    if before == after:
        raise ValueError("SCHEDULE_NO_CHANGE")
    ids = set((before or {}).get("assignee_ids") or []) | set(after["assignee_ids"] or [])
    recipients = _agents_for_members(db, actor, proposed, ids)
    protected = bool(before and (event.status == "DONE" or event.kind == "LEAVE"
                                or (meta and (meta.confirmed_appointment or not meta.movable))))
    return Change(event, before, after, a.operation, protected, recipients)


def _record(db, actor, change, source_run_id, request, *, trigger_run_id=None, undoes=None):
    event = change.event
    if change.before is None:
        db.add(event)
    else:
        for k in ("start_date", "end_date"):
            setattr(event, k, date.fromisoformat(change.after[k]) if change.after[k] else None)
        for k in ("title", "note", "start_time", "assignee_ids", "active"):
            setattr(event, k, change.after[k])
    event.updated_at = datetime.now(timezone.utc)
    db.flush()
    fingerprint = cal.fingerprint(event)
    entry = AuditLog(
        org_id=actor.org_id, actor_id=actor.user_id, action=UNDO if undoes else CHANGE,
        target_type="team_event", target_id=str(event.event_id), detail={
            "source_run_id": str(source_run_id), "trigger_run_id": str(trigger_run_id or source_run_id),
            "operation": change.operation, "before": change.before, "after": change.after,
            "after_fingerprint": fingerprint, "request": request,
            "non_requester_changed": bool(change.recipients), "undoes": undoes,
        },
    )
    db.add(entry)
    db.flush()
    for agent in change.recipients:
        db.add(Outbox(
            org_id=actor.org_id, event_type=NOTICE, status="DELIVERED", attempts=1,
            dedupe_key=f"schedule:{event.event_id}:{fingerprint}:{agent.agent_id}",
            payload={"agent_id": str(agent.agent_id), "audit_id": entry.audit_id},
        ))
    return {
        "event_id": str(event.event_id), "change_id": str(entry.audit_id), "status": "APPLIED",
        "operation": change.operation, "before": change.before, "after": change.after,
        "title": event.title, "start_date": change.after["start_date"], "start_time": event.start_time,
    }


def _prepare_all(db, actor, args, message, preview_ids=()):
    today = message.created_at.astimezone(practical.KST).date()
    changes = [
        _prepare(db, actor, operation, message, today,
                 UUID(preview_ids[i]) if preview_ids else None)
        for i, operation in enumerate(args.operations)
    ]
    for index, change in enumerate(changes):
        after = change.after
        if not after["active"] or not after["start_date"]:
            continue
        for other in changes[index + 1:]:
            o = other.after
            if (o["active"] and o["start_date"] and
                    after["start_date"] <= (o["end_date"] or o["start_date"]) and
                    o["start_date"] <= (after["end_date"] or after["start_date"]) and
                    cal.same_owners(db, _state_for_changes(change.event, assignee_ids=after["assignee_ids"]),
                                    _state_for_changes(other.event, assignee_ids=o["assignee_ids"]))):
                raise ValueError("DESTINATION_CONFLICT")
    return changes


def _affected_people(db, changes):
    people = set()
    for change in changes:
        states = [s for s in (change.before, change.after) if s]
        for state in states:
            event = _state_for_changes(change.event, assignee_ids=state["assignee_ids"])
            people.update(owner for kind, owner in cal.event_owners(db, event) if kind == "user")
    return people


def _authorization(db, actor, run_id):
    job = jobs.fenced_job(db)
    run = db.get(AgentRun, run_id, populate_existing=True)
    if (not job or job.kind != "AGENT_RUN" or job.ref_id != run_id or not run or run.status != "MODEL"
            or run.org_id != actor.org_id or run.user_id != actor.user_id or run.provider not in ("test_gemini", "claude")):
        raise ValueError("SCHEDULE_TOOL_NOT_AUTHORIZED")
    db.refresh(actor)
    session = db.get(ChatSession, run.session_id, populate_existing=True)
    message = db.get(Message, run.user_message_id, populate_existing=True)
    from ..providers import gateway as _gw
    if (not actor.active or _gw.provider_for_user(run.provider, actor) != run.provider or not session or session.archived
            or session.user_id != actor.user_id or session.org_id != actor.org_id
            or not message or message.session_id != session.session_id or message.role != "user"):
        raise ValueError("SCHEDULE_TOOL_NOT_AUTHORIZED")
    return run, session, message


def apply_tool(ctx, args):
    from .tools import _out
    if not ctx.calendar_run_id:
        return _out("DENIED", ctx, error="SCHEDULE_TOOL_NOT_AUTHORIZED")
    try:
        run, session, message = _authorization(ctx.db, ctx.user, ctx.calendar_run_id)
        db, actor = ctx.db, ctx.user
        cal.calendar_lock(db, actor.org_id)
        if jobs.checkpoint_data(db, "schedule_mutation"):
            return _out("ERROR", ctx, error="SCHEDULE_ALREADY_MUTATED")
        changes = _prepare_all(db, actor, args, message)
        # Owner 2026-12-01: AI 직접 대화는 요청 그대로 바로 등록(여러 명·여러 건 포함). 완료·휴가 일정 변경만 확인을 받는다.
        if any(x.protected for x in changes):
            proposal_id = str(uuid4())
            preview = {
                "status": "AWAITING_CONFIRMATION", "proposal_id": proposal_id,
                "operations": [{"operation": x.operation, "before": x.before, "after": x.after} for x in changes],
            }
            session.context = {**(session.context or {}), PENDING: {
                "proposal_id": proposal_id, "source_run_id": str(run.run_id),
                "expires_at": (datetime.now(timezone.utc) + timedelta(seconds=TTL_SECONDS)).isoformat(),
                "args": args.model_dump(mode="json"), "preview": preview,
            }}
            return _out("AWAITING_CONFIRMATION", ctx, records=[preview], total=1,
                        detail="아직 등록되지 않았습니다. 완료·휴가 일정 변경이라 사용자가 채팅의 '확정' 버튼을 눌러야 반영됩니다.")
        rows = [_record(db, actor, x, run.run_id, message.content) for x in changes]
        jobs.checkpoint(db, "schedule_mutation", {"calendar_receipts": rows})
        return _out("OK", ctx, records=rows, total=len(rows), source_ids=[x["event_id"] for x in rows])
    except ValueError as e:
        return _out("ERROR", ctx, error=str(e))


def confirm(db, actor, session, run, pending):
    job = jobs.fenced_job(db)
    db.refresh(actor)
    db.refresh(session)
    if (not job or job.ref_id != run.run_id or not actor.active or session.archived
            or session.org_id != actor.org_id or session.user_id != actor.user_id):
        return cal.finish("schedule_action", "FAILED", "일정 제안을 확인할 권한이 없습니다.")
    if (session.context or {}).get(PENDING) != pending:
        return cal.finish("schedule_action", "NEEDS_INPUT", "일정 제안이 변경되었습니다.")
    cal.calendar_lock(db, actor.org_id)
    session.context = {k: v for k, v in session.context.items() if k != PENDING}
    if datetime.fromisoformat(pending["expires_at"]) <= datetime.now(timezone.utc):
        return cal.finish("schedule_action", "NEEDS_INPUT", "일정 제안이 만료되었습니다. 다시 요청해 주세요.")
    source = db.get(AgentRun, UUID(pending["source_run_id"]), populate_existing=True)
    if (not source or source.session_id != session.session_id or source.user_id != actor.user_id
            or source.org_id != actor.org_id or source.status != "NEEDS_INPUT"
            or ((source.retrieval or {}).get("llm_plan") or {}).get("reason") != "AWAITING_SCHEDULE_MUTATION_CONFIRMATION"):
        return cal.finish("schedule_action", "NEEDS_INPUT", "확정된 변경 목록을 찾을 수 없습니다.")
    message = db.get(Message, source.user_message_id)
    if not message or message.session_id != session.session_id or message.role != "user":
        return cal.finish("schedule_action", "NEEDS_INPUT", "원래 일정 요청을 찾을 수 없습니다.")
    try:
        preview = pending["preview"]["operations"]
        changes = _prepare_all(db, actor, ApplyScheduleIn.model_validate(pending["args"]), message,
                               [x["after"]["event_id"] for x in preview])
        if [{"operation": x.operation, "before": x.before, "after": x.after} for x in changes] != preview:
            raise ValueError("SCHEDULE_PREVIEW_CHANGED")
    except ValueError as e:
        return cal.finish("schedule_action", "NEEDS_INPUT", "일정이 변경되어 다시 확인해야 합니다.", reason=str(e))
    rows = [_record(db, actor, x, source.run_id, message.content, trigger_run_id=run.run_id) for x in changes]
    jobs.checkpoint(db, "schedule_mutation", {"calendar_receipts": rows})
    return cal.finish("schedule_action", "COMPLETED", receipt_message(rows), calendar_changes=rows)


def preview_message(preview):
    messages = ["아래 일정을 바꾸려면 변경 내용을 확인해 주세요."]
    for p in preview["operations"]:
        before, after = p["before"] or {}, p["after"]
        label = {"CREATE": "등록", "UPDATE": "변경", "CANCEL": "취소"}[p["operation"]]
        source = " ".join(filter(None, (before.get("start_date"), before.get("start_time")))) or "기존 일정 없음"
        target = "취소" if p["operation"] == "CANCEL" else " ".join(filter(None, (after["start_date"], after["start_time"]))) or "날짜 미정"
        messages.append(f"· {label} · {after['title']} · {source} → {target}")
    return "\n".join(messages)


def receipt_message(rows):
    labels = {"CREATE": "등록", "UPDATE": "변경", "CANCEL": "취소", "UNDO": "되돌리기"}
    return "\n".join(f"· {labels[x['operation']]} 완료 · {x['title']} · {x['start_date'] or '날짜 미정'} {x['start_time']}".rstrip()
                     for x in rows)


def _visible_change(db, actor, entry):
    if not entry or entry.org_id != actor.org_id or entry.action not in (CHANGE, UNDO):
        return False
    ids = {
        UUID(item["customer_id"])
        for item in (entry.detail["before"], entry.detail["after"])
        if item and item["customer_id"]
    }
    return ids <= allowed_customer_ids(db, actor)


def _notices(db, actor, agent_id):
    return select(Outbox).where(
        Outbox.org_id == actor.org_id, Outbox.event_type == NOTICE,
        Outbox.payload["agent_id"].astext == str(agent_id),
    )


def _actor_agent(db, actor):
    return db.scalar(select(Agent).where(Agent.org_id == actor.org_id, Agent.user_id == actor.user_id))


def _undo_record(db, actor, change_id):
    return db.scalar(select(AuditLog).where(
        AuditLog.org_id == actor.org_id, AuditLog.action == UNDO,
        AuditLog.detail["undoes"].astext == str(change_id),
    ))


def _labels(db, actor, item):
    if not item:
        return None
    ids = [UUID(x) for x in item["assignee_ids"]]
    people = db.scalars(select(TeamMember).where(TeamMember.org_id == actor.org_id, TeamMember.member_id.in_(ids)))
    customer = db.get(Customer, UUID(item["customer_id"])) if item["customer_id"] else None
    return {k: item[k] for k in ("title", "start_date", "start_time", "end_date", "active")} | {
        "assignees": [m.name for m in people], "customer_name": customer.canonical_name if customer else None,
    }


def _request_visible(db, actor, request):
    from ..identify import find_customer_mentions
    ids = {c.customer_id for match in find_customer_mentions(db, actor.org_id, request) for c in match["customers"]}
    return request if ids <= allowed_customer_ids(db, actor) else None


def notifications(db, actor, agent_id):
    rows = db.scalars(_notices(db, actor, agent_id).order_by(Outbox.created_at.desc()).limit(30))
    results = []
    for notice in rows:
        entry = db.get(AuditLog, notice.payload["audit_id"])
        if not _visible_change(db, actor, entry):
            continue
        detail = entry.detail
        requester = db.get(User, entry.actor_id)
        event = db.get(TeamEvent, UUID(entry.target_id))
        undone = _undo_record(db, actor, entry.audit_id) if entry.action == CHANGE else None
        results.append({
            "notification_id": str(notice.event_id), "change_id": str(entry.audit_id),
            "operation": detail["operation"], "before": _labels(db, actor, detail["before"]),
            "after": _labels(db, actor, detail["after"]), "at": entry.created_at.isoformat(),
            "requester": requester.name if requester and requester.org_id == actor.org_id else None,
            "request": _request_visible(db, actor, detail["request"]),
            "acknowledged_at": notice.payload.get("acknowledged_at"), "undone": bool(undone),
            "can_undo": bool(entry.action == CHANGE and not undone and event
                             and cal.fingerprint(event) == detail["after_fingerprint"]),
        })
    return results


def acknowledge(db, actor, agent_id, notice_id):
    notice = db.scalar(_notices(db, actor, agent_id).where(Outbox.event_id == notice_id).with_for_update())
    if not notice or not _visible_change(db, actor, db.get(AuditLog, notice.payload["audit_id"])):
        raise ValueError("SCHEDULE_NOTICE_NOT_FOUND")
    if not notice.payload.get("acknowledged_at"):
        notice.payload = {**notice.payload, "acknowledged_at": datetime.now(timezone.utc).isoformat()}
    return notice.payload["acknowledged_at"]


def undo(db, actor, change_id):
    cal.calendar_lock(db, actor.org_id)
    entry = db.get(AuditLog, change_id)
    if not _visible_change(db, actor, entry) or entry.action != CHANGE:
        raise ValueError("SCHEDULE_CHANGE_NOT_FOUND")
    event = _row(db, actor, UUID(entry.target_id))
    if not event:
        raise ValueError("SCHEDULE_CHANGE_NOT_FOUND")
    if entry.actor_id != actor.user_id:
        agent = _actor_agent(db, actor)
        notice = db.scalar(_notices(db, actor, agent.agent_id).where(
            Outbox.payload["audit_id"].astext == str(change_id)
        )) if agent else None
        if not notice:
            raise ValueError("SCHEDULE_CHANGE_NOT_FOUND")
    # Prior participant or requester can repeat the same undo idempotently.
    if old := _undo_record(db, actor, change_id):
        return {"change_id": str(old.audit_id), "event_id": old.target_id, "status": "APPLIED"}
    if cal.fingerprint(event) != entry.detail["after_fingerprint"]:
        raise ValueError("EVENT_CHANGED_REQUERY_REQUIRED")
    before = entry.detail["before"]
    current = cal.event_snapshot(event)
    restored = before or {**current, "active": False}
    if restored["active"] and restored["start_date"]:  # 날짜 미정으로 되돌리기는 도착 날짜가 없어 충돌·방문 조건 대상 아님
        target =_state_for_changes(event, assignee_ids=restored["assignee_ids"])
        meta = db.get(EventPlanning, event.event_id, populate_existing=True)
        start, end = (date.fromisoformat(restored[k]) if restored[k] else None for k in ("start_date", "end_date"))
        _guard_destination(db, actor, target, start, end, restored["start_time"], meta)
    ids = set(current["assignee_ids"] or []) | set(restored["assignee_ids"] or [])
    recipients = _agents_for_members(db, actor, event, ids)
    return _record(db, actor, Change(event, current, restored, "UNDO", False, recipients),
                   entry.detail["source_run_id"], "일정 변경 되돌리기", undoes=change_id)


def dashboard_changes(db, actor, events):
    if not events:
        return {}
    fingerprints = {str(e.event_id): cal.fingerprint(e) for e in events}
    latest = (
        select(AuditLog).where(AuditLog.org_id == actor.org_id, AuditLog.action.in_((CHANGE, UNDO)),
                              AuditLog.target_id.in_(fingerprints))
        .ext(distinct_on(AuditLog.target_id)).order_by(AuditLog.target_id, AuditLog.audit_id.desc())
        .subquery()
    )
    rows = db.execute(select(latest.c.target_id, latest.c.detail, latest.c.created_at, User.name)
        .join(User, (User.user_id == latest.c.actor_id) & (User.org_id == actor.org_id)))
    return {
        target: {"by": name, "at": at.isoformat()}
        for target, detail, at, name in rows
        if detail["non_requester_changed"] and detail["after_fingerprint"] == fingerprints[target]
    }
