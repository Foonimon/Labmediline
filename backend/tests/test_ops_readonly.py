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
    assert set(names) == {"revision", "sr-inventory", "table-counts", "raw-age", "hermes-health", "search-suggestion-stored", "sr-anchor-survey", "backup-status", "comparison-read", "manual-import", "sheet-images", "storage-usage", "sr-breakdown", "hermes-activity", "mail-status", "sr-force-approve", "review-queue", "hermes-owner-actions", "gemini-budget", "post-review", "hermes-recent", "assignment-managers", "answer-coach", "chat-failures"}
    for n in names:
        r = client.get(f"/api/ops/readonly/{n}", headers=h)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["read_only"] is True and body["role"] is True
    ops_readonly._calls.clear()   # 전체 조회 1바퀴 뒤 개별 확인(분당 30회 제한 자체는 별도 시험)
    rev = client.get("/api/ops/readonly/revision", headers=h).json()["result"]["alembic_version"]
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from app.config import BACKEND_DIR
    assert rev == [ScriptDirectory.from_config(Config(str(BACKEND_DIR / "alembic.ini"))).get_current_head()]
    inv = client.get("/api/ops/readonly/sr-inventory", headers=h).json()["result"]
    assert all(isinstance(v, int) for v in inv.values()) and "total" in inv
    raw = client.get("/api/ops/readonly/raw-age", headers=h).json()["result"]
    assert all(set(v) == {"older_than_3_months", "total"} for v in raw.values())
    assert {"web_sources", "web_search_queries", "messages_web_evidence", "agent_runs_web"} <= set(raw)   # P1-T9 R1: 웹 결과도 Raw 3개월 공통 분류
    chip = client.get("/api/ops/readonly/search-suggestion-stored", headers=h).json()["result"]
    assert set(chip) == {"messages", "bytes", "sessions", "first_day", "last_day"} and isinstance(chip["messages"], int)
    anc = client.get("/api/ops/readonly/sr-anchor-survey", headers=h).json()["result"]
    assert {"lineages", "anchors", "anchor_conflicts", "lineage_multi_report"} <= set(anc) and all(isinstance(v, int) for v in anc.values())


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



# ---------------------------------------------------------------- 점검 5번: 웹 노출 차단의 대체 경로·한도
def test_admin_session_path_runs_the_same_fixed_queries(admin, staff_a):
    ops_readonly._calls.clear()   # 분당 30회 한도 공유 — 앞 시험(전체 고정 조회 19종) 호출 수와 분리
    r = admin.get("/api/admin/ops-readonly/revision")
    assert r.status_code == 200 and r.json()["read_only"] is True and r.json()["query"] == "revision"
    names = [q["name"] for q in admin.get("/api/admin/ops-readonly").json()["queries"]]
    assert "storage-usage" in names and "backup-status" in names
    assert admin.get("/api/admin/ops-readonly/drop-table").status_code == 404
    assert staff_a.get("/api/admin/ops-readonly/revision").status_code == 403                      # 직원 불가
    assert TestClient(app).get("/api/admin/ops-readonly/revision").status_code == 401              # 비로그인 불가


def test_wrong_token_attempts_count_toward_the_rate_limit(client):
    ops_readonly._calls.clear()
    try:
        assert [client.get("/api/ops/readonly/revision", headers={"X-Ops-Token": "x" * 40}).status_code for _ in range(30)] == [401] * 30
        assert client.get("/api/ops/readonly/revision", headers={"X-Ops-Token": "x" * 40}).status_code == 429   # 추측 대입 차단
        assert client.get("/api/ops/readonly/revision", headers={"X-Ops-Token": TOKEN}).status_code == 429
    finally:
        ops_readonly._calls.clear()
