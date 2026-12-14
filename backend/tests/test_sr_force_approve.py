"""Owner 2026-12-11: SR 전산화본 보완 필요 후보 Owner 강제 승인 · 추가 항목 정정 · 모든 직원 리포트 수정(거래처·장비 포함). 합성 데이터만."""
import uuid

import pytest
from sqlalchemy import func, select

from app.candidates import lenient
from app.config import get_settings
from app.db import SessionLocal
from app.models import AuditLog, Customer, Device, ServiceReport
from tests.conftest import client_for
from tests.test_sr_transcript import make_pdf, make_pptx, slide


@pytest.fixture
def owner(monkeypatch):
    monkeypatch.setattr(get_settings(), "hermes_owner_email", "admin@demo.local")


def _import(admin, slides):
    with SessionLocal() as db:
        from app.models import User
        rid = str(db.scalar(select(User).where(User.email == "staff.a@demo.local")).user_id)
    r = admin.post("/api/admin/sr-transcript/import", data={"reviewer_id": rid},
                   files={"pdf": ("syn.pdf", make_pdf(len(slides)), "application/pdf"), "pptx": ("syn.pptx", make_pptx(slides), "application/octet-stream")})
    assert r.status_code == 200, r.text
    return r.json()


def _pick():
    """staff.b 가 볼 수 있는 거래처 중 이름이 유일한 두 곳(정확 일치 식별)."""
    from app.models import User
    from app.security import allowed_customer_ids
    with SessionLocal() as db:
        allowed = allowed_customer_ids(db, db.scalar(select(User).where(User.email == "staff.b@demo.local")))
        rows = db.execute(select(Device, Customer).join(Customer, Customer.customer_id == Device.customer_id)
                          .where(Device.status == "ACTIVE", Customer.customer_id.in_(allowed)).order_by(Customer.canonical_name)).all()
        names = {}
        for _, cu in rows:
            names[cu.canonical_name] = names.get(cu.canonical_name, set()) | {cu.customer_id}
        uniq = [(dv, cu) for dv, cu in rows if len(names[cu.canonical_name]) == 1
                and db.scalar(select(func.count()).select_from(Customer).where(Customer.canonical_name == cu.canonical_name)) == 1]
        d, c = uniq[0]
        others = next((dv, cu) for dv, cu in rows if cu.customer_id != c.customer_id)
        return d, c, others


def test_lenient_strips_markers():
    assert lenient("[합성병원 추정]") == "합성병원"
    assert lenient("[2026년 추정] 1월 6일") == "2026년 1월 6일"
    assert lenient("[판독불명]") is None


def test_force_approve_document_and_staff_edit(owner):
    admin, staff_a, staff_b = client_for("admin@demo.local"), client_for("staff.a@demo.local"), client_for("staff.b@demo.local")
    d, c, (d2, c2) = _pick()
    s_ok = slide({"device_name": f"[{d.model} 추정]", "hospital": f"[{c.canonical_name} 추정]", "symptom": "합성 증상", "repair": "합성 조치",
                  "date": "[2026년 추정] 1월 6일", "engineer": "[서명: 합성기사 추정]"})
    s_nocust = slide({"device_name": "합성모델", "hospital": "[판독불명]", "repair": "합성 조치", "date": "2026년 1월 7일"})
    res = _import(admin, [s_ok, s_nocust])
    c_ok, c_no = res["candidates"]
    assert admin.get(f"/api/candidates/{c_ok}").json()["status"] == "NEEDS_INPUT"
    # 일반 관리자가 아닌 Owner 만, 직원은 불가
    assert staff_a.post("/api/admin/sr/force-approve", json={"document_id": res["document_id"], "reason": "합성"}).status_code == 403
    r = admin.post("/api/admin/sr/force-approve", json={"document_id": res["document_id"], "reason": "Owner 결정 합성"})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["approved"] == 1 and [x["code"] for x in out["skipped"]] == ["NO_CUSTOMER"]
    with SessionLocal() as db:
        rep = db.scalar(select(ServiceReport).where(ServiceReport.candidate_id == uuid.UUID(c_ok)))
        assert rep.customer_id == c.customer_id and rep.occurred_at.isoformat() == "2026-01-06"
        assert rep.technician == "[서명: 합성기사 추정]"   # 불확실 표시는 값에 그대로 보존
        a = db.scalar(select(AuditLog).where(AuditLog.action == "candidate.owner_force_approve", AuditLog.target_id == str(rep.report_id)))
        assert a is not None and {"ENT-02", "EXT-02"} & set(a.detail["bypassed"])
        rid = str(rep.report_id)
    # 멱등: 다시 눌러도 정본 1건
    again = admin.post("/api/admin/sr/force-approve", json={"candidate_ids": [c_ok], "reason": "재실행"}).json()
    assert again["approved"] == 1 and again["items"][0].get("already")
    # 거래처 없는 건: 검토 화면에서 거래처를 고른 뒤 정정 → 강제 승인
    rv = staff_a.patch(f"/api/candidates/{c_no}", json={"customer_id": str(c2.customer_id), "reason": "원본 대조 거래처 지정"})
    assert rv.status_code == 200, rv.text
    r2 = admin.post("/api/admin/sr/force-approve", json={"candidate_ids": [rv.json()["candidate_id"]], "reason": "합성"}).json()
    assert r2["approved"] == 1, r2
    # 모든 직원이 리포트 수정(거래처·장비 포함), 다른 거래처 장비 연결은 거부
    det = staff_b.get(f"/api/reports/{rid}").json()
    assert det["editable"] is True
    bad = staff_b.put(f"/api/reports/{rid}", json={"expected_revision": det["revision"], "device_id": str(d2.device_id), "reason": "장비 연결"})
    assert bad.status_code == 422
    ok = staff_b.put(f"/api/reports/{rid}", json={"expected_revision": det["revision"], "device_id": str(d.device_id), "action": "합성 조치 확인", "reason": "장비 연결"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["device_id"] == str(d.device_id) and ok.json()["revision"] == det["revision"] + 1
    mv = staff_b.put(f"/api/reports/{rid}", json={"expected_revision": det["revision"] + 1, "customer_id": str(c2.customer_id), "reason": "거래처 정정"})
    assert mv.status_code == 200 and mv.json()["customer_id"] == str(c2.customer_id) and mv.json()["device_id"] is None


def test_revise_accepts_transcript_extra_fields():
    admin, staff_a = client_for("admin@demo.local"), client_for("staff.a@demo.local")
    res = _import(admin, [slide({"hospital": "합성", "repair": "합성 조치", "date": "2026년 1월 8일"})])
    cid = res["candidates"][0]
    rv = staff_a.patch(f"/api/candidates/{cid}", json={"fields": {"work_types": {"value": "장비점검", "verified_against_original": True},
                                                                 "customer_sign": {"value": "합성서명", "verified_against_original": True}}, "reason": "원본 대조"})
    assert rv.status_code == 200, rv.text
    assert staff_a.patch(f"/api/candidates/{rv.json()['candidate_id']}", json={"fields": {"no_such": {"value": "x"}}, "reason": "x"}).status_code == 422


def test_non_owner_admin_cannot_force(monkeypatch):
    monkeypatch.setattr(get_settings(), "hermes_owner_email", "someone-else@demo.local")
    r = client_for("admin@demo.local").post("/api/admin/sr/force-approve", json={"candidate_ids": [str(uuid.uuid4())], "reason": "합성"})
    assert r.status_code == 403


def test_guess_customer_name_forms():
    """등록명이 '…병원_시약' 이어도 직원이 쓰는 '…병원' 으로 정하고, 동명 여러 곳이면 정하지 않는다(합성)."""
    from app.candidates import guess_customer
    from app.models import Org
    tag = uuid.uuid4().hex[:6]
    with SessionLocal() as db:
        org = db.scalar(select(Org).limit(1))
        one = Customer(org_id=org.org_id, canonical_name=f"합성{tag}요양병원_시약", region="합성시")
        twin_a = Customer(org_id=org.org_id, canonical_name=f"합성{tag}내과_시약", region="합성시")
        twin_b = Customer(org_id=org.org_id, canonical_name=f"합성{tag}내과_장비", region="합성군")
        db.add_all([one, twin_a, twin_b]); db.flush()
        from app.identify import norm_key
        from app.models import CustomerAlias
        for cu in (one, twin_a, twin_b):   # 거래처 등록 시 등록명이 별칭으로 들어가는 것과 같게
            db.add(CustomerAlias(org_id=org.org_id, customer_id=cu.customer_id, alias=cu.canonical_name, normalized=norm_key(cu.canonical_name)))
        db.flush()
        cid, how = guess_customer(db, org.org_id, f"합성{tag}요양병원", None)
        assert cid == one.customer_id and how
        assert guess_customer(db, org.org_id, f"합성{tag}내과", None) == (None, None)   # 동명 2곳·장비 없음 → 정하지 않음
        db.add(Device(org_id=org.org_id, customer_id=twin_b.customer_id, model="BS-360E", serial_no=f"SYN{tag}")); db.flush()
        db.add(Device(org_id=org.org_id, customer_id=twin_a.customer_id, model="BS-360S", serial_no=f"SYS{tag}")); db.flush()
        assert guess_customer(db, org.org_id, f"합성{tag}내과", "bs360") == (None, None)                  # 부분 일치(360S/360E)는 연결 안 함
        assert guess_customer(db, org.org_id, f"합성{tag}내과", "bs 360e")[0] == twin_b.customer_id     # 표기 차이만 무시한 완전 일치
        assert guess_customer(db, org.org_id, f"합성{tag}내과", None) == (None, None)                    # 장비 있는 등록이 2곳이면 정하지 않음
        assert guess_customer(db, org.org_id, "", None) == (None, None)
        db.rollback()


def test_customer_suggestions_lists_unlinked_sr(owner):
    """Owner 2026-12-14: 거래처 미정 SR 후보마다 원문 병원명과 거래처 후보(점수순) — 관리자만, 연결은 사람이 고름."""
    admin, staff_a = client_for("admin@demo.local"), client_for("staff.a@demo.local")
    d, c, _ = _pick()
    res = _import(admin, [slide({"hospital": f"[{c.canonical_name}x 추정]", "device_name": d.model, "repair": "합성 조치", "date": "2026년 1월 10일"})])
    cid = res["candidates"][0]
    assert staff_a.get("/api/admin/sr/customer-suggestions").status_code == 403
    r = admin.get("/api/admin/sr/customer-suggestions")
    assert r.status_code == 200, r.text
    it = next(x for x in r.json()["items"] if x["candidate_id"] == cid)
    assert it["hospital_raw"].startswith("[") and it["suggestions"], it
    top = it["suggestions"][0]
    assert top["customer_id"] == str(c.customer_id) and top["score"] >= 0.8 and top["model_match"] is True


def test_parse_date_short_year_forms():
    """Owner 2026-12-14: 직원 입력 방문일 '26.12.12' 등도 날짜로(값 전체가 날짜일 때만)."""
    from datetime import date
    from app.ingest.extract import parse_date
    for s in ("26.12.12", "26-12-12", "2026.12.12", "26년 12월 12일", "2026년 12월 12일", "20261212"):
        assert parse_date(s) == date(2026, 12, 12), s
    for s in ("12.12", "교체 1.2.3 버전", "26.13.40", ""):
        assert parse_date(s) is None, s
