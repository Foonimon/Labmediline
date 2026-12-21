"""Owner 2026-12-18: 고객사 관리자(SUPERVISOR, 조회 전용) + 직원 활용 현황(AI 활용·DB 저장·작성 기록 요약).
대화 내용은 어떤 경로로도 나오지 않아야 한다."""
import json
import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select

from app import oversight as ov
from app.db import SessionLocal
from app.main import app
from app.models import Agent, AgentRun, AuditLog, ChatSession, Customer, CustomerNote, Message, User, WorkActivity
from tests.conftest import client_for


def _supervisor(admin):
    email = f"sv.{uuid.uuid4().hex[:8]}@demo.local"
    r = admin.post("/api/admin/users", json={"email": email, "name": f"합성감독{uuid.uuid4().hex[:4]}", "role": "SUPERVISOR",
                                              "department": "고객사", "ai_test_enabled": True})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["role"] == "SUPERVISOR" and body["ai_test_enabled"] is False     # 조회 전용: AI 시험 허용 없음
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"email": email, "password": body["temp_password"]}).status_code == 200
    c.headers.update({"X-Requested-With": "labmediline"})
    return c, body


def test_period_ranges_and_workdays():
    d = date(2026, 12, 18)   # 금요일
    assert ov.period_range("day", d) == (d, d)
    assert ov.period_range("week", d) == (date(2026, 12, 14), date(2026, 12, 20))
    assert ov.period_range("month", d) == (date(2026, 12, 1), date(2026, 12, 31))
    assert ov.period_range("month", date(2027, 2, 3)) == (date(2027, 2, 1), date(2027, 2, 28))
    assert ov._shift("month", date(2026, 1, 1), -1) == date(2025, 12, 1)
    assert ov.workdays(date(2026, 12, 14), date(2026, 12, 20), date(2026, 12, 18)) == 5      # 오늘까지 평일만
    assert ov.workdays(date(2026, 12, 14), date(2026, 12, 20), date(2026, 12, 16)) == 3


def test_supervisor_account_is_read_only(admin, staff_a):
    sv, body = _supervisor(admin)
    with SessionLocal() as db:
        assert db.scalar(select(Agent).where(Agent.user_id == uuid.UUID(body["user_id"]))) is None   # 개인 AI 에이전트 없음
    me = sv.get("/api/auth/me").json()
    assert me["role"] == "SUPERVISOR" and me["agent_id"] is None
    s = sv.get("/api/oversight/summary?period=week")
    assert s.status_code == 200 and s.json()["period"] == "week"
    assert all(x["role"] != "SUPERVISOR" for x in s.json()["staff"])                       # 감독 계정은 직원 목록에 없음
    # Owner 2026-12-21: 관리자 범위 '조회'는 허용(기록·일정·관리·데이터 품질)
    for path in ("/api/admin/users", "/api/calls", "/api/integration/overview", "/api/documents", "/api/candidates", "/api/monitor/overview"):
        r = sv.get(path)
        assert r.status_code == 200, (path, r.status_code, r.text[:200])
    # 제외 화면(Hermes·SR 전산화본·SR 거래처 후보·SR OCR 재분석)과 직원 채팅은 조회도 금지
    for path in ("/api/admin/hermes/status", "/api/admin/hermes/conversation", "/api/admin/sr-transcript/reviewers", "/api/admin/sr/customer-suggestions",
                 "/api/admin/sr-reprocess/status", "/api/sessions", "/api/me/badges", "/api/personal-agent", "/api/monitor/checkpoints", "/api/web-search/log"):
        r = sv.get(path)
        assert r.status_code == 403 and r.json()["detail"]["code"] == "SUPERVISOR_EXCLUDED", (path, r.status_code, r.text[:200])
    # Owner 2026-12-21 '쓰기도 허용': 관리자 범위 쓰기 가능(직원 계정 생성 등). 단 관리자·고객사 관리자 권한 부여·변경은 금지
    tag = uuid.uuid4().hex[:6]
    made = sv.post("/api/admin/users", json={"email": f"sv-made-{tag}@demo.local", "name": f"합성직원{tag}", "role": "STAFF"})
    assert made.status_code == 200 and made.json()["role"] == "STAFF", made.text
    sid = made.json()["user_id"]
    assert sv.post(f"/api/admin/users/{sid}/reset-password").status_code == 200
    assert sv.patch(f"/api/admin/users/{sid}", json={"department": "기술부"}).status_code == 200
    for bad in (sv.post("/api/admin/users", json={"email": f"sv-adm-{tag}@demo.local", "name": "x", "role": "ADMIN"}),
                sv.post("/api/admin/users", json={"email": f"sv-sv-{tag}@demo.local", "name": "x", "role": "SUPERVISOR"}),
                sv.patch(f"/api/admin/users/{sid}", json={"role": "ADMIN"}),
                sv.patch(f"/api/admin/users/{body['user_id']}", json={"role": "ADMIN"})):
        assert bad.status_code == 403 and bad.json()["detail"]["code"] == "SUPERVISOR_LIMIT", bad.text
    with SessionLocal() as db:
        adm = db.scalar(select(User).where(User.email == "admin@demo.local"))
        assert sv.post(f"/api/admin/users/{adm.user_id}/reset-password").status_code == 403     # 관리자 비밀번호 초기화 불가
        a = db.scalar(select(AuditLog).where(AuditLog.action == "user.create", AuditLog.target_id == sid))
        assert a and str(a.actor_id) == body["user_id"]                                         # 감사 기록은 고객사 관리자 본인 명의
    # 제외 화면은 쓰기도 금지
    assert sv.post("/api/sessions", json={}).json()["detail"]["code"] == "SUPERVISOR_EXCLUDED"
    assert sv.post("/api/admin/hermes/instruct", json={"text": "x"}).json()["detail"]["code"] == "SUPERVISOR_EXCLUDED"
    assert sv.post("/api/admin/sr-reprocess", json={}).json()["detail"]["code"] == "SUPERVISOR_EXCLUDED"
    with SessionLocal() as db:                                                               # DB 에서 역할은 그대로 SUPERVISOR(요청 처리용 사본만 관리자)
        assert db.get(User, uuid.UUID(body["user_id"])).role == "SUPERVISOR"
    assert staff_a.get("/api/oversight/summary").status_code == 403                         # 일반 직원은 못 봄
    assert admin.get("/api/oversight/summary?period=month").status_code == 200              # 관리자는 봄
    assert sv.get("/api/oversight/summary?period=year").status_code == 422
    assert sv.get(f"/api/oversight/staff/{body['user_id']}").status_code == 404             # 감독 계정 자신은 직원 요약 대상 아님
    # 동료 선택·질문 대상에 섞이지 않음
    names = [x["name"] for x in staff_a.get("/api/lookup/staff?q=합성감독").json()["items"]]
    assert body["name"] not in names
    assert admin.patch(f"/api/admin/users/{body['user_id']}", json={"role": "OWNER"}).status_code == 422


def test_oversight_counts_ai_use_and_records_without_chat_content(admin):
    sv, _ = _supervisor(admin)
    tag = uuid.uuid4().hex[:8]
    secret = f"비밀대화내용-{tag}"
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        uid, org = u.user_id, u.org_id
        agent = db.scalar(select(Agent).where(Agent.user_id == uid))
        cust = db.scalars(select(Customer).where(Customer.org_id == org)).first()
    before = next(x for x in sv.get("/api/oversight/summary?period=day").json()["staff"] if x["user_id"] == str(uid))
    with SessionLocal() as db:
        sess = ChatSession(org_id=org, user_id=uid, agent_id=agent.agent_id, title=f"제목-{secret}")
        db.add(sess); db.flush()
        db.add(Message(session_id=sess.session_id, seq=1, role="user", content=secret))
        for tools in (["search_records", "register_call"], ["web_search"], []):
            db.add(AgentRun(org_id=org, agent_id=agent.agent_id, session_id=sess.session_id, user_id=uid, request_id="ov-" + uuid.uuid4().hex,
                            status="COMPLETED", policy_version="t", prompt_version="t", provider="test_gemini", trace_id=uuid.uuid4().hex,
                            retrieval={"direct_agent": {"tools": tools}}))
        db.add(WorkActivity(org_id=org, request_key="ov-" + tag, performer_user_id=uid, occurred_on=datetime.now(ov.KST).date(),
                            customer_id=cust.customer_id, activity_type="VISIT", purpose=f"합성 방문 점검 {tag}", result="합성 정상 확인",
                            confirmation_status="DRAFT"))
        db.add(CustomerNote(org_id=org, customer_id=cust.customer_id, content=f"합성 메모 {tag} 주차 위치 확인", created_by=uid))
        db.commit()
    after_all = sv.get("/api/oversight/summary?period=day").json()
    after = next(x for x in after_all["staff"] if x["user_id"] == str(uid))
    assert after["ai_requests"] - before["ai_requests"] == 3
    assert after["ai_db_runs"] - before["ai_db_runs"] == 1          # web_search 만 쓴 요청은 DB 도구 사용 아님
    assert after["ai_write_runs"] - before["ai_write_runs"] == 1
    assert after["ai_days"] >= 1 and after["ai_days"] <= max(after["workdays"], 1)
    assert after["by_type"]["activities"] - before["by_type"]["activities"] == 1
    assert after["by_type"]["notes"] - before["by_type"]["notes"] == 1
    assert after["saves"] - before["saves"] == 2
    assert after["activities_unconfirmed"] - before["activities_unconfirmed"] == 1
    assert any("확인 안 한 업무 활동" in f for f in after["flags"])
    assert after_all["trend"][-1]["start"] == after_all["start"] and len(after_all["trend"]) == ov.PERIODS["day"]
    assert after_all["trend"][-1]["ai_requests"] >= 3

    d = sv.get(f"/api/oversight/staff/{uid}?period=day")
    assert d.status_code == 200, d.text
    det = d.json()
    assert any(tag in a["summary"] for a in det["activities"]) and any(tag in n["content"] for n in det["notes"])
    assert "AI 요청" in det["headline"] and det["counts"]["ai_requests"] >= 3
    blob = json.dumps(after_all, ensure_ascii=False) + json.dumps(det, ensure_ascii=False)
    assert secret not in blob                                       # 대화 본문·대화 제목은 어디에도 없음
    with SessionLocal() as db:                                      # 열람 기록(내용 없이 대상·기간만)
        a = db.scalar(select(AuditLog).where(AuditLog.action == "oversight.staff_view", AuditLog.target_id == str(uid))
                      .order_by(AuditLog.created_at.desc()))
        assert a and a.detail["period"] == "day" and secret not in json.dumps(a.detail, ensure_ascii=False)


def test_supervisor_does_not_see_chat_text_in_quality_view():
    """고객사 관리자에게 품질 화면의 직원·AI 대화 원문은 가려진다(관리자는 그대로)."""
    from app.api.quality import _msg_for

    class M:  # 메시지 대역
        message_id, seq, role, content, content_blocks, created_at = uuid.uuid4(), 1, "user", "비밀 질문", None, None

    class V:
        user_id, role, real_role = uuid.uuid4(), "ADMIN", "SUPERVISOR"
    assert "비밀 질문" not in _msg_for(M(), None, V())["content"]
