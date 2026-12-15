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


def test_recommend_duty_conflict_route_unknown_location_and_refresh(monkeypatch):
    """지시서 §9.3: 엔지니어와 다른 직무 구분(엔지니어 전원 후보), 같은 시간대 일정·휴가 충돌 표시, 방문 시각 직전 방문지에서 출발·직후
    방문지까지 동선, 좌표 미확인 명확 표시, 보낸 뒤 일정·위치가 바뀌면 다시 추천(이전 미답 추천은 대체). 직선거리는 '추정' 표기. 합성."""
    from datetime import datetime, timedelta, timezone
    from app.harness import practical
    day = practical.today() + timedelta(days=9)
    tag = uuid.uuid4().hex[:6]
    monkeypatch.setattr(get_settings(), "assign_engineer_keywords", f"엔지니어{tag}")
    monkeypatch.setattr(get_settings(), "assignment_manager_emails", "staff.b@demo.local")
    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.email == "admin@demo.local"))
        org = admin.org_id
        cs = []
        for i, loc in enumerate([(37.50, 127.00), (37.60, 127.10), None, (37.505, 127.005)]):
            c = Customer(org_id=org, canonical_name=f"합성동선병원{i}-{tag}", region="합성동", attributes={"location": {"lat": loc[0], "lng": loc[1]}} if loc else {})
            db.add(c); db.flush(); cs.append(c)
        eng = TeamMember(org_id=org, name=f"합성엔지{tag}", title=f"엔지니어{tag}", sort_order=901)
        eng2 = TeamMember(org_id=org, name=f"합성엔지둘{tag}", title=f"엔지니어{tag}", sort_order=902)
        sales = TeamMember(org_id=org, name=f"합성영업{tag}", title="영업", sort_order=903)
        db.add_all([eng, eng2, sales]); db.flush()
        mk = lambda title, kind, cust, who, t: TeamEvent(org_id=org, title=f"{title}{tag}", kind=kind, start_date=day, start_time=t,   # noqa: E731
                                                         assignee_ids=who, customer_id=cust.customer_id if cust else None, created_by=admin.user_id, status="TODO")
        db.add(mk("합성오전", "VISIT", cs[0], [str(eng.member_id)], "09:00"))      # 직전 방문지(가까움)
        db.add(mk("합성오후", "VISIT", cs[1], [str(eng.member_id)], "15:00"))      # 직후 방문지
        db.add(mk("합성겹침", "VISIT", cs[2], [str(eng2.member_id)], "10:30"))     # 같은 시간대 + 좌표 없음
        target = mk("합성대상", "VISIT", cs[3], [], "11:00")
        db.add(target); db.commit()
        tid, ids = target.event_id, [str(cs[i].customer_id) for i in range(4)]
        mids = [str(eng.member_id), str(eng2.member_id), str(sales.member_id)]
    try:
        with SessionLocal() as db:
            rec = asg.recommend(db, db.get(TeamEvent, tid))
        by = {r["member_id"]: r for r in rec["candidates"]}
        assert mids[2] not in by and mids[2] in [x["member_id"] for x in rec["other_duties"]]          # 다른 직무는 후보 밖(참고 표시)
        e1, e2 = by[mids[0]], by[mids[1]]
        assert e1["duty"] == "ENGINEER" and e1["from"].startswith("합성동선병원0") and e1["from_time"] == "09:00" and "직전" in e1["basis"]
        assert e1["next_stop"]["to"].startswith("합성동선병원1") and e1["next_stop"]["km"] > 5 and e1["conflicts"] == []
        assert e2["km"] is None and e2["location_status"] == "ORIGIN_UNKNOWN" and "미확인" in e2["basis"] and e2["conflicts"] == [f"10:30 합성겹침{tag}"]
        assert "실제 도로 이동 시간 아님" in rec["distance_note"] and "추정" in e1["method"]
        b = client_for("staff.b@demo.local")
        with SessionLocal() as db:
            out = asg.deliver(db, admin, db.get(TeamEvent, tid)); db.commit()
        assert out["refresh"] is False
        q = next(x for x in b.get("/api/questions/mine").json()["items"] if x["ref"] == f"assign:{tid}")
        assert "직선" in q["context"] and "충돌: 10:30" in q["context"] and "다른 직무" in q["context"] and "다음 15:00" in q["context"]
        with SessionLocal() as db:
            assert tid not in [e.event_id for e in asg.pending(db, org, 500)]                                    # 보냈고 변화 없음
            ev = db.get(TeamEvent, tid)
            ev.start_time, ev.updated_at = "14:00", datetime.now(timezone.utc) + timedelta(seconds=1)              # 일정 시각 변경
            db.commit()
        with SessionLocal() as db:
            assert tid in [e.event_id for e in asg.pending(db, org, 500)]                                        # 다시 추천 대상
            out2 = asg.deliver(db, admin, db.get(TeamEvent, tid)); db.commit()
        assert out2["refresh"] is True
        items = [x for x in b.get("/api/questions/mine").json()["items"] if x["ref"] == f"assign:{tid}"]
        assert any(x["question"].startswith("[배정 추천 갱신]") and "14:00" in x["question"] for x in items)
        assert len(items) == 1                                                                                   # 받은 질문함에는 새 추천만
        with SessionLocal() as db:                                                                               # 이전 미답 추천은 대체(삭제 아님)
            olds = list(db.scalars(select(PracticalTask).where(PracticalTask.follow_up == f"assign:{tid}", PracticalTask.status == "CANCELLED")))
            assert olds and all("대체" in t.result for t in olds)
    finally:
        with SessionLocal() as db:
            for e in db.scalars(select(TeamEvent).where(TeamEvent.title.like(f"합성%{tag}"))):
                db.delete(e)
            for t in db.scalars(select(PracticalTask).where(PracticalTask.follow_up == f"assign:{tid}")):
                t.status = "CANCELLED"
            for m in mids:
                db.delete(db.get(TeamMember, uuid.UUID(m)))
            db.flush()
            for c in ids:
                db.delete(db.get(Customer, uuid.UUID(c)))
            db.commit()
