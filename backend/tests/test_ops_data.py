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


def test_test_ai_only_for_allowed_account(staff_a, staff_b, monkeypatch):
    """외부 AI 시험(EXAONE·Gemini): 키가 설정된 제공자만, 허용 계정만 사용. 그 외는 DEMO 강제. 외부 호출은 모의."""
    from app.config import get_settings
    from app.providers import test_ai

    s = get_settings()
    monkeypatch.setattr(s, "test_ai_enabled", True)
    monkeypatch.setattr(s, "test_ai_exaone_api_key", "exaone-test-key-not-real")
    monkeypatch.setattr(s, "test_ai_gemini_api_key", "")
    monkeypatch.setattr(s, "test_ai_api_key", "")
    monkeypatch.setattr(s, "test_ai_users", "staff.a@demo.local")
    seen = {}

    class R:
        status_code = 200
        text = ""

        def json(self):
            return {"model": "k-exaone_v2.5", "choices": [{"message": {"content": "\n\n가람내과의원 장비 목록은 근거 패널에 있습니다."}}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}}

    def fake_post(url, headers=None, json=None, timeout=None):
        seen.update(url=url, body=json, has_evidence="EVIDENCE" in json["messages"][-1]["content"])
        return R()

    monkeypatch.setattr(test_ai.httpx, "post", fake_post)
    assert [x["provider"] for x in staff_a.get("/api/auth/me").json()["test_ai"]] == ["test_exaone"]  # 키 없는 Gemini 는 미표시
    assert staff_b.get("/api/auth/me").json()["test_ai"] == []
    sid, run = run_chat(staff_a, "가람내과의원 장비 알려줘", provider="test_exaone")
    assert run["status"] == "COMPLETED" and run["provider"] == "test_exaone"
    assert seen["url"] == "https://api.exaone.ai/v1/chat/completions" and seen["has_evidence"]
    assert seen["body"]["model"] == "k-exaone_v2.5" and seen["body"]["reasoning_effort"] == "low"
    last = [m for m in staff_a.get(f"/api/sessions/{sid}/messages").json()["items"] if m["role"] == "assistant"][-1]
    assert last["content_blocks"]["provider"] == "test_exaone" and last["content"].startswith("가람")
    seen.clear()
    _, run = run_chat(staff_a, "가람내과의원 장비 알려줘", provider="test_gemini")  # 키 없는 제공자 → DEMO
    assert run["provider"] == "fixture" and not seen
    _, run = run_chat(staff_b, "가람내과의원 장비 알려줘", provider="test_exaone")  # 허용되지 않은 계정 → DEMO
    assert run["provider"] == "fixture" and not seen
