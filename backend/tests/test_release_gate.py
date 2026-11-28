"""v2.2 §15 릴리스 차단 테스트 보강 — 필수 검색 정답셋 누락 0건, 조회 오류(ERROR)와 자료 없음(EMPTY) 구분."""
import json
from pathlib import Path

from sqlalchemy import select

from app.db import SessionLocal
from app.harness import planner, tools
from app.models import Device, User
from app.security import allowed_customer_ids
from tests.conftest import run_chat

ASET = json.loads((Path(__file__).parent / "data" / "retrieval_answer_set.json").read_text(encoding="utf-8"))
EMAIL = {"staff_a": "staff.a@demo.local", "staff_b": "staff.b@demo.local"}


def test_required_retrieval_answer_set_zero_missing():
    db = SessionLocal()
    try:
        serial = {str(d.device_id): d.serial_no for d in db.scalars(select(Device))}
        missing, wrong_status = [], []
        for c in ASET["cases"]:
            u = db.scalar(select(User).where(User.email == EMAIL[c["user"]]))
            allowed = allowed_customer_ids(db, u)
            p = planner.plan(db, u.org_id, allowed, c["text"], None, None)
            if p["status"] != c["status"] or ((p.get("customer") or {}).get("name") != c["customer"]):
                wrong_status.append((c["id"], p["status"], (p.get("customer") or {}).get("name")))
            got = {(r["tool"], serial.get(r["args"].get("device_id"))) for r in p.get("retrievals", [])}
            tools_only = {t for t, _ in got}
            for tool, dev in c["required"]:
                ok = (tool in tools_only) if dev is None else ((tool, dev) in got)
                if not ok:
                    missing.append((c["id"], tool, dev))
            if c["status"] == "DENIED":
                assert not p.get("retrievals"), f"{c['id']} 권한 밖 조회 계획 발생"
        db.rollback()
        assert not wrong_status, f"식별·상태 불일치: {wrong_status}"
        assert not missing, f"필수 조회 누락: {missing}"   # §15: 정답셋 내 누락 0건
    finally:
        db.close()


def test_retrieval_error_distinct_from_empty(staff_a, monkeypatch):
    model, fn, desc = tools.REGISTRY["get_qc_history"]

    def broken(ctx, a):
        raise RuntimeError("모의 조회 장애")

    monkeypatch.setitem(tools.REGISTRY, "get_qc_history", (model, broken, desc))
    _, run = run_chat(staff_a, "A병원 DPH20-1001 QC가 또 이상하대.")
    ev = run["assistant_message"]["content_blocks"]["evidence"]
    assert ev["qc_history"] and all(q["status"] == "ERROR" for q in ev["qc_history"])   # EMPTY 로 위장하지 않음
    assert ev["service_history"]["status"] in ("OK", "EMPTY")                            # 다른 조회는 정상 진행
    db = SessionLocal()
    try:
        from app.models import FailureItem, ValidationCase
        import uuid
        case = db.scalar(select(ValidationCase).where(ValidationCase.run_id == uuid.UUID(run["run_id"])))
        codes = {f.code for f in db.scalars(select(FailureItem).where(FailureItem.case_id == case.case_id))}
        assert "RET-02" in codes   # 조회 오류는 실패 사례로 추적
    finally:
        db.close()


def test_verify_flag_without_value_change(admin):
    """관리자가 먼저 값을 수기 입력한 뒤, 값 변경 없이 '원본 확인'만 표시해도 저장·반영돼야 한다(시연 중 발견 결함)."""
    import uuid as _u

    from app.models import ExtractedField, RecordCandidate
    db = SessionLocal()
    try:
        c = db.scalar(select(RecordCandidate).where(RecordCandidate.status.in_(("NEEDS_INPUT", "VERIFIED")), RecordCandidate.record_type == "SERVICE_REPORT",
                                                    RecordCandidate.document_id.is_not(None)).limit(1))
        cid = str(c.candidate_id)
    finally:
        db.close()
    v1 = admin.patch(f"/api/candidates/{cid}", json={"fields": {"technician": {"value": "QA검증자"}}, "reason": "QA: 수기 입력"}).json()
    v2 = admin.patch(f"/api/candidates/{v1['candidate_id']}", json={"fields": {"technician": {"value": "QA검증자", "verified_against_original": True}},
                                                                   "reason": "QA: 원본 확인만 표시"}).json()
    db = SessionLocal()
    try:
        f = db.scalar(select(ExtractedField).where(ExtractedField.candidate_id == _u.UUID(v2["candidate_id"]), ExtractedField.field_name == "technician"))
        assert f.normalized_value == "QA검증자" and f.origin == "MANUAL" and f.manual_verified is True
    finally:
        db.close()


def test_work_record_status_follows_corrected_version(staff_a, admin):
    """채팅 업무 기록 제출 → 관리자 정정(새 버전) → 승인 시 직원 화면의 업무 기록 상태도 승인으로 바뀌어야 한다."""
    sid, _ = run_chat(staff_a, "A병원 DPH20-1001 QC가 또 이상하대. 시약 교체했고 정상이라고 연락 받았어.")
    staff_a.patch(f"/api/sessions/{sid}/work-record", json={"edits": {"staff": "이기술", "occurred_at": "2026-11-28"}})
    sub = staff_a.post(f"/api/sessions/{sid}/work-record/submit").json()
    cid = sub["candidate_id"]
    v2 = admin.patch(f"/api/candidates/{cid}", json={"fields": {"technician": {"value": "이기술(확인)", "verified_against_original": True}},
                                                     "reason": "QA: 정정 후 승인"}).json()
    if v2["status"] == "VERIFIED":
        r = admin.post(f"/api/candidates/{v2['candidate_id']}/approve", json={"expected_version": v2["version"]})
        assert r.status_code == 200, r.text
        wr = staff_a.get(f"/api/sessions/{sid}/work-record").json()
        rec = wr.get("record", wr)
        assert rec["status"] == "APPROVED" and rec["validation"]["candidate_id"] == v2["candidate_id"]
    else:   # 규칙상 보완 필요가 남는 경우에도 업무 기록은 최신 버전을 가리켜야 함
        rec = staff_a.get(f"/api/sessions/{sid}/work-record").json()
        rec = rec.get("record", rec)
        assert rec["validation"]["candidate_id"] == v2["candidate_id"]


def test_work_record_rules_11_question_split_outcome_and_device_link(staff_a):
    """rules-1.1: 질문 문장은 사실 절만 증상, '조치하고 결과' 분리, 구어체 결과 인식, 앞선 모델 언급 + 나중 거래처 → 장비 1대면 연결."""
    sid, _ = run_chat(staff_a, "7180 장비 누수 문제가 반복되는데 타병원은 보통 어떻게 처리했어?")
    run_chat(staff_a, "펌프튜브교체하고 해결했어", session_id=sid)
    run_chat(staff_a, "가람내과야", session_id=sid)
    rec = staff_a.get(f"/api/sessions/{sid}/work-record").json()["record"]
    d = rec["data"]
    assert d["symptom"]["value"] == "7180 장비 누수 문제가 반복되는데"          # 질문 부분 제외
    assert d["action"]["value"] == "펌프튜브교체" and d["outcome"]["value"] == "해결했어"
    assert "직원 보고" in (d["outcome"]["note"] or "")
    assert d["serial_no"]["value"] == "LX7180-01" and d["serial_no"]["status"] == "SYSTEM_IDENTIFIED"   # 가람내과의원 LX-7180 1대
    assert rec["extractor"] == "rules-1.2"


def test_quality_issue_type_filter(admin):
    types = {x["key"]: x for x in admin.get("/api/quality/issue-types").json()["items"]}
    assert set(types) == {"MISSED_SEARCH", "SEARCH_FAILURE", "BAD_SOURCE", "CONTRADICTION", "HALLUCINATION"}
    for k, t in types.items():
        r = admin.get(f"/api/quality/cases?issue={k}&page_size=200").json()
        assert r["total_count"] == t["count"]
        prefixes = t["codes"]
        assert all(any(c.startswith(p) for c in it["codes"] for p in prefixes) for it in r["items"])
    assert admin.get("/api/quality/cases?issue=NOPE").status_code == 422
