"""A33-T02: AI 최종 응답(근거 기반) 계약 시험 — DEMO Planner(fixture) + 격리 PostgreSQL 합성 데이터.

모델은 호출하지 않는다. 각 시나리오는 Planner 가 반환하는 final_response 를 스크립트로 고정하고,
서버 검증기가 통과(AI_VERIFIED) 또는 차단(DETERMINISTIC_FALLBACK/FAILED)하는지와 그 사유를 확인한다.
"""
import uuid

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.harness import final_response as fr
from app.harness import tools
from app.models import Device, RecordCandidate, ServiceReport, ToolCall
from tests.test_h01_s014 import scenario  # noqa: F401  (pytest fixture)
from tests.test_llm_planner import call, install, outcome, run


# ---------- 합성 서비스리포트 (승인 정본 경로 = trusted, RecordRegistration 없음)
@pytest.fixture
def sr(scenario):  # noqa: F811
    d, staff, admin = scenario
    with SessionLocal() as db:
        dev = db.get(Device, uuid.UUID(d["old"]))
        cand = RecordCandidate(org_id=dev.org_id, lineage_id=uuid.uuid4(), source_type="CHAT", record_type="SERVICE_REPORT",
                               status="APPROVED", schema_version="t02-synthetic", extractor_version="t02-synthetic",
                               customer_id=dev.customer_id, device_id=dev.device_id)
        db.add(cand); db.flush()
        rep = ServiceReport(org_id=dev.org_id, customer_id=dev.customer_id, device_id=dev.device_id,
                            occurred_at=__import__("datetime").date(2026, 5, 3), symptom="합성 시약 라인 누수",
                            suspected_cause="합성 튜브 노후 의심", confirmed_cause=None, action="합성 튜브 교체",
                            outcome="합성 정상 동작 확인", outcome_verification="DOCUMENTED", follow_up=None,
                            source_type="CHAT", candidate_id=cand.candidate_id)
        db.add(rep); db.commit()
        rid = str(rep.report_id)
    return d, staff, rid


def _row(c, ref, key, val):
    res = next(r for r in c["results"] if r["ref"] == ref)
    return next(x for x in res["result"]["records"] if str(x.get(key)) == val)


def _done(c, final, refs=None):
    refs = refs or [r["ref"] for r in c["results"]]
    return dict(action="DONE", intent="READ", objective="synthetic lookup", answer_refs=refs, result_ref=refs[-1], final_response=final)


def _fact(cid, ref, idf, rid, path, value, statement):
    return dict(claim_id=cid, kind="ROW_FIELD", evidence_ref=ref, record_id_field=idf, record_id=rid, field_path=path, value=value, statement=statement)


def _devices_then(d, finalize):
    """list_devices(ref) 실행 후 finalize(c) 로 DONE."""
    def script(c, n):
        if n == 1:
            return call("list_devices", {"customer_id": d["ref"]})
        return finalize(c)
    return script


def _model_fact(c, d, statement=None, value=None):
    ref = c["results"][-1]["ref"]
    row = _row(c, ref, "device_id", d["old"])
    v = row["model"] if value is None else value
    return ref, row, _fact("C1", ref, "device_id", d["old"], "model", v, statement or f"장비 모델은 {row['model']}입니다.")


def _fr(claims, segments, status="COMPLETED"):
    return dict(objective="합성 장비 조회", claims=claims, segments=segments, completion_status=status)


def _status(r):
    out = outcome(r)
    return out.get("final_response_status"), out.get("final_response_reason")


# T02-01 정상: 검증된 사실 1건 → AI 작성 응답 통과
def test_t02_01_verified_fact_passes(scenario, monkeypatch):  # noqa: F811
    d, staff, _ = scenario
    def fin(c):
        ref, row, f = _model_fact(c, d)
        return _done(c, _fr([f], [dict(kind="FACT", text=f["statement"], claim_id="C1")]))
    install(monkeypatch, _devices_then(d, fin))
    _, r = run(staff, "합성 장비 모델 알려줘")
    assert r["status"] == "COMPLETED", r
    assert _status(r)[0] == "AI_VERIFIED", outcome(r)
    assert "장비 모델은 3100입니다." in r["assistant_message"]["content"]
    assert r["verification"]["ai_final_response_success"] is True and r["verification"]["claim_status"] == "VERIFIED"


# T02-02 final_response 누락 → 결정론 대체, 화면에 제한 모드 명시, 도구 재실행 없음
def test_t02_02_missing_final_response_falls_back_visibly(scenario, monkeypatch):  # noqa: F811
    d, staff, _ = scenario
    install(monkeypatch, _devices_then(d, lambda c: _done(c, None) | {"final_response": None}))
    _, r = run(staff)
    assert _status(r) == ("DETERMINISTIC_FALLBACK", "MISSING_AI_FINAL_RESPONSE"), outcome(r)
    assert r["assistant_message"]["content"].startswith("[제한 모드")
    assert r["verification"]["ai_final_response_success"] is False
    with SessionLocal() as db:
        n = len(list(db.scalars(select(ToolCall).where(ToolCall.run_id == uuid.UUID(r["run_id"])))))
    assert n == 1


# T02-03 final_response 스키마 오류 → 계획은 유지, 응답만 대체
def test_t02_03_invalid_schema_falls_back(scenario, monkeypatch):  # noqa: F811
    d, staff, _ = scenario
    install(monkeypatch, _devices_then(d, lambda c: _done(c, {"objective": "x", "segments": "not-a-list"})))
    _, r = run(staff)
    assert _status(r) == ("DETERMINISTIC_FALLBACK", "INVALID_FINAL_RESPONSE_SCHEMA"), outcome(r)


# T02-04 실행 결과에 없는 레코드 ID → 차단
def test_t02_04_unknown_record_blocked(scenario, monkeypatch):  # noqa: F811
    d, staff, _ = scenario
    def fin(c):
        ref = c["results"][-1]["ref"]
        f = _fact("C1", ref, "device_id", str(uuid.uuid4()), "model", "3100", "장비 모델은 3100입니다.")
        return _done(c, _fr([f], [dict(kind="FACT", text=f["statement"], claim_id="C1")]))
    install(monkeypatch, _devices_then(d, fin))
    _, r = run(staff)
    assert _status(r) == ("DETERMINISTIC_FALLBACK", "FINAL_RESPONSE_RECORD_NOT_FOUND"), outcome(r)


# T02-05 존재하는 ID 에 다른 값(모델 바꿔치기) → 차단
def test_t02_05_value_swap_blocked(scenario, monkeypatch):  # noqa: F811
    d, staff, _ = scenario
    def fin(c):
        ref, row, f = _model_fact(c, d, statement="장비 모델은 AU480입니다.", value="AU480")
        return _done(c, _fr([f], [dict(kind="FACT", text=f["statement"], claim_id="C1")]))
    install(monkeypatch, _devices_then(d, fin))
    _, r = run(staff)
    assert _status(r) == ("DETERMINISTIC_FALLBACK", "FINAL_RESPONSE_FIELD_VALUE_MISMATCH"), outcome(r)


# T02-06 값은 맞지만 문장이 다른 값을 말함 → 차단
def test_t02_06_statement_value_mismatch_blocked(scenario, monkeypatch):  # noqa: F811
    d, staff, _ = scenario
    def fin(c):
        ref, row, f = _model_fact(c, d, statement="장비 모델은 AU-480입니다.")
        return _done(c, _fr([f], [dict(kind="FACT", text=f["statement"], claim_id="C1")]))
    install(monkeypatch, _devices_then(d, fin))
    _, r = run(staff)
    assert _status(r)[0] == "DETERMINISTIC_FALLBACK"
    assert _status(r)[1] in ("FINAL_RESPONSE_SEMANTIC_LABEL_OR_VALUE_MISMATCH", "FINAL_RESPONSE_UNBOUND_NUMBER_OR_CODE"), outcome(r)


# T02-07 근거 없는 숫자 추가 → 차단
def test_t02_07_unbound_number_blocked(scenario, monkeypatch):  # noqa: F811
    d, staff, _ = scenario
    def fin(c):
        ref, row, f = _model_fact(c, d, statement="장비 모델은 3100이며 5년 사용했습니다.")
        return _done(c, _fr([f], [dict(kind="FACT", text=f["statement"], claim_id="C1")]))
    install(monkeypatch, _devices_then(d, fin))
    _, r = run(staff)
    assert _status(r) == ("DETERMINISTIC_FALLBACK", "FINAL_RESPONSE_UNBOUND_NUMBER_OR_CODE"), outcome(r)


def _sr_script(d, rid, segs_fn, claims_fn, query=None):
    def script(c, n):
        if n == 1:
            args = {"customer_id": d["ref"]}
            if query:
                args["query"] = query
            return call("search_service_history", args)
        ref = c["results"][-1]["ref"]
        return _done(c, _fr(claims_fn(ref), segs_fn(ref)))
    return script


def _sr_action(ref, rid):
    return _fact("C1", ref, "report_id", rid, "action", "합성 튜브 교체", "조치는 합성 튜브 교체였습니다.")


# T02-08 승인 서비스리포트 사실 → VERIFIED
def test_t02_08_service_report_fact_verified(sr, monkeypatch):
    d, staff, rid = sr
    install(monkeypatch, _sr_script(d, rid, lambda ref: [dict(kind="FACT", text="조치는 합성 튜브 교체였습니다.", claim_id="C1")],
                                    lambda ref: [_sr_action(ref, rid)]))
    _, r = run(staff, "합성 누수 사례 알려줘")
    assert _status(r)[0] == "AI_VERIFIED", outcome(r)
    assert r["verification"]["claim_status"] == "VERIFIED"


def _analysis(text, typ="INFERENCE", basis=("C1",)):
    return dict(kind="ANALYSIS", text=text, basis_claim_ids=list(basis), analysis_type=typ)


# T02-09 조치를 해결 원인으로 단정 → 차단
def test_t02_09_causal_attribution_blocked(sr, monkeypatch):
    d, staff, rid = sr
    install(monkeypatch, _sr_script(d, rid, lambda ref: [dict(kind="FACT", text="조치는 합성 튜브 교체였습니다.", claim_id="C1"),
                                                         _analysis("튜브 교체로 해결되었다고 추정합니다.")],
                                    lambda ref: [_sr_action(ref, rid)]))
    _, r = run(staff, "합성 누수 사례 알려줘")
    assert _status(r) == ("DETERMINISTIC_FALLBACK", "CAUSAL_ATTRIBUTION_UNSUPPORTED"), outcome(r)


# T02-10 후속 기록 없음을 재발 없음으로 단정 → 차단
def test_t02_10_recurrence_absence_blocked(sr, monkeypatch):
    d, staff, rid = sr
    install(monkeypatch, _sr_script(d, rid, lambda ref: [dict(kind="FACT", text="조치는 합성 튜브 교체였습니다.", claim_id="C1"),
                                                         _analysis("이후 재발하지 않았다고 추정합니다.")],
                                    lambda ref: [_sr_action(ref, rid)]))
    _, r = run(staff, "합성 누수 사례 알려줘")
    assert _status(r) == ("DETERMINISTIC_FALLBACK", "RECURRENCE_ABSENCE_UNSUPPORTED"), outcome(r)


# T02-11 한정 표현을 갖춘 추론 + 미확인 필드(ABSENCE) → 통과, 사실/추론/미확인 구분 표시
def test_t02_11_qualified_inference_and_absence_pass(sr, monkeypatch):
    d, staff, rid = sr
    def claims(ref):
        return [_sr_action(ref, rid),
                dict(claim_id="C2", kind="ABSENCE", evidence_ref=ref, record_id_field="report_id", record_id=rid,
                     field_path="confirmed_cause", value=None, statement="확인된 원인은 기록되지 않아 미확인입니다.")]
    def segs(ref):
        return [dict(kind="FACT", text="조치는 합성 튜브 교체였습니다.", claim_id="C1"),
                dict(kind="UNCONFIRMED", text="확인된 원인은 기록되지 않아 미확인입니다.", claim_id="C2"),
                _analysis("튜브 상태가 증상과 관련되었을 가능성이 있으나 원인은 확정할 수 없습니다.")]
    install(monkeypatch, _sr_script(d, rid, segs, claims))
    _, r = run(staff, "합성 누수 사례 알려줘")
    assert _status(r)[0] == "AI_VERIFIED", outcome(r)
    text = r["assistant_message"]["content"]
    assert "[미확인]" in text and "[AI 분석/추론]" in text and "조치는 합성 튜브 교체였습니다." in text
    assert r["verification"]["claim_status"] == "UNVERIFIED"  # 미확인 항목이 섞이면 전체를 확정으로 표시하지 않음


def _two_lists(d, second_customer, finalize):
    def script(c, n):
        if n == 1:
            return call("list_devices", {"customer_id": d["ref"]})
        if n == 2:
            return call("list_devices", {"customer_id": second_customer})
        return finalize(c)
    return script


# T02-12 같은 레코드를 두 번 인용한 '비교' → 차단
def test_t02_12_comparison_same_record_blocked(scenario, monkeypatch):  # noqa: F811
    d, staff, _ = scenario
    def fin(c):
        ref = c["results"][-1]["ref"]
        f1 = _fact("C1", ref, "device_id", d["old"], "model", "3100", "장비 모델은 3100입니다.")
        f2 = _fact("C2", ref, "device_id", d["old"], "model", "3100", "장비 모델은 3100입니다.")
        segs = [dict(kind="FACT", text=f1["statement"], claim_id="C1"), dict(kind="FACT", text=f2["statement"], claim_id="C2"),
                _analysis("두 장비의 모델은 동일합니다.", "COMPARISON", ("C1", "C2"))]
        return _done(c, _fr([f1, f2], segs))
    install(monkeypatch, _devices_then(d, fin))
    _, r = run(staff)
    assert _status(r) == ("DETERMINISTIC_FALLBACK", "COMPARISON_SAME_RECORD"), outcome(r)


def _cross(d, text):
    def fin(c):
        r1, r2 = c["results"][0]["ref"], c["results"][1]["ref"]
        other = next(x for x in c["results"][1]["result"]["records"] if x["model"] == "3100")
        f1 = _fact("C1", r1, "device_id", d["old"], "model", "3100", "장비 모델은 3100입니다.")
        f2 = _fact("C2", r2, "device_id", other["device_id"], "model", "3100", "장비 모델은 3100입니다.")
        segs = [dict(kind="FACT", text=f1["statement"], claim_id="C1"), dict(kind="FACT", text=f2["statement"], claim_id="C2"),
                _analysis(text, "COMPARISON", ("C1", "C2"))]
        return _done(c, _fr([f1, f2], segs))
    return fin


# T02-13 서로 다른 거래처 비교: 실제 다른 거래처면 통과, 같은 거래처라고 말하면 차단
def test_t02_13_cross_customer_comparison(scenario, monkeypatch):  # noqa: F811
    d, staff, _ = scenario
    install(monkeypatch, _two_lists(d, d["other"], _cross(d, "두 거래처 간 장비 모델은 동일합니다.")))
    _, r = run(staff)
    assert _status(r)[0] == "AI_VERIFIED", outcome(r)
    install(monkeypatch, _two_lists(d, d["other"], _cross(d, "같은 거래처의 두 장비 모델은 동일합니다.")))
    _, r = run(staff)
    assert _status(r) == ("DETERMINISTIC_FALLBACK", "COMPARISON_SAME_CUSTOMER_UNSUPPORTED"), outcome(r)


# T02-14 같은 거래처 레코드를 '다른 거래처' 비교로 서술 → 차단
def test_t02_14_cross_customer_claim_on_same_customer_blocked(scenario, monkeypatch):  # noqa: F811
    d, staff, _ = scenario
    def fin(c):
        ref = c["results"][-1]["ref"]
        rows = c["results"][-1]["result"]["records"]
        a, b = rows[0], rows[1]
        f1 = _fact("C1", ref, "device_id", a["device_id"], "model", a["model"], f"장비 모델은 {a['model']}입니다.")
        f2 = _fact("C2", ref, "device_id", b["device_id"], "model", b["model"], f"장비 모델은 {b['model']}입니다.")
        segs = [dict(kind="FACT", text=f1["statement"], claim_id="C1"), dict(kind="FACT", text=f2["statement"], claim_id="C2"),
                _analysis("다른 거래처 장비와 모델이 다릅니다.", "COMPARISON", ("C1", "C2"))]
        return _done(c, _fr([f1, f2], segs))
    install(monkeypatch, _devices_then(d, fin))
    _, r = run(staff)
    assert _status(r) == ("DETERMINISTIC_FALLBACK", "COMPARISON_CROSS_CUSTOMER_UNSUPPORTED"), outcome(r)


# T02-15 결과 없음: 제한 설명 없으면 차단, 있으면 통과
def test_t02_15_no_results_requires_limitation(scenario, monkeypatch):  # noqa: F811
    d, staff, _ = scenario
    def script_with(segs):
        return lambda c, n: call("get_qc_history", {"device_id": d["old"]}) if n == 1 else _done(c, _fr([], segs, "NO_RESULTS"))
    install(monkeypatch, script_with([dict(kind="FOLLOW_UP", text="다른 기간으로 다시 조회할 수 있습니다.")]))
    _, r = run(staff)
    assert _status(r) == ("DETERMINISTIC_FALLBACK", "EMPTY_RESULT_LIMITATION_MISSING"), outcome(r)
    install(monkeypatch, script_with([dict(kind="LIMITATION", text="요청 범위에서 QC 기록이 조회되지 않았습니다.")]))
    _, r = run(staff)
    assert _status(r)[0] == "AI_VERIFIED" and outcome(r)["status"] == "NO_RESULTS", outcome(r)


# T02-16 잘린 결과(전체 > 반환): 제한 설명 필수, 전체 건수는 SQL 결과 필드로만
def test_t02_16_truncated_result_partial(scenario, monkeypatch):  # noqa: F811
    d, staff, _ = scenario
    def script_with(with_limit):
        def script(c, n):
            if n == 1:
                return call("search_devices_org", {"models": ["AU480"], "limit": 2})
            res = c["results"][-1]
            total = res["result"]["total_count"]
            claim = dict(claim_id="C1", kind="RESULT_FIELD", evidence_ref=res["ref"], field_path="total_count", value=total,
                         statement=f"전체 건수는 {total}건입니다.")
            segs = [dict(kind="FACT", text=claim["statement"], claim_id="C1")]
            if with_limit:
                segs.append(dict(kind="LIMITATION", text="일부 거래처만 표시했습니다."))
            return _done(c, _fr([claim], segs, "PARTIAL"))
        return script
    install(monkeypatch, script_with(False))
    _, r = run(staff, "AU480 쓰는 거래처 알려줘")
    assert outcome(r)["status"] == "PARTIAL" and outcome(r)["truncated"] is True, outcome(r)
    assert _status(r) == ("DETERMINISTIC_FALLBACK", "PARTIAL_RESULT_LIMITATION_MISSING"), outcome(r)
    install(monkeypatch, script_with(True))
    _, r = run(staff, "AU480 쓰는 거래처 알려줘")
    assert _status(r)[0] == "AI_VERIFIED", outcome(r)
    assert "[조회 범위]" in r["assistant_message"]["content"]


# T02-17 '서비스리포트만': 식별 조회는 실행 가능하나 인용 불가, 서비스리포트 인용은 통과
def test_t02_17_service_reports_only_scope(sr, monkeypatch):
    d, staff, rid = sr
    def script_with(cite_devices):
        def script(c, n):
            if n == 1:
                return call("list_devices", {"customer_id": d["ref"]})
            if n == 2:
                return call("search_service_history", {"customer_id": d["ref"]})
            dev_ref, sr_ref = c["results"][0]["ref"], c["results"][1]["ref"]
            if cite_devices:
                f = _fact("C1", dev_ref, "device_id", d["old"], "model", "3100", "장비 모델은 3100입니다.")
            else:
                f = _sr_action(sr_ref, rid)
            return _done(c, _fr([f], [dict(kind="FACT", text=f["statement"], claim_id="C1")]))
        return script
    install(monkeypatch, script_with(False))
    _, r = run(staff, "서비스리포트만 보고 합성 누수 사례 알려줘")
    assert outcome(r)["source_scope"] == "SERVICE_REPORTS_ONLY"
    assert _status(r)[0] == "AI_VERIFIED", outcome(r)
    install(monkeypatch, script_with(True))
    _, r = run(staff, "서비스리포트만 보고 합성 누수 사례 알려줘")
    assert _status(r) == ("DETERMINISTIC_FALLBACK", "FINAL_RESPONSE_CLAIM_SOURCE_SCOPE_VIOLATION"), outcome(r)


# T02-18 '회사 DB만': 첨부(OCR) 도구 실행 차단, 일반 기술 설명 차단
def test_t02_18_company_db_only_scope(scenario, monkeypatch):  # noqa: F811
    d, staff, _ = scenario
    install(monkeypatch, lambda c, n: call("get_session_attachments", {}))
    _, r = run(staff, "회사 DB만 보고 알려줘")
    assert r["status"] == "FAILED" and outcome(r)["reason"] == "SOURCE_SCOPE_VIOLATION", outcome(r)
    def fin(c):
        ref, row, f = _model_fact(c, d)
        return _done(c, _fr([f], [dict(kind="FACT", text=f["statement"], claim_id="C1"),
                                   dict(kind="GENERAL_TECHNICAL", text="생화학 분석기는 일반적으로 정기 점검이 필요합니다.")]))
    install(monkeypatch, _devices_then(d, fin))
    _, r = run(staff, "회사 DB만 보고 장비 모델 알려줘")
    assert _status(r) == ("DETERMINISTIC_FALLBACK", "GENERAL_TECHNICAL_SOURCE_SCOPE_VIOLATION"), outcome(r)


# T02-19 '웹 검색만'(미연결)·출처 충돌 → 도구 실행 없이 실패, 다른 출처로 대체하지 않음
@pytest.mark.parametrize("text,reason", [("웹 검색만 해서 알려줘", "SOURCE_SCOPE_UNAVAILABLE"),
                                         ("회사 DB만, 웹 검색만 해서 알려줘", "SOURCE_SCOPE_CONFLICT")])
def test_t02_19_unavailable_or_conflicting_scope(scenario, monkeypatch, text, reason):  # noqa: F811
    d, staff, _ = scenario
    install(monkeypatch, lambda c, n: call("list_devices", {"customer_id": d["ref"]}))
    _, r = run(staff, text)
    assert r["status"] == "FAILED", r
    assert outcome(r)["reason"] == reason and outcome(r)["calls_executed"] == 0, outcome(r)


# T02-20 출처 분류표가 등록 도구 전체를 덮고, 미분류 신규 도구는 제한 범위에서 차단
def test_t02_20_tool_source_policy_complete_and_fail_closed():
    assert set(tools.REGISTRY) <= set(fr.TOOL_SOURCE_CLASS), set(tools.REGISTRY) - set(fr.TOOL_SOURCE_CLASS)
    for scope in ("COMPANY_DB_ONLY", "SERVICE_REPORTS_ONLY", "WEB_ONLY", "ATTACHMENTS_ONLY", "CONFLICT"):
        assert not fr.tool_allowed(scope, "web_search") and not fr.tool_citable(scope, "web_search")
    assert fr.tool_allowed("COMPANY_DB_ONLY", "search_service_history") and not fr.tool_allowed("COMPANY_DB_ONLY", "get_session_attachments")
    assert fr.tool_allowed("SERVICE_REPORTS_ONLY", "resolve_customer") and not fr.tool_citable("SERVICE_REPORTS_ONLY", "resolve_customer")
    assert not fr.tool_citable("COMPANY_DB_ONLY", "propose_schedule")
    assert fr.source_scope("합성 병원 장비 알려줘") == "AUTO"
