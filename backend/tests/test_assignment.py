"""v2.4 (Owner 2026-12-15): 엔지니어 배정 추천 — 그날 방문 병원 기준 거리·이동 시간(직선 추정), 제외 없이 가까운 순,
배정 담당 관리자 에이전트 탭으로(Owner 제외), 배정은 바꾸지 않음. 합성."""
import uuid
from datetime import date

from sqlalchemy import select

from app import assignment as asg
from app.config import get_settings
from app.db import SessionLocal
from app.models import Customer, PracticalTask, TeamEvent, TeamMember, User
from tests.conftest import client_for
from tests.test_hermes_bridge import cfg  # noqa: F401
from tests.test_hermes_owner_actions import _call, _running_instruct


def test_recommend_sorts_all_engineers_and_sends_to_manager(cfg, monkeypatch):
    day = __import__('app.harness.practical', fromlist=['today']).today() + __import__('datetime').timedelta(days=10)   # 14일 안(추천 대상 기간)
    tag = uuid.uuid4().hex[:6]
    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.email == "admin@demo.local"))
        org = admin.org_id
        cs = []
        for i, (lat, lng) in enumerate([(37.50, 127.00), (37.51, 127.01), (37.70, 127.30), (37.505, 127.005)]):
            c = Customer(org_id=org, canonical_name=f"합성배정병원{i}-{tag}", region="합성구")
            db.add(c); db.flush()
            cs.append(c)
        staff = client_for("staff.a@demo.local")
        mids = []
        for n in ("가", "나", "다", "라"):
            m = TeamMember(org_id=org, name=f"합성엔지니어{n}{tag}", title="", sort_order=900)
            db.add(m); db.flush()
            mids.append(str(m.member_id))
        db.commit()
        cids = [str(c.customer_id) for c in cs]
    for i, (lat, lng) in enumerate([(37.50, 127.00), (37.51, 127.01), (37.70, 127.30)]):
        assert staff.put(f"/api/customers/{cids[i]}/location", json={"lat": lat, "lng": lng}).status_code == 200
    assert staff.put(f"/api/customers/{cids[3]}/location", json={"lat": 37.505, "lng": 127.005}).status_code == 200
    assert staff.put(f"/api/customers/{cids[3]}/location", json={"lat": 137, "lng": 1}).status_code == 422
    assert staff.get(f"/api/customers/{cids[3]}").json()["customer"]["location"] == {"lat": 37.505, "lng": 127.005}
    with SessionLocal() as db:
        aid = db.scalar(select(User.user_id).where(User.email == "admin@demo.local"))
        mk = lambda title, kind, cust, who: TeamEvent(org_id=org, title=f"{title}{tag}", kind=kind, start_date=day, start_time="09:00",   # noqa: E731
                                                      assignee_ids=who, customer_id=uuid.UUID(cust) if cust else None, created_by=aid, status="TODO")
        db.add(mk("합성가방문", "VISIT", cids[0], [mids[0]]))    # 가: 대상 옆(약 0.7km)
        db.add(mk("합성나방문", "VISIT", cids[1], [mids[1]]))    # 나: 약 0.7km 다른 쪽
        db.add(mk("합성다방문", "VISIT", cids[2], [mids[2]]))    # 다: 멀리(약 34km)
        db.add(mk("합성라휴가", "LEAVE", None, [mids[3]]))       # 라: 휴가 — 그래도 후보에 포함
        target = mk("합성대상", "VISIT", cids[3], [])
        db.add(target); db.commit()
        tid = str(target.event_id)
    try:
        with SessionLocal() as db:
            rec = asg.recommend(db, db.get(TeamEvent, uuid.UUID(tid)))
        mine = [r for r in rec["candidates"] if r["member_id"] in mids]
        assert len(mine) == 4                                                            # 제외 없음
        order = [r["member_id"] for r in mine]
        assert set(order[:2]) == {mids[0], mids[1]} and order[2] == mids[2] and order[3] == mids[3]
        far = next(r for r in mine if r["member_id"] == mids[2])
        assert 25 < far["km"] < 45 and far["minutes"] > 30 and "추정" in far["method"] and far["from"].startswith("합성배정병원2")
        assert next(r for r in mine if r["member_id"] == mids[3])["on_leave"] is True
        assert staff.get(f"/api/team/events/{tid}/recommend").status_code == 403         # 일반 직원 불가
        assert client_for("admin@demo.local").get(f"/api/team/events/{tid}/recommend").status_code == 200
        with SessionLocal() as db:                                                       # 배정 담당 미지정 → 보낼 곳 없음(엉뚱한 관리자에게 안 감)
            if not asg.managers(db, org):
                assert asg.pending(db, org, 500) == []
        monkeypatch.setattr(get_settings(), "assignment_manager_emails", "staff.b@demo.local")   # 배정 담당(역할) = 설정
        with SessionLocal() as db:
            assert tid in [str(e.event_id) for e in asg.pending(db, org, 500)]
        err, _m = _call(cfg, "recommend_assignment", {"event_id": tid})
        assert err                                                                        # 지시·자동 점검 중에만
        jid = _running_instruct()
        try:
            err, out = _call(cfg, "recommend_assignment", {"event_id": tid})
            assert not err and out["sent"][0]["sent_to"][0]["name"], out
        finally:
            with SessionLocal() as db:
                from app.models import WorkJob
                db.get(WorkJob, jid).status = "SUCCEEDED"; db.commit()
        b = client_for("staff.b@demo.local").get("/api/questions/mine").json()["items"]
        q = next(x for x in b if x["ref"] == "assign:" + tid)
        assert q["link"] == "/dashboard" and "가까운 순" in q["context"] and "km" in q["context"]
        assert not any(x["ref"] == "assign:" + tid for x in client_for("admin@demo.local").get("/api/questions/mine").json()["items"])   # Owner 에게는 안 감
        with SessionLocal() as db:
            assert db.get(TeamEvent, uuid.UUID(tid)).assignee_ids == []                     # 배정은 바꾸지 않음
            assert tid not in [str(e.event_id) for e in asg.pending(db, org, 500)]        # 보낸 건 다시 대기 아님
    finally:
        with SessionLocal() as db:
            for e in db.scalars(select(TeamEvent).where(TeamEvent.title.like(f"합성%{tag}"))):
                db.delete(e)
            for t in db.scalars(select(PracticalTask).where(PracticalTask.follow_up == "assign:" + tid)):
                t.status = "CANCELLED"
            for m in mids:
                db.delete(db.get(TeamMember, uuid.UUID(m)))
            db.flush()
            for c in cids:   # 합성 거래처는 지운다(비활성으로 남기면 '권한 안 아무 거래처'를 고르는 다른 시험이 흔들림)
                db.delete(db.get(Customer, uuid.UUID(c)))
            db.commit()


def test_nearby_same_model_customers_exact_model_and_distance():
    """v2.3 R-MAP-01 유지분: 같은 모델(정확 일치) 장비를 쓰는 가까운 거래처 거리순, 좌표 없는 곳은 건수만."""
    from app.models import Device
    tag = uuid.uuid4().hex[:6]
    with SessionLocal() as db:
        org = db.scalar(select(User.org_id).where(User.email == "admin@demo.local"))
        spots = [(37.50, 127.00), (37.52, 127.02), (37.60, 127.10), None, (37.501, 127.001)]
        cs, devs = [], []
        for i, loc in enumerate(spots):
            c = Customer(org_id=org, canonical_name=f"합성근처{i}-{tag}", region="합성구",
                         attributes={"location": {"lat": loc[0], "lng": loc[1]}} if loc else None)
            db.add(c); db.flush(); cs.append(c)
        mdl = f"ZM-{tag}S"
        for i, c in enumerate(cs):
            d = Device(org_id=org, customer_id=c.customer_id, model=(f"ZM-{tag}E" if i == 4 else mdl), serial_no=f"SN{tag}{i}", status="ACTIVE")
            db.add(d); devs.append(d)
        db.commit()
        ids = [c.customer_id for c in cs]
    try:
        r = client_for("staff.a@demo.local").get(f"/api/customers/{ids[0]}/nearby-same-model").json()
        names = [x["customer"] for x in r["items"]]
        assert names == [f"합성근처1-{tag}", f"합성근처2-{tag}"]                          # 가까운 순, 다른 모델(…E, 가장 가까워도) 제외
        assert r["without_location"] == 1 and r["items"][0]["km"] < r["items"][1]["km"] and "추정" in r["items"][0]["method"]
        r2 = client_for("staff.a@demo.local").get(f"/api/customers/{ids[0]}/nearby-same-model", params={"model": f"zm {tag}e"}).json()
        assert [x["customer"] for x in r2["items"]] == [f"합성근처4-{tag}"]               # 구분자·대소문자만 무시한 정확 일치
    finally:
        with SessionLocal() as db:
            for d in db.scalars(select(Device).where(Device.serial_no.like(f"SN{tag}%"))):
                db.delete(d)
            db.flush()
            for cid in ids:
                db.delete(db.get(Customer, cid))
            db.commit()


def test_managers_by_name_with_title(monkeypatch):
    """배정 담당을 이름(직함 포함)으로 지정 — 운영 변수 ASSIGNMENT_MANAGERS(실명은 저장소에 두지 않음). 못 찾은 이름은 보내지 않음."""
    with SessionLocal() as db:
        org = db.scalar(select(User.org_id).where(User.email == "admin@demo.local"))
        b = db.scalar(select(User).where(User.email == "staff.b@demo.local"))
    monkeypatch.setattr(get_settings(), "assignment_managers", f"{b.name} 차장, 없는사람{uuid.uuid4().hex[:4]} 부장")
    with SessionLocal() as db:
        found, missing = asg.resolve_managers(db, org)
        assert [u.email for u in found] == ["staff.b@demo.local"] and len(missing) == 1
        assert [u.email for u in asg.managers(db, org)] == ["staff.b@demo.local"]
