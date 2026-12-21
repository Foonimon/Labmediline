"""Owner 2026-12-21: 검증 ENT-04 — 원문에 장비 분류명(예: 생화학분석기)이 빠졌거나 표기만 다르면 같은 장비로 추론 보완해 통과,
모델 코드가 다르면(BS-360S ≠ BS-360E) 불일치 유지."""
import uuid

import pytest
from sqlalchemy import select

from app import identify, integration
from app.db import SessionLocal
from app.models import Customer, Device, RecordCandidate, User
from app.names import same_model


@pytest.mark.parametrize("written,registered,same", [
    ("BS-360S", "생화학분석기, BS-360S", True), ("bs 360s", "생화학분석기, BS-360S", True), ("생화학분석기 BS-360S", "BS-360S", True),
    ("BS-360S(생화학)", "BS-360S", True), ("BS360E", "생화학분석기, BS-360S", False), ("BS-360E", "BS-360S", False),
    ("BS-200", "BS-2000", False), ("생화학분석기", "생화학분석기, BS-360S", False), ("", "BS-360S", False),
])
def test_same_model(written, registered, same):
    assert same_model(written, registered) is same


def _device(db, model):
    u = db.scalar(select(User).where(User.email == "admin@demo.local"))
    c = db.scalars(select(Customer).where(Customer.org_id == u.org_id, Customer.active.is_(True))).first()
    d = Device(org_id=u.org_id, customer_id=c.customer_id, model=model, serial_no="ZX" + uuid.uuid4().hex[:10].upper())
    db.add(d); db.flush()
    return u, c, d


def test_excel_sr_model_without_category_passes_but_other_model_conflicts():
    with SessionLocal() as db:
        u, c, d = _device(db, "생화학분석기, ZQ-360S")
        cand = RecordCandidate(org_id=u.org_id, record_type="SERVICE_REPORT")
        base = {"hospital": c.canonical_name, "region": c.region, "serial": d.serial_no, "visit_date": "2026-12-01"}
        ok = integration.identify_record(db, cand, {**base, "model": "ZQ-360S"})["ident"]["device"]
        assert "model_conflict" not in ok and ok["model_inferred"]["registered"] == "생화학분석기, ZQ-360S"
        bad = integration.identify_record(db, cand, {**base, "model": "ZQ-360E"})["ident"]["device"]
        assert bad["model_conflict"] == {"written": "ZQ-360E", "registered": "생화학분석기, ZQ-360S"}
        # OCR(사진·PDF) 경로도 같은 규칙
        r1 = identify.resolve_device(db, u.org_id, c.customer_id, "zq 360s", d.serial_no)
        assert "model_conflict" not in r1 and r1["model_inferred"]
        assert identify.resolve_device(db, u.org_id, c.customer_id, "ZQ360E", d.serial_no)["model_conflict"]
        # 일련번호 없이 모델로 후보 찾기: 분류명 없이 적어도 후보에 나옴
        cands = identify.resolve_device(db, u.org_id, c.customer_id, "ZQ-360S", None)["candidates"]
        assert any(x["device_id"] == str(d.device_id) for x in cands)
        db.rollback()


def test_revalidation_relaxes_stored_conflict_for_chat_and_confirmed_devices():
    """재식별하지 않는 후보(대화 출처·장비 확인됨)에 남은 예전 '모델 불일치'도 재검증 때 새 규칙으로 다시 본다."""
    from app.candidates import _infer_model, reidentify
    stale = {"device": {"status": "OK", "device_id": "d1", "model_conflict": {"written": "BS-360S", "registered": "생화학분석기, BS-360S"}},
             "device_confirmed": True}
    cand = RecordCandidate(source_type="CHAT", record_type="SERVICE_REPORT", identification=stale)
    reidentify(None, cand)
    dev = cand.identification["device"]
    assert "model_conflict" not in dev and dev["model_inferred"]["registered"] == "생화학분석기, BS-360S" and dev["device_id"] == "d1"
    other = {"device": {"model_conflict": {"written": "BS-360E", "registered": "생화학분석기, BS-360S"}}}
    assert _infer_model(other)["device"]["model_conflict"]                                  # 다른 모델은 그대로 불일치
    assert stale["device"]["model_conflict"]                                                # 원본 dict 는 바꾸지 않음(새 dict 로 교체)
