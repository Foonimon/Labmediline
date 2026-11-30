"""실제 Gemini 로 직접 대화형 에이전트 검증(합성 데이터·격리 PostgreSQL 전용).

- 운영 DB·실제 회사 자료 사용 금지: DATABASE_URL 이 격리 QA DB(labmediline_qa*)가 아니면 중단한다.
- API 키는 코드·로그에 두지 않는다(세션 네트워크 프록시가 주입, 키 변수는 'proxy-injected' 자리표시).
- 결과는 수량·도구·경로·지연·답변 앞부분(합성 거래처명만)을 JSON 으로 남긴다.

실행: TEST_AI_GEMINI_API_KEY=proxy-injected python -m scripts.qa_live_direct_agent --out ../docs/qa/live_direct_agent.json
"""
import argparse
import json
import sys
import time
import uuid

from app.config import get_settings


SCENARIOS = [
    ("S1 의도·거래처·장비·일반지식", ["다온 a1c 장비 뭐야?"]),
    ("S2 연속 맥락", ["다온의원 설치 장비 알려줘", "그 중에 LX-7180 은 몇 대야?", "그 병원 예전에 누수 사례 있었어?"]),
    ("S3 장애 상황 → 과거 사례(CBR) 자발 검색", ["다온의원 LX-7180 에서 물이 새"]),
    ("S4 Owner 문장(합성 DB에 '1번 병원' 없음 → 확인 질문 기대)", ["1번 병원에서 HITACHI 7180 장비 누수 문제가 발생했어."]),
    ("S5 권한 밖 거래처(staff.b)", ["미르병원 장비 알려줘"]),
]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    s = get_settings()
    if "labmediline_qa" not in s.db_url():
        print("격리 QA DB 가 아님 — 중단")
        return 2
    s.chat_agent_mode = "direct"
    s.test_ai_enabled = True
    s.test_ai_users = "staff.a@demo.local,staff.b@demo.local"
    s.test_ai_gemini_api_key = s.test_ai_gemini_api_key or "proxy-injected"
    from tests.conftest import client_for
    from app.db import SessionLocal
    from app.models import AgentRun

    report = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "provider": "test_gemini", "transport": "LIVE (real Gemini API, synthetic DB)",
              "scenarios": []}
    for name, turns in SCENARIOS:
        c = client_for("staff.b@demo.local" if name.startswith("S5") else "staff.a@demo.local")
        sid = c.post("/api/sessions", json={}).json()["session_id"]
        steps = []
        for text in turns:
            t = time.time()
            r = c.post("/api/v1/agent/runs", json={"session_id": sid, "text": text, "request_id": uuid.uuid4().hex, "provider": "test_gemini"})
            run = c.get(f"/api/v1/agent/runs/{r.json()['run_id']}").json()
            msgs = c.get(f"/api/sessions/{sid}/messages").json()["items"]
            a_msg = [m for m in msgs if m["role"] == "assistant"][-1]
            b = a_msg.get("content_blocks") or {}
            with SessionLocal() as db:
                ar = db.get(AgentRun, uuid.UUID(run["run_id"]))
                model_id = ar.model_id
            tools = [{"tool": x["tool"], "args": x.get("args"), "status": x.get("status"), "total": x.get("total"), "ms": x.get("ms")}
                     for x in ((b.get("evidence") or {}).get("direct_tools") or [])]
            steps.append({"user": text, "status": run["status"], "error_code": run.get("error_code"), "route": b.get("execution_route"),
                          "model_id": model_id, "wall_ms": int((time.time() - t) * 1000), "usage": b.get("agent_usage"),
                          "tools": tools, "answer": (a_msg.get("content") or "")[:600]})
            print(f"[{name}] {text} → {run['status']} {b.get('execution_route')} {model_id} {int((time.time()-t)*1000)}ms tools={[x['tool'] for x in tools]}")
        report["scenarios"].append({"name": name, "steps": steps})
    out = json.dumps(report, ensure_ascii=False, indent=1)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
