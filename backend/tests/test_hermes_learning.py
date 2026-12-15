"""지시서 PART B(§11~§16, 2026-12-16): Hermes 학습·자율 개선. 사건 1건이 전체 순환을 통과하는지 + 제안 단계·스킬·운영 기억·도구 공백 신호. 합성.

순환: 직원 업무 기록(Gemini 등록) → Hermes 독립 사후 검수 → 오류 발견 → 직원 확인 요청 → 직원 정정 → 재검수 통과 → 사례 지식(가설·적용 조건)
→ 다른 직원 Gemini 검색(가설로 표시) → 답변 → 직원 피드백(오답) → Hermes 원인 분류·교정·회귀 사례 → 지식 교정(새 버전) → 이전 답에 표지
→ 실제 적용 결과 누적(효과) → 회귀 재확인 기록.
"""
import json
import uuid
from datetime import timedelta

from sqlalchemy import select

from app import hermes_learning as hl
from app.db import SessionLocal
from app.harness import direct_agent, memory_tools as mt, practical, tools
from app.models import ChatSession, FailureItem, MemoryVersion, Message, RegressionCase, ServiceReport, User
from app.security import allowed_customer_ids
from tests.conftest import client_for
from tests.test_h01_s014 import scenario  # noqa: F401
from tests.test_hermes_bridge import cfg, rpc  # noqa: F401
from tests.test_hermes_owner_actions import _call
from tests.test_hermes_tools import call as _read
from tests.test_kgraph import _report
from tests.test_post_review import _done, _hermes_on, _reg_of, _running_instruct


def _ctx(db, email):
    u = db.scalar(select(User).where(User.email == email))
    return tools.ToolContext(db=db, user=u, allowed=allowed_customer_ids(db, u), trace_id="learn-" + uuid.uuid4().hex[:8]), u


def test_one_case_through_the_whole_learning_cycle(cfg, scenario, monkeypatch):
    d, staff, admin = scenario
    word = "LC" + uuid.uuid4().hex[:5].upper()
    sid = _report(staff, d, word, practical.today() - timedelta(days=1))
    reg = _reg_of(sid)
    email = _hermes_on(monkeypatch, reg.org_id)
    cid, rid = str(reg.candidate_id), str(reg.report_id)
    # 1) Hermes 독립 사후 검수 → 오류 발견 → 직원 확인 요청 → 직원 정정 → 재검수 통과
    src = _read(cfg, "read_registration_source", {"candidate_id": cid})
    jid = _running_instruct(email)
    try:
        err, out = _call(cfg, "case_knowledge", {"report_id": rid, "statement": "합성 세척으로 경고 해소", "kind": "STAFF_HYPOTHESIS"})
        assert not err and out.get("error") == "LEARNING" and "사후 검수" in out["message"]          # 검수 전 리포트는 지식으로 만들지 않음
        err, out = _call(cfg, "post_review", {"candidate_id": cid, "report_revision": src["report_revision"], "verdict": "ISSUES",
                                              "issues": [{"field": "outcome", "problem": "재발 여부가 없음", "suggestion": "재발 여부 기록"}]})
        assert not err and out["review_status"] == "REVIEW_REQUIRED"
    finally:
        _done(jid)
    with SessionLocal() as db:
        rev = db.get(ServiceReport, reg.report_id).revision
    assert staff.put(f"/api/reports/{rid}", json={"expected_revision": rev, "outcome": f"합성 정상 · {word} 1주 재발 없음", "reason": "검수 요청 반영"}).status_code == 200
    src2 = _read(cfg, "read_registration_source", {"candidate_id": cid})
    jid = _running_instruct(email)
    try:
        err, out = _call(cfg, "post_review", {"candidate_id": cid, "report_revision": src2["report_revision"], "verdict": "OK"})
        assert not err and out["review_status"] == "AI_REVIEWED"
        # 2) 검증된 경험 → 사례 지식(직원 경험 가설, 같은 모델만, 적용 조건·성공·재발)
        err, k = _call(cfg, "case_knowledge", {"report_id": rid, "statement": f"{word} 경고 반복은 합성 세척으로 해소된 경험", "kind": "STAFF_HYPOTHESIS",
                                               "conditions": f"{word} 경고가 반복될 때", "success": True, "recurrence": False})
        assert not err and k["version"] == 1 and k["report"].startswith("SR-"), k
        err, bad = _call(cfg, "case_knowledge", {"report_id": rid, "statement": "웹 근거 https://example.invalid/x", "kind": "FACT"})
        assert not err and bad.get("error") == "LEARNING"                                         # 웹 자료는 사례 지식에 넣지 않음
        err, ops = _call(cfg, "ops_memory_save", {"kind": "REVIEW_ERROR", "subject": f"{word} 재발 누락", "content": "서비스리포트 결과에 재발 여부가 빠지는 경우가 있음",
                                                  "evidence": [cid]})
        assert not err and ops["version"] == 1
    finally:
        _done(jid)
    kid = k["knowledge_id"]
    # 3) 다른 직원 Gemini 공용 지식 검색 — 가설로 표시, 적용 조건·근거 개정, Hermes 운영 기억은 안 보임
    with SessionLocal() as db:
        aemail = db.scalar(select(User.email).where(User.org_id == reg.org_id, User.role == "ADMIN"))
        ctx, _u = _ctx(db, aemail)
        found = mt.search_shared_knowledge(ctx, mt.SearchSharedKnowledgeIn(query=word))
        rec = next(x for x in found["records"] if x.get("knowledge_id") == kid)
        assert rec["case_kind"] == "STAFF_HYPOTHESIS" and "가설" in rec["case_kind_label"] and rec["conditions"] and rec["same_model_only"] is True
        assert rec["evidence_report"].startswith("SR-") and rec["version"] == 1 and "⟦meta⟧" not in rec["summary"] and "가설" in rec["note"]
        assert not any("재발 누락" in x["summary"] for x in found["records"])                       # 운영 기억은 직원 검색 제외
        db.rollback()
    # 4) 직원이 그 지식을 쓴 답변에 '잘못됨' 피드백 → Hermes 원인 분류·교정·회귀 사례
    with SessionLocal() as db:
        su = db.scalar(select(User).where(User.email == staff.get("/api/auth/me").json()["email"]))
        s = ChatSession(agent_id=db.scalar(select(ChatSession.agent_id).where(ChatSession.session_id == uuid.UUID(sid))), user_id=su.user_id,
                        org_id=su.org_id, title="합성 학습")
        db.add(s); db.flush()
        db.add(Message(session_id=s.session_id, seq=1, role="user", content=f"{word} 경고 반복이면 어떻게 해?"))
        ans = Message(session_id=s.session_id, seq=2, role="assistant", content="합성 세척만 하면 항상 해결됩니다.",
                      content_blocks={"execution_route": "DIRECT_AGENT", "evidence": {"direct_tools": [
                          {"tool": "search_shared_knowledge", "status": "OK", "result": {"status": "OK", "records": [
                              {"knowledge_id": kid, "subject_type": "CASE_KNOWLEDGE", "version": 1}]}}]}})
        db.add(ans); db.flush()
        db.add(Message(session_id=s.session_id, seq=3, role="user", content="다음"))
        db.commit()
        ssid, mid = str(s.session_id), str(ans.message_id)
    assert admin.post(f"/api/sessions/{ssid}/messages/{mid}/feedback", json={"kind": "WRONG"}).status_code == 404   # 남의 대화에는 못 남김
    r = staff.post(f"/api/sessions/{ssid}/messages/{mid}/feedback", json={"kind": "WRONG", "note": "항상 해결된다는 건 과장 — 1건 경험"})
    assert r.status_code == 200 and r.json()["status"] == "OPEN"
    item_id = r.json()["item_id"]
    fb = _read(cfg, "answer_feedback", {"status": "OPEN", "limit": 50})
    it = next(x for x in fb["items"] if x["item_id"] == item_id)
    assert it["kind"] == "WRONG" and it["question"].startswith(word) and it["answer"].startswith("합성 세척만") and it["tools"][0]["tool"] == "search_shared_knowledge"
    jid = _running_instruct(email)
    try:
        err, c = _call(cfg, "classify_feedback", {"item_id": item_id, "cause": "PROMPT_SKILL", "remedy": "SKILL_IMPROVE",
                                                  "corrected": "1건의 직원 경험(가설)입니다. 같은 모델·같은 경고일 때 세척을 먼저 시도해 볼 수 있으나 항상 해결된다고 할 수 없습니다.",
                                                  "register_regression": True})
        assert not err and c["status"] == "CLASSIFIED" and c["regression_id"] and "skill_propose" in c["next"]
        # 5) 지식 교정(새 버전) + 실제 적용 결과 누적(효과) — 이전 버전 보존
        err, u2 = _call(cfg, "case_knowledge_update", {"knowledge_id": kid, "statement": f"{word} 경고 반복 시 합성 세척을 먼저 시도(1건 경험, 확정 아님)",
                                                       "reason": "피드백: 과장된 일반화"})
        assert not err and u2["version"] == 2
        err, u3 = _call(cfg, "case_knowledge_update", {"knowledge_id": kid, "outcome": "SUCCESS", "reason": "다른 직원 적용 성공"})
        assert not err and u3["applied"] == {"success": 1, "fail": 0}
        err, rr = _call(cfg, "regression_result", {"results": [{"regression_id": c["regression_id"], "passed": True, "evidence": "교정 지식 v3 기준 재확인"}]})
        assert not err and rr["status"] == "PASS" and "HERMES_REEVALUATION" in rr["method"]
    finally:
        _done(jid)
    with SessionLocal() as db:
        assert db.scalar(select(MemoryVersion).where(MemoryVersion.subject_id == uuid.UUID(kid), MemoryVersion.version == 1)) is not None   # 이전 버전 보존
        reg_case = db.get(RegressionCase, uuid.UUID(c["regression_id"]))
        assert reg_case.last_run_status == "PASS" and reg_case.failure_codes == ["FB-WRONG", "PROMPT_SKILL"] and reg_case.input["question"].startswith(word)
        ctx, _u = _ctx(db, aemail)
        found = mt.search_shared_knowledge(ctx, mt.SearchSharedKnowledgeIn(query=word))
        recs = [x for x in found["records"] if x.get("knowledge_id") == kid]
        assert len(recs) == 1 and recs[0]["version"] == 3 and "확정 아님" in recs[0]["summary"] and recs[0]["applied_success"] == 1   # 최신만
        # 이전 답(지식 v1 근거)은 다음 대화에서 확정 사실로 쓰지 않도록 표지(§8.2)
        sess = db.get(ChatSession, uuid.UUID(ssid))
        um = db.scalar(select(Message).where(Message.session_id == sess.session_id, Message.seq == 3))
        h = direct_agent.history(db, sess, um, 0)
        assert "수정·삭제됨" in next(x["content"] for x in h if x["role"] == "assistant")
        db.rollback()
    # 6) 근거 리포트가 다시 바뀌면 지식 검색에 '근거 수정됨' 표시
    with SessionLocal() as db:
        rev = db.get(ServiceReport, reg.report_id).revision
    assert staff.put(f"/api/reports/{rid}", json={"expected_revision": rev, "follow_up": "합성 후속", "reason": "후속 추가"}).status_code == 200
    with SessionLocal() as db:
        ctx, _u = _ctx(db, aemail)
        rec = next(x for x in mt.search_shared_knowledge(ctx, mt.SearchSharedKnowledgeIn(query=word))["records"] if x.get("knowledge_id") == kid)
        assert rec["source_changed"] is True and "최신 확인" in rec["note"]
        db.rollback()
    rep = _read(cfg, "feedback_repeats", {"days": 7})
    assert rep["by_cause"].get("PROMPT_SKILL", 0) >= 1 and rep["regression"]["total"] >= 1


def test_proposal_lifecycle_dev_spec_skills_ops_and_gap_signals(cfg):
    """§14 제안 단계(Hermes 는 발견~협의·효과 검증, 승인·개발·배포는 Owner) + 개발 명세, §15 스킬(실제 도구 검증·평가·Owner 활성·복구),
    §12.3 운영 기억(웹 URL 거부), 도구 공백 신호 집계."""
    tag = uuid.uuid4().hex[:6]
    r = rpc(cfg, "tools/call", {"name": "propose_task", "arguments": {
        "title": f"합성 장비 S/N 이력 한 번에 보기 {tag}", "description": "같은 S/N 의 리포트·QC·교정을 한 번에", "action_type": "NEW_TOOL", "risk": "LOW",
        "stage": "ANALYZED", "proposal": {"problem": "직원이 S/N 이력을 세 번 나눠 조회", "frequency": "주 12회(tool_gap_signals)", "needed": "S/N 통합 이력 조회 도구",
                                          "reuse": "search_service_history·get_qc_history 묶음", "io": "입력 S/N → 시간순 이력", "cost": "없음(읽기)"}}}).json()["result"]
    assert not r["isError"], r
    task = json.loads(r["content"][0]["text"])["task"]
    tid = task["task_id"]
    assert task["stage"] == "ANALYZED" and task["proposal"]["needed"] == "S/N 통합 이력 조회 도구"
    jid = _running_instruct("admin@demo.local")
    try:
        err, up = _call(cfg, "proposal_update", {"task_id": tid, "stage": "PROPOSED", "proposal": {"effect": "조회 3회 → 1회"}, "note": "근거 보강"})
        assert not err and up["stage"] == "PROPOSED" and up["proposal"]["effect"] == "조회 3회 → 1회" and up["proposal"]["problem"]
        err, no = _call(cfg, "proposal_update", {"task_id": tid, "stage": "APPROVED"})
        assert not err and no.get("error") == "LEARNING" and "Owner" in no["message"]               # 승인은 Owner 만
    finally:
        _done(jid)
    owner = cfg
    assert owner.post(f"/api/admin/hermes/tasks/{tid}/stage", json={"stage": "DEPLOYED"}).status_code == 409   # 단계 건너뛰기 불가
    for st in ("DISCUSSING", "APPROVED"):
        assert owner.post(f"/api/admin/hermes/tasks/{tid}/stage", json={"stage": st, "note": "합성 협의"}).status_code == 200
    spec = owner.get(f"/api/admin/hermes/tasks/{tid}/dev-spec").json()
    assert "필요한 신규 도구 또는 기능" in spec["markdown"] and "S/N 통합 이력" in spec["markdown"] and spec["delivery"].startswith("MANUAL_COPY")
    for st in ("DEVELOPING", "TESTING", "DEPLOYED"):
        assert owner.post(f"/api/admin/hermes/tasks/{tid}/stage", json={"stage": st}).status_code == 200
    jid = _running_instruct("admin@demo.local")
    try:
        err, v = _call(cfg, "proposal_update", {"task_id": tid, "stage": "VERIFIED", "note": "배포 후 조회 횟수 감소 확인"})
        assert not err and v["stage"] == "VERIFIED"
    finally:
        _done(jid)
    assert client_for("staff.a@demo.local").post(f"/api/admin/hermes/tasks/{tid}/stage", json={"stage": "REJECTED"}).status_code == 403
    # 회귀 사례 1건(스킬 평가에 연결)
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        agent = db.scalar(select(ChatSession.agent_id).where(ChatSession.user_id == u.user_id).limit(1))
        if agent is None:
            from app.models import Agent
            agent = db.scalar(select(Agent.agent_id).where(Agent.user_id == u.user_id))
        s = ChatSession(agent_id=agent, user_id=u.user_id, org_id=u.org_id, title="합성 스킬")
        db.add(s); db.flush()
        db.add(Message(session_id=s.session_id, seq=1, role="user", content="합성 질문"))
        m = Message(session_id=s.session_id, seq=2, role="assistant", content="합성 답", content_blocks={"execution_route": "DIRECT_AGENT"})
        db.add(m); db.flush()
        fb = hl.give_feedback(db, u, s, m, "WRONG_DEVICE", "다른 장비 정보")
        admin_u = db.scalar(select(User).where(User.email == "admin@demo.local"))
        reg = hl.classify(db, admin_u, fb["item_id"], "DEVICE_ID_FAIL", "SKILL_IMPROVE", "S/N 로 장비를 먼저 확정한 뒤 답한다", "", True)
        db.commit()
        rcase = reg["regression_id"]
    name = f"합성 장비 식별 {tag}"
    jid = _running_instruct("admin@demo.local")
    try:
        err, bad = _call(cfg, "skill_propose", {"name": name, "purpose": "장비 식별", "steps": [{"step": "없는 도구", "tool": "make_magic"}], "reason": "시험"})
        assert not err and bad.get("error") == "LEARNING" and "실제 Hermes 도구" in bad["message"]   # 텍스트만 스킬 금지
        steps = [{"step": "대기 목록 확인", "tool": "pending_post_reviews"}, {"step": "판정", "tool": "post_review"}]
        err, sk = _call(cfg, "skill_propose", {"name": name, "purpose": "S/N 로 장비 확정", "steps": steps, "reason": "장비 식별 실패 피드백", "linked_cases": [rcase]})
        assert not err and sk["status"] == "CANDIDATE" and sk["version"] == 1
        err, ev = _call(cfg, "skill_evaluate", {"name": name, "version": 1, "results": [{"regression_id": "baseline", "passed": True}], "regression_ok": True})
        assert not err and ev.get("error") == "LEARNING" and "모두 평가" in ev["message"]          # 연결 사례를 빼먹으면 거부
        err, ev = _call(cfg, "skill_evaluate", {"name": name, "version": 1, "results": [{"regression_id": rcase, "passed": True}, {"regression_id": "baseline", "passed": True}],
                                                "regression_ok": True})
        assert not err and ev["status"] == "EVALUATED" and ev["version"] == 2
        err, mem = _call(cfg, "ops_memory_save", {"kind": "POLICY", "subject": "웹 참고", "content": "참고 https://example.invalid"})
        assert not err and mem.get("error") == "LEARNING" and "웹" in mem["message"]              # 웹 자료는 영속 기억 금지
        err, mem = _call(cfg, "ops_memory_save", {"kind": "PROCEDURE", "subject": f"장비 식별 {tag}", "content": "S/N → 모델 표준명 순서로 확인"})
        assert not err
    finally:
        _done(jid)
    assert owner.post(f"/api/admin/hermes/skills/{name}/activate", json={"version": 2}).json()["status"] == "ACTIVE"
    jid = _running_instruct("admin@demo.local")
    try:
        err, sk2 = _call(cfg, "skill_propose", {"name": name, "purpose": "개정", "steps": steps[:1], "reason": "단계 축소"})
        assert not err and sk2["version"] == 4
    finally:
        _done(jid)
    assert owner.post(f"/api/admin/hermes/skills/{name}/activate", json={"version": 4}).status_code == 409   # 평가 전 활성 불가
    rb = owner.post(f"/api/admin/hermes/skills/{name}/rollback", json={"version": 3}).json()
    assert rb["status"] == "ACTIVE" and rb["restored_from"] == 3 and rb["version"] == 5
    sl = _read(cfg, "skills_list")
    me = next(x for x in sl["items"] if x["name"] == name)
    assert me["active_version"] == 5 and len(me["active_steps"]) == 2 and [h["version"] for h in me["history"]] == [1, 2, 3, 4, 5]
    assert any(x["subject"] == f"장비 식별 {tag}" for x in _read(cfg, "ops_memory_search", {"query": tag})["items"])
    with SessionLocal() as db:                                                                    # 스킬·운영 기억은 직원 공용 지식 검색에 안 나옴
        ctx, _u = _ctx(db, "staff.a@demo.local")
        assert not any(tag in x["summary"] for x in mt.search_shared_knowledge(ctx, mt.SearchSharedKnowledgeIn(query=tag))["records"])
        db.rollback()
    # 도구 공백 신호: 같은 도구 오류 반복
    tool = f"synthetic_tool_{tag}"
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        s = db.scalar(select(ChatSession).where(ChatSession.user_id == u.user_id, ChatSession.title == "합성 스킬"))
        for i in range(6):
            db.add(Message(session_id=s.session_id, seq=10 + i, role="assistant", content="합성",
                           content_blocks={"execution_route": "DIRECT_AGENT", "evidence": {"direct_tools": [{"tool": tool, "status": "ERROR", "args": {"q": "same"}}]}}))
        db.commit()
    gap = _read(cfg, "tool_gap_signals", {"days": 1})
    assert any(h["signal"] == "TOOL_ERRORS" and h["tool"] == tool for h in gap["hints"]) and any(tool in x["call"] for x in gap["repeated_queries"])
    summ = owner.get("/api/admin/hermes/learning").json()
    assert {"feedback", "skills", "proposals", "case_knowledge", "ops_memory"} <= set(summ)
    assert client_for("staff.a@demo.local").get("/api/admin/hermes/learning").status_code == 403


def test_feedback_api_updates_and_web_answer_text_not_kept(cfg):
    """같은 답변 피드백은 1건(갱신), 웹 근거 답변 본문은 Hermes·평가 데이터로 넘기지 않음(약관)."""
    a = client_for("staff.a@demo.local")
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        from app.models import Agent
        s = ChatSession(agent_id=db.scalar(select(Agent.agent_id).where(Agent.user_id == u.user_id)), user_id=u.user_id, org_id=u.org_id, title="합성 웹")
        db.add(s); db.flush()
        db.add(Message(session_id=s.session_id, seq=1, role="user", content="합성 웹 질문"))
        m = Message(session_id=s.session_id, seq=2, role="assistant", content="합성 그라운딩 본문",
                    content_blocks={"execution_route": "DIRECT_AGENT", "evidence": {"web": {"results": [{"url": "https://a.example", "domain": "a.example"}]}}})
        db.add(m); db.commit()
        sid, mid = str(s.session_id), str(m.message_id)
    r1 = a.post(f"/api/sessions/{sid}/messages/{mid}/feedback", json={"kind": "CORRECT"}).json()
    r2 = a.post(f"/api/sessions/{sid}/messages/{mid}/feedback", json={"kind": "SOURCE_MISMATCH", "note": "출처와 다름"}).json()
    assert r1["item_id"] == r2["item_id"] and r2["status"] == "OPEN"
    assert a.post(f"/api/sessions/{sid}/messages/{mid}/feedback", json={"kind": "NOPE"}).status_code == 422
    it = next(x for x in _read(cfg, "answer_feedback", {"status": "OPEN", "limit": 50})["items"] if x["item_id"] == r2["item_id"])
    assert it["web_grounded"] is True and it["answer"] is None and "약관" in it["answer_note"]
    msg = next(x for x in a.get(f"/api/sessions/{sid}/messages").json()["items"] if x["message_id"] == mid)
    assert msg["content_blocks"]["feedback"]["kind"] == "SOURCE_MISMATCH"
    with SessionLocal() as db:
        assert db.get(FailureItem, uuid.UUID(r2["item_id"])).code == "FB-SOURCE_MISMATCH"
