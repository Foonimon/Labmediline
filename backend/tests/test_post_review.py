"""v2.4 (Owner 2026-12-15): Gemini 등록 즉시 DB → Hermes 사후 검수(항상 필수). 문제는 등록 직원 에이전트 탭 확인 요청, 답하면 재검수. 합성."""
import uuid
from datetime import timedelta

from sqlalchemy import select

from app.db import SessionLocal
from app.harness import practical
from app.models import AuditLog, RecordRegistration, ServiceReport, WorkJob
from tests.test_h01_s014 import scenario  # noqa: F401
from tests.test_hermes_bridge import cfg  # noqa: F401
from tests.test_hermes_owner_actions import _call
from tests.test_hermes_tools import call as _read
from tests.test_kgraph import _report


def _hermes_on(monkeypatch, org_id):
    """scenario 는 합성 조직 — Hermes 계정(Owner)을 그 조직 관리자로."""
    from app.config import get_settings
    from app.models import User
    with SessionLocal() as db:
        email = db.scalar(select(User.email).where(User.org_id == org_id, User.role == "ADMIN"))
    for k in ("hermes_agent_email", "hermes_owner_email"):
        monkeypatch.setattr(get_settings(), k, email)
    return email


def _running_instruct(email):
    from datetime import datetime, timezone
    from app import jobs
    from app.models import User
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email))
        j = jobs.enqueue(db, org_id=u.org_id, kind="HERMES_INSTRUCT", ref_id=u.user_id, key="pr-" + uuid.uuid4().hex, user_id=u.user_id)
        j.status, j.started_at = "RUNNING", datetime.now(timezone.utc)
        db.commit()
        return j.job_id


def _done(jid):
    with SessionLocal() as db:
        db.get(WorkJob, jid).status = "SUCCEEDED"; db.commit()


def _reg_of(sid):
    with SessionLocal() as db:
        return db.scalar(select(RecordRegistration).where(RecordRegistration.session_id == uuid.UUID(sid)))


def test_post_review_flags_and_asks_registering_staff(cfg, scenario, monkeypatch):
    d, staff, admin = scenario
    sid = _report(staff, d, "ZR" + uuid.uuid4().hex[:4].upper(), practical.today() - timedelta(days=1))
    reg = _reg_of(sid)
    email = _hermes_on(monkeypatch, reg.org_id)
    cid = str(reg.candidate_id)
    assert reg.review_status == "PENDING_AI" and reg.report_id                               # 바로 사내 DB(승인 없음), 검수 대기
    with SessionLocal() as db:
        assert db.get(ServiceReport, reg.report_id) is not None
    got = _read(cfg, "pending_post_reviews", {"limit": 50})
    assert got["by_status"].get("PENDING_AI", 0) >= 1 and all(x["code"] for x in got["items"])
    from app import post_review as pr
    with SessionLocal() as db:                                                                # 오래된 순 목록(시험 DB 누적 무관하게 해당 건 확인)
        mine = [x for x in pr.pending(db, reg.org_id, 10_000) if x["candidate_id"] == cid]
    assert mine and mine[0]["code"].startswith("SR-") and mine[0]["has_conversation"]
    src = _read(cfg, "read_registration_source", {"candidate_id": cid})
    assert src["values"]["symptom"] and src["messages"] and "post_review" in src["how"] and src["report_revision"] >= 1
    assert src["evidence_message_ids"] and all(m["message_id"] in src["evidence_message_ids"] for m in src["messages"])   # 근거 메시지만(§9.5)
    err, _msg = _call(cfg, "post_review", {"candidate_id": cid, "verdict": "OK"})
    assert err                                                                                # 지시·자동 점검 중이 아니면 거부
    jid = _running_instruct(email)
    try:
        err, out = _call(cfg, "post_review", {"candidate_id": cid, "verdict": "OK"})
        assert not err and out.get("error") == "POST_REVIEW" and "report_revision" in out["message"]   # 지시서 §5: 읽은 개정 필수
        err, out = _call(cfg, "post_review", {"candidate_id": cid, "report_revision": src["report_revision"] + 7, "verdict": "OK"})
        assert not err and "STALE_REVISION" in out["message"]                                # 그 사이 바뀐 개정이면 거절
        err, out = _call(cfg, "post_review", {"candidate_id": cid, "report_revision": src["report_revision"], "verdict": "ISSUES"})
        assert not err and out.get("error") == "POST_REVIEW"                                 # 무엇이 문제인지 없으면 거부
        err, out = _call(cfg, "post_review", {"candidate_id": cid, "report_revision": src["report_revision"], "verdict": "ISSUES", "issues": [
            {"field": "action", "problem": "대화에는 세척만 했다고 했는데 합성 부품 교체가 적혀 있음", "suggestion": "교체 문구 삭제"}]})
        assert not err and out["review_status"] == "REVIEW_REQUIRED" and out["question_task_id"], out
    finally:
        _done(jid)
    with SessionLocal() as db:
        r = db.get(RecordRegistration, reg.candidate_id)
        assert r.review_status == "REVIEW_REQUIRED"
        rep = db.get(ServiceReport, reg.report_id)
        assert rep.revision == 1                                                              # Hermes 는 리포트 값을 고치지 않음
        assert db.scalar(select(AuditLog).where(AuditLog.action == "hermes.post_review", AuditLog.target_id == cid)) is not None
        assert all(j.status == "SUCCEEDED" for j in db.scalars(select(WorkJob).where(WorkJob.kind == "RECORD_REVIEW", WorkJob.ref_id == reg.candidate_id)))
    mine = staff.get("/api/questions/mine").json()["items"]                                   # 등록한 직원 에이전트 탭
    q = next(x for x in mine if x["task_id"] == out["question_task_id"])
    assert q["link"] == f"/reports/{reg.report_id}" and "검수 확인 요청" in q["question"] and "세척" in q["context"]
    assert not any(x["task_id"] == out["question_task_id"] for x in admin.get("/api/questions/mine").json()["items"])   # 다른 사람에게는 안 보임
    assert staff.post(f"/api/questions/{q['task_id']}/answer", json={"answer": "수정했어요"}).status_code == 200
    assert _reg_of(sid).review_status == "PENDING_AI"                                         # 답하면 재검수 대기
    with SessionLocal() as db:                                                                # 답만 했는지·실제 수정했는지 구분 기록
        ans = db.scalar(select(AuditLog).where(AuditLog.action == "post_review.staff_answer", AuditLog.target_id == cid))
        assert ans.detail["edited"] is False
    src2 = _read(cfg, "read_registration_source", {"candidate_id": cid})
    assert any(h["action"] == "post_review.staff_answer" for h in src2["history"])           # 재검수 때 직원 답 맥락
    jid = _running_instruct(email)
    try:
        err, out = _call(cfg, "post_review", {"candidate_id": cid, "report_revision": src2["report_revision"], "verdict": "OK", "pages": [1]})
        assert not err and out["review_status"] == "AI_REVIEWED"
        err, again = _call(cfg, "post_review", {"candidate_id": cid, "report_revision": src2["report_revision"], "verdict": "OK"})
        assert not err and again.get("skipped")                                               # 이미 검수됨
    finally:
        _done(jid)
    assert _reg_of(sid).review_status == "AI_REVIEWED"
    with SessionLocal() as db:                                                                # 판정 근거 기록(개정·근거 메시지·시각·모델)
        log = db.scalar(select(AuditLog).where(AuditLog.action == "hermes.post_review", AuditLog.target_id == cid).order_by(AuditLog.audit_id.desc()))
        d = log.detail
        assert d["report_revision"] == src2["report_revision"] and d["reviewed_at"] and d["model"] and d["pages"] == [1] and d["evidence_message_ids"]
        rep = db.get(ServiceReport, reg.report_id)
        rid, rev = str(rep.report_id), rep.revision
    r = staff.put(f"/api/reports/{rid}", json={"expected_revision": rev, "follow_up": "합성 후속 수정", "reason": "합성 수정"})
    assert r.status_code == 200
    assert _reg_of(sid).review_status == "PENDING_AI"                                         # 지시서 §5: 검수 완료 후 수정 → 최신 개정 재검수


def test_auto_check_fingerprint_counts_pending_reviews(cfg, monkeypatch):
    from app import hermes_bridge as hb
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "hermes_read_enabled", False)
    assert "pending_post_reviews" in hb.AUTO_PROMPT and "post_review" in hb.AUTO_PROMPT
    from app.hermes_owner_actions import ACTIONS
    assert "post_review" in ACTIONS
