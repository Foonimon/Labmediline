"""C03 (A33 §4 / A33-CBR-01~07): CBR 사례 검색 AI 도구 — 합성 seed 기본 조직."""
import uuid

from sqlalchemy import select

from app.db import SessionLocal
from app.harness import tools
from app.harness.final_response import TOOL_SOURCE_CLASS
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
    assert TOOL_SOURCE_CLASS["search_failure_cases"] == "COMPANY_DB_SERVICE_REPORT"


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

from app import cbr  # noqa: E402
from tests.test_a33_t02_final_response import _analysis, _done, _fact, _fr, _status, sr  # noqa: E402,F401
from tests.test_h01_s014 import scenario  # noqa: E402,F401
from tests.test_llm_planner import call, install, outcome, run  # noqa: E402


@pytest.fixture
def cases(sr):  # noqa: F811
    d, staff, rid = sr
    with SessionLocal() as db:
        rep = db.get(ServiceReport, uuid.UUID(rid))
        rep.approved_by = db.scalar(select(User.user_id).where(User.email == f"h01-admin-{d['suffix']}@demo.local"))
        db.flush()
        cbr.rebuild_device(db, uuid.UUID(d["old"]))
        db.commit()
    return d, staff, rid


def _cbr_script(d, segs_fn, claims_fn):
    def script(c, n):
        if n == 1:
            return call("search_failure_cases", {"device_id": d["old"], "symptom_codes": ["LEAK"]})
        ref = c["results"][-1]["ref"]
        return _done(c, _fr(claims_fn(ref), segs_fn(ref)))
    return script


def test_planner_cbr_case_fact_verified(cases, monkeypatch):
    d, staff, rid = cases
    stmt = "과거 증상은 합성 시약 라인 누수였습니다."
    install(monkeypatch, _cbr_script(d, lambda ref: [dict(kind="FACT", text=stmt, claim_id="C1")],
                                     lambda ref: [_fact("C1", ref, "report_id", rid, "symptom", "합성 시약 라인 누수", stmt)]))
    _, r = run(staff, "합성 장비에서 물이 새")
    assert _status(r)[0] == "AI_VERIFIED", outcome(r)
    res = [x for x in outcome(r)["results"] if x["tool"] == "search_failure_cases"][0]["result"]
    assert res["records"][0]["report_id"] == rid and res["records"][0]["tier"] == "SAME_CUSTOMER_SAME_MODEL"


def test_planner_cbr_wrong_value_and_causal_claim_blocked(cases, monkeypatch):
    d, staff, rid = cases
    stmt = "과거 증상은 합성 전원 고장이었습니다."
    install(monkeypatch, _cbr_script(d, lambda ref: [dict(kind="FACT", text=stmt, claim_id="C1")],
                                     lambda ref: [_fact("C1", ref, "report_id", rid, "symptom", "합성 전원 고장", stmt)]))
    _, r = run(staff, "합성 장비에서 물이 새")
    assert _status(r)[0] != "AI_VERIFIED", outcome(r)
    ok = "과거 증상은 합성 시약 라인 누수였습니다."
    install(monkeypatch, _cbr_script(d, lambda ref: [dict(kind="FACT", text=ok, claim_id="C1"),
                                                     _analysis("그 조치로 해결되었다고 추정합니다.")],
                                     lambda ref: [_fact("C1", ref, "report_id", rid, "symptom", "합성 시약 라인 누수", ok)]))
    _, r = run(staff, "합성 장비에서 물이 새")
    assert _status(r) == ("DETERMINISTIC_FALLBACK", "CAUSAL_ATTRIBUTION_UNSUPPORTED"), outcome(r)


# ---------- C04: 사례 순번·report_id 영속, 재접속 후 'n번째' 조회, 권한 회수 시 차단
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app as _app  # noqa: E402
from app.models import ChatSession, Device as _Dev, UserCustomerScope  # noqa: E402
from tests.test_llm_planner import block  # noqa: E402,F401
from tests.test_h01_s014 import PW as _PW  # noqa: E402


@pytest.fixture
def two_cases(cases):
    d, staff, rid = cases
    with SessionLocal() as db:
        first = db.get(ServiceReport, uuid.UUID(rid))
        other_dev = db.scalar(select(_Dev).where(_Dev.customer_id == uuid.UUID(d["other"])))
        from app.models import RecordCandidate
        cand = RecordCandidate(org_id=first.org_id, lineage_id=uuid.uuid4(), source_type="CHAT", record_type="SERVICE_REPORT",
                               status="APPROVED", schema_version="c04-synthetic", extractor_version="c04-synthetic",
                               customer_id=other_dev.customer_id, device_id=other_dev.device_id)
        db.add(cand); db.flush()
        rep = ServiceReport(org_id=first.org_id, customer_id=other_dev.customer_id, device_id=other_dev.device_id,
                            occurred_at=__import__("datetime").date(2026, 4, 1), symptom="합성 배관 누수",
                            action="합성 밸브 교체", outcome="합성 정상", source_type="CHAT",
                            candidate_id=cand.candidate_id, approved_by=first.approved_by)
        db.add(rep); db.flush()
        cbr.rebuild_device(db, other_dev.device_id)
        db.commit()
        rid2 = str(rep.report_id)
    return d, staff, rid, rid2


def test_case_ordinal_persists_across_relogin_and_scope(two_cases, monkeypatch):
    d, staff, rid, rid2 = two_cases
    seen = {}

    def first(c, n):
        if n == 1:
            return call("search_failure_cases", {"device_id": d["old"], "symptom_codes": ["LEAK"]})
        return _done(c, None)
    install(monkeypatch, first)
    sid, r = run(staff, "합성 장비에서 물이 새")
    with SessionLocal() as db:
        st = db.get(ChatSession, uuid.UUID(sid)).context["case_state"]
    assert [x["rank"] for x in st["items"]] == [1, 2] and st["items"][1]["report_id"] == rid2

    def second(c, n):
        if n == 1:
            seen["state"] = c["case_state"]
            pick = next(x for x in c["case_state"]["items"] if x["rank"] == 2)
            return call("get_service_report", {"report_id": pick["report_id"]})
        seen["result"] = c["results"][-1]["result"]
        return _done(c, None)
    install(monkeypatch, second)
    fresh = TestClient(_app)  # 로그아웃·재로그인과 같은 새 클라이언트
    email = f"h01-staff-{d['suffix']}@demo.local"
    assert fresh.post("/api/auth/login", json={"email": email, "password": _PW}).status_code == 200
    fresh.headers.update({"X-Requested-With": "labmediline"})
    from tests.test_h01_s014 import send as _send
    _send(fresh, sid, "두 번째 사례 자세히 알려줘")
    assert seen["result"]["status"] == "OK" and seen["result"]["records"][0]["report_id"] == rid2
    assert seen["result"]["records"][0]["source"]["note"] == "원본 파일 미등록 — DB 기록만 표시"

    with SessionLocal() as db:  # 두 번째 사례 거래처 권한 회수
        uid = db.scalar(select(User.user_id).where(User.email == email))
        db.delete(db.get(UserCustomerScope, (uid, uuid.UUID(d["other"]))))
        db.commit()

    def third(c, n):
        if n == 1:
            seen["state3"] = c["case_state"]
            return call("get_service_report", {"report_id": rid2})
        seen["result3"] = c["results"][-1]["result"]
        return _done(c, None)
    install(monkeypatch, third)
    _send(fresh, sid, "두 번째 사례 다시 보여줘")
    assert seen["state3"]["hidden_by_scope"] == 1 and all(x["report_id"] != rid2 for x in seen["state3"]["items"])
    assert seen.get("result3", {}).get("status") in (None, "DENIED")
    fresh.close()
