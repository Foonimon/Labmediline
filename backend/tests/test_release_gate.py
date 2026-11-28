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
