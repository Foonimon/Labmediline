"""v2.4 필수(Owner 2026-12-15): 의미 기반 사례 검색 — 표현이 달라도 비슷한 과거 수리 사례. Mock 임베딩(외부 호출 없음)·글자 유사도 대체. 합성."""
import json
import uuid
from datetime import timedelta

import httpx
from sqlalchemy import select

from app import semantic
from app.config import get_settings
from app.db import SessionLocal
from app.harness import practical, tools
from app.models import ChatSession, Device, RecordRegistration, User
from tests.test_direct_register_chat_sr import _ai_record
from tests.test_h01_s014 import scenario  # noqa: F401
from tests.test_hermes_autonomy import _run_ctx


def _sr(staff, d, symptom, action, day):
    sid = staff.post("/api/sessions", json={}).json()["session_id"]
    with SessionLocal() as db:
        sn = db.get(Device, uuid.UUID(d["old"])).serial_no
    _ai_record(sid, d, {"serial_no": sn, "symptom": symptom, "action": action, "outcome": "합성 정상", "staff": "합성 담당", "occurred_at": day.isoformat()})
    with SessionLocal() as db:
        user = db.get(User, db.get(ChatSession, uuid.UUID(sid)).user_id)
        res = tools.execute(_run_ctx(db, user, sid), "save_work_record", {})
        db.commit()
    assert res["status"] == "OK", res
    with SessionLocal() as db:
        reg = db.scalar(select(RecordRegistration).where(RecordRegistration.session_id == uuid.UUID(sid)))
        return str(reg.report_id), sid, reg.org_id


def _vec(text):
    v = [0.0] * 768
    t = text
    v[0 if any(w in t for w in ("부팅", "전원", "켜지", "켜짐")) else 1 if any(w in t for w in ("누수", "누액", "샘")) else 2] = 1.0
    v[5] = 0.1
    return v


def test_semantic_search_finds_differently_worded_case(scenario, monkeypatch):
    d, staff, admin = scenario
    day = practical.today() - timedelta(days=3)
    boot, sid, org = _sr(staff, d, "합성 장비 부팅 불가, 화면 검게 멈춤", "합성 메인보드 재장착", day)
    leak, _, _ = _sr(staff, d, "합성 시약 라인 누수", "합성 튜브 교체", day - timedelta(days=1))
    s = get_settings()
    for k, v in {"test_ai_enabled": True, "test_ai_gemini_api_key": "synthetic-key", "gemini_daily_budget_usd": 0}.items():
        monkeypatch.setattr(s, k, v)
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        assert req.url.path.endswith("/embeddings") and body["model"] == s.gemini_embedding_model
        return httpx.Response(200, json={"data": [{"index": i, "embedding": _vec(t)} for i, t in enumerate(body["input"])]})
    monkeypatch.setattr(semantic, "TRANSPORT", httpx.MockTransport(handler))
    monkeypatch.setattr(semantic, "SYNC_LIMIT", 10_000)   # 이 시험은 검색 중 바로 색인(큐 경로는 아래 별도 시험)
    semantic._MEM.clear()
    semantic._path(org).unlink(missing_ok=True)
    try:
        with SessionLocal() as db:
            from app.security import allowed_customer_ids
            u = db.get(User, db.get(ChatSession, uuid.UUID(sid)).user_id)
            r = semantic.search(db, org, allowed_customer_ids(db, u), "전원이 안 켜져요")
        assert r["method"] == "EMBEDDING" and r["items"][0]["report_id"] == boot          # 표현이 달라도 같은 사례
        assert all(x["report_id"] != leak for x in r["items"])                             # 다른 증상은 제외
        assert r["items"][0]["code"].startswith("SR-") and r["items"][0]["link"] == f"/reports/{boot}"   # 원본 리포트 근거
        n = len(seen)
        api = staff.get("/api/graph/semantic", params={"q": "켜지지 않음"}).json()             # 이미 색인된 리포트는 다시 임베딩하지 않음(질문만)
        assert api["items"][0]["report_id"] == boot and len(seen) == n + 1 and len(seen[-1]["input"]) == 1
        assert semantic._path(org).exists()                                                    # 저장 볼륨 파일 캐시(migration 없음)
        with SessionLocal() as db:                                                              # Gemini 직원 채팅 도구
            u = db.get(User, db.get(ChatSession, uuid.UUID(sid)).user_id)
            res = tools.execute(_run_ctx(db, u, sid), "semantic_case_search", {"query": "기계가 안 켜짐"})
            db.rollback()
        assert res["status"] == "OK" and res["records"][0]["report_id"] == boot and res["method"] == "EMBEDDING"
        monkeypatch.setattr(semantic, "TRANSPORT", None)                                       # 임베딩 불가 → 글자·사전 유사도
        monkeypatch.setattr(s, "test_ai_enabled", False)
        lex = staff.get("/api/graph/semantic", params={"q": "부팅 불가"}).json()
        assert lex["method"] == "LEXICAL" and lex["items"][0]["report_id"] == boot
    finally:
        semantic._MEM.clear()
        semantic._path(org).unlink(missing_ok=True)


def test_semantic_cache_freshness_composite_and_queue(scenario, monkeypatch):
    """지시서 §8.3: 캐시에 모델 ID·차원·내용 해시·개정 — 다른 모델 캐시·바뀐 리포트 벡터는 쓰지 않음, 병원+모델+증상 복합,
    BS-360S = BS360S(≠ BS-360E), 밀린 색인은 작업 큐(SEMANTIC_REFRESH)로 넘기고 HYBRID/LEXICAL 구분."""
    from app import jobs
    from app.models import Customer, ServiceReport, WorkJob
    from app.names import model_key
    d, staff, admin = scenario
    day = practical.today() - timedelta(days=3)
    boot, sid, org = _sr(staff, d, "합성 장비 부팅 불가, 화면 검게 멈춤", "합성 메인보드 재장착", day)
    s = get_settings()
    for k, v in {"test_ai_enabled": True, "test_ai_gemini_api_key": "synthetic-key", "gemini_daily_budget_usd": 0}.items():
        monkeypatch.setattr(s, k, v)
    calls = []

    def handler(req):
        body = json.loads(req.content)
        calls.append(len(body["input"]))
        return httpx.Response(200, json={"data": [{"index": i, "embedding": _vec(t)} for i, t in enumerate(body["input"])]})
    monkeypatch.setattr(semantic, "TRANSPORT", httpx.MockTransport(handler))
    monkeypatch.setattr(semantic, "SYNC_LIMIT", 10_000)
    semantic._MEM.clear()
    semantic._path(org).unlink(missing_ok=True)
    try:
        with SessionLocal() as db:
            rep = db.get(ServiceReport, uuid.UUID(boot))
            dev = db.get(Device, rep.device_id)
            cust = db.get(Customer, rep.customer_id)
            model_name, cname = dev.model, cust.canonical_name
            from app.security import allowed_customer_ids
            u = db.get(User, db.get(ChatSession, uuid.UUID(sid)).user_id)
            allowed = allowed_customer_ids(db, u)
            semantic.search(db, org, allowed, "전원 안 켜짐")
        raw = json.loads(semantic._path(org).read_text())
        assert raw["v"] == 2 and raw["model"] == s.gemini_embedding_model and raw["dim"] == semantic.DIM   # 모델 ID·차원
        h, rev, _b = raw["items"][boot]
        assert rev == 1 and len(h) == 16                                                                   # 내용 해시·개정
        # 병원명 + 모델(하이픈 없이) + 증상 복합 검색 — 같은 모델 키로 좁힘
        squashed = model_name.replace("-", "").replace(" ", "")
        with SessionLocal() as db:
            r = semantic.search(db, org, allowed, f"{cname} {squashed} 전원이 안 켜져요")
        assert r["filters"]["model"] and model_key(r["filters"]["model"]) == model_key(model_name)
        assert cname in (r["filters"]["customer"] or []) and r["filters"]["symptom_query"] == "전원이 안 켜져요"
        assert r["items"] and r["items"][0]["report_id"] == boot and r["items"][0]["revision"] == 1
        assert all(model_key(x["model"]) == model_key(model_name) for x in r["items"])
        with SessionLocal() as db:                                                                         # 다른 모델(끝 글자 다름)은 다른 모델
            other = semantic.search(db, org, allowed, "전원이 안 켜져요", model=model_name[:-1] + ("E" if model_name[-1] != "E" else "S"))
        assert all(x["report_id"] != boot for x in other["items"])
        # 리포트 내용이 바뀌면 예전 벡터는 쓰지 않는다(임베딩 불가 상태에서 → 그 리포트는 LEXICAL)
        with SessionLocal() as db:
            rep = db.get(ServiceReport, uuid.UUID(boot))
            rep.symptom = "합성 장비 부팅 불가, 전원 램프 꺼짐"
            rep.revision += 1
            db.commit()
        monkeypatch.setattr(semantic, "TRANSPORT", None)
        monkeypatch.setattr(s, "test_ai_enabled", False)
        with SessionLocal() as db:
            lx = semantic.search(db, org, allowed, "부팅 불가")
        assert lx["method"] == "LEXICAL" and all(x["method"] == "LEXICAL" for x in lx["items"]) and lx["index"]
        # 다른 임베딩 모델 캐시는 버린다
        monkeypatch.setattr(semantic, "TRANSPORT", httpx.MockTransport(handler))
        monkeypatch.setattr(s, "test_ai_enabled", True)
        monkeypatch.setattr(s, "gemini_embedding_model", "synthetic-other-embedding")
        semantic._MEM.clear()
        assert semantic._load(org) == {}
        # 밀린 색인이 많으면 응답을 기다리게 하지 않고 작업 큐로 — 이번 결과는 HYBRID/LEXICAL 표시
        monkeypatch.setattr(semantic, "SYNC_LIMIT", 0)
        before = sum(calls)
        with SessionLocal() as db:
            q = semantic.search(db, org, allowed, "부팅 불가")
        assert q["method"] == "HYBRID" and "작업 큐" in q["index"] and all(x["method"] == "LEXICAL" for x in q["items"])
        assert sum(calls) == before + 1                                                                    # 질문 1건만 임베딩
        with SessionLocal() as db:
            job = db.scalar(select(WorkJob).where(WorkJob.kind == "SEMANTIC_REFRESH", WorkJob.org_id == org, WorkJob.status == "QUEUED"))
            assert job is not None
            jid = job.job_id
        assert jobs.claim_and_process(jid) is not None
        with SessionLocal() as db:
            assert db.get(WorkJob, jid).status == "SUCCEEDED"
        assert semantic._load(org).get(boot) and semantic._load(org)[boot][1] == 2                           # 큐가 현재 개정으로 색인
        with SessionLocal() as db:
            e = semantic.search(db, org, allowed, "부팅 불가")
        assert e["method"] == "EMBEDDING" and e["items"][0]["report_id"] == boot
    finally:
        semantic._MEM.clear()
        semantic._path(org).unlink(missing_ok=True)
