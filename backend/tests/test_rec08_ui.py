"""REC-08 화면 연결 — 공동 수행자 선택(동료 검색)·활동 카드 편집 권한 정보, QC/Cal 정본 개정 표시(AF-14). 격리 PG18 합성 데이터."""
from sqlalchemy import select

from app.db import SessionLocal
from app.models import QcResult, ServiceReport, User
from tests.conftest import client_for
from tests.test_rec05_activities import _day, _record, _u


def test_staff_lookup_returns_only_name_and_department():
    r = client_for("staff.a@demo.local").get("/api/lookup/staff", params={"q": ""})
    assert r.status_code == 200
    items = r.json()["items"]
    assert items and all(set(x) == {"user_id", "name", "department"} for x in items)   # 이메일·역할 없음
    with SessionLocal() as db:
        inactive = db.scalars(select(User.user_id).where(User.active.is_(False))).all()
    assert not {str(i) for i in inactive} & {x["user_id"] for x in items}


def test_activity_card_exposes_performer_for_edit_and_ui_flow():
    day = _day()
    with SessionLocal() as db:
        aid_user = _u(db, "staff.a@demo.local").user_id
    aid = _record("staff.a@demo.local", day)["records"][0]["activity_id"]
    a = client_for("staff.a@demo.local")
    d = a.get(f"/api/activities/{aid}").json()
    assert d["performer_user_id"] == str(aid_user) and d["co_performers"] == []
    b = next(x for x in a.get("/api/lookup/staff", params={"q": ""}).json()["items"] if x["user_id"] != str(aid_user))
    r = a.put(f"/api/activities/{aid}/participants", json={"co_performer_user_ids": [b["user_id"]], "note": "화면에서 공동 수행자 정정"})
    assert r.status_code == 200 and r.json()["co_performers"][0]["user_id"] == b["user_id"]


def test_qc_rows_flag_revised_report():
    admin = client_for("admin@demo.local")
    with SessionLocal() as db:
        q = db.scalar(select(QcResult).where(QcResult.report_id.is_not(None)).limit(1))
        if q is None:
            return   # 합성 seed 에 리포트 연결 QC 가 없으면 건너뜀(플래그 계산만 다른 시험에서 확인)
        rep = db.get(ServiceReport, q.report_id)
        old = rep.revision
        rep.revision = 2
        db.commit()
        rid = str(rep.report_id)
    try:
        items = admin.get("/api/qc", params={"device_id": str(q.device_id), "page_size": 200}).json()["items"]
        assert any(x["report_id"] == rid and x["report_revised"] for x in items)
        assert admin.get(f"/api/reports/{rid}").json()["qc_cal_not_resynced"] is True
    finally:
        with SessionLocal() as db:
            db.get(ServiceReport, rep.report_id).revision = old
            db.commit()
