"""사내 DB 지식 그래프(Owner 2026-12-15 "DB를 그래피파이화해서 시각적으로 + 장비·병원·유사증상을 묶어 Hermes·Gemini 가 빠르게 찾게").

- 마이그레이션 없음: 거래처·장비·서비스리포트(정본)·증상 사전(CBR)에서 요청 때 계산(짧은 메모리 캐시).
- 노드: 병원(c:) · 장비 모델(m:) · 증상 분류(s: CBR 사전) · 증상 핵심어(k: 리포트 2건 이상에 나온 낱말) · 서비스리포트(r:)
- 간선: 병원─모델(설치 대수) · 리포트─병원/모델/증상/핵심어 · 모델─증상(함께 나온 리포트 수)
- 유사 사례: 같은 증상 분류·핵심어를 공유하는 리포트를 공유 개수·같은 모델 가중치로 정렬(결정론 계산, 지어내지 않음).
- 권한: 보는 사람의 거래처 범위 안 노드만.
"""
import re
import time
from collections import Counter, defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import cbr
from .models import Customer, Device, EquipmentModel, ServiceReport
from .names import model_key

_STOP = {"점검", "교체", "확인", "정상", "필요", "결과", "장비", "이상", "요청", "방문", "고객", "진행", "완료", "조치", "증상", "원인", "추정",
         "확정", "후속", "예정", "있음", "없음", "관련", "기존", "부분", "사용", "발생", "문의", "해당", "현재", "작업", "처리", "내용", "상태",
         "the", "and", "for", "with", "check"}
_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9/\-\.]{1,}|[가-힣]{2,}")
_CACHE: dict = {}
TTL = 120


def norm_model(m: str | None) -> str:
    """모델 노드 키 — names.model_key 와 같은 기준(BS-360S = BS360S, BS-360S ≠ BS-360E). 표시 이름은 처음 본 표기."""
    return model_key(m)


def tokens(text: str | None) -> set[str]:
    out = set()
    for t in _TOKEN.findall(text or ""):
        k = t.lower().strip(".-/")
        k = re.sub(r"(을|를|이|가|은|는|에서|에|의|로|으로|및|과|와|도)$", "", k) if re.match(r"[가-힣]", k) else k
        if len(k) >= 2 and k not in _STOP and not k.isdigit():
            out.add(k.upper() if re.match(r"[a-z]", k) else k)
    return out


def build(db: Session, org_id, allowed: set | None = None) -> dict:
    key = (str(org_id), frozenset(allowed) if allowed is not None else None)
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    custs = {c.customer_id: c for c in db.scalars(select(Customer).where(Customer.org_id == org_id, Customer.active.is_(True)))
             if allowed is None or c.customer_id in allowed}
    std = {m.model_id: m for m in db.scalars(select(EquipmentModel).where(EquipmentModel.org_id == org_id))}
    devs = [d for d in db.scalars(select(Device).where(Device.org_id == org_id, Device.status == "ACTIVE")) if d.customer_id in custs]
    nodes: dict = {}
    edges: Counter = Counter()

    def node(nid, kind, label, **kw):
        n = nodes.setdefault(nid, {"id": nid, "type": kind, "label": label, "weight": 0, **kw})
        n["weight"] += 1
        return n

    dev_model = {}
    for d in devs:
        m = std.get(d.model_id).standard_name if d.model_id in std else d.model
        mk = "m:" + norm_model(m)
        dev_model[d.device_id] = mk
        node(mk, "model", m, manufacturer=(std[d.model_id].manufacturer if d.model_id in std else d.manufacturer))
        node("c:" + str(d.customer_id), "customer", custs[d.customer_id].canonical_name, region=custs[d.customer_id].region)
        edges[("c:" + str(d.customer_id), mk)] += 1
    sdict = cbr.symptom_dict(db, org_id)   # 한 번만 읽고 리포트마다 메모리에서 분류(리포트 수천 건 대비)
    labels = {s.code: s.label for s in sdict}
    syn = [(s.code, [w.lower() for w in (s.synonyms or [])]) for s in sdict]
    reps = [r for r in db.scalars(select(ServiceReport).where(ServiceReport.org_id == org_id)) if r.customer_id in custs]
    rep_tok: dict = {}
    tok_count: Counter = Counter()
    for r in reps:
        text = " ".join(x or "" for x in (r.symptom, r.suspected_cause, r.confirmed_cause))
        rep_tok[r.report_id] = tokens(text)
        tok_count.update(rep_tok[r.report_id])
    for r in reps:
        rid = "r:" + str(r.report_id)
        node(rid, "report", f"SR-{r.report_no:04d}", date=r.occurred_at.isoformat() if r.occurred_at else None, symptom=(r.symptom or "")[:200])
        ck = "c:" + str(r.customer_id)
        node(ck, "customer", custs[r.customer_id].canonical_name, region=custs[r.customer_id].region)
        edges[(rid, ck)] += 1
        mk = dev_model.get(r.device_id)
        if mk:
            edges[(rid, mk)] += 1
        text = " ".join(x or "" for x in (r.symptom, r.suspected_cause, r.confirmed_cause))
        low = text.lower()
        for code in [c for c, ws in syn if any(w in low for w in ws)]:
            sk = "s:" + code
            node(sk, "symptom", labels.get(code, code))
            edges[(rid, sk)] += 1
            if mk:
                edges[(mk, sk)] += 1
        for t in rep_tok[r.report_id]:
            if tok_count[t] >= 2:   # 2건 이상 리포트에 나온 낱말만 '유사 증상' 묶음
                kk = "k:" + t
                node(kk, "keyword", t)
                edges[(rid, kk)] += 1
    out = {"nodes": list(nodes.values()), "edges": [{"source": a, "target": b, "weight": w} for (a, b), w in edges.items()],
           "counts": Counter(n["type"] for n in nodes.values())}
    _CACHE[key] = (time.time(), out)
    return out


def neighbors(g: dict, nid: str, limit: int = 30) -> dict:
    """노드 주변(직접 연결) + 유사 리포트(같은 증상 분류·핵심어 공유, 같은 모델 가중)."""
    by = {n["id"]: n for n in g["nodes"]}
    if nid not in by:
        return {"node": None, "neighbors": [], "similar_reports": []}
    adj = defaultdict(list)
    for e in g["edges"]:
        adj[e["source"]].append((e["target"], e["weight"]))
        adj[e["target"]].append((e["source"], e["weight"]))
    nb = sorted(adj[nid], key=lambda x: -x[1])[:limit]
    # 유사 리포트: 시작 노드에 닿는 리포트들의 증상·핵심어 집합과 겹치는 다른 리포트
    def feats(rid):
        return {t for t, _ in adj[rid] if t[:2] in ("s:", "k:")}
    def model_of(rid):
        return {t for t, _ in adj[rid] if t.startswith("m:")}
    if nid.startswith("r:"):
        seeds = [nid]
    elif nid[:2] in ("s:", "k:", "c:", "m:"):
        seeds = [t for t, _ in adj[nid] if t.startswith("r:")]
    else:
        seeds = []
    want, models = set(), set()
    for s in seeds:
        want |= feats(s)
        models |= model_of(s)
    if nid[:2] in ("s:", "k:"):
        want.add(nid)
    if nid.startswith("m:"):
        models.add(nid)
    score = Counter()
    for f in want:
        for t, _ in adj[f]:
            if t.startswith("r:") and t not in seeds:
                score[t] += 1 + (0.5 if model_of(t) & models else 0)
    if nid[:2] in ("s:", "k:", "m:"):   # 그 증상·핵심어·모델에 직접 닿은 리포트가 먼저
        for t, _ in adj[nid]:
            if t.startswith("r:"):
                score[t] += 100
    sim = [{**by[r], "score": round(s, 2), "direct": r in {t for t, _ in adj[nid]}, "shared": sorted(by[f]["label"] for f in feats(r) & want)}
           for r, s in score.most_common(limit)]
    return {"node": by[nid], "neighbors": [{**by[t], "weight": w} for t, w in nb], "similar_reports": sim}


def find(g: dict, query: str, limit: int = 8) -> list[dict]:
    """이름·모델·증상·핵심어로 노드 찾기(부분 일치, 공백·대소문자 무시)."""
    q = re.sub(r"[\s\-_./·]+", "", (query or "")).lower()   # 모델 표기 차이(BS-360S·BS360S)도 같은 노드로
    if not q:
        return []
    def lab(n):
        return re.sub(r"[\s\-_./·]+", "", n["label"] or "").lower()
    hits = [n for n in g["nodes"] if q in lab(n) or (len(lab(n)) >= 3 and lab(n) in q)]
    order = {"customer": 0, "model": 1, "symptom": 2, "keyword": 3, "report": 4}
    return sorted(hits, key=lambda n: (order.get(n["type"], 9), -n["weight"]))[:limit]
