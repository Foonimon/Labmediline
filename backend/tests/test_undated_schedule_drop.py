"""Owner 2026-12-08: 날짜 미정 일정 → 캘린더 끌어 놓기(합성 조직·합성 데이터만)."""
from datetime import timedelta
import uuid

from sqlalchemy import select

from app.db import SessionLocal
from app.harness import practical
from app.models import Agent, AuditLog, Outbox, TeamEvent, TeamMember, User
from tests.test_h01_s014 import scenario  # noqa: F401


def tomorrow():
    return practical.today() + timedelta(days=1)


def undated(client, **kw):
    r = client.post("/api/team/events", json={"title": "합성 미정 연락", "kind": "CONTACT", "start_date": None, **kw})
    assert r.status_code == 200, r.text
    e = r.json()
    assert e["start_date"] is None and len(e["fingerprint"]) == 64
    return e


def drop(client, e, day=None, **kw):
    return client.post(f"/api/team/events/{e['event_id']}/schedule",
                       json={"start_date": (day or tomorrow()).isoformat(), "expected_fingerprint": e["fingerprint"], **kw})


def listed(client, event_id):
    day = tomorrow().isoformat()
    items = client.get("/api/team/events", params={"start": day, "end": day}).json()["items"]
    return next((x for x in items if x["event_id"] == event_id), None)


def row(event_id):
    with SessionLocal() as db:
        return db.get(TeamEvent, uuid.UUID(event_id))


def test_drop_sets_date_with_audit_notice_and_undo(scenario):  # noqa: F811
    d, staff, admin = scenario
    with SessionLocal() as db:
        recipient = db.scalar(select(User).where(User.email == f"h01-admin-{d['suffix']}@demo.local"))
        m = TeamMember(org_id=recipient.org_id, name="합성담당", user_id=recipient.user_id)
        db.add(m)
        db.commit()
        mid = str(m.member_id)
        agent_id = db.scalar(select(Agent.agent_id).where(Agent.user_id == recipient.user_id))
    e = undated(staff, customer_id=d["ref"], kind="VISIT", assignee_ids=[mid])
    seen = listed(staff, e["event_id"])
    assert seen and seen["start_date"] is None and seen["fingerprint"] == e["fingerprint"]
    r = drop(staff, e, start_time="10:30")
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["event"]["start_date"] == tomorrow().isoformat() and out["event"]["start_time"] == "10:30"
    assert out["event"]["fingerprint"] != e["fingerprint"]
    assert row(e["event_id"]).start_date == tomorrow()
    with SessionLocal() as db:
        change = db.get(AuditLog, int(out["change_id"]))
        assert change.target_id == e["event_id"] and change.detail["before"]["start_date"] is None
        assert change.detail["after"]["start_date"] == tomorrow().isoformat() and change.detail["non_requester_changed"]
        assert db.scalar(select(AuditLog).where(AuditLog.action == "team_event.undated_drop", AuditLog.target_id == e["event_id"]))
        assert db.scalar(select(Outbox).where(Outbox.payload["agent_id"].astext == str(agent_id),
                                              Outbox.payload["audit_id"].astext == out["change_id"]))
    # 다른 담당자 화면에 '타인이 변경함' 표시(기존 대시보드 변경 표시 재사용)
    assert listed(admin, e["event_id"])["changed_by_other"]
    # 되돌리기 → 다시 날짜 미정(방문 일정도 도착 날짜가 없으므로 되돌릴 수 있음)
    u = staff.post(f"/api/team/events/changes/{out['change_id']}/undo")
    assert u.status_code == 200, u.text
    assert row(e["event_id"]).start_date is None


def test_drop_denied_outside_customer_scope_and_other_org(scenario, staff_a):  # noqa: F811
    d, staff, admin = scenario
    e = undated(admin, customer_id=d["forbidden"], kind="VISIT")
    r = drop(staff, e)
    assert r.status_code == 404 and r.json()["detail"]["code"] == "EVENT_DENIED"
    assert drop(staff_a, e).status_code == 404  # 다른 조직 직원
    assert row(e["event_id"]).start_date is None
    with SessionLocal() as db:
        assert not db.scalar(select(AuditLog).where(AuditLog.target_id == e["event_id"],
                                                    AuditLog.action == "team_event.gemini_change"))


def test_drop_conflict_keeps_item_undated(scenario):  # noqa: F811
    d, staff, _ = scenario
    busy = staff.post("/api/team/events", json={"title": "합성 기존", "kind": "CONTACT", "start_date": tomorrow().isoformat()})
    assert busy.status_code == 200, busy.text
    e = undated(staff)
    r = drop(staff, e)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "DESTINATION_CONFLICT"
    assert "다른 일정" in r.json()["detail"]["message"]
    assert row(e["event_id"]).start_date is None
    assert drop(staff, e, day=tomorrow() + timedelta(days=1)).status_code == 200


def test_drop_stale_fingerprint_already_scheduled_and_past(scenario):  # noqa: F811
    d, staff, admin = scenario
    e = undated(staff)
    assert admin.patch(f"/api/team/events/{e['event_id']}", json={"note": "합성 메모 변경"}).status_code == 200
    r = drop(staff, e)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "EVENT_CHANGED_REQUERY_REQUIRED"
    assert row(e["event_id"]).start_date is None
    fresh = listed(staff, e["event_id"])
    past = drop(staff, fresh, day=practical.today() - timedelta(days=1))
    assert past.status_code == 400 and past.json()["detail"]["code"] == "DESTINATION_PAST"
    ok = drop(staff, fresh, day=tomorrow() + timedelta(days=3))
    assert ok.status_code == 200, ok.text
    again = drop(staff, ok.json()["event"])
    assert again.status_code == 409 and again.json()["detail"]["code"] == "ALREADY_SCHEDULED"
    done = undated(staff, status="DONE")
    p = drop(staff, done, day=tomorrow() + timedelta(days=5))
    assert p.status_code == 409 and p.json()["detail"]["code"] == "EVENT_PROTECTED"
