"""운영 DB 읽기 전용 조회(조회 토큰) — 격리 QA DB 에서 인증·읽기 전용·실데이터 비노출 확인."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.api import ops_readonly
from app.config import get_settings
from app.main import app

TOKEN = "t" * 40


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(get_settings(), "ops_readonly_token", TOKEN)
    with TestClient(app) as c:
        yield c


def test_disabled_without_token(monkeypatch):
    monkeypatch.setattr(get_settings(), "ops_readonly_token", "")
    with TestClient(app) as c:
        assert c.get("/api/ops/readonly/revision", headers={"X-Ops-Token": TOKEN}).status_code == 404


def test_wrong_or_missing_token_rejected(client):
    assert client.get("/api/ops/readonly/revision").status_code == 401
    assert client.get("/api/ops/readonly/revision", headers={"X-Ops-Token": "x" * 40}).status_code == 401


def test_unknown_query_rejected(client):
    assert client.get("/api/ops/readonly/drop-table", headers={"X-Ops-Token": TOKEN}).status_code == 404


def test_all_fixed_queries_return_counts_only(client):
    h = {"X-Ops-Token": TOKEN}
    names = [q["name"] for q in client.get("/api/ops/readonly", headers=h).json()["queries"]]
    assert set(names) == {"revision", "sr-inventory", "table-counts", "raw-age"}
    for n in names:
        r = client.get(f"/api/ops/readonly/{n}", headers=h)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["read_only"] is True and body["role"] is True
    rev = client.get("/api/ops/readonly/revision", headers=h).json()["result"]["alembic_version"]
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from app.config import BACKEND_DIR
    assert rev == [ScriptDirectory.from_config(Config(str(BACKEND_DIR / "alembic.ini"))).get_current_head()]
    inv = client.get("/api/ops/readonly/sr-inventory", headers=h).json()["result"]
    assert all(isinstance(v, int) for v in inv.values()) and "total" in inv
    raw = client.get("/api/ops/readonly/raw-age", headers=h).json()["result"]
    assert all(set(v) == {"older_than_3_months", "total"} for v in raw.values())


def test_writes_blocked_and_users_hidden():
    def write(conn):
        conn.execute(text("UPDATE service_reports SET follow_up = follow_up WHERE false"))
    with pytest.raises(DBAPIError):
        ops_readonly.execute_readonly(write)
    with pytest.raises(DBAPIError):
        ops_readonly.execute_readonly(lambda c: c.execute(text("SELECT password_hash FROM users LIMIT 1")).all())
    # 읽기 전용 트랜잭션이 없어도 역할 권한만으로 쓰기가 거부되는지(두 번째 겹)
    from app.db import engine
    with engine.connect() as conn:
        t = conn.begin()
        try:
            conn.execute(text("SET LOCAL ROLE lml_readonly"))
            with pytest.raises(DBAPIError):
                conn.execute(text("UPDATE service_reports SET follow_up = follow_up WHERE false"))
        finally:
            t.rollback()


# ---------------------------------------------------------------- 운영 변경 요청(승인 대기만)
def test_ops_change_proposes_only_and_admin_approval_applies(client, monkeypatch):
    import uuid as _u
    from app.db import SessionLocal
    from app.models import Customer, MasterChangeRequest
    from tests.conftest import client_for
    monkeypatch.setattr(get_settings(), "ops_agent_email", "admin@demo.local")
    h = {"X-Ops-Token": TOKEN}
    assert client.post("/api/ops/changes", json={"target_type": "CUSTOMER", "changes": {}, "reason": "x"}).status_code == 401
    with SessionLocal() as db:
        c = db.scalars(__import__("sqlalchemy").select(Customer).limit(1)).first()
        cid, old_region = str(c.customer_id), c.region
    found = client.get("/api/ops/changes/lookup", params={"type": "customer", "q": c.canonical_name[:3]}, headers=h).json()["items"]
    assert any(x["customer_id"] == cid for x in found) and set(found[0]) == {"customer_id", "name", "region", "active"}
    new = "합성지역-" + _u.uuid4().hex[:6]
    r = client.post("/api/ops/changes", headers=h, json={"kind": "UPDATE", "target_type": "CUSTOMER", "target_id": cid,
                                                       "changes": {"region": new}, "reason": "ops 시험"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "PROPOSED" and body["source"] == "OPS" and body["changes"]["region"]["old"] == old_region
    with SessionLocal() as db:
        assert db.get(Customer, _u.UUID(cid)).region == old_region          # 승인 전 미반영
    bad = client.post("/api/ops/changes", headers=h, json={"target_type": "CUSTOMER", "target_id": cid, "changes": {"password": "x"}, "reason": "x"})
    assert bad.status_code == 422
    admin = client_for("admin@demo.local")
    ok = admin.post(f"/api/master-changes/{body['request_id']}/approve", json={"note": "Owner 승인"})
    assert ok.status_code == 200, ok.text
    with SessionLocal() as db:
        assert db.get(Customer, _u.UUID(cid)).region == new
    assert client.get(f"/api/ops/changes/{body['request_id']}", headers=h).json()["status"] == "APPLIED"


def test_ops_change_without_agent_disabled(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "ops_agent_email", "")
    r = client.post("/api/ops/changes", headers={"X-Ops-Token": TOKEN}, json={"target_type": "CUSTOMER", "changes": {"region": "a"}, "reason": "x"})
    assert r.status_code == 503
