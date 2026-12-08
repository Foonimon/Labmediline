"""Owner 2026-12-08 운영 보고: AI 대화 업무 기록(직원 수정 포함) → 기본 검증 통과 → 'DB 직접 등록' 실패 재현·회귀.
합성 데이터만. 실제 외부 모델 호출 없음(업무 기록은 AI 추출과 같은 형태로 직접 기록)."""
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.harness import practical, work_records as wr
from app.models import ChatSession, Customer, Device, Message, ServiceReport
from tests.test_h01_s014 import scenario  # noqa: F401


def _ai_record(sid, d, values, device_identified=True):
    """AI 대화 추출(update_work_record 와 같은 형태: CONFIRMED + 근거 메시지)로 업무 기록을 만든다."""
    with SessionLocal() as db:
        s = db.get(ChatSession, uuid.UUID(sid))
        cust = db.get(Customer, uuid.UUID(d["ref"])); dev = db.get(Device, uuid.UUID(d["old"]))
        msg = Message(session_id=s.session_id, seq=1, role="user", content="\n".join(f"{k}: {v}" for k, v in values.items()))
        db.add(msg); db.flush()
        rec = wr._open_record(db, s)
        data = wr.WorkRecordData.model_validate(rec.data).model_dump()
        vals = {"customer": cust.canonical_name, "device_model": dev.model, **values}
        for k, v in vals.items():
            data[k] = wr.FieldValue(value=v, status="CONFIRMED", source_message_ids=[str(msg.message_id)], note="AI 대화 추출").model_dump()
        data["customer_id"] = str(cust.customer_id)
        if device_identified:
            data["device_id"] = str(dev.device_id)
        data["outcome_verification"] = "STAFF_REPORTED"
        data["raw_message_ids"] = [str(msg.message_id)]
        rec.data = data
        rec.version += 1
        ver = rec.version
        db.commit()
        return ver


def _flow(staff, d, values, edits=None, device_identified=True):
    sid = staff.post("/api/sessions", json={}).json()["session_id"]
    ver = _ai_record(sid, d, values, device_identified)
    if edits:
        r = staff.patch(f"/api/sessions/{sid}/work-record", json={"edits": edits, "expected_version": ver})
        assert r.status_code == 200, r.text
    r = staff.post(f"/api/sessions/{sid}/work-record/submit")
    assert r.status_code == 200, r.text
    items = staff.get("/api/direct-records/eligible", params={"session_id": sid}).json()["items"]
    c = [x for x in items if x["record_type"] == "SERVICE_REPORT"][-1]
    return sid, c


def _register(staff, sid, c):
    return staff.post("/api/direct-records", json={"candidate_id": c["candidate_id"], "expected_version": c["version"], "session_id": sid})


def _base(d):
    day = practical.today() - timedelta(days=1)
    with SessionLocal() as db:
        sn = db.get(Device, uuid.UUID(d["old"])).serial_no
    return day, {"serial_no": sn, "symptom": "합성 장비 오류 표시", "action": "합성 점검 후 부품 세척\n재측정 정상 확인",
                 "outcome": "합성 정상 보고", "staff": "합성 담당자", "occurred_at": day.isoformat()}


@pytest.mark.parametrize("variant", ["iso_date", "dot_date", "datetime", "staff_edit_date_follow", "multiline_edit", "serial_nohyphen"])
def test_chat_sr_direct_register_variants(scenario, variant):
    d, staff, admin = scenario
    day, v = _base(d)
    edits = None
    if variant == "dot_date":
        v["occurred_at"] = day.strftime("%Y.%m.%d")
    elif variant == "datetime":
        v["occurred_at"] = day.isoformat() + " 14:30"
    elif variant == "staff_edit_date_follow":
        edits = {"occurred_at": day.strftime("%Y.%m.%d"), "follow_up": "다음 주 재방문 예정"}
    elif variant == "multiline_edit":
        edits = {"action": "1. 합성 튜브 교체\n\n2.  합성 세척   진행\n3. 재측정"}
    elif variant == "serial_nohyphen":
        v["serial_no"] = v["serial_no"].replace("-", "")
    sid, c = _flow(staff, d, v, edits)
    assert c["status"] == "VERIFIED", c
    r = _register(staff, sid, c)
    assert r.status_code == 200, (variant, r.text)
    with SessionLocal() as db:
        rep = db.get(ServiceReport, uuid.UUID(r.json()["report_id"]))
        assert rep.occurred_at == day
        if variant == "multiline_edit":
            assert rep.action == "1. 합성 튜브 교체\n2. 합성 세척 진행\n3. 재측정"
        if variant == "staff_edit_date_follow":
            assert rep.follow_up == "다음 주 재방문 예정"


def test_legacy_candidate_with_dotted_date_registers(scenario):
    """이미 운영에 쌓인 후보(정리 값=원문 '2026.12.08')도 재제출 없이 등록된다 — 같은 날짜면 일치로 본다."""
    from app import candidates
    d, staff, admin = scenario
    day, v = _base(d)
    sid = staff.post("/api/sessions", json={}).json()["session_id"]
    with SessionLocal() as db:
        s = db.get(ChatSession, uuid.UUID(sid))
        cust = db.get(Customer, uuid.UUID(d["ref"])); dev = db.get(Device, uuid.UUID(d["old"]))
        vals = {"visit_date": day.strftime("%Y.%m.%d"), "hospital": cust.canonical_name, "model": dev.model, "serial": dev.serial_no,
                "symptom": "합성 오류", "action": "합성 점검", "outcome": "합성 정상"}
        msg = Message(session_id=s.session_id, seq=1, role="user", content="\n".join(k + ": " + x for k, x in vals.items()))
        db.add(msg); db.flush()
        fields = {k: {"raw": x, "normalized": x, "source_ref": str(msg.message_id), "source_text": k + ": " + x} for k, x in vals.items()}
        ident = {"customer": {"status": "OK", "customer_id": str(cust.customer_id)}, "device": {"status": "OK", "device_id": str(dev.device_id)}}
        c = candidates.create_from_chat(db, org_id=s.org_id, session_id=s.session_id, user_id=s.user_id, fields=fields,
                                        message_ids=[str(msg.message_id)], customer_id=cust.customer_id, device_id=dev.device_id, ident=ident)
        assert c.status == "VERIFIED"
        cid = str(c.candidate_id); db.commit()
    r = _register(staff, sid, {"candidate_id": cid, "version": 1})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        assert db.get(ServiceReport, uuid.UUID(r.json()["report_id"])).occurred_at == day


def test_unparseable_date_blocked_before_register(scenario):
    """해석할 수 없는 발생 일시는 검증 단계에서 '방문일 해석 불가'(EXT-02)로 보완 필요 — 등록 버튼까지 가지 않는다."""
    d, staff, admin = scenario
    day, v = _base(d)
    sid, c = _flow(staff, d, v, {"occurred_at": "어제 오후"})
    assert c["status"] == "NEEDS_INPUT"
    from app.models import FailureItem, ValidationCase
    with SessionLocal() as db:
        codes = db.scalars(select(FailureItem.code).join(ValidationCase, ValidationCase.case_id == FailureItem.case_id)
                           .where(ValidationCase.candidate_id == uuid.UUID(c["candidate_id"]))).all()
    assert "EXT-02" in codes, codes


def test_real_serial_mismatch_still_blocked_with_specific_reason(scenario):
    d, staff, admin = scenario
    day, v = _base(d)
    v["serial_no"] = "SYN-OTHER-999"
    sid, c = _flow(staff, d, v)
    assert c["status"] == "VERIFIED", c  # 세션 맥락으로 장비가 식별된 상태 — 등록 직전 S/N 대조가 마지막 방어선
    r = _register(staff, sid, c)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "DEVICE_SOURCE_MISMATCH"
    assert "S/N 불일치" in r.json()["detail"]["message"]


def test_manual_edit_own_confirms_but_others_unverified_blocked(scenario):
    """본인 대화 후보에서 본인이 고친 값은 직원 확인으로 인정, 관리자 미확인 수정 값은 계속 차단(필드명 표시)."""
    from app import candidates
    from app.models import FailureItem, RecordCandidate, User
    d, staff, admin = scenario
    day, v = _base(d)
    sid, c = _flow(staff, d, v)
    assert c["status"] == "VERIFIED"
    with SessionLocal() as db:
        cand = db.get(RecordCandidate, uuid.UUID(c["candidate_id"]))
        me = db.get(User, db.get(ChatSession, uuid.UUID(sid)).user_id)
        # 원문(확인 메시지)에 있는 표현으로 고친 값 → 검증 SRC 통과, origin=MANUAL·manual_verified=False
        new = candidates.revise(db, cand, user=me, field_edits={"outcome": {"value": "합성 정상"}}, row_edits=[], reason="직원 정정")
        assert new.status == "VERIFIED", new.status
        nid, nver = str(new.candidate_id), new.version
        db.commit()
    r = _register(staff, sid, {"candidate_id": nid, "version": nver})
    assert r.status_code == 200, r.text

    v["occurred_at"] = (day - timedelta(days=1)).isoformat()  # 앞 등록과 중복(DUP-01) 피함
    sid2, c2 = _flow(staff, d, v)
    with SessionLocal() as db:
        cand = db.get(RecordCandidate, uuid.UUID(c2["candidate_id"]))
        me = db.get(User, db.get(ChatSession, uuid.UUID(sid2)).user_id)
        adm = db.scalar(select(User).where(User.org_id == me.org_id, User.role == "ADMIN"))
        v2 = candidates.revise(db, cand, user=adm, field_edits={"outcome": {"value": "합성 정상"}}, row_edits=[], reason="관리자 정정(원본 확인 없음)")
        v3 = candidates.revise(db, v2, user=me, field_edits={"symptom": {"value": "합성 장비 오류"}}, row_edits=[], reason="직원 정정")
        db.flush()
        assert v3.status == "VERIFIED", (v2.status, [(x.code, x.target) for x in db.scalars(select(FailureItem).where(FailureItem.case_id == candidates.latest_case(db, v3).case_id))])
        nid, nver = str(v3.candidate_id), v3.version
        db.commit()
    r = _register(staff, sid2, {"candidate_id": nid, "version": nver})
    assert r.status_code == 409, r.text
    det = r.json()["detail"]
    assert det["code"] == "SOURCE_VALUE_NOT_CONFIRMED" and "결과" in det["message"], det
