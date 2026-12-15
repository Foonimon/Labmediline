"""Owner 2026-12-11: ① 한 건으로 뭉친 채팅 등록 SR 을 Hermes 가 원문 판독 후 분리(split_report) ② 대리점 거래처 '대리점명(병원명)' 형식. 합성 데이터."""
import uuid

import pytest
from sqlalchemy import select

from app import candidates as svc
from app import hermes_tools as ht
from app import master_changes as mc
from app.db import SessionLocal
from app.models import AuditLog, Message, ServiceReport, User
from tests.test_h01_s014 import scenario  # noqa: F401
from tests.test_hermes_owner_actions import _call  # noqa: F401
from tests.test_hermes_bridge import cfg  # noqa: F401
from tests.test_rec04_records import _direct_report


def test_split_report_reads_source_and_splits(scenario):
    d, staff, admin = scenario
    a = _direct_report(d, staff, "합성 CRP 참고치 초과, 합성 CRE 저농도 보정 필요")
    rid = a["report_id"]
    with SessionLocal() as db:
        rep = db.get(ServiceReport, uuid.UUID(rid))
        db.add(Message(session_id=rep.source_session_id, seq=2, role="user", content="합성 CRP건이랑 CRE건 서비스리포트 따로 작성해줘"))
        db.commit()
        owner = db.scalar(select(User).where(User.org_id == rep.org_id, User.role == "ADMIN"))
        code = f"SR-{rep.report_no:04d}"
        scan = ht.find_merged_reports(db, rep.org_id, owner, ht.MergeScanIn(days=30))
        assert code in [x["code"] for x in scan["candidates"]]                      # 분리 요청 대화가 있는 리포트를 후보로
        src = ht.read_report_source(db, rep.org_id, owner, ht.ReportSourceIn(report=code))
        assert src["report"]["code"] == code and any("따로" in m["content"] for m in src["messages"])
        db.commit()
        with pytest.raises(svc.CandidateError):
            svc.split_report(db, rep.report_id, user=owner, parts=[{"symptom": "하나만"}], reason="합성")   # 2건 미만 거부
        out = svc.split_report(db, rep.report_id, user=owner, reason="직원 요청 건별 분리(합성)", parts=[
            {"symptom": "합성 CRP 참고치 초과", "action": "합성 CRP 시약 교체"},
            {"symptom": "합성 CRE 저농도 보정 필요", "action": "합성 CRE Offset 조정"}])
        db.commit()
        assert out["original"] == code and len(out["created"]) == 1
        rep = db.get(ServiceReport, uuid.UUID(rid), populate_existing=True)
        new_no = int(out["created"][0].split("-")[1])
        new = db.scalar(select(ServiceReport).where(ServiceReport.report_no == new_no))
        assert rep.symptom == "합성 CRP 참고치 초과" and rep.revision == out["revision"]
        assert new.symptom == "합성 CRE 저농도 보정 필요" and new.customer_id == rep.customer_id and new.occurred_at == rep.occurred_at
        assert new.source_session_id == rep.source_session_id and new.outcome_verification == "STAFF_REPORTED"
        aud = db.scalar(select(AuditLog).where(AuditLog.action == "report.split", AuditLog.target_id == rid))
        assert "합성 CRP 참고치 초과, 합성 CRE 저농도 보정 필요" == aud.detail["before"]["symptom"]   # 분리 전 값 보존
        with pytest.raises(svc.CandidateError) as e:
            svc.split_report(db, rep.report_id, user=owner, reason="재시도", parts=[{"symptom": "a"}, {"symptom": "b"}])
        assert e.value.code == "ALREADY_SPLIT"


def test_split_report_owner_action_registered(cfg):
    from app.hermes_owner_actions import ACTIONS, describe
    assert "split_report" in ACTIONS and "split_report" in describe()["tools"]
    assert "report_split" in ht.GROUPS and set(ht.GROUPS["report_split"]["tools"]) == {"find_merged_reports", "read_report_source"}


def test_dealer_name_format():
    assert mc.dealer_name_error("에이엔바이오") and "대리점명(병원명)" in mc.dealer_name_error("에이엔 바이오")
    assert mc.dealer_name_error("지티바이오 합성병원")
    assert mc.dealer_name_error("에이엔바이오(합성병원)") is None and mc.dealer_name_error("지티바이오 (합성내과)") is None
    assert mc.dealer_name_error("합성병원") is None
    assert mc.dealer_parts("지티바이오(합성내과)") == ("지티바이오", "합성내과")


def test_dealer_customer_create_via_change_request(scenario):
    d, staff, admin = scenario
    bad = admin.post("/api/master-changes", json={"kind": "CREATE", "target_type": "CUSTOMER", "changes": {"canonical_name": "에이엔바이오"}})
    rid = bad.json()["request_id"]
    sub = admin.post(f"/api/master-changes/{rid}/submit", json={"confirm_new": True})
    assert sub.status_code == 422 and "대리점명(병원명)" in sub.text
    name = f"에이엔바이오(합성{uuid.uuid4().hex[:5]}병원)"
    ok = admin.post("/api/master-changes", json={"kind": "CREATE", "target_type": "CUSTOMER", "changes": {"canonical_name": name}}).json()
    r = admin.post(f"/api/master-changes/{ok['request_id']}/submit", json={"confirm_new": True})
    assert r.status_code == 200, r.text
    if r.json()["status"] != "APPLIED":
        assert admin.post(f"/api/master-changes/{ok['request_id']}/apply-now", json={}).status_code == 200
    with SessionLocal() as db:
        from app.identify import resolve_customer
        from app.models import Customer
        cust = db.scalar(select(Customer).where(Customer.canonical_name == name))
        assert cust is not None
        rc = resolve_customer(db, cust.org_id, mc.dealer_parts(name)[1])
        assert rc["status"] == "OK" and rc["customer_id"] == str(cust.customer_id)      # 병원명만으로도 찾힘(별칭)


def test_hermes_force_approve_sr_action(cfg):
    """Owner 2026-12-14: '검수 대기 문서들 헤르메스가 일괄 처리' — Owner 지시 중에만 강제 승인, 거래처 없는 건은 사유와 함께 건너뜀."""
    from tests.conftest import client_for
    from tests.test_hermes_owner_actions import _running_instruct
    from tests.test_sr_force_approve import _import, _pick
    from tests.test_sr_transcript import slide
    admin = client_for("admin@demo.local")
    d, c, _ = _pick()
    res = _import(admin, [slide({"hospital": f"[{c.canonical_name} 추정]", "repair": "합성 조치", "date": "2026년 1월 9일"}),
                          slide({"hospital": "[판독불명]", "repair": "합성 조치", "date": "2026년 1월 9일"})])
    err, msg = _call(cfg, "force_approve_sr", {"document_id": res["document_id"]})
    assert err and "스스로 실행 불가" in msg                                   # Owner 지시 처리 중이 아니면 거부
    jid = _running_instruct()
    try:
        err, out = _call(cfg, "force_approve_sr", {"document_id": res["document_id"], "reason": "합성 일괄"})
        assert not err and out["approved"] == 1 and [x["code"] for x in out["skipped"]] == ["NO_CUSTOMER"], out
        # Hermes 가 값을 고쳐 넣고(revise_candidate, 방문일 '26.01.09' 형식 포함) 다시 강제 승인
        skipped = out["skipped"][0]["candidate_id"]
        err, rv = _call(cfg, "revise_candidate", {"candidate_id": skipped, "customer_id": str(c.customer_id),
                                                  "fields": {"visit_date": "26.01.09"}, "reason": "합성 원문 대조"})
        assert not err and rv.get("candidate_id") and rv["candidate_id"] != skipped, rv
        err, out2 = _call(cfg, "force_approve_sr", {"candidate_ids": [rv["candidate_id"]], "reason": "합성 재승인"})
        assert not err and out2["approved"] == 1, out2
    finally:
        from app.models import WorkJob
        with SessionLocal() as db:
            db.get(WorkJob, jid).status = "SUCCEEDED"; db.commit()


def test_hermes_site_api_owner_only_and_blocks(cfg):
    """Owner 2026-12-14: Owner 지시 중에는 화면과 같은 사이트 API 를 Owner 로 실행, 스스로는 불가, 계정·권한·Hermes 제어 경로는 막힘."""
    from tests.test_hermes_owner_actions import _running_instruct
    err, msg = _call(cfg, "site_api", {"method": "GET", "path": "/api/admin/sr/customer-suggestions"})
    assert err and "스스로 실행 불가" in msg
    jid = _running_instruct()
    try:
        err, out = _call(cfg, "site_api", {"method": "GET", "path": "/api/admin/sr/customer-suggestions"})
        assert not err and out["status"] == 200 and "items" in out["json"], out
        err, out = _call(cfg, "site_api", {"method": "GET", "path": "/api/reports?page_size=1"})   # 경로에 조회 조건
        assert not err and out["status"] == 200, out
        for p in ("/api/auth/password", "/api/admin/hermes/kill", "/api/admin/hermes/instruct", "/api/hermes/mcp"):   # 안전장치(Owner 2026-12-15 D3)
            err, out = _call(cfg, "site_api", {"method": "POST", "path": p, "body": {}})
            assert not err and out.get("error") == "BLOCKED_PATH", (p, out)
        err, out = _call(cfg, "site_api", {"method": "GET", "path": "/api/admin/users"})          # D3: Owner 지시 중엔 계정 화면도 열림
        assert not err and out.get("status") == 200, out
        err, out = _call(cfg, "site_api", {"method": "GET", "path": "https://evil.example/x"})
        assert out.get("error") == "BAD_PATH"
        # v2.4 §19-D3: 인코딩·겹 슬래시·점 구간·대소문자로 차단 경로 우회 불가
        for p in ("/api/%61uth/password", "/api//auth/password", "/api/./auth/password", "/api/x/../auth/password", "/api/admin/./users"):
            err, out = _call(cfg, "site_api", {"method": "POST", "path": p, "body": {}})
            assert not err and out.get("error") == "BAD_PATH", (p, out)
        for p in ("/api/AUTH/password", "/api/Admin/Hermes/kill", "/api/hermes/"):
            err, out = _call(cfg, "site_api", {"method": "POST", "path": p, "body": {}})
            assert not err and out.get("error") == "BLOCKED_PATH", (p, out)
    finally:
        from app.models import WorkJob
        with SessionLocal() as db:
            db.get(WorkJob, jid).status = "SUCCEEDED"; db.commit()


def test_mcp_schema_lists_every_owner_action_and_group(cfg):
    """Owner 2026-12-14 회귀: MCP tools/list 의 owner_action·load_tool_group 허용 이름이 실제 도구와 같아야 한다
    (새 도구가 enum 에 빠지면 Hermes 쪽 인자 검증에서 호출이 전부 거부되고 사이트에는 기록도 남지 않는다)."""
    from app.hermes_owner_actions import ACTIONS
    from tests.test_hermes_bridge import rpc
    tools = {t["name"]: t for t in rpc(cfg, "tools/list").json()["result"]["tools"]}
    names = tools["owner_action"]["inputSchema"]["properties"]["name"]["enum"]
    assert set(ACTIONS) | {"describe"} == set(names)
    assert set(ht.GROUPS) == set(tools["load_tool_group"]["inputSchema"]["properties"]["group"]["enum"])
