"""QA 테스트 — 시드된 로컬 PostgreSQL(합성 데이터)을 대상으로 실제 API·worker·OCR 을 실행한다.
사전 조건: `python -m scripts.seed --reset` 실행 완료. 테스트는 새 세션·업로드 등을 추가하지만 기존 정본을 삭제하지 않는다."""
import os
import uuid

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("OMP_THREAD_LIMIT", "1")
os.environ.setdefault("CHAT_EXECUTOR_WORKERS", "0")  # 기존 시험은 TestClient 가 요청 후처리(BackgroundTasks)를 동기 실행하는 것에 의존. 전용 실행기는 test_hardening_* 가 직접 시험
# 기존 JSON 계획(planner) 경로 시험을 유지한다. 운영 기본값은 direct(직접 대화형 에이전트) — test_direct_agent 가 별도 검증.
os.environ.setdefault("CHAT_AI_ALL_STAFF", "false")  # 기존 시험은 허용 목록 기준을 그대로 검증

from app.main import app  # noqa: E402

PW = "Demo!2026"


def client_for(email: str) -> TestClient:
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200, r.text
    c.headers.update({"X-Requested-With": "labmediline"})
    return c


@pytest.fixture(scope="session")
def admin():
    return client_for("admin@demo.local")


@pytest.fixture(scope="session")
def staff_a():
    return client_for("staff.a@demo.local")


@pytest.fixture(scope="session")
def staff_b():
    return client_for("staff.b@demo.local")


def run_chat(c: TestClient, text: str, session_id: str | None = None, **kw) -> tuple[str, dict]:
    if not session_id:
        session_id = c.post("/api/sessions", json={}).json()["session_id"]
    r = c.post("/api/v1/agent/runs", json={"session_id": session_id, "text": text, "request_id": "req-" + uuid.uuid4().hex, **kw})
    assert r.status_code == 202, r.text
    run = c.get(f"/api/v1/agent/runs/{r.json()['run_id']}").json()  # TestClient 는 BackgroundTasks 를 응답 후 동기 실행
    return session_id, run
