"""OD-02/04 Hermes 자율 정정 도구 — 기본 꺼짐, OD-09 게이트(쓰기 스위치·비상 중지·백업·복원 시험), 권한·감사·롤백 시험.
격리 QA DB, 합성 데이터만. 운영에서는 HERMES_AUTONOMOUS_WRITES_ENABLED 가 꺼져 있다."""
import json
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app import hermes_changes as hc
from app.config import get_settings
from app.db import SessionLocal
from app.models import AuditLog, Customer, CustomerAlias, Document, User
from tests.test_hermes_bridge import cfg, rpc  # noqa: F401

NOW = lambda: datetime.now(timezone.utc).isoformat()  # noqa: E731
GOOD = lambda: {"last_at": NOW(), "ok": True, "last_restore": {"at": NOW(), "ok": True}}  # noqa: E731


@pytest.fixture
def opened(monkeypatch):
    monkeypatch.setattr(get_settings(), "hermes_autonomous_writes_enabled", True)
    monkeypatch.setattr("app.backup.summary", lambda db: GOOD())


def _agent(db):
    return db.scalar(select(User).where(User.email == "admin@demo.local"))


def change(c, name, args):
    return rpc(c, "tools/call", {"name": "call_change_tool", "arguments": {"name": name, "arguments": args}}).json()["result"]


def test_disabled_by_default_gate_reports_reasons(cfg):
    d = json.loads(change(cfg, "describe", {})["content"][0]["text"])
    assert "WRITES_DISABLED" in d["gate_closed"] and {t["name"] for t in d["tools"]} == {"retry_failed_document", "add_customer_alias", "rollback_change"}
    with SessionLocal() as db:
        cid = str(db.scalar(select(Customer.customer_id).limit(1)))
    r = change(cfg, "add_customer_alias", {"customer_id": cid, "alias": "합성별칭" + uuid.uuid4().hex[:6], "reason": "합성 시험 사유"})
    assert r["isError"] and "게이트 닫힘" in r["content"][0]["text"]


def test_gate_requires_recent_backup_and_restore(cfg, monkeypatch):
    monkeypatch.setattr(get_settings(), "hermes_autonomous_writes_enabled", True)
    monkeypatch.setattr("app.backup.summary", lambda db: {"last_at": NOW(), "ok": True, "last_restore": {"at": "2026-01-01T00:00:00+00:00", "ok": True}})
    with SessionLocal() as db:
        assert hc.gate(db, _agent(db).org_id) == ["RESTORE_NOT_VERIFIED_8D"]
    monkeypatch.setattr("app.backup.summary", lambda db: None)
    with SessionLocal() as db:
        assert set(hc.gate(db, _agent(db).org_id)) == {"BACKUP_NOT_VERIFIED_30H", "RESTORE_NOT_VERIFIED_8D"}


def test_alias_change_audited_and_rolled_back(cfg, opened):
    with SessionLocal() as db:
        cid = str(db.scalar(select(Customer.customer_id).limit(1)))
    alias = "합성별칭" + uuid.uuid4().hex[:6]
    r = change(cfg, "add_customer_alias", {"customer_id": cid, "alias": alias, "reason": "합성 시험: 문서 표기 연결"})
    assert not r["isError"], r
    ch = json.loads(r["content"][0]["text"])["change_id"]
    dup = change(cfg, "add_customer_alias", {"customer_id": cid, "alias": alias, "reason": "합성 시험 중복"})
    assert dup["isError"] and "이미 있습니다" in dup["content"][0]["text"]
    with SessionLocal() as db:
        a = db.scalar(select(AuditLog).where(AuditLog.action == "hermes.change", AuditLog.target_id == ch))
        assert a.detail["tool"] == "add_customer_alias" and a.detail["after"]["alias"] == alias and a.detail["reason"] and a.actor_id
        assert db.scalar(select(CustomerAlias).where(CustomerAlias.alias == alias)) is not None
    rb = change(cfg, "rollback_change", {"change_id": ch, "reason": "합성 시험 되돌림"})
    assert not rb["isError"], rb
    with SessionLocal() as db:
        assert db.scalar(select(CustomerAlias).where(CustomerAlias.alias == alias)) is None
        assert db.scalar(select(AuditLog).where(AuditLog.action == "hermes.rollback", AuditLog.target_id == ch)).detail["tool"] == "add_customer_alias"
    again = change(cfg, "rollback_change", {"change_id": ch, "reason": "합성 시험 두 번째"})
    assert again["isError"] and "이미 되돌린" in again["content"][0]["text"]


def test_rollback_refused_after_human_change(cfg, opened):
    with SessionLocal() as db:
        cid = str(db.scalar(select(Customer.customer_id).limit(1)))
    alias = "합성별칭" + uuid.uuid4().hex[:6]
    ch = json.loads(change(cfg, "add_customer_alias", {"customer_id": cid, "alias": alias, "reason": "합성 시험 사유"})["content"][0]["text"])["change_id"]
    with SessionLocal() as db:   # 사람이 그사이 별칭을 고침
        al = db.scalar(select(CustomerAlias).where(CustomerAlias.alias == alias)); al.alias = alias + "-사람수정"; db.commit()
    r = change(cfg, "rollback_change", {"change_id": ch, "reason": "합성 시험 되돌림"})
    assert r["isError"] and "사람 확인" in r["content"][0]["text"]


def test_document_retry_and_rollback_in_one_transaction(opened):
    """실제 워커가 집어가지 않도록 같은 트랜잭션 안에서 재처리 대기 → 되돌림을 확인(커밋 없음)."""
    with SessionLocal() as db:
        ag = _agent(db)
        d = db.scalar(select(Document).where(Document.org_id == ag.org_id).limit(1))
        d.status, d.last_error = "FAILED", "합성 실패"
        db.flush()
        out = hc.call(db, ag, "retry_failed_document", {"doc_no": d.doc_no, "reason": "합성 시험 재처리"})
        assert db.get(Document, d.document_id).status == "QUEUED"
        hc.call(db, ag, "rollback_change", {"change_id": out["change_id"], "reason": "합성 시험 되돌림"})
        assert db.get(Document, d.document_id).status == "FAILED" and db.get(Document, d.document_id).last_error == "합성 실패"
        db.rollback()


def test_kill_switch_blocks_even_rollback(cfg, opened):
    cfg.post("/api/admin/hermes/kill", json={"on": True, "reason": "합성 시험"})
    try:
        with SessionLocal() as db:
            assert "HERMES_KILLED" in hc.gate(db, _agent(db).org_id)
        r = change(cfg, "rollback_change", {"change_id": str(uuid.uuid4()), "reason": "합성 시험 되돌림"})
        assert r["isError"]
    finally:
        cfg.post("/api/admin/hermes/kill", json={"on": False})


def test_no_other_write_paths(cfg, opened):
    r = change(cfg, "delete_customer", {"customer_id": str(uuid.uuid4()), "reason": "합성 시험 사유"})
    assert r["isError"]   # enum 밖 → 거부(스키마·삭제·권한 변경 도구 없음)
