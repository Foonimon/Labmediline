"""REC-05(AF-07, 인터뷰 15 옵션 1) 공동 수행·업무 연결·KPI — 격리 PG18 합성 데이터, 외부 호출 없음."""
import random
import uuid
from datetime import date

from sqlalchemy import func, select

from app import kpi
from app.db import SessionLocal
from app.harness import tools, work_tools as wt
from app.models import Agent, AgentRun, ChatSession, Message, User, WorkActivity, WorkActivityRevision
from app.security import allowed_customer_ids
from tests.conftest import client_for


def _u(db, email):
    return db.scalar(select(User).where(User.email == email))


def _ctx(db, email):
    u = _u(db, email)
    ag = db.scalar(select(Agent).where(Agent.user_id == u.user_id))
    s = ChatSession(agent_id=ag.agent_id, user_id=u.user_id, org_id=u.org_id, title="합성 활동")
    db.add(s); db.flush()
    m = Message(session_id=s.session_id, seq=1, role="user", content="합성 활동 기록"); db.add(m); db.flush()
    run = AgentRun(org_id=u.org_id, agent_id=ag.agent_id, user_id=u.user_id, session_id=s.session_id, user_message_id=m.message_id,
                   request_id=uuid.uuid4().hex, status="RUNNING", policy_version="t", prompt_version="t", provider="test_gemini",
                   trace_id="trace-" + uuid.uuid4().hex)
    db.add(run); db.flush()
    return tools.ToolContext(db=db, user=u, allowed=allowed_customer_ids(db, u), trace_id=run.trace_id), u


def _day():
    return date(2035, random.randint(1, 12), random.randint(1, 28))


def _record(email, day, co=(), **kw):
    with SessionLocal() as db:
        ctx, u = _ctx(db, email)
        r = wt.record_activity(ctx, wt.RecordActivityIn(activity_type=kw.pop("activity_type", "VISIT"), occurred_on=day.isoformat(),
                                                         co_performer_user_ids=list(co), **kw))
        db.commit()
        return r


def _confirm(email, aid):
    r = client_for(email).post(f"/api/activities/{aid}/confirm")
    assert r.status_code == 200, r.text


def _kpi(email, day, scope, by=False):
    with SessionLocal() as db:
        return kpi.aggregate(db, _u(db, email), start=day, end=day, group="day", scope=scope, by_performer=by)


def test_two_and_three_person_co_performance_individual_each_team_unique():
    day = _day()
    with SessionLocal() as db:
        b, adm = _u(db, "staff.b@demo.local"), _u(db, "admin@demo.local")
        bid, aid_admin = b.user_id, adm.user_id
    r3 = _record("staff.a@demo.local", day, co=[bid, aid_admin], start_time="09:00", end_time="10:30")   # 3인
    r2 = _record("staff.a@demo.local", day, co=[bid], activity_type="REMOTE")                           # 2인, 시간 미기록
    assert r3["status"] == "OK" and r2["status"] == "OK"
    for r in (r3, r2):
        _confirm("staff.a@demo.local", r["records"][0]["activity_id"])
    assert {x["user_id"] for x in r3["records"][0]["co_performers"]} == {str(bid), str(aid_admin)}
    assert _kpi("staff.a@demo.local", day, "mine")["totals"]["confirmed"] == 2      # 주담당 2건
    assert _kpi("staff.b@demo.local", day, "mine")["totals"]["confirmed"] == 2      # 공동 수행 2건(각 1건)
    assert _kpi("admin@demo.local", day, "mine")["totals"]["confirmed"] == 1
    org = _kpi("admin@demo.local", day, "org")
    assert org["totals"]["confirmed"] == 2 and org["totals"]["participant_credits"] == 5   # 팀·전사 고유 2건, 개인 합계 5
    assert "공동 수행" in org["definitions"]["co_performance"]
    per = _kpi("admin@demo.local", day, "org", by=True)["items"]
    cnt = {}
    for x in per:
        cnt[x["performer_user_id"]] = cnt.get(x["performer_user_id"], 0) + x["count"]
    assert cnt[str(bid)] == 2 and cnt[str(aid_admin)] == 1 and sum(cnt.values()) == 5
    visit_b = [x for x in per if x["performer_user_id"] == str(bid) and x["activity_type"] == "VISIT"][0]
    remote_b = [x for x in per if x["performer_user_id"] == str(bid) and x["activity_type"] == "REMOTE"][0]
    assert visit_b["as_co_performer"] == 1 and visit_b["duration_min_sum"] == 90 and visit_b["with_duration"] == 1
    assert remote_b["duration_min_sum"] is None and remote_b["with_duration"] == 0                  # NULL 을 0 으로 보지 않음
    lst = client_for("staff.b@demo.local").get("/api/activities", params={"start": day.isoformat(), "end": day.isoformat()}).json()["items"]
    assert len(lst) == 2                                                                            # 공동 수행자 본인 목록에 보임


def test_retry_and_co_performer_duplicate_submission_blocked():
    day = _day()
    with SessionLocal() as db:
        bid = _u(db, "staff.b@demo.local").user_id
    first = _record("staff.a@demo.local", day, co=[bid], start_time="14:00")
    again = _record("staff.a@demo.local", day, co=[bid], start_time="14:00")                    # 재시도·중복 제출
    by_b = _record("staff.b@demo.local", day, start_time="14:00")                               # 공동 수행자가 같은 활동을 또 등록
    assert first["status"] == "OK" and again["status"] == "DUPLICATE_SUSPECT" and by_b["status"] == "DUPLICATE_SUSPECT"
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(WorkActivity).where(WorkActivity.occurred_on == day)) == 1
    dup_self = _record("staff.a@demo.local", day, co=[bid, bid], start_time="15:00")            # 같은 사람 두 번 → 1명
    assert len(dup_self["records"][0]["co_performers"]) == 1
    bad = _record("staff.a@demo.local", day, co=[uuid.uuid4()], start_time="16:00")
    assert bad["status"] == "ERROR" and bad["error"] == "CO_PERFORMER_INVALID"


def test_participant_correction_keeps_history_and_is_idempotent():
    day = _day()
    with SessionLocal() as db:
        bid, adm = _u(db, "staff.b@demo.local").user_id, _u(db, "admin@demo.local").user_id
    aid = _record("staff.a@demo.local", day, co=[bid, adm])["records"][0]["activity_id"]
    _confirm("staff.a@demo.local", aid)
    a = client_for("staff.a@demo.local")
    assert client_for("staff.b@demo.local").put(f"/api/activities/{aid}/participants", json={"co_performer_user_ids": []}).status_code == 404
    r = a.put(f"/api/activities/{aid}/participants", json={"co_performer_user_ids": [str(bid)], "note": "관리자는 실제 미참여"})
    assert r.status_code == 200 and [x["user_id"] for x in r.json()["co_performers"]] == [str(bid)]
    again = a.put(f"/api/activities/{aid}/participants", json={"co_performer_user_ids": [str(bid)]})
    assert again.json()["version"] == r.json()["version"]                                       # 재시도 → 새 버전 없음
    with SessionLocal() as db:
        revs = db.scalars(select(WorkActivityRevision).where(WorkActivityRevision.activity_id == uuid.UUID(aid))
                          .order_by(WorkActivityRevision.version)).all()
        assert revs[-1].note == "관리자는 실제 미참여" and len(revs[-1].before["co_performers"]) == 2   # 이전 참여자 보존
    assert _kpi("admin@demo.local", day, "mine")["totals"]["confirmed"] == 0
    assert _kpi("staff.b@demo.local", day, "mine")["totals"]["confirmed"] == 1


def test_department_snapshot_survives_department_change():
    from app import activity_participants as ap
    day = _day()
    dept = "합성부서" + uuid.uuid4().hex[:4]
    with SessionLocal() as db:
        b = _u(db, "staff.b@demo.local")
        old, b.department = b.department, dept
        db.commit()
        bid = b.user_id
    try:
        aid = _record("staff.a@demo.local", day, co=[bid])["records"][0]["activity_id"]
        with SessionLocal() as db:
            db.get(User, bid).department = dept + "-이동"
            db.commit()
            hit = db.scalar(select(func.count()).select_from(WorkActivity).where(ap.department_clause(dept), WorkActivity.occurred_on == day))
            assert hit == 1                                                                         # 기록 당시 부서로 팀 집계
            assert db.get(WorkActivity, uuid.UUID(aid)).co_performer_ids[0]["department"] == dept
    finally:
        with SessionLocal() as db:
            db.get(User, bid).department = old
            db.commit()


def test_links_and_incident_unit_separate_from_visits():
    from app.models import Customer, ServiceReport
    day = _day()
    with SessionLocal() as db:
        u = _u(db, "staff.a@demo.local")
        rep = db.scalar(select(ServiceReport).where(ServiceReport.org_id == u.org_id).limit(1))
        rid = rep.report_id
    bad = _record("staff.a@demo.local", day, links=[wt.ActivityLinkIn(target_type="CONSULT", target_id=uuid.uuid4())])
    assert bad["status"] == "ERROR" and bad["error"] == "LINK_TARGET_NOT_FOUND"
    half = _record("staff.a@demo.local", day, incident_ref_type="SERVICE_REPORT")
    assert half["error"] == "INCIDENT_REF_INVALID"
    v1 = _record("staff.a@demo.local", day, start_time="09:00", incident_ref_type="SERVICE_REPORT", incident_ref_id=rid,
                 links=[wt.ActivityLinkIn(target_type="REPORT", target_id=rid)])
    v2 = _record("staff.a@demo.local", day, start_time="13:00", incident_ref_type="SERVICE_REPORT", incident_ref_id=rid)
    for v in (v1, v2):
        assert v["status"] == "OK", v
        _confirm("staff.a@demo.local", v["records"][0]["activity_id"])
    assert v1["records"][0]["links"] == [{"target_type": "REPORT", "target_id": str(rid)}]
    t = _kpi("staff.a@demo.local", day, "mine")["totals"]
    assert t["confirmed"] == 2 and t["incidents"] == 1 and t["activities_with_incident"] == 2         # 방문 2건, 장애 사건 1건
