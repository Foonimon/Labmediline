"""RV-01 통합 감사(2026-12-01): 재시도·중복·동시 실행, 저장 후 AI 실패 복구. 합성 데이터·격리 PG·Mock Gemini.

결함은 고치지 않고 재현만 한다(xfail strict = 현재 결함이 재현됨을 증명. 고쳐지면 XPASS→실패로 알려 준다).
"""
import threading
import uuid

import httpx
import pytest
from sqlalchemy import func, select

from app.db import SessionLocal
from app.harness import direct_agent
from app.models import Customer, WorkActivity
from tests.direct_mock import call, install, run, text

import random as _r
from datetime import date as _d, timedelta as _td
_DAYS = {}


def _day(k):
    """시험 실행마다 겹치지 않는 과거 날짜(이전 실행 기록과 중복 판정되지 않게)."""
    if k not in _DAYS:   # 같은 실행의 다른 시험과도 겹치지 않게 다시 뽑는다
        _DAYS[k] = next(d for d in iter(lambda: (_d(2020, 1, 1) + _td(days=_r.randrange(0, 1800))).isoformat(), None) if d not in _DAYS.values())
    return _DAYS[k]


ACT = lambda cid, d: {"activity_type": "CALL", "occurred_on": _day(d), "customer_id": cid, "detail": "RV01 합성 통화"}  # noqa: E731


def _daon():
    with SessionLocal() as db:
        return str(db.scalar(select(Customer.customer_id).where(Customer.canonical_name == "다온의원")))


def _count(detail_day):
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(WorkActivity).where(WorkActivity.occurred_on == _d.fromisoformat(_day(detail_day)),
                                                                           WorkActivity.detail == "RV01 합성 통화"))


def test_record_activity_identical_retry_in_same_run_is_deduplicated(staff_a, monkeypatch):
    args = ACT(_daon(), "1")
    before = _count("1")
    install(monkeypatch, "staff.a@demo.local", lambda n, last: call("record_activity", args) if n <= 2 else text("기록했습니다."))
    run(staff_a, "통화 기록해줘")
    assert _count("1") - before == 1


def test_resent_same_report_does_not_duplicate_activity(staff_a, monkeypatch):
    args = ACT(_daon(), "2")
    before = _count("2")
    for _ in range(2):
        install(monkeypatch, "staff.a@demo.local", lambda n, last: call("record_activity", args) if n == 1 else text("기록했습니다."))
        run(staff_a, "오늘 다온의원 통화했어 기록해줘")
    assert _count("2") - before == 1


def test_concurrent_runs_do_not_corrupt_or_collide(staff_a, monkeypatch):
    """서로 다른 세션 2개 동시 실행: 고유키 충돌·예외 없이 처리, 같은 활동은 1건만(FX-01 직렬화)."""
    args = ACT(_daon(), "3")
    before = _count("3")
    install(monkeypatch, "staff.a@demo.local", lambda n, last: call("record_activity", args) if last is None else text("기록했습니다."))
    out = []
    ts = [threading.Thread(target=lambda: out.append(run(staff_a, "통화 기록")[1]["status"])) for _ in range(2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert out == ["COMPLETED", "COMPLETED"] and _count("3") - before == 1


def test_saved_write_is_reported_when_model_fails_afterwards(staff_a, monkeypatch):
    args = ACT(_daon(), "4")
    before = _count("4")
    install(monkeypatch, "staff.a@demo.local", lambda n, last: call("record_activity", args))
    real = direct_agent.GEMINI_TRANSPORT
    n = {"i": 0}

    def handler(req):
        n["i"] += 1
        return real.handle_request(req) if n["i"] == 1 else httpx.Response(503, json={})
    monkeypatch.setattr(direct_agent, "GEMINI_TRANSPORT", httpx.MockTransport(handler))
    monkeypatch.setattr(direct_agent, "BUSY_WAITS", (0, 0, 0))
    _, r, b = run(staff_a, "통화 기록해줘")
    saved = _count("4") - before
    assert saved == 1, "저장 자체는 커밋됨(재현 전제)"
    assert r["status"] == "FAILED"
    assert b.get("activity_ids"), "실패 응답에도 실제 저장된 활동(확인 카드)이 보여야 함"  # FX-02 로 수정
    assert b["execution_route"] == "DIRECT_AGENT_FAILED" and "업무 활동 초안 1건" in " ".join(b["saved_before_failure"])


def test_rolled_back_write_is_not_reported_as_saved(staff_a, monkeypatch):
    """FX-02: 저장이 롤백된(커밋 전 실패) 쓰기는 '저장됨'으로 보여 주지 않는다."""
    from app.harness import runtime
    args = ACT(_daon(), "5")
    before = _count("5")
    install(monkeypatch, "staff.a@demo.local", lambda n, last: call("record_activity", args))
    real = direct_agent.Budget.before_http
    n = {"i": 0}

    def boom(self):
        n["i"] += 1
        if n["i"] == 2:  # 도구 실행 직후, 커밋(before_http) 전에 실패
            raise direct_agent.AgentError("AGENT_TIMEOUT")
        return real(self)
    monkeypatch.setattr(direct_agent.Budget, "before_http", boom)
    _, r, b = run(staff_a, "통화 기록해줘")
    assert r["status"] == "FAILED" and _count("5") == before and not b.get("activity_ids") and "saved_before_failure" not in b


def test_user_confirmed_separate_activity_is_saved(staff_a, monkeypatch):
    """FX-01: 사용자가 별개 활동이라고 확인하면(allow_duplicate) 같은 조건이라도 저장된다."""
    args = ACT(_daon(), "6")
    before = _count("6")
    install(monkeypatch, "staff.a@demo.local", lambda n, last: call("record_activity", args) if n == 1 else text("기록했습니다."))
    run(staff_a, "통화 기록해줘")
    install(monkeypatch, "staff.a@demo.local", lambda n, last: call("record_activity", args | {"allow_duplicate": True}) if n == 1 else text("기록했습니다."))
    run(staff_a, "다른 통화였어, 별도로 기록해줘")
    assert _count("6") - before == 2


def _attach_and_read(client, name, data):
    import json as _j
    import time as _t
    sid = client.post("/api/sessions", json={}).json()["session_id"]
    item = client.post(f"/api/sessions/{sid}/attachments", data={"data_type": "AUTO"}, files=[("files", (name, data, "application/octet-stream"))]).json()["items"][0]
    doc = item["document_id"]
    for _ in range(90):
        st = client.get(f"/api/sessions/{sid}/attachments/{doc}")
        if st.status_code != 200 or st.json()["status"] not in ("QUEUED", "PROCESSING"):
            break
        _t.sleep(1)
    return sid, item, doc, st


def test_duplicate_file_attachment_is_readable_but_not_writable(staff_a, monkeypatch):
    """FX-03(RV01-D4): 이미 등록된 파일을 채팅에 올리면 본인 세션에서 읽기는 가능, 유형 변경(쓰기)은 불가."""
    import json as _j
    from pathlib import Path
    pdf = Path(__file__).resolve().parents[2] / "fixtures/synthetic/integration/05_consultations/consultation_note_2026-11-19.pdf"
    from tests.conftest import client_for
    _attach_and_read(client_for("staff.b@demo.local"), f"first-{uuid.uuid4().hex[:4]}.pdf", pdf.read_bytes())   # 전제: 다른 사람이 이미 등록한 파일(시험 순서에 기대지 않음)
    sid, item, doc, st = _attach_and_read(staff_a, f"dup-{uuid.uuid4().hex[:4]}.pdf", pdf.read_bytes())
    assert item["outcome"] == "DUPLICATE" and st.status_code == 200
    seen = install(monkeypatch, "staff.a@demo.local", lambda n, last: call("get_session_attachments", {}) if n == 1 else text("확인"))
    staff_a.post("/api/v1/agent/runs", json={"session_id": sid, "text": "첨부 확인해줘", "request_id": uuid.uuid4().hex})
    res = _j.loads(seen[1]["messages"][-1]["content"])
    assert res["records"] and res["records"][0]["document_id"] == doc and res["records"][0]["ocr_text"]
    assert staff_a.post(f"/api/sessions/{sid}/attachments/{doc}/retype", json={"data_type": "MANUAL"}).status_code == 404


def test_excel_attachment_contents_reach_ai(staff_a, monkeypatch):
    """FX-04(RV01-D5): 채팅 Excel 첨부의 시트 내용이 AI 도구 결과에 들어간다."""
    import io
    import json as _j
    import openpyxl
    tag = "RV01X-" + uuid.uuid4().hex[:6].upper()
    wb = openpyxl.Workbook()
    wb.active.append(["거래처", "장비", "결과"])
    wb.active.append(["다온의원", "DPH20", tag])
    buf = io.BytesIO()
    wb.save(buf)
    sid, item, doc, st = _attach_and_read(staff_a, f"rv01-{uuid.uuid4().hex[:4]}.xlsx", buf.getvalue())
    seen = install(monkeypatch, "staff.a@demo.local", lambda n, last: call("get_session_attachments", {}) if n == 1 else text("확인"))
    staff_a.post("/api/v1/agent/runs", json={"session_id": sid, "text": "엑셀 확인해줘", "request_id": uuid.uuid4().hex})
    res = _j.loads(seen[1]["messages"][-1]["content"])
    assert tag in res["records"][0]["ocr_text"] and "[시트]" in res["records"][0]["ocr_text"]


def test_ai_registers_customer_only_and_creator_can_see_it(staff_b, monkeypatch):
    """Owner 2026-12-01: 장비 없이 거래처만 신규 등록. 범위가 지정된 직원도 자기가 등록한 거래처는 조회 가능, 동명은 확인 요청."""
    from app.models import UserCustomerScope, User
    from app.security import allowed_customer_ids
    name = "합성신규의원" + uuid.uuid4().hex[:5]

    def step(n, last):
        if n == 1:
            return call("draft_master_change", {"operation": "CREATE_CUSTOMER", "changes": {"canonical_name": name, "region": "합성 지역"}, "reason": "신규 거래처"})
        if n == 2:
            return call("submit_master_change", {"request_id": last["records"][0]["request_id"]})
        return text("등록했습니다." if (last or {}).get("status") == "OK" else "확인이 필요합니다.")
    install(monkeypatch, "staff.b@demo.local", step)
    _, r, b = run(staff_b, f"{name} 거래처만 등록해줘")
    assert r["status"] == "COMPLETED", r
    with SessionLocal() as db:
        c = db.scalar(select(Customer).where(Customer.canonical_name == name))
        u = db.scalar(select(User).where(User.email == "staff.b@demo.local"))
        assert c is not None and c.customer_id in allowed_customer_ids(db, u)
        assert db.scalar(select(func.count()).select_from(UserCustomerScope).where(UserCustomerScope.customer_id == c.customer_id)) <= 1
    assert staff_b.get(f"/api/customers/{c.customer_id}").status_code == 200
    # 같은 이름 다시 등록 → 바로 등록하지 않고 확인 요청(동명 거래처)
    install(monkeypatch, "staff.b@demo.local", step)
    _, r2, b2 = run(staff_b, f"{name} 거래처 등록해줘")
    st = [t["status"] for t in b2["evidence"]["direct_tools"] if t["tool"] == "submit_master_change"]
    assert st == ["NEEDS_INPUT"]
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Customer).where(Customer.canonical_name == name)) == 1
