"""Owner 2026-12-09: 처리 실패 문서·격리 작업 'Owner 승인 삭제'(보존형) — Owner 전용, 원본·이력 보존, 실패·격리 아닌 항목은 건너뜀. 합성 데이터."""
import uuid

from sqlalchemy import select

from app import jobs
from app.config import get_settings
from app.db import SessionLocal
from app.models import AuditLog, Document, ImportBatch, User, WorkJob
from tests.conftest import client_for


def _mk():
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "admin@demo.local"))
        b = ImportBatch(org_id=u.org_id, name="합성 정리", created_by=u.user_id); db.add(b); db.flush()
        d = Document(org_id=u.org_id, batch_id=b.batch_id, filename=f"x-{uuid.uuid4().hex[:6]}.pdf", storage_key="x/" + uuid.uuid4().hex,
                     sha256=uuid.uuid4().hex + uuid.uuid4().hex, size_bytes=1, mime="application/pdf", status="FAILED", data_type="MANUAL",
                     last_error="SYS: [Errno 28] No space left on device: '/data/storage/x'")
        ok = Document(org_id=u.org_id, batch_id=b.batch_id, filename="y.pdf", storage_key="y/" + uuid.uuid4().hex,
                      sha256=uuid.uuid4().hex + uuid.uuid4().hex, size_bytes=1, mime="application/pdf", status="APPROVED", data_type="MANUAL")
        db.add_all([d, ok]); db.flush()
        j = jobs.enqueue(db, org_id=u.org_id, kind="AGENT_RUN", ref_id=uuid.uuid4(), key="cleanup-" + uuid.uuid4().hex)
        j.status, j.needs_admin, j.last_error = "QUARANTINED", True, "합성 격리"
        db.commit()
        return str(d.document_id), str(ok.document_id), str(j.job_id)


def test_owner_cleanup_is_owner_only_and_preserving(monkeypatch):
    monkeypatch.setattr(get_settings(), "hermes_owner_email", "admin@demo.local")
    did, okid, jid = _mk()
    admin = client_for("admin@demo.local")
    lst = admin.get("/api/admin/hermes/cleanup").json()
    row = next(x for x in lst["documents"] if x["document_id"] == did)
    assert row["storage_full"] and "/data/storage" not in (row["error"] or "")          # 경로 가림
    assert any(x["job_id"] == jid for x in lst["jobs"])
    r = admin.post("/api/admin/hermes/cleanup", json={"document_ids": [did, okid], "job_ids": [jid], "note": "합성"})
    assert r.status_code == 200 and len(r.json()["documents"]) == 1 and len(r.json()["jobs"]) == 1 and len(r.json()["skipped"]) == 1
    with SessionLocal() as db:
        d = db.get(Document, uuid.UUID(did))
        assert d.status == "REJECTED" and d.last_error.startswith("[Owner 승인 삭제") and "No space left" in d.last_error   # 이전 오류 보존
        assert db.get(Document, uuid.UUID(okid)).status == "APPROVED"                                                   # 실패 아닌 문서 무변경
        j = db.get(WorkJob, uuid.UUID(jid))
        assert j.status == "CANCELLED" and j.checkpoint["previous_status"] == "QUARANTINED" and not j.needs_admin
        assert db.scalar(select(AuditLog).where(AuditLog.action == "owner.cleanup_failed").order_by(AuditLog.created_at.desc()).limit(1))
    monkeypatch.setattr(get_settings(), "hermes_owner_email", "someone-else@demo.local")
    assert admin.get("/api/admin/hermes/cleanup").status_code == 403                    # Owner 전용
