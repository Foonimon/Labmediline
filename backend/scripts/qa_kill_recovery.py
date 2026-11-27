"""QA: 실제 API 프로세스 강제 종료(kill -9) → 재기동 → 업무 큐 복구 검증 (A9 7.3 '서버 강제 종료').

1) 지연 모드(RUN_TEST_SLEEP_AT_MODEL)로 API 를 띄우고 채팅 실행 요청
2) 실행이 MODEL 단계에 들어간 순간 API 프로세스를 SIGKILL
3) DB 에서 업무가 RUNNING(lease 보유)·응답 0건인지 확인
4) API 를 일반 모드로 재기동 → job loop 가 죽은 worker 의 lease 를 해제·회수 → 실행 완료, 응답 정확히 1건
실행: python -m scripts.qa_kill_recovery   (포트 8010 사용, seed 된 로컬 DB 필요)
"""
import json
import os
import signal
import subprocess
import sys
import time
import uuid

import httpx
from sqlalchemy import select, text

from app.db import SessionLocal
from app.models import AgentRun, Message, WorkJob

PORT = 8010
BASE = f"http://127.0.0.1:{PORT}"


def start(extra_env=None):
    env = {**os.environ, **(extra_env or {})}
    p = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT)], env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(60):
        try:
            if httpx.get(f"{BASE}/api/health", timeout=1).status_code == 200:
                return p
        except Exception:
            time.sleep(0.5)
    raise RuntimeError("API 기동 실패")


def main():
    out = {"steps": []}
    p = start({"RUN_TEST_SLEEP_AT_MODEL": "15"})
    c = httpx.Client(base_url=BASE, headers={"X-Requested-With": "labmediline"})
    c.post("/api/auth/login", json={"email": "staff.a@demo.local", "password": "Demo!2026"}).raise_for_status()
    sid = c.post("/api/sessions", json={}).json()["session_id"]
    r = c.post("/api/v1/agent/runs", json={"session_id": sid, "text": "A병원 DPH20-1001 QC가 또 이상하대.", "request_id": "kill-" + uuid.uuid4().hex})
    run_id = uuid.UUID(r.json()["run_id"])
    for _ in range(40):
        st = c.get(f"/api/v1/agent/runs/{run_id}").json()["status"]
        if st == "MODEL":
            break
        time.sleep(0.25)
    os.killpg(p.pid, signal.SIGKILL)  # 실제 프로세스 강제 종료
    p.wait()
    db = SessionLocal()
    j = db.scalar(select(WorkJob).where(WorkJob.idempotency_key == f"run:{run_id}"))
    run = db.get(AgentRun, run_id)
    n0 = db.query(Message).filter(Message.run_id == run_id, Message.role == "assistant").count()
    out["after_kill"] = {"run_status": run.status, "job_status": j.status, "job_locked_by": j.locked_by, "assistant_messages": n0}
    db.close()
    t0 = time.time()
    p2 = start()
    done = None
    for _ in range(120):
        db = SessionLocal()
        run = db.get(AgentRun, run_id)
        if run.status in ("COMPLETED", "FAILED"):
            done = run.status
            j = db.scalar(select(WorkJob).where(WorkJob.idempotency_key == f"run:{run_id}"))
            n1 = db.query(Message).filter(Message.run_id == run_id, Message.role == "assistant").count()
            out["after_restart"] = {"run_status": run.status, "job_status": j.status, "attempts": j.attempts, "assistant_messages": n1,
                                    "recovery_seconds": round(time.time() - t0, 1), "history": [h["outcome"] for h in j.history]}
            db.close()
            break
        db.close()
        time.sleep(0.5)
    os.killpg(p2.pid, signal.SIGTERM)
    ok = (out["after_kill"]["job_status"] == "RUNNING" and out["after_kill"]["assistant_messages"] == 0 and done == "COMPLETED"
          and out["after_restart"]["assistant_messages"] == 1 and out["after_restart"]["job_status"] == "SUCCEEDED")
    out["result"] = "PASS" if ok else "FAIL"
    print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
