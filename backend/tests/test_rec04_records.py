"""REC-04(AF-06·AF-14·AF-21) 업무 데이터·CBR — 격리 PG18 합성 데이터, 외부 호출 없음(Gemini 모의)."""
import uuid
from datetime import timedelta

from sqlalchemy import func, select

from app.config import get_settings
from app.db import SessionLocal
from app.harness import memory_tools as mt, practical, tools
from app.models import (CaseAction, Customer, Device, FailureCase, MasterChangeRequest, MemoryVersion, Message, RecordRegistration,
                        ServiceReport, User)
from tests import direct_mock as dm
from tests.conftest import client_for
from tests.test_h01_s014 import scenario  # noqa: F401
from tests.test_sr_dup_repro import _values, approve, extract, make_doc, org  # noqa: F401


# ---------------------------------------------------------------- AF-06 검수 대기 직접 등록 자료 = 참고 검색, 통계 제외
def _direct_report(d, staff, symptom, days_ago=1):
    from app import candidates
    from app.models import ChatSession
    sid = staff.post("/api/sessions", json={}).json()["session_id"]
    with SessionLocal() as db:
        s = db.get(ChatSession, uuid.UUID(sid))
        cust = db.get(Customer, uuid.UUID(d["ref"])); dev = db.get(Device, uuid.UUID(d["old"]))
        v = {"visit_date": (practical.today() - timedelta(days=days_ago)).isoformat(), "hospital": cust.canonical_name, "model": dev.model,
             "serial": dev.serial_no, "symptom": symptom, "action": "합성 점검 완료", "outcome": "합성 정상 보고"}
        msg = Message(session_id=s.session_id, seq=1, role="user", content="\n".join(k + ": " + x for k, x in v.items()))
        db.add(msg); db.flush()
        fields = {k: {"raw": x, "normalized": x, "source_ref": str(msg.message_id), "source_text": k + ": " + x} for k, x in v.items()}
        ident = {"customer": {"status": "OK", "customer_id": str(cust.customer_id)}, "device": {"status": "OK", "device_id": str(dev.device_id)}}
        c = candidates.create_from_chat(db, org_id=s.org_id, session_id=s.session_id, user_id=s.user_id, fields=fields,
                                        message_ids=[str(msg.message_id)], customer_id=cust.customer_id, device_id=dev.device_id, ident=ident)
        cid = str(c.candidate_id); db.commit()
    r = staff.post("/api/direct-records", json={"candidate_id": cid, "expected_version": 1, "session_id": sid})
    assert r.status_code == 200, r.text
    return r.json()


def test_af06_pending_direct_report_is_reference_not_confirmed(scenario):
    d, staff, admin = scenario
    a = _direct_report(d, staff, "합성 참고용 오류")
    b = _direct_report(d, staff, "합성 이상 판정 오류", days_ago=3)
    with SessionLocal() as db:
        db.get(RecordRegistration, uuid.UUID(b["candidate_id"])).review_status = "REVIEW_REQUIRED"   # 독립 검수 이상 판정
        db.commit()
        u = db.get(User, uuid.UUID(a["registered_by"]))
        ctx = tools.ToolContext(db, u, {uuid.UUID(d["ref"])}, "synthetic")
        r = tools.search_service_history(ctx, tools.ServiceHistoryIn(customer_id=uuid.UUID(d["ref"])))
        assert r["total_count"] == 0 and r["records"] == [] and r["status"] == "PENDING_ONLY"      # 확정 건수·통계에는 없음
        pend = r["pending_reference"]
        assert [p["symptom"] for p in pend] == ["합성 참고용 오류"] and "확정 근거 아님" in pend[0]["evidence_status"]   # 이상 판정 제외
        assert not list(db.scalars(select(FailureCase).where(FailureCase.device_id == uuid.UUID(d["old"]))))   # CBR 사례·해결률 미반영
    assert staff.get("/api/reports", params={"customer_id": d["ref"]}).json()["total_count"] == 0


# ---------------------------------------------------------------- AF-14 정본 개정 → CBR 재생성·공용 기억 새 버전(이전 보존)
def test_af14_revision_rebuilds_cbr_and_versions_shared_memory(org):
    o, admin = org, org["login"]()
    v = _values(org, action="합성 실링 교체")
    doc = make_doc(o, {**v, "action_note": "합성 펌프 교체"})
    c1, _, _ = extract(o, doc, v)
    rid = approve(admin, c1).json()["report_id"]
    c2, _, _ = extract(o, doc, {**v, "action": "합성 펌프 교체"})
    assert approve(admin, c2).status_code == 200
    with SessionLocal() as db:
        acts = [a.action_raw for a in db.scalars(select(CaseAction).where(CaseAction.report_id == uuid.UUID(rid)))]
        assert acts and all("펌프" in x for x in acts) and not any("실링" in x for x in acts)   # CBR 조치 값 = 개정본
        mv = db.scalars(select(MemoryVersion).where(MemoryVersion.subject_type == "SERVICE_REPORT", MemoryVersion.subject_id == uuid.UUID(rid))
                        .order_by(MemoryVersion.version)).all()
        assert [m.version for m in mv] == [1, 2] and "실링" in mv[0].summary and "펌프" in mv[1].summary   # 이전 버전 보존
        u = db.get(User, o["admin_id"])
        ctx = tools.ToolContext(db=db, user=u, allowed={o["customer_id"]}, trace_id="t")
        got = mt.search_shared_knowledge(ctx, mt.SearchSharedKnowledgeIn(query=o["hospital"]))
        sums = [x["summary"] for x in got["records"]]
        assert any("펌프" in s for s in sums) and not any("실링 교체 결과" in s or ("실링" in s and "펌프" not in s) for s in sums)   # 최신만


def test_af14_qc_cal_values_not_auto_changed_only_marked():
    assert tools._revised_note(1) == {} and tools._revised_note(None) == {}
    n = tools._revised_note(3)
    assert n["report_revised"] and n["report_revision"] == 3 and "자동 변경되지 않았" in n["revision_note"]


# ---------------------------------------------------------------- AF-21 소실 시험 복구
def test_af21_attachment_analysis_resumes_original_request(monkeypatch):
    """A33-ATT-02: 첨부 후 거래처 선택 차례에 원래 분석 요청·첨부 표지가 모델 입력에 이어진다."""
    from app.harness import direct_agent
    from app.models import Agent, ChatSession
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        ag = db.scalar(select(Agent).where(Agent.user_id == u.user_id))
        s = ChatSession(agent_id=ag.agent_id, user_id=u.user_id, org_id=u.org_id, title="합성 첨부")
        db.add(s); db.flush()
        doc = str(uuid.uuid4())
        db.add_all([Message(session_id=s.session_id, seq=1, role="user", content="이 점검표 분석해서 등록해줘"),
                    Message(session_id=s.session_id, seq=2, role="user", content="합성.pdf",
                            content_blocks={"kind": "attachment", "filename": "합성점검표.pdf", "document_id": doc}),
                    Message(session_id=s.session_id, seq=3, role="assistant", content="같은 이름 거래처가 2곳입니다. 어느 곳인가요?")])
        um = Message(session_id=s.session_id, seq=4, role="user", content="시약 거래처")
        db.add(um); db.flush()
        h = direct_agent.history(db, s, um, 0)
        joined = " ".join(x["content"] for x in h)
        assert "분석해서 등록해줘" in joined and doc in joined and "합성점검표.pdf" in joined and "어느 곳인가요" in joined
        db.rollback()


def test_af21_lookup_error_distinct_from_no_result(monkeypatch):
    """조회 오류(권한 거부)와 결과 없음은 업무 상태가 다르다."""
    c = client_for("staff.b@demo.local")
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.b@demo.local"))
        from app.security import allowed_customer_ids
        allowed = allowed_customer_ids(db, u)
        foreign = db.scalar(select(Customer.customer_id).where(Customer.org_id == u.org_id, Customer.customer_id.not_in(allowed)).limit(1))
    assert foreign, "seed: staff.b 범위 밖 거래처 필요"
    dm.install(monkeypatch, "staff.b@demo.local", lambda n, last: dm.call("list_devices", {"customer_id": str(foreign)}) if n == 1 else dm.text("조회할 수 없습니다."))
    _, _, b1 = dm.run(c, "그 거래처 장비 목록 알려줘")
    assert dm.tool_status(b1, "list_devices") == ["DENIED"] and b1["task_status"]["state"] == "FAILED"
    dm.install(monkeypatch, "staff.b@demo.local", lambda n, last: dm.call("search_devices_org", {"models": ["없는합성모델" + uuid.uuid4().hex[:4]]})
               if n == 1 else dm.text("해당 장비 병원이 없습니다."))
    _, _, b2 = dm.run(c, "없는 모델 쓰는 병원 알려줘")
    assert b2["task_status"]["state"] in ("NO_RESULTS", "NEEDS_CONFIRMATION") and b2["task_status"]["state"] != "FAILED"


def test_af21_master_change_stale_and_permission():
    """Master 정정: 요청 뒤 정본이 바뀌면 승인 STALE(409), 관리자 아닌 승인 403, 권한 밖 거래처 초안 거부.
    시험 전용 합성 거래처·장비만 쓰고 끝에 요청을 반려해 다른 시험 데이터에 영향을 남기지 않는다."""
    from app.harness import work_tools as wt
    from app.security import allowed_customer_ids
    with SessionLocal() as db:
        b = db.scalar(select(User).where(User.email == "staff.b@demo.local"))
        outside = db.scalar(select(Device).where(Device.org_id == b.org_id, Device.customer_id.not_in(allowed_customer_ids(db, b))).limit(1))
        ctx_b = tools.ToolContext(db=db, user=b, allowed=allowed_customer_ids(db, b), trace_id="t")
        assert wt.draft_master_change(ctx_b, wt.DraftMasterChangeIn(operation="UPDATE_DEVICE", device_id=outside.device_id,
                                                                    changes={"serial_no": "SYN-X"}, reason="합성 정정"))["status"] == "DENIED"
        adm = db.scalar(select(User).where(User.email == "admin@demo.local"))
        cust = Customer(org_id=adm.org_id, canonical_name="합성정정시험" + uuid.uuid4().hex[:5]); db.add(cust); db.flush()
        orig = "SYN-MC-" + uuid.uuid4().hex[:6].upper()
        dev = Device(org_id=adm.org_id, customer_id=cust.customer_id, model="합성정정모델", serial_no=orig, status="ACTIVE", attributes={})
        db.add(dev); db.flush()
        ctx = tools.ToolContext(db=db, user=adm, allowed=allowed_customer_ids(db, adm) | {cust.customer_id}, trace_id="t")
        r = wt.draft_master_change(ctx, wt.DraftMasterChangeIn(operation="UPDATE_DEVICE", device_id=dev.device_id,
                                                               changes={"serial_no": orig + "-FIX"}, reason="합성 정정"))
        rid = r["records"][0]["request_id"]
        assert wt.submit_master_change(ctx, wt.SubmitMasterChangeIn(request_id=rid))["status"] == "OK"
        dev_id = dev.device_id
        db.commit()
    assert client_for("staff.b@demo.local").post(f"/api/master-changes/{rid}/approve", json={}).status_code == 403
    with SessionLocal() as db:   # 다른 경로로 정본이 먼저 바뀜
        db.get(Device, dev_id).serial_no = orig + "-CHANGED"
        db.commit()
    admin = client_for("admin@demo.local")
    assert admin.post(f"/api/master-changes/{rid}/approve", json={}).status_code == 409   # STALE
    with SessionLocal() as db:
        assert db.get(Device, dev_id).serial_no == orig + "-CHANGED" and db.get(MasterChangeRequest, uuid.UUID(rid)).status == "PROPOSED"
    assert admin.post(f"/api/master-changes/{rid}/reject", json={"note": "합성 시험 정리"}).status_code == 200
