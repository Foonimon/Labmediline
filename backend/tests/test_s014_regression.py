"""S-014 필수 회귀 (Owner 원문 A18 §2.6~2.8, 인터뷰 13 · REC-02). 직접 대화형 에이전트 기준.

모델 판단은 MockTransport 로 도구 호출 순서를 고정하고(실제 Gemini 추론 품질 검증 아님), 서버가 보장해야 할 데이터 경로·
권한·승인·업무 완료 상태(§2.7)를 격리 PostgreSQL 합성 데이터로 확인한다. 조건 번호 T01~T15 = 원문 §2.8 목록 순서.
대응표: docs/qa/RECOVERY_IMPLEMENTATION_REPORT.md REC-02.
"""
import uuid

import pytest
from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.harness import task_status
from app.models import ChatSession, Customer, Device, EquipmentModel, User
from tests import direct_mock as dm
from tests.conftest import client_for

ASK = "어느 거래처인가요? 시약 거래처인가요, 장비 거래처인가요?"


@pytest.fixture
def s014(monkeypatch):
    """합성 A병원(동명 2곳: 시약·장비) — 시약 거래처는 장비 9대(기타 7 + 생화학 OLD). 동일 NEW 모델 병원 7곳, 유사 모델 1곳,
    NEW 보유 2곳뿐인 FEW 모델, 장비 거래처(동명)에도 NEW 2대."""
    monkeypatch.setattr(get_settings(), "all_staff_all_customers", True)
    sfx = uuid.uuid4().hex[:5].upper()
    m = {k: f"SQ{sfx}{v}" for k, v in {"old": "3100", "new": "AU480", "similar": "AU4800", "few": "FEW9"}.items()}
    with SessionLocal() as db:
        org = db.scalar(select(User).where(User.email == "admin@demo.local")).org_id
        for name in m.values():
            db.add(EquipmentModel(org_id=org, standard_name=name, manufacturer="합성", synonyms=[]))
        name = f"합성A병원{sfx}"
        base = Customer(org_id=org, canonical_name=name, region="시약")
        twin = Customer(org_id=org, canonical_name=name, region="장비")
        db.add_all([base, twin]); db.flush()
        for i in range(7):
            db.add(Device(org_id=org, customer_id=base.customer_id, model=f"SQ{sfx}ETC{i}", serial_no=f"Q{sfx}E{i}", status="ACTIVE", attributes={}))
        old = Device(org_id=org, customer_id=base.customer_id, model=m["old"], serial_no=f"Q{sfx}OLD", status="ACTIVE", attributes={})
        db.add(old)
        for i in range(2):
            db.add(Device(org_id=org, customer_id=twin.customer_id, model=m["new"], serial_no=f"Q{sfx}TW{i}", status="ACTIVE", attributes={}))
        others = []
        for i in range(6):
            c = Customer(org_id=org, canonical_name=f"합성동일장비{sfx}{i}", region="합성"); db.add(c); db.flush(); others.append(str(c.customer_id))
            db.add(Device(org_id=org, customer_id=c.customer_id, model=m["new"], serial_no=f"Q{sfx}O{i}", status="ACTIVE", attributes={}))
        sim = Customer(org_id=org, canonical_name=f"합성유사모델{sfx}", region="합성"); db.add(sim); db.flush()
        db.add(Device(org_id=org, customer_id=sim.customer_id, model=m["similar"], serial_no=f"Q{sfx}SIM", status="ACTIVE", attributes={}))
        few = []
        for i in range(2):
            c = Customer(org_id=org, canonical_name=f"합성소수장비{sfx}{i}", region="합성"); db.add(c); db.flush(); few.append(str(c.customer_id))
            db.add(Device(org_id=org, customer_id=c.customer_id, model=m["few"], serial_no=f"Q{sfx}F{i}", status="ACTIVE", attributes={}))
        db.commit()
        return {"m": m, "name": name, "base": str(base.customer_id), "twin": str(twin.customer_id), "old_dev": str(old.device_id),
                "others": set(others), "similar": str(sim.customer_id), "few": set(few)}


def _devices(db, cid):
    return {(d.model, d.status) for d in db.scalars(select(Device).where(Device.customer_id == uuid.UUID(cid)))}


def _replace_by_staff_b_and_approve(s, approve=True):
    """다른 직원(staff.b)이 AI 대화로 교체 요청(기존 상태 변경 + 신규 장비) → 관리자 승인."""
    b = client_for("staff.b@demo.local")
    state = {}

    def step(n, last):
        if n == 1:
            return dm.call("draft_master_change", {"operation": "REPLACE_DEVICE", "device_id": s["old_dev"], "new_model": s["m"]["new"],
                                                   "new_serial_no": "SYN-NEW-" + uuid.uuid4().hex[:4], "reason": "생화학 장비 교체"})
        if n == 2:
            state["ids"] = [r["request_id"] for r in last["records"]]
            return dm.call("submit_master_change", {"request_id": state["ids"][0]})
        if n == 3:
            return dm.call("submit_master_change", {"request_id": state["ids"][1]})
        return dm.text("교체 요청 2건을 관리자 승인 대기로 제출했습니다.")
    return b, step, state


# ---------------------------------------------------------------- T02·T14 거래처 후보 선택 → 원래 질문 재개 / 실제 모호할 때만 되묻기
def test_t14_ambiguous_customer_asks_and_t02_selection_resumes_original_question(monkeypatch, s014):
    c = client_for("admin@demo.local")
    dm.install(monkeypatch, "admin@demo.local",
               lambda n, last: dm.call("resolve_customer", {"query": s014["name"]}) if n == 1 else dm.text(ASK))
    sid, run1, b1 = dm.run(c, f"{s014['name']} 생화학 장비가 뭐야?")
    res = [t for t in b1["evidence"]["direct_tools"] if t["tool"] == "resolve_customer"][0]["result"]
    assert res["status"] == "AMBIGUOUS" and {r["customer_id"] for r in res["records"]} >= {s014["base"], s014["twin"]}   # T14
    assert b1["task_status"]["state"] == "NEEDS_CONFIRMATION"                     # 선택 필요 — 완료 아님

    seen = dm.install(monkeypatch, "admin@demo.local",
                      lambda n, last: dm.call("list_devices", {"customer_id": s014["base"]}) if n == 1 else dm.text("생화학 장비는 3100 입니다."))
    r = c.post("/api/v1/agent/runs", json={"session_id": sid, "text": "장비 9대 있는 시약 거래처", "request_id": uuid.uuid4().hex})
    assert c.get(f"/api/v1/agent/runs/{r.json()['run_id']}").json()["status"] == "COMPLETED"
    model_input = " ".join(str(x.get("content")) for x in seen[0]["messages"])
    assert "생화학 장비가 뭐야" in model_input and ASK in model_input             # T02: 원래 질문·후보 질문이 이어서 모델에 전달


# ---------------------------------------------------------------- T04·T05·T06·T11 교체: 미승인 차단 → 승인(다른 직원 요청) 후 최신 모델
def test_t05_unapproved_replace_not_used_then_t04_t06_t11_after_approval(monkeypatch, s014):
    b, step, state = _replace_by_staff_b_and_approve(s014)
    dm.install(monkeypatch, "staff.b@demo.local", step)
    _, run_b, bb = dm.run(b, "최근 3100에서 AU480으로 교체했어. DB 최신화 해줘")
    assert dm.tool_status(bb, "submit_master_change") == ["OK", "OK"]
    assert bb["task_status"]["state"] == "PENDING_APPROVAL"                       # §2.7 승인 대기
    with SessionLocal() as db:
        assert _devices(db, s014["base"]) >= {(s014["m"]["old"], "ACTIVE")}
        assert all(mdl != s014["m"]["new"] for mdl, _ in _devices(db, s014["base"]))   # T05: 승인 전 신규 장비 미반영(교체 짝 직접 등록 차단)
    admin = client_for("admin@demo.local")
    for rid in state["ids"]:
        r = admin.post(f"/api/master-changes/{rid}/approve", json={})
        assert r.status_code == 200, r.text
    with SessionLocal() as db:
        devs = _devices(db, s014["base"])
        assert (s014["m"]["new"], "ACTIVE") in devs and (s014["m"]["old"], "ACTIVE") not in devs   # T04·T06: 현재=NEW, 이전 장비는 현재 아님
    a = client_for("staff.a@demo.local")                                          # T11: 다른 직원이 바꾼 최신 정본을 staff.a 가 사용
    got = {}

    def search(n, last):
        if n == 1:
            return dm.call("list_devices", {"customer_id": s014["base"]})
        if n == 2:
            cur = [d["model"] for d in last["records"] if d["status"] == "ACTIVE" and d["model"] in (s014["m"]["new"], s014["m"]["old"])]
            got["model"] = cur
            return dm.call("search_devices_org", {"models": cur, "exclude_customer_id": s014["base"], "limit": 5})
        got["result"] = last
        return dm.text("같은 장비 병원 5곳: " + ", ".join(r["customer"] for r in last["records"]))
    dm.install(monkeypatch, "staff.a@demo.local", search)
    _, run_a, ba = dm.run(a, f"{s014['name']} 시약 거래처하고 같은 생화학장비 쓰는 병원 5군데 알려줘")   # T03: 모델명 생략
    assert got["model"] == [s014["m"]["new"]]                                     # T03·T04: 최신 승인 모델로 검색
    ids = [r["customer_id"] for r in got["result"]["records"]]
    assert len(ids) == 5 and got["result"]["total_count"] == 7                          # T07: 전체 후보 7곳 중 최대 5곳
    assert s014["base"] not in ids and s014["similar"] not in ids                 # 기준 병원·유사 모델 제외(T09)
    assert ba["task_status"]["state"] == "COMPLETED" and ba["task_status"]["returned"] == 7


# ---------------------------------------------------------------- T07·T09·T10 서버 검색: 전체 후보·유사 모델 제외·동명 병원 비병합
def test_t07_t09_t10_search_all_candidates_exact_model_no_merge(monkeypatch, s014):
    from app.harness import tools
    from app.security import allowed_customer_ids
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        ctx = tools.ToolContext(db=db, user=u, allowed=allowed_customer_ids(db, u), trace_id="t")
        r = tools.search_devices_org(ctx, tools.OrgDeviceSearchIn(models=[s014["m"]["new"]], exclude_customer_id=uuid.UUID(s014["base"]), limit=200))
        ids = [x["customer_id"] for x in r["records"]]
        assert set(ids) == s014["others"] | {s014["twin"]} and len(ids) == len(set(ids))   # T10: 같은 거래처 중복 없음
        tw = [x for x in r["records"] if x["customer_id"] == s014["twin"]][0]
        assert tw["device_count"] == 2                                            # 동명 장비 거래처는 별도 ID 로(임의 병합 안 함)
        assert s014["similar"] not in ids                                         # T09: AU4800 은 AU480 아님
        r5 = tools.search_devices_org(ctx, tools.OrgDeviceSearchIn(models=[s014["m"]["new"]], exclude_customer_id=uuid.UUID(s014["base"]), limit=5))
        assert len(r5["records"]) == 5 and r5["total_count"] == 7                       # T07
        old = tools.search_devices_org(ctx, tools.OrgDeviceSearchIn(models=[s014["m"]["similar"]], limit=50))
        assert {x["customer_id"] for x in old["records"]} == {s014["similar"]}


# ---------------------------------------------------------------- T08 5곳 미만 → 실제 결과만, 완료
def test_t08_fewer_than_requested_returns_actual_results(monkeypatch, s014):
    c = client_for("admin@demo.local")
    dm.install(monkeypatch, "admin@demo.local", lambda n, last: dm.call("search_devices_org", {"models": [s014["m"]["few"]], "limit": 5})
               if n == 1 else dm.text("해당 장비 병원은 2곳뿐입니다: " + ", ".join(r["customer"] for r in last["records"])))
    _, _, b = dm.run(c, f"{s014['m']['few']} 쓰는 병원 5곳 알려줘")
    ts = b["task_status"]
    assert ts["state"] == "COMPLETED" and ts["returned"] == 2 and ts["requested"] == 5 and "요청 5, 실제 2" in ts["note"]


# ---------------------------------------------------------------- T01·T12·T13 확정 거래처 이어감·새로고침 후 복원·불필요한 재질문 방지
def test_t01_t12_t13_confirmed_customer_survives_reload_and_no_reask(monkeypatch, s014):
    c = client_for("admin@demo.local")
    dm.install(monkeypatch, "admin@demo.local",
               lambda n, last: dm.call("list_devices", {"customer_id": s014["base"]}) if n == 1 else dm.text("장비 9대입니다."))
    sid, _, b1 = dm.run(c, f"{s014['name']} 시약 거래처 장비 뭐야?")
    assert b1["task_status"]["state"] == "COMPLETED"
    c2 = client_for("admin@demo.local")                                           # T12: 새로고침(새 로그인)
    items = c2.get(f"/api/sessions/{sid}/messages").json()["items"]
    assert items[-1]["content_blocks"]["task_status"]["state"] == "COMPLETED"     # 업무 상태 복원
    with SessionLocal() as db:
        ctx = db.get(ChatSession, uuid.UUID(sid)).context
        assert ctx["confirmed_customers"][0]["customer_id"] == s014["base"] and ctx["task"]["status"] == "COMPLETED"
    seen = dm.install(monkeypatch, "admin@demo.local", lambda n, last: dm.text(ASK))   # 모델이 또 되물음(실제 S-014 결함 재현)
    r = c2.post("/api/v1/agent/runs", json={"session_id": sid, "text": "그럼 같은 생화학장비 쓰는 병원 5군데 알려줘", "request_id": uuid.uuid4().hex})
    assert c2.get(f"/api/v1/agent/runs/{r.json()['run_id']}").json()["status"] == "COMPLETED"
    system = seen[0]["messages"][0]["content"]
    assert f"customer_id={s014['base']}" in system and "되묻지 말고" in system  # T01·T13: 확정 거래처 ID + 재질문 금지 지침
    last = c2.get(f"/api/sessions/{sid}/messages").json()["items"][-1]["content_blocks"]
    assert last["task_status"]["state"] == "NEEDS_CONFIRMATION" and last["task_status"]["tools"] == []   # T15: 검색 없이 되물음 → 완료 아님


# ---------------------------------------------------------------- T15 검색 미실행 응답의 완료 PASS 차단(상태 판정 단위)
def test_t15_task_status_never_completed_without_search():
    q = "같은 장비 쓰는 병원 5군데 알려줘"
    assert task_status.classify([], "5곳은 A, B, C, D, E 입니다.", q)["state"] == "NOT_EXECUTED"      # 조회 없이 답함
    assert task_status.classify([], "AU480 기준으로 찾을까요, 3100 기준으로 찾을까요?", q)["state"] == "NEEDS_CONFIRMATION"
    empty = [{"tool": "search_devices_org", "status": "NO_MATCH", "result": {"status": "NO_MATCH", "records": [], "total_count": 0}}]
    assert task_status.classify(empty, "해당 장비 병원이 없습니다.", q)["state"] == "NO_RESULTS"          # 실제 검색 결과 없음 ≠ 미실행
    fail = [{"tool": "search_devices_org", "status": "ERROR", "result": {"status": "ERROR"}}]
    assert task_status.classify(fail, "조회에 실패했습니다.", q)["state"] == "FAILED"
    ok = [{"tool": "search_devices_org", "status": "OK", "result": {"status": "OK", "records": [{}] * 5, "total_count": 7}}]
    assert task_status.classify(ok, "5곳입니다.", q)["state"] == "COMPLETED"
    assert task_status.classify(ok + fail, "일부만 찾았습니다.", q)["state"] == "PARTIAL"
    assert task_status.classify(ok, "7곳이 있는데 어느 5곳을 원하세요?", q)["state"] == "NEEDS_CONFIRMATION"   # 결과 있는데 재질문
    assert task_status.classify([], "안녕하세요!", "안녕")is None
    pend = [{"tool": "search_service_history", "status": "PENDING_ONLY", "result": {"status": "PENDING_ONLY", "records": [], "total_count": 0}}]
    ts = task_status.classify(pend, "확정 기록은 없고 검수 대기 자료 1건이 있습니다.", "이 장비 서비스 이력 알려줘")
    assert ts["state"] == "NO_RESULTS" and "검수 대기" in ts["note"]                                # REC-04: 참고 자료만 → 확정 결과 0건                                         # 일반 대화는 표시 없음
