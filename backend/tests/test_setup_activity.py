"""Owner 2026-12-30: 신규 거래처 세팅 업무 활동이 거래처 등록과 동시에 저장된다(화면·채팅·Hermes). 합성 데이터."""
import uuid

from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import Customer, User, WorkActivity, WorkActivityLink, WorkActivityRevision, WorkJob
from tests import direct_mock as dm
from tests.test_c12_direct_master import _draft
from tests.test_hermes_bridge import cfg  # noqa: F401
from tests.test_hermes_owner_actions import _call, _running_instruct


def _name():
    return "합성세팅의원" + uuid.uuid4().hex[:8]


def _act(name):
    with SessionLocal() as db:
        rows = list(db.scalars(select(WorkActivity).join(Customer, Customer.customer_id == WorkActivity.customer_id).where(Customer.canonical_name == name)))
        assert len(rows) <= 1
        return rows[0] if rows else None


def _uid(email="staff.a@demo.local"):
    with SessionLocal() as db:
        return db.scalar(select(User.user_id).where(User.email == email))


def test_card_registration_records_setup_and_device(staff_a):
    name = _name()
    r = staff_a.post(f"/api/master-changes/{_draft(staff_a, 'CUSTOMER', {'canonical_name': name, 'region': '합성시'})}/submit",
                     json={"setup": {"occurred_on": "2026-12-01", "start_time": "10:00", "end_time": "11:30", "detail": "검사실 확인"}}).json()
    assert r["status"] == "APPLIED" and r["setup_activity_id"]
    a = _act(name)
    assert str(a.activity_id) == r["setup_activity_id"] and (a.activity_type, a.confirmation_status, a.duration_min, a.detail) == ("SETUP", "DRAFT", 90, "검사실 확인")
    assert a.performer_user_id == _uid() and a.action == f"거래처 등록: {name} (합성시)" and str(a.occurred_on) == "2026-12-01"
    # 이어서 장비를 등록하면 같은 활동에 적힌다
    sn = "SET-" + uuid.uuid4().hex[:8]
    d = staff_a.post(f"/api/master-changes/{_draft(staff_a, 'DEVICE', {'customer_id': str(a.customer_id), 'model': 'LX-7180', 'serial_no': sn})}/submit", json={})
    assert d.json()["status"] == "APPLIED" and d.json()["setup_activity_id"] is None
    b = _act(name)
    assert b.activity_id == a.activity_id and sn in b.action and b.version == 2
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(WorkActivityLink).where(WorkActivityLink.activity_id == a.activity_id)) == 1
        assert db.scalar(select(func.count()).select_from(WorkActivityRevision).where(WorkActivityRevision.activity_id == a.activity_id)) == 2
    # 직원이 확인하면 확정. 대조할 원문 대화가 없으니 독립 검수로 보내지 않는다
    c = staff_a.post(f"/api/activities/{a.activity_id}/confirm").json()
    assert (c["confirmation_status"], c["review_status"]) == ("CONFIRMED", "NOT_NEEDED")
    with SessionLocal() as db:
        assert db.scalar(select(WorkJob).where(WorkJob.ref_id == a.activity_id)) is None


def test_card_can_skip_and_bad_time_saves_nothing(staff_a, admin):
    name = _name()
    rid = _draft(staff_a, "CUSTOMER", {"canonical_name": name, "region": "합성시"})
    bad = staff_a.post(f"/api/master-changes/{rid}/submit", json={"setup": {"start_time": "12:00", "end_time": "09:00"}})
    assert bad.status_code == 422 and "빠릅니다" in bad.text
    with SessionLocal() as db:
        assert db.scalar(select(Customer).where(Customer.canonical_name == name)) is None   # 활동을 못 만들면 거래처도 저장하지 않음(동시 입력)
    r = staff_a.post(f"/api/master-changes/{rid}/submit", json={"setup": {"record": False}}).json()
    assert r["status"] == "APPLIED" and r["setup_activity_id"] is None and _act(name) is None
    # 관리자 바로 반영도 같다. Hermes 가 사이트 API 로 등록하면 수행자를 모르므로 만들지 않는다
    n2, n3 = _name(), _name()
    assert admin.post(f"/api/master-changes/{_draft(admin, 'CUSTOMER', {'canonical_name': n2, 'region': '합성시'})}/apply-now", json={}).json()["setup_activity_id"]
    r3 = admin.post(f"/api/master-changes/{_draft(admin, 'CUSTOMER', {'canonical_name': n3, 'region': '합성시'})}/apply-now", json={}, headers={"X-Hermes-Owner-Action": "1"})
    assert r3.json()["status"] == "APPLIED" and _act(n2) and _act(n3) is None


def test_chat_registration_and_later_detail(staff_a, monkeypatch):
    name, st = _name(), {}

    def step(n, last):
        if n == 1:
            return dm.call("draft_master_change", {"operation": "CREATE_CUSTOMER", "changes": {"canonical_name": name, "region": "합성시"}, "reason": "신규 거래처",
                                                   "setup_date": "2026-12-02", "setup_start": "14:00", "setup_detail": "거래처 정보와 검사실 위치 확인"})
        if n == 2:
            return dm.call("submit_master_change", {"request_id": last["records"][0]["request_id"]})
        if n == 3:
            st["rec"] = last["records"][0]
            return dm.text("거래처를 등록하고 세팅 업무 활동 초안도 저장했습니다.")
        if n == 4:
            return dm.call("record_activity", {"activity_type": "SETUP", "occurred_on": "2026-12-02", "customer_id": str(_act(name).customer_id), "end_time": "15:00", "result": "세팅 완료"})
        return dm.text("세팅 내용을 보충했습니다.")
    dm.install(monkeypatch, "staff.a@demo.local", step)
    _, run, blocks = dm.run(staff_a, f"{name} 새 거래처 등록해줘. 12월 2일 14시부터 검사실 위치 확인했어")
    assert run["status"] == "COMPLETED", run
    a = _act(name)
    assert st["rec"]["setup_activity_id"] == str(a.activity_id) and st["rec"]["request_id"] in blocks["master_change_ids"]
    assert a.detail == "거래처 정보와 검사실 위치 확인" and a.start_at and not a.end_at and len(a.source_message_ids) == 1
    _, run, _ = dm.run(staff_a, "15시에 끝났고 세팅 완료야")
    b = _act(name)
    assert run["status"] == "COMPLETED" and b.activity_id == a.activity_id and b.duration_min == 60 and b.result == "세팅 완료" and b.detail == a.detail
    assert len(b.source_message_ids) == 2


def test_hermes_registers_and_records_in_one_action(cfg):
    c, name = cfg, _name()
    args = {"name": name, "region": "합성시", "performer": "staff.a@demo.local", "occurred_on": "2026-12-03", "detail": "장비 배치 협의", "reason": "Owner 지시"}
    assert _call(c, "setup_customer", args)[0]   # Owner 지시 처리 중이 아니면 거부
    job = _running_instruct()
    try:
        assert "setup_customer" in str(_call(c, "describe")[1])
        for who in (None, "없는사람" + uuid.uuid4().hex[:4]):
            _, out = _call(c, "setup_customer", args | {"performer": who})
            assert out["error"] == "NEED_PERFORMER" and _act(name) is None
        err, out = _call(c, "setup_customer", args | {"confirm_new": True})   # 무작위 이름끼리 비슷해질 수 있어 새 곳임을 밝힌다
        assert not err and out["customer_registered"] and out["activity"]["activity_type"] == "SETUP", out
        a = _act(name)
        assert a.performer_user_id == _uid() and a.confirmation_status == "DRAFT" and a.detail == "장비 배치 협의"
        # 같은 이름을 다시 말하면 새로 만들지 않고 고르게 한다. customer_id 로는 같은 초안에 보충
        assert _call(c, "setup_customer", args)[1]["error"] == "CHOOSE_CUSTOMER"
        _, out = _call(c, "setup_customer", {"customer_id": str(a.customer_id), "performer": "staff.a@demo.local", "result": "완료", "reason": "보충"})
        assert not out["customer_registered"] and _act(name).activity_id == a.activity_id and _act(name).result == "완료"
        # 이미 확정한 활동은 바꾸지 않는다
        with SessionLocal() as db:
            db.get(WorkActivity, a.activity_id).confirmation_status = "CONFIRMED"
            db.commit()
        assert "바꾸지 않음" in _call(c, "setup_customer", {"customer_id": str(a.customer_id), "performer": "staff.a@demo.local", "result": "다른 말", "reason": "보충"})[1]["activity_result"]
        assert _act(name).result == "완료"
    finally:
        with SessionLocal() as db:
            db.get(WorkJob, job).status = "SUCCEEDED"
            db.commit()
