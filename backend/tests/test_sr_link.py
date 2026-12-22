"""Owner 2026-12-22: Hermes 가 대기 서비스리포트를 원문 병원명으로 연결하고, 없으면 거래처를 새로 등록해 승인. 합성 데이터."""
import uuid

import pytest
from sqlalchemy import select

from app import sr_link
from app.db import SessionLocal
from app.models import AuditLog, Customer, MasterChangeRequest, RecordCandidate, ServiceReport, User, WorkJob
from tests.conftest import client_for
from tests.test_hermes_bridge import cfg  # noqa: F401
from tests.test_hermes_owner_actions import _call, _running_instruct
from tests.test_sr_force_approve import _import, _pick
from tests.test_sr_transcript import slide


@pytest.fixture
def instruct():
    jid = _running_instruct()
    yield jid
    with SessionLocal() as db:
        db.get(WorkJob, jid).status = "SUCCEEDED"
        db.commit()


def _uniq():   # 무작위 한글 고유 이름(다른 거래처와 비슷하지 않게)
    return "".join(chr(0xAC00 + b * 43 % 11172) for b in uuid.uuid4().bytes[:4])


def _count(name):
    with SessionLocal() as db:
        return len(list(db.scalars(select(Customer).where(Customer.canonical_name == name))))


def test_link_register_and_approve(cfg, instruct):
    admin = client_for("admin@demo.local")
    d, c, _ = _pick()
    new = f"{_uniq()}내과의원"
    res = _import(admin, [slide({"hospital": f"[{c.canonical_name} 추정]", "device_name": d.model, "repair": "합성 조치", "date": "2026년 1월 9일"}),
                          slide({"hospital": f"[{new} 추정]", "repair": "합성 조치", "date": "2026년 1월 10일"}),
                          slide({"hospital": new, "repair": "합성 조치 둘째", "date": "2026년 1월 11일"}),
                          slide({"hospital": "[판독불명]", "repair": "합성 조치", "date": "2026년 1월 12일"})])
    err, out = _call(cfg, "link_pending_sr", {"document_id": res["document_id"], "reason": "합성 지시"})
    assert not err, out
    assert out["targets"] == 4 and out["approved"] == 3, out
    assert [x["name"] for x in out["customers_registered"]] == [new] and _count(new) == 1    # 같은 병원 두 건에 거래처는 하나만
    assert [x["need"] for x in out["need_decision"]] == ["HOSPITAL_NAME"] and out["next"]     # 판독불명은 판단 요청(원본 쪽 포함)
    left = out["need_decision"][0]
    assert left["document"]
    with SessionLocal() as db:
        cu = db.scalar(select(Customer).where(Customer.canonical_name == new))
        assert len(list(db.scalars(select(ServiceReport).where(ServiceReport.customer_id == cu.customer_id)))) == 2
        req = db.scalar(select(MasterChangeRequest).where(MasterChangeRequest.target_id == cu.customer_id))
        assert req.status == "APPLIED" and req.source == "HERMES"
        assert db.scalar(select(AuditLog).where(AuditLog.action == "master_change.apply", AuditLog.target_id == str(cu.customer_id)))
    # Hermes 가 원본을 보고 정한 거래처로 다시 호출하면 끝난다
    err, out = _call(cfg, "link_pending_sr", {"items": [{"candidate_id": left["candidate_id"], "customer_id": str(c.customer_id)}]})
    assert not err and out["approved"] == 1 and not out["need_decision"], out


def test_similar_name_is_not_merged_or_duplicated(cfg, instruct):
    """'한빛내과의원'과 '한솔내과의원'처럼 어미만 같은 다른 병원에 잘못 붙이지 않는다. 비슷한 곳이 있으면 고르게 한다."""
    admin = client_for("admin@demo.local")
    a = _uniq()
    base, other = f"{a}가정의학과의원", f"{a}나가정의학과의원"
    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.email == "admin@demo.local"))
        sr_link.register_customer(db, owner, base, "", "합성")
        db.commit()
    assert sr_link._close("한빛내과의원", "한솔내과의원") < 0.75
    res = _import(admin, [slide({"hospital": other + " 분원", "repair": "합성 조치", "date": "2026년 2월 9일"})])
    err, out = _call(cfg, "link_pending_sr", {"document_id": res["document_id"]})
    assert not err and out["linked"] == 0, out
    n = out["need_decision"][0]
    assert n["need"] == "CHOOSE_CUSTOMER" and base in [x["name"] for x in n["similar"]]
    err, out = _call(cfg, "link_pending_sr", {"items": [{"candidate_id": n["candidate_id"], "new_customer_name": other, "confirm_new": True, "region": "합성시"}]})
    assert not err and out["approved"] == 1 and out["customers_registered"][0]["region"] == "합성시", out


def test_missing_date_keeps_link_then_completes(cfg, instruct):
    admin = client_for("admin@demo.local")
    _, c, _ = _pick()
    res = _import(admin, [slide({"hospital": c.canonical_name, "repair": "합성 조치", "date": "[판독불명]"})])
    err, out = _call(cfg, "link_pending_sr", {"document_id": res["document_id"]})
    x = out["items"][0]
    assert not err and x["not_approved"]["code"] == "NO_DATE" and out["next"], out
    with SessionLocal() as db:
        assert db.get(RecordCandidate, uuid.UUID(x["candidate_id"])).customer_id == c.customer_id
    err, out = _call(cfg, "link_pending_sr", {"items": [{"candidate_id": x["candidate_id"], "visit_date": "2026-02-03"}]})
    assert not err and out["approved"] == 1, out


def test_new_customer_only_during_owner_instruction(cfg, instruct):
    """자동 점검 중에는 새 거래처를 만들지 않는다. 대리점 이름만 있으면 형식 확인을 요청."""
    admin = client_for("admin@demo.local")
    new = f"{_uniq()}병원"
    res = _import(admin, [slide({"hospital": new, "repair": "합성 조치", "date": "2026년 3월 9일"}),
                          slide({"hospital": "에이엔바이오", "repair": "합성 조치", "date": "2026년 3월 9일"})])
    with SessionLocal() as db:
        db.get(WorkJob, instruct).checkpoint = {"auto": True}
        db.commit()
    err, out = _call(cfg, "link_pending_sr", {"document_id": res["document_id"]})
    assert not err and "REGISTER_NEW" in [x["need"] for x in out["need_decision"]] and not out["customers_registered"], out
    assert _count(new) == 0 and _count("에이엔바이오") == 0


def test_approved_report_gets_device_and_counts_as_linked(cfg, instruct):
    from app.integration import overview
    admin = client_for("admin@demo.local")
    d, c, _ = _pick()
    res = _import(admin, [slide({"hospital": c.canonical_name, "repair": "합성 조치", "date": "2026년 4월 9일"})])
    err, out = _call(cfg, "link_pending_sr", {"document_id": res["document_id"]})
    code = out["items"][0]["approved"]
    assert not out["items"][0]["device_linked"]
    with SessionLocal() as db:
        org = db.scalar(select(User).where(User.email == "admin@demo.local")).org_id
        before = overview(db, org)["linked"]
    err, out = _call(cfg, "link_pending_sr", {"items": [{"report": code, "device_id": str(d.device_id)}]})
    assert not err and code in out["approved_reports"]["linked"], out
    with SessionLocal() as db:
        r = db.scalar(select(ServiceReport).where(ServiceReport.report_no == int(code.split("-")[1])))
        assert r.device_id == d.device_id and r.revision >= 2
        assert overview(db, org)["linked"] > before
