"""Owner 2026-12-15: 사내 DB 지식 그래프 — 병원·장비·증상·리포트 묶음, 유사 리포트 찾기(Hermes·Gemini 공용). 합성."""
import uuid
from datetime import timedelta

from sqlalchemy import select

from app import kgraph
from app.db import SessionLocal
from app.harness import practical, tools
from app.models import ChatSession, Device, User
from tests.test_direct_register_chat_sr import _ai_record
from tests.test_h01_s014 import scenario  # noqa: F401
from tests.test_hermes_autonomy import _run_ctx


def test_tokens_strip_particles_and_stopwords():
    t = kgraph.tokens("R/O 누수가 발생, 펌프를 교체 확인 2026 CRP")
    assert {"R/O", "누수", "펌프", "CRP"} <= t
    assert not ({"교체", "확인", "발생", "2026"} & t)


def _g():
    n = lambda i, k, l: {"id": i, "type": k, "label": l, "weight": 1}   # noqa: E731
    nodes = [n("c:1", "customer", "합성내과"), n("m:BS-360S", "model", "BS-360S"), n("m:BS-360E", "model", "BS-360E"),
             n("s:LEAK", "symptom", "누수"), n("k:펌프", "keyword", "펌프"),
             n("r:a", "report", "SR-0001"), n("r:b", "report", "SR-0002"), n("r:c", "report", "SR-0003"), n("r:d", "report", "SR-0004")]
    e = lambda a, b: {"source": a, "target": b, "weight": 1}   # noqa: E731
    edges = [e("r:a", "c:1"), e("r:a", "m:BS-360S"), e("r:a", "s:LEAK"), e("r:a", "k:펌프"),
             e("r:b", "m:BS-360S"), e("r:b", "s:LEAK"), e("r:b", "k:펌프"),     # 같은 모델 + 증상 2개 공유 → 가장 유사
             e("r:c", "m:BS-360E"), e("r:c", "s:LEAK"),                         # 다른 모델 + 증상 1개
             e("r:d", "m:BS-360E")]                                              # 공유 없음
    return {"nodes": nodes, "edges": edges, "counts": {}}


def test_neighbors_rank_similar_reports():
    out = kgraph.neighbors(_g(), "r:a")
    ids = [r["id"] for r in out["similar_reports"]]
    assert ids[:2] == ["r:b", "r:c"] and "r:d" not in ids and "r:a" not in ids
    assert set(out["similar_reports"][0]["shared"]) == {"누수", "펌프"}
    assert {n["id"] for n in out["neighbors"]} == {"c:1", "m:BS-360S", "s:LEAK", "k:펌프"}
    sym = kgraph.neighbors(_g(), "s:LEAK")                                       # 증상 노드 → 그 증상 리포트 전부
    assert {"r:a", "r:b", "r:c"} <= {r["id"] for r in sym["similar_reports"]}
    kw = [r["id"] for r in kgraph.neighbors(_g(), "k:펌프")["similar_reports"]]   # 그 핵심어 리포트가 먼저, 그다음 비슷한 것
    assert set(kw[:2]) == {"r:a", "r:b"} and kw[2] == "r:c"
    assert kgraph.neighbors(_g(), "x:none")["node"] is None


def test_find_matches_model_exactly_not_sibling():
    hits = kgraph.find(_g(), "bs-360s")
    assert hits and hits[0]["id"] == "m:BS-360S" and all(h["id"] != "m:BS-360E" for h in hits)   # 360S ≠ 360E(Owner 12-13)
    assert kgraph.find(_g(), "  ") == []
    assert [h["id"] for h in kgraph.find(_g(), "합성 내과")] == ["c:1"]          # 공백 무시


def _report(staff, d, word, day):
    sid = staff.post("/api/sessions", json={}).json()["session_id"]
    with SessionLocal() as db:
        sn = db.get(Device, uuid.UUID(d["old"])).serial_no
    _ai_record(sid, d, {"serial_no": sn, "symptom": f"합성 {word} 경고 반복", "action": "합성 세척", "outcome": "합성 정상",
                        "staff": "합성 담당", "occurred_at": day.isoformat()})
    with SessionLocal() as db:
        user = db.get(User, db.get(ChatSession, uuid.UUID(sid)).user_id)
        res = tools.execute(_run_ctx(db, user, sid), "save_work_record", {})
        db.commit()
    assert res["status"] == "OK" and res["records"][0]["registered"] is True, res
    return sid


def test_graph_api_and_agent_tool_group_similar_reports(scenario):
    d, staff, admin = scenario
    word = "ZQ" + uuid.uuid4().hex[:5].upper()
    day = practical.today() - timedelta(days=2)
    _report(staff, d, word, day)
    sid = _report(staff, d, word, day - timedelta(days=1))
    kgraph._CACHE.clear()
    g = admin.get("/api/graph").json()
    kk = "k:" + word
    assert any(n["id"] == kk and n["type"] == "keyword" for n in g["nodes"])           # 2건 이상 리포트에 나온 낱말 → 묶음
    reps = {e["source"] for e in g["edges"] if e["target"] == kk}
    assert len(reps) == 2 and all(r.startswith("r:") for r in reps)
    assert g["counts"]["report"] >= 2 and g["counts"]["customer"] >= 1
    f = admin.get("/api/graph/find", params={"q": word.lower()}).json()
    assert f["items"][0]["id"] == kk and {r["id"] for r in f["top"]["similar_reports"]} >= reps
    nb = admin.get("/api/graph/neighbors", params={"node": sorted(reps)[0]}).json()
    assert sorted(reps)[1] in {r["id"] for r in nb["similar_reports"]}                   # 같은 낱말 리포트가 유사 사례
    assert admin.get("/api/graph/find", params={"q": ""}).status_code == 422
    assert client_noauth_status() == 401
    with SessionLocal() as db:                                                            # 직원 AI(Gemini) 도구로도 같은 결과
        user = db.get(User, db.get(ChatSession, uuid.UUID(sid)).user_id)
        res = tools.execute(_run_ctx(db, user, sid), "find_related", {"query": word})
        db.rollback()
    assert res["status"] == "OK" and {r["id"] for r in res["records"][0]["similar_reports"]} >= reps
    with SessionLocal() as db:                                                            # 거래처 범위 밖은 보이지 않음
        org = db.scalar(select(User).where(User.email == "admin@demo.local")).org_id
        assert kgraph.build(db, org, set())["nodes"] == []


def client_noauth_status():
    from fastapi.testclient import TestClient
    from app.main import app
    return TestClient(app).get("/api/graph").status_code
