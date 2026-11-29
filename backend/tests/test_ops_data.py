"""운영 적재 보조 기능 (합성 데이터로 시험): 매출명세 참고 적재, 거래처명 정규화, 실자료형 모델명 인식, 거래처 프로필 도구, 운영 DB 보호."""
import uuid

import openpyxl
import pytest
from sqlalchemy import func, select

from app import sales_import
from app.db import SessionLocal
from app.harness.planner import detect_models
from app.harness.work_records import RulesExtractor
from app.models import Org, SalesLine
from app.names import normalize_name
from tests.conftest import run_chat


def test_normalize_name_rules():
    assert normalize_name("2022나우_가람 내과의원*") == normalize_name("가람내과의원")
    assert normalize_name("가람내과의원") != normalize_name("가람내과")  # 유사 이름은 같게 보지 않음


def test_detect_models_real_style_names():
    ms = ["혈액학분석기, BC-760", "면역학분석기, cobas e411", "뇨화학분석기, UroMeter-720"]
    assert detect_models("BC-760 에러 떠", ms) == ["혈액학분석기, BC-760"]
    assert detect_models("cobas e411 QC 이상", ms) == ["면역학분석기, cobas e411"]
    assert detect_models("오늘 방문 예정", ms) == []


def test_rules_12_issue_then_action():
    class M:
        def __init__(s, c):
            s.role, s.content, s.content_blocks, s.message_id = "user", c, {}, c
    r = RulesExtractor().extract([M("BC-760 에러가 떠서 점검했어"), M("점검 후 리셋하고 정상 작동 확인했어")], {})
    assert r["symptom"].value == "BC-760 에러가 떠서"
    assert r["action"].value == "점검 후 리셋" and r["outcome"].value == "정상 작동 확인했어"


def test_sales_import_links_exact_normalized_and_is_idempotent(tmp_path):
    tag = uuid.uuid4().hex[:6]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["매출일자", "명세일자", "거래처명", "코드", "제품명", "규격", "수량", "명세단가", "공급가액", "세액", "합계금액", "제조번호", "유효기한", "상세비고", "명세비고", "세금계산서"])
    ws.append(["2026-01-05", "2026-01-05", "가람내과의원*", "A1", f"시험시약{tag}", "1 ea", 2, 1000, 2000, 200, 2200, "L1", "2027-01-31", None, None, "Y"])
    ws.append(["2026-01-06", "2026-01-06", "가람정형외과의원", "A2", f"시험부품{tag}", "1 ea", 1, 5000, 5000, 500, 5500, "P1", "9999-12-31", None, "장비", "Y"])
    ws.append(["[ 합 계 ]", None, None, None, None, None, None, None, "7,000", None, None, None, None, None, None, None])
    f = tmp_path / f"sales_{tag}.xlsx"
    wb.save(f)
    db = SessionLocal()
    try:
        org = db.scalar(select(Org))
        s1 = sales_import.import_file(db, org.org_id, f)
        assert s1["inserted"] == 2 and s1["skipped_no_date"] == 1
        assert s1["linked"] == 1 and s1["unlinked"] == 1  # '*' 표시만 다른 이름은 연결, 등록되지 않은 비슷한 이름(가람정형외과의원)은 자동 병합하지 않음
        s2 = sales_import.import_file(db, org.org_id, f)
        assert s2["inserted"] == 0 and s2["skipped_existing"] == 2
        cats = {x.product_name: x.category for x in db.scalars(select(SalesLine).where(SalesLine.product_name.like(f"%{tag}")))}
        assert cats[f"시험시약{tag}"] == "시약·소모품" and cats[f"시험부품{tag}"] == "장비(비고)"
    finally:
        db.close()


def test_chat_profile_tool_lists_devices(staff_a):
    sid, run = run_chat(staff_a, "가람내과의원 장비 알려줘")
    assert run["status"] == "COMPLETED"
    msgs = staff_a.get(f"/api/sessions/{sid}/messages").json()["items"]
    ev = [m for m in msgs if m["role"] == "assistant"][-1]["content_blocks"]["evidence"]
    assert ev["profile"]["status"] == "OK" and ev["profile"]["total_count"] >= 1
    assert all("serial_no" in d for d in ev["profile"]["records"])
    assert "등록 장비" in [m for m in msgs if m["role"] == "assistant"][-1]["content"]


def test_ops_load_refuses_demo_db():
    from scripts.ops_load import init

    db = SessionLocal()
    try:
        with pytest.raises(SystemExit):
            init(db, "x", "nobody@example.invalid", "x" * 12)
    finally:
        db.close()


def _test_ai_setup(monkeypatch, primary):
    """외부 호출 없이 Gemini 응답을 대체. primary: 'ok' | 'http503' | 'timeout' | 'http401'."""
    import httpx

    from app.config import get_settings
    from app.providers import test_ai

    s = get_settings()
    monkeypatch.setattr(s, "test_ai_enabled", True)
    monkeypatch.setattr(s, "test_ai_gemini_api_key", "gemini-test-key-not-real")
    monkeypatch.setattr(s, "test_ai_api_key", "")
    monkeypatch.setattr(s, "test_ai_users", "staff.a@demo.local")
    seen = {"stream": [], "post": []}
    # Deterministic adapter-local clock: verify the primary retry budget without wall-clock sleeps.
    from types import SimpleNamespace
    clock = [0.0]
    def advance(seconds):
        clock[0] += seconds
    monkeypatch.setattr(test_ai, "time", SimpleNamespace(monotonic=lambda: clock[0], sleep=advance))

    class Stream:
        def __init__(self, url, json):
            self.url, self.body = url, json
            self.status_code = {"http503": 503, "http401": 401}.get(primary, 200)
            self.text = "err"

        def __enter__(self):
            if primary == "timeout":
                raise httpx.ReadTimeout("no first byte")
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b""

        def iter_lines(self):
            yield 'data: {"choices":[{"delta":{"content":"가람내과의원 장비는 "}}]}'
            yield 'data: {"choices":[{"delta":{"content":"근거 패널에 있습니다."}}],"usage":{"prompt_tokens":10,"completion_tokens":5}}'
            yield "data: [DONE]"

    def fake_stream(method, url, headers=None, content=None, timeout=None):
        import json as _json
        json = _json.loads(content)
        seen["stream"].append(json["model"])
        if json["model"] == "gemini-3.8-flash":
            assert 0 < timeout.read <= 10
        else:
            assert timeout.read == 20
        return Stream(url, json)

    class R:
        status_code = 200
        text = ""

        def json(self):
            return {"choices": [{"message": {"content": "대체 모델 응답입니다."}}], "usage": {"prompt_tokens": 10, "completion_tokens": 4}}

    def fake_post(url, headers=None, content=None, timeout=None):
        import json as _json
        json = _json.loads(content)
        seen["post"].append(json["model"])
        assert json["reasoning_effort"] == "low" and json["max_tokens"] >= 2000
        return R()

    monkeypatch.setattr(test_ai.httpx, "stream", fake_stream)
    monkeypatch.setattr(test_ai.httpx, "post", fake_post)
    return seen


def _last(c, sid):
    return [m for m in c.get(f"/api/sessions/{sid}/messages").json()["items"] if m["role"] == "assistant"][-1]


def test_test_ai_gemini_primary_and_account_gate(staff_a, staff_b, monkeypatch):
    seen = _test_ai_setup(monkeypatch, "ok")
    assert staff_a.get("/api/auth/me").json()["test_ai"] == [{"provider": "test_gemini", "label": "Google Gemini", "model": "gemini-3.8-flash", "fallback": "gemini-3.6-flash → gemini-3.5-flash-lite → gemini-flash-lite-latest"}]
    assert staff_b.get("/api/auth/me").json()["test_ai"] == []
    sid, run = run_chat(staff_a, "가람내과의원 장비 알려줘", provider="test_gemini")
    assert run["status"] == "COMPLETED" and run["provider"] == "test_gemini" and run["model_id"] == "gemini-3.8-flash"
    assert seen["stream"] == ["gemini-3.8-flash"] and seen["post"] == []
    assert _last(staff_a, sid)["content"].startswith("가람내과의원 장비는")
    _, run = run_chat(staff_b, "가람내과의원 장비 알려줘", provider="test_gemini")  # 허용되지 않은 계정 → DEMO
    assert run["provider"] == "fixture" and len(seen["stream"]) == 1
    assert staff_a.post("/api/v1/agent/runs", json={"session_id": sid, "text": "x", "request_id": "req-exaone-1", "provider": "test_exaone"}).status_code == 422  # EXAONE 폐기


@pytest.mark.parametrize("primary", ["http503", "timeout"])
def test_test_ai_falls_back_to_36(staff_a, monkeypatch, primary):
    seen = _test_ai_setup(monkeypatch, primary)
    sid, run = run_chat(staff_a, "가람내과의원 장비 알려줘", provider="test_gemini")
    assert run["status"] == "COMPLETED" and run["model_id"] == "gemini-3.6-flash"
    assert seen["stream"][-1] == "gemini-3.6-flash"
    assert set(seen["stream"][:-1]) == {"gemini-3.8-flash"}
    assert len(seen["stream"][:-1]) == (6 if primary == "http503" else 1)
    assert seen["post"] == ["gemini-3.6-flash"]
    assert _last(staff_a, sid)["content_blocks"]["model_id"] == "gemini-3.6-flash"


def test_test_ai_auth_error_no_fallback(staff_a, monkeypatch):
    seen = _test_ai_setup(monkeypatch, "http401")
    _, run = run_chat(staff_a, "가람내과의원 장비 알려줘", provider="test_gemini")
    assert run["status"] == "FAILED" and seen["post"] == []  # 키 오류는 대체 모델로 넘기지 않음


def test_display_forms_and_tags():
    from app.names import display_forms

    assert display_forms("(서진)삼성바른병원") == ["삼성바른병원"]
    assert display_forms("서진메디칼_지씨쎌_삼성바른병원") == ["삼성바른병원"]
    assert display_forms("(의)상원의료재단 인천힘찬종합병원**") == ["상원의료재단 인천힘찬종합병원", "인천힘찬종합병원"]
    assert normalize_name("(서진)삼성바른병원") == normalize_name("삼성바른병원")


def test_device_source_check_flags_category_mismatch():
    from types import SimpleNamespace

    from app.device_check import check

    emap = {"원심분리기": "원심분리기", "혈액학": "혈액학분석기"}
    ok = SimpleNamespace(model="원심분리기, DM0424", attributes={"category": "원심분리기"})
    bad = SimpleNamespace(model="뇨화학분석기, UroMeter-120", attributes={"category": "원심분리기"})
    unknown = SimpleNamespace(model="X", attributes={"category": "희귀분류"})
    assert check(ok, emap) is None and check(unknown, emap) is None
    r = check(bad, emap)
    assert r["code"] == "SRC-CAT" and r["expected_class"] == "원심분리기"


def test_customers_list_counts_and_ops_admin_only(admin, staff_a):
    d = admin.get("/api/customers").json()
    garam = next(c for c in d["items"] if c["canonical_name"] == "가람내과의원")
    assert garam["device_count"] >= 4 and garam["report_count"] >= 1 and "가람내과" in garam["aliases"]
    assert staff_a.get("/api/ops/load").status_code == 403
    assert admin.get("/api/ops/load").json()["status"] in ("IDLE", "DONE", "FAILED", "RUNNING")
    assert staff_a.get("/api/devices/source-check.csv").status_code == 200
    det = admin.get(f"/api/customers/{garam['customer_id']}").json()
    assert all("source_check" in v for v in det["devices"])


def test_ops_init_creates_admin_only_on_empty_db(monkeypatch, capsys):
    from scripts import ops_init

    monkeypatch.setenv("OPS_ADMIN_EMAIL", "never@example.invalid")
    monkeypatch.setenv("OPS_ADMIN_PASSWORD", "x" * 12)
    ops_init.main()
    assert "이미 있어 건너뜀" in capsys.readouterr().out
    db = SessionLocal()
    try:
        from app.models import User

        assert not db.scalar(select(User).where(User.email == "never@example.invalid"))
    finally:
        db.close()


def test_qc_image_date_column_inferred_from_values():
    """OCR 헤더 오독(예: '측정일'→'Sag')으로 필수 날짜 열이 빠지면 값이 날짜인 열 1개를 제안 매핑."""
    from app.integration import _infer_date_columns

    sug = {"record_type": "QC", "mapping": {"serial_no": 0, "analyte": 2, "value": 3}, "missing_required": ["measured_at"]}
    rows = [(i, ["DPH20-1003", f"2026-09-1{i}", "HbA1c", "5.1"]) for i in range(1, 5)]
    _infer_date_columns(sug, ["시리얼번호", "Sag", "항목", "측정값"], rows)
    assert sug["mapping"]["measured_at"] == 1 and sug["missing_required"] == []


def test_qc_cal_accepts_images():
    from app.datatypes import DATA_TYPES

    assert {"png", "jpg"} <= set(DATA_TYPES["QC_CAL"]["formats"])


def test_staff_registers_device_via_chat_then_admin_approves(staff_a, admin):
    """일반 팀원(STAFF)이 웹 채팅으로 장비 등록 요청 → 카드 제출 → 관리자 승인 → 정본 반영."""
    sn = "STF" + uuid.uuid4().hex[:7].upper()
    sid, run = run_chat(staff_a, f"가람내과의원에 DPH20 장비 새로 설치됐어 등록해줘 S/N {sn}")
    assert run["status"] == "COMPLETED"
    blk = [m for m in staff_a.get(f"/api/sessions/{sid}/messages").json()["items"] if m["role"] == "assistant"][-1]["content_blocks"]
    assert blk["kind"] == "master_change"
    req = staff_a.get(f"/api/master-changes/{blk['request_id']}").json()
    assert req["kind"] == "CREATE" and req["changes"]["serial_no"]["new"] == sn and req["changes"]["model"]["new"] == "DPH20"
    assert staff_a.post(f"/api/master-changes/{req['request_id']}/submit").status_code == 200
    assert staff_a.post(f"/api/master-changes/{req['request_id']}/approve", json={}).status_code == 403  # 직원은 승인 불가
    r = admin.post(f"/api/master-changes/{req['request_id']}/approve", json={"note": "현장 확인"})
    assert r.status_code == 200 and r.json()["status"] == "APPLIED"
    garam = next(c for c in staff_a.get("/api/customers").json()["items"] if c["canonical_name"] == "가람내과의원")
    assert sn in [d["serial_no"] for d in staff_a.get(f"/api/customers/{garam['customer_id']}").json()["devices"]]


def test_admin_user_management_ai_flag_and_password(admin, staff_a, monkeypatch):
    from fastapi.testclient import TestClient

    from app.config import get_settings
    from app.main import app

    email = f"member{uuid.uuid4().hex[:6]}@example.com"
    assert staff_a.post("/api/admin/users", json={"email": email, "name": "팀원"}).status_code == 403
    r = admin.post("/api/admin/users", json={"email": email, "name": "팀원", "department": "기술부", "ai_test_enabled": True})
    assert r.status_code == 200
    tmp = r.json()["temp_password"]
    assert admin.post("/api/admin/users", json={"email": email, "name": "중복"}).status_code == 409
    c = TestClient(app)
    c.headers.update({"X-Requested-With": "labmediline"})
    assert c.post("/api/auth/login", json={"email": email, "password": tmp}).status_code == 200
    me = c.get("/api/auth/me").json()
    assert me["must_change_password"] is True and me["role"] == "STAFF"
    s = get_settings()  # 서버 AI 켜짐 + 관리자 허용 계정 → Gemini 표시 (TEST_AI_USERS 에 없어도)
    monkeypatch.setattr(s, "test_ai_enabled", True)
    monkeypatch.setattr(s, "test_ai_gemini_api_key", "gemini-test-key-not-real")
    monkeypatch.setattr(s, "test_ai_users", "")
    assert [x["provider"] for x in c.get("/api/auth/me").json()["test_ai"]] == ["test_gemini"]
    uid = me["user_id"]
    admin.patch(f"/api/admin/users/{uid}", json={"ai_test_enabled": False})
    assert c.get("/api/auth/me").json()["test_ai"] == []
    assert c.post("/api/auth/password", json={"current": "wrong-password", "new": "NewPassw0rd!"}).status_code == 403
    assert c.post("/api/auth/password", json={"current": tmp, "new": "NewPassw0rd!"}).status_code == 200
    assert c.get("/api/auth/me").json()["must_change_password"] is False
    admin.patch(f"/api/admin/users/{uid}", json={"active": False})
    assert c.get("/api/auth/me").status_code == 401  # 비활성화 즉시 차단
    me_admin = admin.get("/api/auth/me").json()
    assert admin.patch(f"/api/admin/users/{me_admin['user_id']}", json={"active": False}).status_code == 409  # 본인 비활성화 금지


def test_chat_attachment_upload_goes_to_ocr_pipeline(staff_a):
    """직원이 채팅에 사진(클립보드 붙여넣기 포함)을 올리면 세션 메시지로 남고, 원본 등록 → OCR·추출 → 검수 대기로 처리된다."""
    import io
    import time

    from PIL import Image, ImageDraw

    sid = staff_a.post("/api/sessions", json={}).json()["session_id"]
    im = Image.new("RGB", (900, 300), "white")
    ImageDraw.Draw(im).text((20, 20), f"SERVICE REPORT {uuid.uuid4().hex}", fill="black")
    buf = io.BytesIO()
    im.save(buf, "PNG")
    r = staff_a.post(f"/api/sessions/{sid}/attachments", data={"data_type": "AUTO"},
                     files=[("files", (f"clipboard-{uuid.uuid4().hex[:6]}.png", buf.getvalue(), "image/png"))])
    assert r.status_code == 200, r.text
    item = r.json()["items"][0]
    assert item["outcome"] == "REGISTERED" and item["data_type"] == "SERVICE_REPORT"
    msgs = staff_a.get(f"/api/sessions/{sid}/messages").json()["items"]
    att = [m for m in msgs if (m["content_blocks"] or {}).get("kind") == "attachment"]
    assert len(att) == 1 and att[0]["content_blocks"]["document_id"] == item["document_id"]
    for _ in range(120):
        st = staff_a.get(f"/api/sessions/{sid}/attachments/{item['document_id']}").json()
        if st["status"] not in ("QUEUED", "PROCESSING"):
            break
        time.sleep(1)
    assert st["status"] in ("NEEDS_REVIEW", "FAILED", "APPROVED")
    other = staff_a.post("/api/sessions", json={}).json()["session_id"]
    assert staff_a.get(f"/api/sessions/{other}/attachments/{item['document_id']}").status_code == 404  # 다른 세션에서 조회 불가
    assert staff_a.post(f"/api/sessions/{sid}/attachments", data={"data_type": "PASSWORD"},
                        files=[("files", ("a.png", buf.getvalue(), "image/png"))]).status_code == 422


def test_admin_apply_now_direct_edit(admin, staff_a):
    """관리자 직접 편집: 작성 중 요청을 바로 정본 반영(이력 보존). 직원은 불가."""
    from app.models import Device

    garam = next(c for c in admin.get("/api/customers").json()["items"] if c["canonical_name"] == "가람내과의원")
    dev = admin.get(f"/api/customers/{garam['customer_id']}").json()["devices"][0]
    note = f"직접편집{uuid.uuid4().hex[:4]}"
    x = admin.post("/api/master-changes", json={"kind": "UPDATE", "target_type": "DEVICE", "target_id": dev["device_id"], "changes": {"attr:note": note}}).json()
    y = staff_a.post("/api/master-changes", json={"kind": "UPDATE", "target_type": "DEVICE", "target_id": dev["device_id"], "changes": {"attr:note": "x"}}).json()
    assert staff_a.post(f"/api/master-changes/{y['request_id']}/apply-now", json={}).status_code == 403
    r = admin.post(f"/api/master-changes/{x['request_id']}/apply-now", json={})
    assert r.status_code == 200 and r.json()["status"] == "APPLIED"
    db = SessionLocal()
    try:
        assert db.get(Device, uuid.UUID(dev["device_id"])).attributes["note"] == note
    finally:
        db.close()


def test_test_ai_skips_busy_fallback_to_lite(staff_a, monkeypatch):
    """3.8 혼잡 → 3.6 도 503 → 3.5 Flash-Lite 가 답함(대체 순서·건너뛴 모델 기록)."""
    from app.providers import test_ai

    seen = _test_ai_setup(monkeypatch, "http503")

    class Busy:
        status_code = 503
        text = "busy"

    class Ok:
        status_code = 200
        text = ""

        def json(self):
            return {"choices": [{"message": {"content": "경량 모델 응답입니다."}}], "usage": {}}

    def fake_post(url, headers=None, content=None, timeout=None):
        import json as _json
        json = _json.loads(content)
        seen["post"].append(json["model"])
        return Busy() if json["model"] == "gemini-3.6-flash" else Ok()

    monkeypatch.setattr(test_ai.httpx, "post", fake_post)
    # Use the deterministic advancing clock from _test_ai_setup.
    sid, run = run_chat(staff_a, "가람내과의원 장비 알려줘", provider="test_gemini")
    assert run["status"] == "COMPLETED" and run["model_id"] == "gemini-3.5-flash-lite"
    assert seen["post"] == ["gemini-3.6-flash", "gemini-3.5-flash-lite"]


def test_general_question_gets_org_summary(staff_a):
    """병원 언급 없는 일반 질문 → 권한 범위 전체 집계를 근거로 답(거래처 수 등)."""
    sid, run = run_chat(staff_a, "거래처 몇개 등록되있어?")
    last = [m for m in staff_a.get(f"/api/sessions/{sid}/messages").json()["items"] if m["role"] == "assistant"][-1]
    o = last["content_blocks"]["evidence"]["org_summary"]["records"][0]
    assert o["customers"] >= 2 and o["devices"] >= 1
    assert f"거래처 {o['customers']}곳" in last["content"]
