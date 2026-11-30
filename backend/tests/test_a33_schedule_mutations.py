"""Durable direct schedule contracts, with synthetic staff and no provider requests."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app import jobs
from app.config import get_settings
from app.db import SessionLocal
from app.harness import practical, schedule_mutations as mutations, schedule_runtime as calendar, tools
from app.models import Agent, AgentRun, AuditLog, ChatSession, Customer, Message, TeamEvent, TeamMember, User, UserCustomerScope
from tests.test_h01_s014 import scenario  # noqa: F401


@pytest.fixture
def schedule(scenario, monkeypatch):  # noqa: F811
    data, staff_client, recipient_client = scenario
    email = f"h01-staff-{data['suffix']}@demo.local"
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_planner_gemini_enabled", True)
    monkeypatch.setattr(settings, "llm_planner_live_enabled", True)
    monkeypatch.setattr(settings, "test_ai_enabled", True)
    monkeypatch.setattr(settings, "test_ai_gemini_api_key", "synthetic-only")
    monkeypatch.setattr(settings, "test_ai_users", email)
    with SessionLocal() as db:
        staff = db.scalar(select(User).where(User.email == email))
        recipient = db.scalar(select(User).where(User.email == f"h01-admin-{data['suffix']}@demo.local"))
        member = TeamMember(org_id=staff.org_id, name="합성담당자", user_id=recipient.user_id)
        db.add(member)
        customer = db.get(Customer, UUID(data["ref"]))
        db.flush()
        tomorrow = practical.today() + timedelta(days=1)
        event = TeamEvent(org_id=staff.org_id, title=customer.canonical_name, kind="VISIT", start_date=tomorrow,
                          start_time="14:00", assignee_ids=[str(member.member_id)], customer_id=customer.customer_id,
                          created_by=recipient.user_id)
        db.add(event)
        db.flush()
        values = (staff.user_id, recipient.user_id, member.member_id, event.event_id, customer.customer_id,
                  tomorrow, calendar.fingerprint(event), staff_client, recipient_client)
        db.commit()
    return values


@contextmanager
def run_for(db, actor, request, *, session=None, source_run=None):
    agent = db.scalar(select(Agent).where(Agent.user_id == actor.user_id))
    if not session:
        session = ChatSession(org_id=actor.org_id, user_id=actor.user_id, agent_id=agent.agent_id)
        db.add(session)
        db.flush()
    msg = Message(session_id=session.session_id, seq=3 if source_run else 1, role="user", content=request)
    db.add(msg)
    db.flush()
    run = AgentRun(org_id=actor.org_id, user_id=actor.user_id, session_id=session.session_id,
                   agent_id=agent.agent_id, user_message_id=msg.message_id, request_id=uuid4().hex,
                   status="MODEL", policy_version=agent.policy_version, prompt_version="test",
                   provider="test_gemini", trace_id=uuid4().hex)
    db.add(run)
    db.flush()
    task = jobs.enqueue(db, org_id=actor.org_id, kind="AGENT_RUN", ref_id=run.run_id,
                        key=f"test-calendar:{run.run_id}", user_id=actor.user_id, session_id=session.session_id)
    task.status, task.locked_by, task.attempts = "RUNNING", jobs.WORKER_ID, 1
    task.lease_until = datetime.now(timezone.utc) + timedelta(minutes=5)
    db.flush()
    tokens = jobs.current_job.set(task.job_id), jobs.current_attempt.set(1)
    try:
        yield run, session
    finally:
        jobs.current_job.reset(tokens[0])
        jobs.current_attempt.reset(tokens[1])
        task.status = "SUCCEEDED"


def apply(db, actor, run, *operations):
    return tools.execute(tools.ToolContext(db, actor, set(), run.trace_id, calendar_run_id=run.run_id),
                         "apply_schedule", {"operations": list(operations)})


def move(event_id, fingerprint, day):
    return {"operation": "UPDATE", "event_id": str(event_id), "expected_fingerprint": fingerprint,
            "start_date": day.isoformat()}


def test_other_assignee_move_notice_ack_undo_and_idempotency(schedule):
    actor_id, recipient_id, _, event_id, _, tomorrow, fingerprint, staff, recipient = schedule
    destination = tomorrow + timedelta(days=1)
    request = "합성담당자의 내일 방문을 모레로 옮겨줘"
    with SessionLocal() as db:
        actor = db.get(User, actor_id)
        with run_for(db, actor, request) as (run, _):
            outcome = apply(db, actor, run, move(event_id, fingerprint, destination))
            assert outcome["status"] == "OK", outcome
            receipt = outcome["records"][0]
            assert receipt["before"]["start_date"] == tomorrow.isoformat()
            assert receipt["after"]["start_date"] == destination.isoformat()
            assert apply(db, actor, run, move(event_id, fingerprint, destination))["error"] == "SCHEDULE_ALREADY_MUTATED"
        db.commit()

    notices = recipient.get("/api/personal-agent").json()["schedule_notifications"]
    assert len(notices) == 1
    notice = notices[0]
    assert notice["request"] == request
    assert notice["after"]["assignees"] == ["합성담당자"]
    assert notice["before"]["start_date"] == tomorrow.isoformat()
    assert notice["can_undo"] is True
    assert staff.get("/api/personal-agent").json()["schedule_notifications"] == []
    ack = f"/api/personal-agent/schedule-notifications/{notice['notification_id']}/acknowledge"
    assert staff.post(ack).status_code == 404
    ack_first = recipient.post(ack)
    assert ack_first.status_code == 200
    assert ack_first.json() == recipient.post(ack).json()
    events = recipient.get(f"/api/team/events?start={tomorrow}&end={destination}").json()["items"]
    assert next(e for e in events if e["event_id"] == str(event_id))["changed_by_other"]
    undo = f"/api/team/events/changes/{receipt['change_id']}/undo"
    assert recipient.post(undo).status_code == 200
    assert staff.post(undo).status_code == 200
    with SessionLocal() as db:
        assert db.get(TeamEvent, event_id).start_date == tomorrow
        assert len(list(db.scalars(select(AuditLog).where(AuditLog.target_id == str(event_id))))) == 2


def test_protected_preview_confirms_once_and_only_current_snapshot(schedule):
    actor_id, _, _, event_id, _, tomorrow, _, _, _ = schedule
    with SessionLocal() as db:
        actor = db.get(User, actor_id)
        event = db.get(TeamEvent, event_id)
        event.status = "DONE"
        db.flush()
        with run_for(db, actor, "합성담당자의 내일 방문을 모레로 옮겨줘") as (run, session):
            r = apply(db, actor, run, move(event_id, calendar.fingerprint(event), tomorrow + timedelta(days=1)))
            assert r["records"][0]["status"] == "AWAITING_CONFIRMATION", r
            assert event.start_date == tomorrow
        run.status = "NEEDS_INPUT"
        run.retrieval = {"llm_plan": {"reason": "AWAITING_SCHEDULE_MUTATION_CONFIRMATION"}}
        with run_for(db, actor, "일정 제안 확정", session=session, source_run=run) as (confirmation, _):
            pending = session.context[mutations.PENDING]
            ans = mutations.confirm(db, actor, session, confirmation, pending)
            assert ans["status"] == "COMPLETED", ans
            assert event.start_date == tomorrow + timedelta(days=1)
            assert mutations.confirm(db, actor, session, confirmation, pending)["status"] == "NEEDS_INPUT"
        db.rollback()


def test_denies_unrelated_request_ambiguous_reference_and_scoped_recipient(schedule):
    actor_id, recipient_id, member_id, event_id, customer_id, tomorrow, fingerprint, _, _ = schedule
    destination = tomorrow + timedelta(days=1)
    with SessionLocal() as db:
        actor = db.get(User, actor_id)
        recipient = db.get(User, recipient_id)
        event = db.get(TeamEvent, event_id)
        recipient.role = "STAFF"
        hidden = Customer(org_id=actor.org_id, canonical_name="합성범위병원")
        db.add(hidden)
        db.flush()
        db.add(UserCustomerScope(user_id=recipient.user_id, customer_id=hidden.customer_id))
        statements = (
            ("합성담당자의 내일 방문을 취소해도 될까?", "EXPLICIT_SCHEDULE_REQUEST_REQUIRED"),
            ("그 일정을 모레로 옮겨줘", "SCHEDULE_TARGET_AMBIGUOUS"),
            ("합성담당자의 내일 방문을 모레로 옮겨줘", "SCHEDULE_RECIPIENT_SCOPE_DENIED"),
        )
        for request, expected in statements:
            with run_for(db, actor, request) as (run, _):
                outcome = apply(db, actor, run, move(event_id, fingerprint, destination))
                assert outcome.get("error") == expected, outcome
                assert event.start_date == tomorrow
        with run_for(db, actor, "모레 합성담당자 연락 잡아줘") as (run, _):
            create = {"operation": "CREATE", "kind": "VISIT", "member_id": str(member_id),
                      "customer_id": str(customer_id), "start_date": destination.isoformat()}
            assert apply(db, actor, run, create)["error"] == "SCHEDULE_TARGET_KIND_MISMATCH"
        db.rollback()


def test_batch_preview_rolls_back_every_change_on_conflict(schedule):
    actor_id, _, _, event_id, _, tomorrow, fingerprint, _, _ = schedule
    destination = tomorrow + timedelta(days=1)
    with SessionLocal() as db:
        actor = db.get(User, actor_id)
        event = db.get(TeamEvent, event_id)
        second = TeamEvent(org_id=actor.org_id, title="합성본인점검", kind="VISIT", start_date=tomorrow,
                           start_time="14:00", assignee_ids=[], customer_id=event.customer_id,
                           created_by=actor.user_id)
        db.add(second)
        db.flush()
        request = f"합성담당자의 내일 방문을 모레로 옮겨줘, 그리고 {second.event_id} 내일 방문도 모레로 옮겨줘"
        with run_for(db, actor, request) as (run, session):
            outcome = apply(db, actor, run, move(event_id, fingerprint, destination),
                            move(second.event_id, calendar.fingerprint(second), destination))
            assert outcome["records"][0]["status"] == "AWAITING_CONFIRMATION", outcome
            assert event.start_date == second.start_date == tomorrow
        run.status = "NEEDS_INPUT"
        run.retrieval = {"llm_plan": {"reason": "AWAITING_SCHEDULE_MUTATION_CONFIRMATION"}}
        db.add(TeamEvent(org_id=actor.org_id, title="합성충돌", kind="MEETING", start_date=destination,
                         assignee_ids=[], created_by=actor.user_id))
        with run_for(db, actor, "일정 제안 확정", session=session, source_run=run) as (confirmation, _):
            result = mutations.confirm(db, actor, session, confirmation, session.context[mutations.PENDING])
            assert result["blocks"]["reason"] == "DESTINATION_CONFLICT"
        assert event.start_date == second.start_date == tomorrow
        db.rollback()


def test_ordinal_cannot_select_a_different_fresh_event(schedule):
    actor_id, _, _, event_id, _, tomorrow, fingerprint, _, _ = schedule
    with SessionLocal() as db:
        actor = db.get(User, actor_id)
        event = db.get(TeamEvent, event_id)
        other = TeamEvent(org_id=actor.org_id, title="합성다른방문", kind="VISIT", start_date=tomorrow,
                          assignee_ids=[], customer_id=event.customer_id, created_by=actor.user_id)
        db.add(other)
        db.flush()
        with run_for(db, actor, "내일 팀 일정 조회해줘") as (run, session):
            db.add(Message(session_id=session.session_id, seq=2, role="assistant", content="합성 조회 결과",
                           content_blocks={"kind": "schedule_list", "schedule_refs": [calendar.ref(other), calendar.ref(event)]}))
        with run_for(db, actor, "첫 번째 일정을 모레로 옮겨줘", session=session, source_run=run) as (move_run, _):
            result = apply(db, actor, move_run, move(event_id, fingerprint, tomorrow + timedelta(days=1)))
            assert result["error"] == "SCHEDULE_TARGET_AMBIGUOUS"
        assert event.start_date == other.start_date == tomorrow
        db.rollback()


def test_explicit_confirmation_receipt_hidden_after_requester_scope_revoked(schedule):
    actor_id, _, _, event_id, customer_id, tomorrow, _, _, _ = schedule
    with SessionLocal() as db:
        actor = db.get(User, actor_id)
        event = db.get(TeamEvent, event_id)
        event.status = "DONE"
        db.flush()
        with run_for(db, actor, "합성담당자의 내일 방문을 모레로 옮겨줘") as (run, session):
            arg = move(event_id, calendar.fingerprint(event), tomorrow + timedelta(days=1))
            assert apply(db, actor, run, arg)["records"][0]["status"] == "AWAITING_CONFIRMATION"
        run.status = "NEEDS_INPUT"
        run.retrieval = {"llm_plan": {"reason": "AWAITING_SCHEDULE_MUTATION_CONFIRMATION"}}
        with run_for(db, actor, "일정 제안 확정", session=session, source_run=run) as (confirm_run, _):
            outcome = mutations.confirm(db, actor, session, confirm_run, session.context[mutations.PENDING])
            assert outcome["status"] == "COMPLETED"
        assert calendar.historical_visible(db, actor, outcome["blocks"])
        db.delete(db.get(UserCustomerScope, (actor_id, customer_id)))
        db.flush()
        assert not calendar.historical_visible(db, actor, outcome["blocks"])
        db.rollback()


def test_direct_mode_multi_person_request_applies_without_batch_preview(schedule, monkeypatch):
    """Owner 2026-12-01: AI 직접 대화는 여러 명·여러 건 요청도 바로 등록(완료·휴가 일정만 확인)."""
    actor_id, _, member_id, _, customer_id, tomorrow, _, _, _ = schedule
    monkeypatch.setattr(get_settings(), "chat_agent_mode", "direct")
    monkeypatch.setattr(get_settings(), "llm_planner_gemini_enabled", False)
    with SessionLocal() as db:
        actor = db.get(User, actor_id)
        visit = {"operation": "CREATE", "title": "합성 방문", "kind": "VISIT", "start_date": (tomorrow + timedelta(days=2)).isoformat(),
                 "customer_id": str(customer_id), "member_id": str(member_id)}
        with run_for(db, actor, "노송 쪽 내일 두 건 잡아줘") as (run, _):  # 원문에 이름·제목이 없어도 AI 해석대로 등록
            out = apply(db, actor, run, visit, {**visit, "start_date": (tomorrow + timedelta(days=3)).isoformat()})
            assert out["status"] == "OK", out.get("error")
            assert len(out["records"]) == 2 and all(r["operation"] == "CREATE" for r in out["records"]), out
        db.rollback()
