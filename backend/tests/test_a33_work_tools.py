"""A33 AI 업무 쓰기 도구: 초안/제안 도구는 정본·업무 테이블을 바꾸지 않는다(R1 이후 direct 에이전트 + Mock Gemini, 격리 PG 합성 데이터)."""
import uuid

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Device, MasterChangeRequest, RecordCandidate, User, ChatSession
from tests.test_h01_s014 import scenario  # noqa: F401
from tests.direct_mock import call, install as _install, run as _run, text, tool_status


def _done(*_):
    return text("처리했습니다.")


def install(monkeypatch, d, step):
    return _install(monkeypatch, _email(d), lambda n, last: step(last, n))


def run(staff, msg="요청"):
    _, r, b = _run(staff, msg)
    r["_blocks"] = b
    return None, r


def block(r):
    return r["_blocks"]


def _drafts(staff_email):
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == staff_email))
        return list(db.scalars(select(MasterChangeRequest).where(MasterChangeRequest.requested_by == u.user_id)))


def _email(d):
    return f"h01-staff-{d['suffix']}@demo.local"


def test_replace_device_creates_two_drafts_without_touching_master(scenario, monkeypatch):  # noqa: F811
    d, staff, _ = scenario
    install(monkeypatch, d, lambda c, n: call("draft_master_change", {"operation": "REPLACE_DEVICE", "device_id": d["old"],
                                                                    "new_model": "AU480", "reason": "합성 교체 보고"}) if n == 1 else _done(c))
    _, r = run(staff, "기준 병원 3100 장비를 AU480으로 교체했어")
    assert r["status"] == "COMPLETED", r
    rows = _drafts(_email(d))
    assert len(rows) == 2 and {x.kind for x in rows} == {"UPDATE", "CREATE"} and all(x.status == "DRAFT" for x in rows)
    upd = next(x for x in rows if x.kind == "UPDATE")
    assert upd.changes["status"]["new"] == "DISPOSED" and str(upd.target_id) == d["old"]
    new = next(x for x in rows if x.kind == "CREATE")
    assert new.changes["model"]["new"] == "AU480" and new.changes["serial_no"]["new"] is None
    with SessionLocal() as db:
        dev = db.get(Device, uuid.UUID(d["old"]))
        assert dev.model == "3100" and dev.status == "ACTIVE"  # 정본 무변경
    assert sorted(block(r)["master_change_ids"]) == sorted(str(x.request_id) for x in rows)


def test_update_serial_draft_records_old_value(scenario, monkeypatch):  # noqa: F811
    d, staff, _ = scenario
    install(monkeypatch, d, lambda c, n: call("draft_master_change", {"operation": "UPDATE_DEVICE", "device_id": d["old"],
                                                                    "changes": {"serial_no": "SYN-NEW-1"}, "reason": "명판 확인"}) if n == 1 else _done(c))
    _, r = run(staff, "기준 병원 3100 시리얼 잘못됐어 실제는 SYN-NEW-1이야")
    assert r["status"] == "COMPLETED", r
    (req,) = _drafts(_email(d))
    assert req.changes["serial_no"]["new"] == "SYN-NEW-1" and req.changes["serial_no"].get("old", "x") != "SYN-NEW-1"
    with SessionLocal() as db:
        assert db.get(Device, uuid.UUID(d["old"])).serial_no != "SYN-NEW-1"


def test_forbidden_device_and_invalid_field_create_nothing(scenario, monkeypatch):  # noqa: F811
    d, staff, _ = scenario
    with SessionLocal() as db:
        forbidden_dev = db.scalar(select(Device.device_id).where(Device.customer_id == uuid.UUID(d["forbidden"])))
    install(monkeypatch, d, lambda c, n: call("draft_master_change", {"operation": "UPDATE_DEVICE", "device_id": str(forbidden_dev),
                                                                    "changes": {"serial_no": "X"}, "reason": "권한 밖"}) if n == 1 else _done(c))
    _, r = run(staff)
    assert tool_status(block(r), "draft_master_change") == ["DENIED"], block(r)  # 권한 밖 장비: 도구가 거부, 초안 없음
    assert not _drafts(_email(d))
    install(monkeypatch, d, lambda c, n: call("draft_master_change", {"operation": "UPDATE_DEVICE", "device_id": d["old"],
                                                                    "changes": {"org_id": "X"}, "reason": "잘못된 항목"}) if n == 1 else _done(c))
    _, r = run(staff)
    assert not _drafts(_email(d))


def test_registration_proposal_does_not_register(scenario, monkeypatch):  # noqa: F811
    d, staff, _ = scenario
    sid = staff.post("/api/sessions", json={}).json()["session_id"]
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == _email(d)))
        dev = db.get(Device, uuid.UUID(d["old"]))
        c = RecordCandidate(org_id=u.org_id, lineage_id=uuid.uuid4(), source_type="CHAT", record_type="CAL", status="VERIFIED",
                            schema_version="t", extractor_version="t", customer_id=dev.customer_id, device_id=dev.device_id,
                            session_id=uuid.UUID(sid), created_by=u.user_id)
        db.add(c); db.commit(); cid = str(c.candidate_id)
    install(monkeypatch, d, lambda c, n: call("propose_record_registration", {"candidate_id": cid}) if n == 1 else _done(c))
    _, r = run(staff, "방금 올린 Cal 결과 DB에 등록해줘")
    assert r["status"] == "COMPLETED", r
    prop = block(r)["registration_proposals"][0]
    assert prop["candidate_id"] == cid and prop["eligible"] is True
    with SessionLocal() as db:
        assert db.get(RecordCandidate, uuid.UUID(cid)).status == "VERIFIED"  # 등록은 직원 버튼으로만
