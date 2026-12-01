"""0018: 실무 팀장(C11)·공용 메모 승인·QC/Cal 물질 Lot(C13)·공통 업무 활동(C14). 합성 데이터·격리 PG·Mock Gemini."""
import uuid
from datetime import date

from sqlalchemy import select

from app.db import SessionLocal
from app.harness import tools
from app.models import Customer, Device, QcResult, User
from app.security import allowed_customer_ids
from tests.direct_mock import call, install, run, text


def _cid(name):
    with SessionLocal() as db:
        return str(db.scalar(select(Customer.customer_id).where(Customer.canonical_name == name)))


def _user(email):
    with SessionLocal() as db:
        return db.scalar(select(User).where(User.email == email))


def test_note_proposal_team_lead_approval_and_visibility(staff_a, staff_b, admin):
    daon = _cid("다온의원")
    content = f"합성 메모 {uuid.uuid4().hex[:6]}: 오전 방문 선호"
    nid = staff_a.post(f"/api/customers/{daon}/notes", json={"content": content}).json()["note_id"]
    seen = lambda c: [n for n in c.get(f"/api/customers/{daon}").json()["notes"] if n["note_id"] == nid]  # noqa: E731
    assert seen(staff_a) and seen(staff_a)[0]["status"] == "PROPOSED"  # 작성자 본인에게만 '승인 대기'
    assert not seen(staff_b)  # 승인 전 다른 직원에게 공유되지 않음
    assert staff_a.get("/api/customer-notes/pending").status_code == 403  # 팀장 아님

    a = _user("staff.a@demo.local")
    b = _user("staff.b@demo.local")
    role = admin.post("/api/admin/practice-roles", json={"user_id": str(b.user_id), "department_scope": a.department, "reason": "합성 시험"}).json()
    try:
        pend = staff_b.get("/api/customer-notes/pending").json()["items"]
        assert any(n["note_id"] == nid for n in pend)
        r = staff_b.post(f"/api/customer-notes/{nid}/review", json={"decision": "APPROVE"})
        assert r.status_code == 200 and r.json()["status"] == "APPROVED"
        assert staff_b.post(f"/api/customer-notes/{nid}/review", json={"decision": "APPROVE"}).status_code == 409
        assert seen(staff_b) and seen(staff_b)[0]["status"] == "APPROVED"  # 승인 후 공유
    finally:
        admin.post(f"/api/admin/practice-roles/{role['role_id']}/revoke")
    assert staff_b.get("/api/customer-notes/pending").status_code == 403  # 해제 즉시 권한 없음

    own = admin.post(f"/api/customers/{daon}/notes", json={"content": "합성 관리자 메모"}).json()["note_id"]
    assert admin.post(f"/api/customer-notes/{own}/review", json={"decision": "APPROVE"}).status_code == 403  # 본인 제안 승인 불가
    assert admin.post(f"/api/customer-notes/{own}/review", json={"decision": "REJECT"}).status_code in (403, 422)


def test_material_lot_link_reuses_material_and_respects_scope():
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        allowed = allowed_customer_ids(db, u)
        qc = db.scalar(select(QcResult).join(Device, Device.device_id == QcResult.device_id).where(Device.customer_id.in_(allowed)).limit(1))
        assert qc is not None
        ctx = tools.ToolContext(db=db, user=u, allowed=allowed, trace_id="t-0018", calendar_run_id=uuid.uuid4())  # 쓰기 도구는 실행 안에서만
        lot = "SYN-LOT-" + uuid.uuid4().hex[:6]
        args = {"record_type": "QC", "record_id": str(qc.qc_id), "kind": "CONTROL", "product_name": "합성 컨트롤", "lot_no": lot, "level_or_point": "L1"}
        r1 = tools.execute(ctx, "link_record_material", args)
        r2 = tools.execute(ctx, "link_record_material", args)
        assert r1["status"] == "OK" and r1["records"][0]["new_material"] is True
        assert r2["status"] == "OK" and r2["records"][0]["material_id"] == r1["records"][0]["material_id"] and r2["records"][0]["new_material"] is False
        denied = tools.execute(tools.ToolContext(db=db, user=u, allowed=set(), trace_id="t-0018", calendar_run_id=uuid.uuid4()), "link_record_material", args)
        assert denied["status"] == "DENIED"
        db.rollback()


def test_activity_draft_from_chat_confirm_by_performer_only(staff_a, staff_b, monkeypatch):
    daon = _cid("다온의원")
    today = date.today().isoformat()
    install(monkeypatch, "staff.a@demo.local", lambda n, last: call("record_activity", {
        "activity_type": "VISIT", "occurred_on": today, "customer_id": daon, "start_time": "10:00", "end_time": "11:30",
        "face_to_face": True, "detail": "합성 정기 점검", "allow_duplicate": True}) if n == 1 else text("업무 활동 초안을 만들었습니다."))
    _, r, b = run(staff_a, "오늘 10시부터 11시 반까지 다온의원 방문해서 정기 점검했어")
    assert r["status"] == "COMPLETED", r
    (aid,) = b["activity_ids"]
    a = staff_a.get(f"/api/activities/{aid}").json()
    assert a["confirmation_status"] == "DRAFT" and a["duration_min"] == 90 and a["review_status"] == "PENDING_AI"
    assert a["travel_min"] is None  # 말하지 않은 값은 비움(0 으로 채우지 않음)
    assert staff_b.get(f"/api/activities/{aid}").status_code == 404  # 다른 직원(팀장 아님)
    assert staff_b.post(f"/api/activities/{aid}/confirm").status_code == 404
    c = staff_a.post(f"/api/activities/{aid}/confirm")
    assert c.status_code == 200 and c.json()["confirmation_status"] == "CONFIRMED" and c.json()["version"] == 2
    assert staff_a.post(f"/api/activities/{aid}/confirm").status_code == 409
    assert any(x["activity_id"] == aid for x in staff_a.get("/api/activities").json()["items"])


def test_activity_kpi_counts_confirmed_only_and_null_time_not_zero(staff_a, staff_b, admin, monkeypatch):
    """C17: 확정만 집계, 시간은 기록된 건만(분모 공개), 미확인은 커버리지, 팀·전사 집계 권한."""
    from app.models import WorkActivity
    import random
    from datetime import date as _dd, timedelta as _tt
    day = (_dd(2015, 1, 1) + _tt(days=random.randrange(0, 1800))).isoformat()  # 다른 실행과 겹치지 않는 과거 날짜
    daon = _cid("다온의원")
    steps = iter([
        {"activity_type": "CALL", "occurred_on": day, "customer_id": daon, "start_time": "09:00", "end_time": "09:20", "face_to_face": False},
        {"activity_type": "CALL", "occurred_on": day, "customer_id": daon, "face_to_face": False, "resolution_status": "RESOLVED"},
        {"activity_type": "CALL", "occurred_on": day, "customer_id": daon, "allow_duplicate": True},
    ])
    ids = []
    for args in steps:
        install(monkeypatch, "staff.a@demo.local", lambda n, last, a=args: call("record_activity", a) if n == 1 else text("기록했습니다."))
        _, r, b = run(staff_a, "통화 업무 기록해줘")
        ids += b["activity_ids"]
    for aid in ids[:2]:
        assert staff_a.post(f"/api/activities/{aid}/confirm").status_code == 200
    q = {"start": day, "end": day, "group": "day"}
    k = staff_a.get("/api/activities/kpi", params=q).json()
    (row,) = [x for x in k["items"] if x["activity_type"] == "CALL"]
    assert row["count"] == 2 and row["with_duration"] == 1 and row["duration_min_sum"] == 20  # NULL 은 0 으로 세지 않음
    assert row["non_face_to_face"] == 2 and row["resolved"] == 1 and row["resolution_unknown"] == 1
    assert k["coverage"]["draft_not_counted"] >= 1 and k["coverage"]["pending_review"] >= 2
    assert "가중치" in k["definitions"]["not_included"]
    assert staff_a.get("/api/activities/kpi", params=q | {"scope": "team"}).status_code == 403
    assert staff_a.get("/api/activities/kpi", params=q | {"scope": "org"}).status_code == 403
    org = admin.get("/api/activities/kpi", params=q | {"scope": "org", "by_performer": True}).json()
    assert any(x.get("performer") and x["activity_type"] == "CALL" for x in org["items"])
    with SessionLocal() as db:  # 다른 직원 활동은 본인 집계에 섞이지 않음
        assert db.get(WorkActivity, uuid.UUID(ids[0])).performer_user_id == _user("staff.a@demo.local").user_id
    assert all(x["count"] == 0 for x in staff_b.get("/api/activities/kpi", params=q).json()["items"]) or \
        not staff_b.get("/api/activities/kpi", params=q).json()["items"]


def test_team_lead_sees_member_task_status_only_within_scope(staff_a, staff_b, admin):
    """C15: 실무 팀장은 담당 부서 팀원 업무 상태만 본다. 권한 밖 거래처명은 숨김, 팀장 아니면 팀 정보 없음."""
    raon = _cid("라온검진센터")  # staff.b 권한 밖 합성 거래처(있으면 staff.a 범위 확인)
    title = "합성 팀 업무 " + uuid.uuid4().hex[:6]
    a = _user("staff.a@demo.local")
    with SessionLocal() as db:
        in_a = uuid.UUID(raon) in allowed_customer_ids(db, a) if raon != "None" else False
    body = {"title": title, "kind": "SERVICE", "due_date": "2026-01-01", "request_key": uuid.uuid4().hex} | ({"customer_id": raon} if in_a else {})
    r = staff_a.post("/api/practical/tasks", json=body)
    assert r.status_code in (200, 201), r.text
    assert "team" not in staff_a.get("/api/practical/team").json()
    role = admin.post("/api/admin/practice-roles", json={"user_id": str(_user("staff.b@demo.local").user_id),
                                                         "department_scope": a.department, "reason": "합성 시험"}).json()
    try:
        t = staff_b.get("/api/practical/team").json()
        assert t["scope"] == "TEAM_LEAD"
        row = next(m for m in t["team"] if m["user_id"] == str(a.user_id))
        task = next(x for x in row["tasks"] if x["title"] == title)
        assert task["overdue"] is True and row["overdue"] >= 1
        if in_a:
            assert task["customer"] == "권한 밖 거래처"  # 팀장(staff.b) 권한 밖 거래처명은 숨김
        assert set(task) == {"title", "status", "due_date", "overdue", "customer"}  # 메모·설명·대화 없음
    finally:
        admin.post(f"/api/admin/practice-roles/{role['role_id']}/revoke")
    assert "team" not in staff_b.get("/api/practical/team").json()


def _new_activity(staff_a, monkeypatch, detail):
    install(monkeypatch, "staff.a@demo.local", lambda n, last: call("record_activity", {
        "activity_type": "REMOTE", "occurred_on": "2026-03-03", "customer_id": _cid("다온의원"), "detail": detail, "result": "정상",
        "allow_duplicate": True})
        if n == 1 else text("기록했습니다."))
    _, r, b = run(staff_a, f"다온의원 원격으로 {detail} 했고 정상이야")
    return b["activity_ids"][0]


def test_ai_review_off_by_default_keeps_pending(staff_a, admin, monkeypatch):
    aid = _new_activity(staff_a, monkeypatch, "합성 설정 점검")
    assert staff_a.post(f"/api/activities/{aid}/confirm").json()["review_status"] == "PENDING_AI"
    from app.models import WorkJob
    with SessionLocal() as db:
        assert not db.scalar(select(WorkJob).where(WorkJob.kind == "AI_REVIEW", WorkJob.ref_id == uuid.UUID(aid)))
    assert admin.get("/api/activities/review/flagged").json()["enabled"] is False


def test_ai_review_read_only_flags_unsupported_values(staff_a, admin, monkeypatch):
    import httpx
    from app import jobs, reviewer
    from app.config import get_settings
    from app.models import WorkJob
    monkeypatch.setattr(get_settings(), "ai_review_enabled", True)
    verdicts = iter(['{"verdict":"SUPPORTED","issues":[]}',
                     '{"verdict":"ISSUES","issues":[{"field":"result","problem":"원문에 없는 결과"}]}'])
    monkeypatch.setattr(reviewer, "TRANSPORT", httpx.MockTransport(
        lambda req: httpx.Response(200, json={"choices": [{"message": {"content": next(verdicts)}}]})))
    out = {}
    for label in ("ok", "bad"):
        aid = _new_activity(staff_a, monkeypatch, f"합성 {label} 점검")
        before = staff_a.post(f"/api/activities/{aid}/confirm").json()
        with SessionLocal() as db:
            jid = db.scalar(select(WorkJob.job_id).where(WorkJob.kind == "AI_REVIEW", WorkJob.ref_id == uuid.UUID(aid)))
        assert jid, "확정 시 검수 작업 생성"
        res = jobs.claim_and_process(jid)
        with SessionLocal() as db:
            j = db.get(WorkJob, jid)
            assert res == "SUCCEEDED", (res, j.status, j.last_error)
        after = staff_a.get(f"/api/activities/{aid}").json()
        assert {k: v for k, v in after.items() if k != "review_status"} == {k: v for k, v in before.items() if k != "review_status"}  # 기록 무변경
        out[label] = (aid, after["review_status"])
    assert out["ok"][1] == "REVIEWED" and out["bad"][1] == "FLAGGED"
    f = admin.get("/api/activities/review/flagged").json()
    hit = next(x for x in f["items"] if x["activity_id"] == out["bad"][0])
    assert hit["issues"][0]["field"] == "result"
    assert staff_a.get("/api/activities/review/flagged").status_code == 403  # 팀장·관리자만


def test_dot_overview_sections_and_no_auto_changes(staff_a):
    """C16 (A33-DOT-01/02/05): Dot 화면 데이터 — 진행/다음/준비/알림/메모리, 자동 변경 없음, DEMO 모델 노출 없음."""
    title = "합성 Dot 업무 " + uuid.uuid4().hex[:6]
    r = staff_a.post("/api/practical/tasks", json={"title": title, "kind": "OTHER", "priority": "URGENT", "request_key": uuid.uuid4().hex})
    assert r.status_code in (200, 201), r.text
    before = staff_a.get("/api/practical/tasks").json()
    d = staff_a.get("/api/personal-agent").json()
    dot = d["dot"]
    assert set(dot) >= {"in_progress", "next", "prep", "alerts", "memory", "auto_changes"}
    assert any(t["title"] == title and t["why"] == "긴급" for t in dot["next"])
    assert any(a["kind"] == "URGENT" and title in a["text"] for a in dot["alerts"])
    assert all(m.get("provider") != "fixture" for m in d["models"])
    assert staff_a.get("/api/practical/tasks").json() == before  # 조회만으로 업무가 바뀌지 않음
