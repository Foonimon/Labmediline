"""C03 (A33 §4 / A33-CBR-01~07): CBR 사례 검색 AI 도구 — 합성 seed 기본 조직."""
import uuid

from sqlalchemy import select

from app.db import SessionLocal
from app.harness import tools
from app.models import Customer, Device, ServiceReport, User
from app.providers.gemini_native import ALLOWED
from app.security import allowed_customer_ids


def _run(email, **args):
    db = SessionLocal()
    u = db.scalar(select(User).where(User.email == email))
    ctx = tools.ToolContext(db=db, user=u, allowed=allowed_customer_ids(db, u), trace_id="c03")
    return db, ctx, tools.execute(ctx, "search_failure_cases", args)


def _dev(db, customer, model):
    c = db.scalar(select(Customer).where(Customer.canonical_name == customer))
    return db.scalar(select(Device).where(Device.customer_id == c.customer_id, Device.model == model))


def test_registered_everywhere():
    assert "search_failure_cases" in tools.REGISTRY and "search_failure_cases" in ALLOWED


def test_leak_same_customer_first_then_other_customers_with_real_reports():
    db, ctx, _ = _run("staff.a@demo.local")
    d = _dev(db, "다온의원", "LX-7180")
    r = tools.execute(ctx, "search_failure_cases", {"device_id": str(d.device_id), "symptom_codes": ["LEAK"], "limit": 10})
    assert r["status"] == "OK", r
    recs = r["records"]
    assert recs[0]["tier"] == "SAME_CUSTOMER_SAME_MODEL" and recs[0]["customer_name"] == "다온의원"
    tiers = [x["tier"] for x in recs]
    assert tiers.index("OTHER_CUSTOMER_SAME_MODEL") > 0
    same_model = [x for x in recs if x["tier"] in ("SAME_CUSTOMER_SAME_MODEL", "OTHER_CUSTOMER_SAME_MODEL")]
    assert {x["model"] for x in same_model} == {"LX-7180"}  # LX-7810 은 동일 모델로 합치지 않음
    assert len({x["customer_id"] for x in same_model}) == 5
    for x in recs:  # 실제 서비스리포트 ID만 근거로 사용
        for rid in x["report_ids"]:
            assert db.get(ServiceReport, uuid.UUID(rid)) is not None
        assert x["service_completed"] is True
        assert x["resolution_label"] and x["recurrence_label"]
    # 전체 SQL 집계는 반환 사례와 별도(동일 모델·동일 증상 전체)
    st = r["stats"]["same_model_same_symptom"]
    assert st["total_cases"] == 6 and st["customers"] == 5
    assert st["resolution"]["UNKNOWN"] == 1 and st["resolution_confirmed"] == 5
    db.close()


def test_similar_model_only_as_related_tier_and_expansion_flagged():
    db, ctx, _ = _run("staff.a@demo.local")
    r = tools.execute(ctx, "search_failure_cases", {"model": "LX-7180", "symptom_codes": ["LEAK"], "limit": 10})
    related = [x for x in r["records"] if x["model"] == "LX-7810"]
    assert related and all(x["tier"] == "RELATED_MODEL" for x in related)
    assert "RELATED_MODEL" in r["scope"]["scope_expanded"]
    # 상위 단계로 limit 이 차면 범위 확대하지 않음
    r2 = tools.execute(ctx, "search_failure_cases", {"model": "LX-7180", "symptom_codes": ["LEAK"], "limit": 3})
    assert r2["scope"]["scope_expanded"] == [] and all(x["model"] == "LX-7180" for x in r2["records"])
    db.close()


def test_scope_limited_staff_sees_only_allowed_customers():
    db, ctx, _ = _run("staff.b@demo.local")  # 가람·다온만
    names = {db.get(Customer, c).canonical_name for c in ctx.allowed}
    r = tools.execute(ctx, "search_failure_cases", {"model": "LX-7180", "symptom_codes": ["LEAK"], "limit": 10})
    assert {x["customer_name"] for x in r["records"]} <= names
    assert r["stats"]["same_model_same_symptom"]["customers"] <= len(names)
    other = db.scalar(select(Customer).where(Customer.canonical_name == "미르병원"))
    denied = tools.execute(ctx, "search_failure_cases", {"customer_id": str(other.customer_id), "model": "LX-7180"})
    assert denied["status"] == "DENIED"
    dev = _dev(db, "미르병원", "LX-7180")
    assert tools.execute(ctx, "search_failure_cases", {"device_id": str(dev.device_id)})["status"] == "DENIED"
    db.close()


def test_no_model_needs_input_and_unknown_model_empty_without_fabrication():
    db, ctx, _ = _run("staff.a@demo.local")
    assert tools.execute(ctx, "search_failure_cases", {"symptom_codes": ["LEAK"]})["status"] == "NEEDS_INPUT"
    r = tools.execute(ctx, "search_failure_cases", {"model": "ZZ-9999", "symptom_codes": ["LEAK"]})
    assert r["status"] == "EMPTY" and r["records"] == []
    bad = tools.execute(ctx, "search_failure_cases", {"model": "LX-7180", "symptom_codes": ["NOT_A_CODE"], "limit": 2})
    assert bad["scope"]["symptom_codes"] == []  # 사전에 없는 코드는 버림(조작 차단)
    db.close()


# ---------- AI Planner 경로: 모델이 사례 검색 도구를 호출하고 근거 기반 최종 응답이 검증된다 (DEMO Planner, 모델 호출 없음)
import pytest  # noqa: E402

def test_direct_agent_persists_case_order_for_followups(monkeypatch):
    """C04(R1 이후 direct): AI 가 사례 검색을 하면 순번·report_id 가 세션에 남아 '두 번째 사례' 후속 질문의 근거가 된다."""
    from app.models import ChatSession
    from tests.conftest import client_for
    from tests.direct_mock import call, install, run, text
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        dev = db.scalar(select(Device).where(Device.model == "LX-7180", Device.customer_id.in_(allowed_customer_ids(db, u))))
    install(monkeypatch, "staff.a@demo.local",
            lambda n, last: call("search_failure_cases", {"device_id": str(dev.device_id), "symptom_codes": ["LEAK"]}) if n == 1 else text("사례를 찾았습니다."))
    sid, r, b = run(client_for("staff.a@demo.local"), "LX-7180 누수 사례 찾아줘")
    assert r["status"] == "COMPLETED", (r.get("error_code"), b)
    with SessionLocal() as db:
        st = (db.get(ChatSession, uuid.UUID(sid)).context or {}).get("case_state") or {}
    items = st.get("items") or []
    assert items and [x["rank"] for x in items] == list(range(1, len(items) + 1)) and all(x.get("report_id") for x in items)
