"""v2.4 (Owner 2026-12-15): 업무 현황 팀 전체 일정 한눈에 — 누구나 열람, 일반 팀원에게는 외근·휴가 상태만(서버에서 상세 제거). 합성."""
import uuid
from datetime import date, timedelta

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Customer, TeamEvent, TeamMember, User
from tests.conftest import client_for


def test_team_week_status_only_for_staff_details_for_admin():
    start = date(2031, 3, 3)   # 월요일 — 다른 시험 일정과 겹치지 않는 먼 날짜
    tag = uuid.uuid4().hex[:6]
    with SessionLocal() as db:
        a = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        cust = db.scalar(select(Customer).where(Customer.org_id == a.org_id, Customer.active.is_(True)).limit(1))
        m = TeamMember(org_id=a.org_id, name=f"합성팀원{tag}", title="대리", user_id=None, sort_order=999)
        db.add(m); db.flush()
        ids = [str(m.member_id)]
        db.add(TeamEvent(org_id=a.org_id, title=f"합성방문{tag}", note="비공개 메모", kind="VISIT", start_date=start + timedelta(days=1),
                         start_time="10:00", assignee_ids=ids, customer_id=cust.customer_id, created_by=a.user_id, status="TODO"))
        db.add(TeamEvent(org_id=a.org_id, title=f"합성휴가{tag} 병원진료", note="사유 비공개", kind="LEAVE", start_date=start + timedelta(days=3),
                         end_date=start + timedelta(days=4), assignee_ids=ids, created_by=a.user_id, status="TODO"))
        db.add(TeamEvent(org_id=a.org_id, title=f"합성회의{tag}", kind="MEETING", start_date=start + timedelta(days=2), assignee_ids=ids,
                         created_by=a.user_id, status="TODO"))
        db.commit()
        cname, mid = cust.canonical_name, str(m.member_id)
    try:
        staff = client_for("staff.b@demo.local").get("/api/team/week", params={"start": start.isoformat(), "days": 7})
        assert staff.status_code == 200 and staff.json()["view"] == "STATUS_ONLY"
        row = next(x for x in staff.json()["members"] if x["member_id"] == mid)
        st = {c["date"]: c["status"] for c in row["days"]}
        assert st[(start + timedelta(days=1)).isoformat()] == ["외근"]
        assert st[(start + timedelta(days=3)).isoformat()] == ["휴가"] and st[(start + timedelta(days=4)).isoformat()] == ["휴가"]
        assert st[(start + timedelta(days=2)).isoformat()] == []                       # 회의 등은 일반 팀원에게 표시 안 함
        raw = staff.text
        assert all("events" not in c for c in row["days"]) and row["detail"] is False
        assert f"합성방문{tag}" not in raw and "비공개 메모" not in raw and "사유 비공개" not in raw and "병원진료" not in raw and "10:00" not in raw
        assert cname not in raw
        admin = client_for("admin@demo.local").get("/api/team/week", params={"start": start.isoformat()}).json()
        arow = next(x for x in admin["members"] if x["member_id"] == mid)
        assert admin["view"] == "ADMIN" and arow["detail"]
        day1 = next(c for c in arow["days"] if c["date"] == (start + timedelta(days=1)).isoformat())
        assert day1["events"][0]["customer"] == cname and day1["events"][0]["time"] == "10:00"
        assert client_for("staff.b@demo.local").get("/api/team/week").json()["days"][0]                  # 기본 = 이번 주
    finally:
        with SessionLocal() as db:
            for e in db.scalars(select(TeamEvent).where(TeamEvent.title.like(f"합성%{tag}%"))):
                db.delete(e)
            db.delete(db.get(TeamMember, uuid.UUID(mid)))
            db.commit()
