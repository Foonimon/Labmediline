"""원본 비교 검수·품질 평가 — 중복 후보 삭제(관리자 전용·보존형 폐기) 시험. 합성 데이터만 사용."""
import uuid

from sqlalchemy import select

from app import candidates as svc
from app.db import SessionLocal
from app.models import AuditLog, RecordCandidate, User, ValidationCase


def _make(session_id: str, msg_ids: list[str], status: str | None = None) -> str:
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "admin@demo.local"))
        fields = {"symptom": {"raw": "합성 증상 문구", "normalized": "합성 증상 문구", "source_text": "합성 증상 문구"}}
        c = svc.create_from_chat(db, org_id=u.org_id, session_id=uuid.UUID(session_id), user_id=u.user_id, fields=fields,
                                 message_ids=msg_ids, customer_id=None, device_id=None, ident={})
        if status:
            c.status = status
        db.commit()
        return str(c.candidate_id)


def _session(c) -> str:
    return c.post("/api/sessions", json={}).json()["session_id"]


def _ids(r) -> set[str]:
    return {x["candidate_id"] for x in r.json()["items"]}


def test_admin_discards_pending_and_audit(admin):
    cid = _make(_session(admin), [str(uuid.uuid4())])
    r = admin.post(f"/api/candidates/{cid}/discard", json={"reason": "중복 삭제"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "REJECTED"
    with SessionLocal() as db:
        c = db.get(RecordCandidate, uuid.UUID(cid))
        assert c.change_reason.startswith(svc.DISCARD_MARK)
        a = db.scalar(select(AuditLog).where(AuditLog.action == "candidate.discard", AuditLog.target_id == cid))
        assert a is not None and a.detail["previous_status"] in svc.DISCARDABLE
    # 기본 목록·반려 목록에서는 사라지고, 삭제됨 필터에서만 보인다
    assert cid not in _ids(admin.get("/api/candidates", params={"page_size": 200}))
    assert cid not in _ids(admin.get("/api/candidates", params={"status": "REJECTED", "page_size": 200}))
    assert cid in _ids(admin.get("/api/candidates", params={"discarded": "true", "page_size": 200}))
    # 상세 조회는 보존(물리 삭제 아님)
    assert admin.get(f"/api/candidates/{cid}").status_code == 200
    # 다시 삭제 불가(이미 최종 상태)
    assert admin.post(f"/api/candidates/{cid}/discard", json={}).status_code == 409


def test_staff_cannot_discard(admin, staff_a):
    cid = _make(_session(admin), [str(uuid.uuid4())])
    assert staff_a.post(f"/api/candidates/{cid}/discard", json={}).status_code in (401, 403)
    assert staff_a.post("/api/candidates/discard", json={"candidate_ids": [cid]}).status_code in (401, 403)
    with SessionLocal() as db:
        assert db.get(RecordCandidate, uuid.UUID(cid)).status != "REJECTED"


def test_approved_cannot_be_discarded(admin):
    cid = _make(_session(admin), [str(uuid.uuid4())], status="APPROVED")
    r = admin.post(f"/api/candidates/{cid}/discard", json={})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "NOT_DISCARDABLE"
    r = admin.post("/api/candidates/discard", json={"candidate_ids": [cid]})
    assert r.status_code == 200 and r.json()["discarded"] == [] and r.json()["skipped"][0]["code"] == "NOT_DISCARDABLE"
    with SessionLocal() as db:
        assert db.get(RecordCandidate, uuid.UUID(cid)).status == "APPROVED"


def test_duplicates_and_bulk_discard(admin):
    sid, mid = _session(admin), str(uuid.uuid4())
    a, b, c = (_make(sid, [mid]) for _ in range(3))  # 같은 세션·같은 원본 메시지·같은 유형 → 중복 3건
    other = _make(sid, [str(uuid.uuid4())])
    d = admin.get("/api/candidates/duplicates").json()
    assert {a, b} <= set(d["candidate_ids"]) and c in d["keep_ids"]  # 최신 1건만 남김
    assert c not in d["candidate_ids"] and other not in d["candidate_ids"]
    r = admin.post("/api/candidates/discard", json={"candidate_ids": [a, b, a, "not-a-uuid"], "reason": "중복 삭제"})
    assert r.status_code == 200, r.text
    assert set(r.json()["discarded"]) == {a, b}
    assert [s["code"] for s in r.json()["skipped"]] == ["NOT_FOUND"]
    listed = _ids(admin.get("/api/candidates", params={"page_size": 200}))
    assert a not in listed and b not in listed and c in listed
    with SessionLocal() as db:
        n = len(db.scalars(select(AuditLog).where(AuditLog.action == "candidate.discard", AuditLog.target_id.in_([a, b]))).all())
        assert n == 2
    # 품질 평가: 삭제된 후보의 검증 사례는 기본 목록에서 빠지고 삭제됨 필터에서만 보인다(사례는 보존)
    with SessionLocal() as db:
        case_a = str(db.scalar(select(ValidationCase.case_id).where(ValidationCase.candidate_id == uuid.UUID(a))))
        case_c = str(db.scalar(select(ValidationCase.case_id).where(ValidationCase.candidate_id == uuid.UUID(c))))
    q = lambda **p: {x["case_id"] for x in admin.get("/api/quality/cases", params={"page_size": 200, "case_type": "CANDIDATE", **p}).json()["items"]}  # noqa: E731
    assert case_a not in q() and case_c in q()
    assert case_a in q(discarded="true") and case_c not in q(discarded="true")
