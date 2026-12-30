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


def test_three_jobs_in_one_message_including_a_new_customer(staff_a, monkeypatch):
    """Owner 2026-12-30 실제 사례(합성 재현): 거래처를 새로 등록한 같은 답변에서 그 거래처의 활동 저장이 거절됐는데 3건 모두 저장했다고 답함."""
    name, st = _name(), {}

    def step(n, last):
        if n == 1:
            return dm.call("draft_master_change", {"operation": "CREATE_CUSTOMER", "changes": {"canonical_name": name, "region": "합성시"}, "reason": "신규 거래처"})
        if n == 2:
            return dm.call("submit_master_change", {"request_id": last["records"][0]["request_id"]})
        if n == 3:
            st["cid"] = str(_act_customer(name))
            return dm.call("record_activity", {"activity_type": "INSTALL", "occurred_on": "2026-12-04", "customer_id": st["cid"], "start_time": "10:00", "end_time": "14:00", "detail": "장비 세팅"})
        if n == 4:
            st["first"] = last
            return dm.call("record_activity", {"activity_type": "VISIT", "occurred_on": "2026-12-04", "customer_id": st["cid"], "start_time": "15:00", "end_time": "16:00", "detail": "추가 방문"})
        st["second"] = last
        return dm.text("업무 활동 초안을 저장했습니다.")
    dm.install(monkeypatch, "staff.a@demo.local", step)
    _, run, blocks = dm.run(staff_a, f"오늘 10~14시 {name} 세팅했고 15~16시에 다시 방문했어. 새 거래처야")
    assert run["status"] == "COMPLETED" and st["first"]["status"] == "OK" and st["second"]["status"] == "OK", st
    with SessionLocal() as db:
        rows = list(db.scalars(select(WorkActivity).where(WorkActivity.customer_id == uuid.UUID(st["cid"])).order_by(WorkActivity.start_at)))
        assert [(a.activity_type, a.duration_min, a.detail) for a in rows] == [("SETUP", 240, "장비 세팅"), ("VISIT", 60, "추가 방문")]   # 같은 일을 두 번 만들지 않음
    assert "save_failures" not in blocks


def _act_customer(name):
    with SessionLocal() as db:
        return db.scalar(select(Customer.customer_id).where(Customer.canonical_name == name))


def test_failed_save_is_reported_not_claimed(staff_a, monkeypatch):
    sent = []

    def step(n, last):
        if n == 1:
            return dm.call("record_activity", {"activity_type": "VISIT", "occurred_on": "2026-12-05", "start_time": "09:00", "detail": "합성 방문 " + uuid.uuid4().hex, "allow_duplicate": True})
        if n == 2:
            return dm.call("record_activity", {"activity_type": "VISIT", "occurred_on": "2026-12-05", "customer_id": str(uuid.uuid4()), "start_time": "13:00"})
        sent.append(n)
        return dm.text("2건 모두 업무 활동 초안을 만들었습니다.")   # 되돌려도 고집하는 경우까지 화면에는 사실이 나온다
    seen = dm.install(monkeypatch, "staff.a@demo.local", step)
    _, run, blocks = dm.run(staff_a, "9시, 13시 방문했어 업무 활동 저장해줘")
    assert run["status"] == "COMPLETED" and len(sent) == 2 and "저장되지 않은" in seen[-1]["messages"][-1]["content"]   # 한 번만 되돌림
    f = blocks["save_failures"]
    assert len(f) == 1 and f[0]["label"] == "업무 활동(2026-12-05 13:00)" and "거래처" in f[0]["reason"] and len(blocks["activity_ids"]) == 1


def test_hermes_records_missing_activity(cfg):
    c = cfg
    with SessionLocal() as db:
        cid = str(db.scalar(select(Customer.customer_id).where(Customer.canonical_name == "다온의원")))
    args = {"performer": "staff.a@demo.local", "activity_type": "VISIT", "occurred_on": "2026-11-0" + str(uuid.uuid4().int % 9 + 1), "customer_id": cid,
            "start_time": f"{uuid.uuid4().int % 24:02d}:{uuid.uuid4().int % 60:02d}", "detail": "합성 누락분", "reason": "Owner 지시"}
    assert _call(c, "record_activity", args)[0]
    job = _running_instruct()
    try:
        assert _call(c, "record_activity", args | {"performer": ""})[1]["error"] == "NEED_PERFORMER"
        assert _call(c, "record_activity", args | {"activity_type": "SETUP"})[1]["error"] == "USE_SETUP_CUSTOMER"
        assert _call(c, "record_activity", args | {"customer_id": str(uuid.uuid4())})[1]["error"] == "NOT_FOUND"
        err, out = _call(c, "record_activity", args)
        assert not err and out["activity"]["confirmation_status"] == "DRAFT" and out["activity"]["performer_user_id"] == str(_uid()), out
        assert _call(c, "record_activity", args)[1]["error"] == "DUPLICATE_SUSPECT"
    finally:
        with SessionLocal() as db:
            db.get(WorkJob, job).status = "SUCCEEDED"
            db.commit()


def test_corrected_save_is_not_reported_as_failure():
    from app.harness.direct_agent import save_failures, write_check
    t = lambda tool, st, err=None, **a: {"tool": tool, "status": st, "args": a, "result": {"status": st, "error": err}}   # noqa: E731
    act = lambda st, **a: t("record_activity", st, "CUSTOMER_SCOPE_DENIED" if st != "OK" else None, occurred_on="2026-12-05", **a)   # noqa: E731
    assert save_failures([act("ERROR", customer_id="c1", start_time="10시"), act("OK", customer_id="c1", start_time="10:00")]) == []
    assert save_failures([t("submit_master_change", "ERROR", request_id="a"), t("submit_master_change", "OK", request_id="b")]) == []
    two = [act("DENIED", customer_id="c1", start_time="10:00"), act("OK", customer_id="c2", start_time="15:00")]
    assert len(save_failures(two)) == 1 and "저장되지 않은" in write_check("모두 저장했습니다", two)
    assert write_check("1건은 저장하지 못했습니다", two) is None
