"""의미 기반 사례 검색(기획서 v2.4 §2 '필수 항목', Owner 2026-12-15 "꼭 필요해", 부록 A-2).

증상 표현이 달라도 비슷한 과거 수리 사례를 찾는다(예: "전원이 안 켜짐" → "부팅 불가").
- 1순위 EMBEDDING: Gemini 임베딩(OpenAI 호환 /embeddings, GEMINI_EMBEDDING_MODEL)으로 리포트(증상·원인·조치)와 질문을 벡터화해
  코사인 유사도로 찾는다. 하루 비용 상한 경로(gemini_budget)를 따르고 비용을 기록한다.
- 2순위 LEXICAL(키 없음·상한 차단·오류): 글자 2·3-gram 유사도 + 증상 사전(CBR 동의어 분류)이 같으면 가산.
- 저장(migration 없음 — pgvector 는 §19-D13 Owner 승인 대상): 저장 볼륨 파일 캐시 storage/semantic/<org>.json
  {report_id: [텍스트 해시, base64(float32 벡터)]}. 리포트 내용이 바뀌면 해시가 달라져 다시 계산. 지우면 다시 만들어짐(정본 아님).
- 결과는 원본 리포트(번호·id·날짜·거래처·모델·증상·조치·결과)를 근거로 함께 돌려준다. 거래처 권한 범위 안만.
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import re
import struct
import threading
from collections import Counter
from pathlib import Path

import httpx
from sqlalchemy import select

from .config import get_settings
from .models import Customer, Device, EquipmentModel, ServiceReport

DIM = 768
BATCH = 64
TRANSPORT = None       # 시험용 MockTransport
_LOCK = threading.Lock()
_MEM: dict = {}        # org -> {report_id: (hash, vec)}


def _text(r: ServiceReport) -> str:
    parts = [("증상", r.symptom), ("추정 원인", r.suspected_cause), ("확정 원인", r.confirmed_cause), ("조치", r.action), ("결과", r.outcome)]
    return " / ".join(f"{k}: {v.strip()}" for k, v in parts if v and v.strip())[:2000]


def _h(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()[:16]


def _path(org_id) -> Path:
    d = Path(get_settings().storage_dir) / "semantic"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{org_id}.json"


def _pack(v: list[float]) -> str:
    return base64.b64encode(struct.pack(f"{len(v)}f", *v)).decode()


def _unpack(s: str) -> list[float]:
    b = base64.b64decode(s)
    return list(struct.unpack(f"{len(b) // 4}f", b))


def _norm(v: list[float]) -> list[float]:
    v = v[:DIM]   # Matryoshka 임베딩 — 앞부분 잘라 쓰고 다시 정규화
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def _load(org_id) -> dict:
    key = str(org_id)
    if key not in _MEM:
        p = _path(org_id)
        data = {}
        if p.exists():
            try:
                data = {rid: (h, _unpack(b)) for rid, (h, b) in json.loads(p.read_text()).items()}
            except (ValueError, TypeError, struct.error):
                data = {}
        _MEM[key] = data
    return _MEM[key]


def _save(org_id, data: dict) -> None:
    p = _path(org_id)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({rid: [h, _pack(v)] for rid, (h, v) in data.items()}))
    tmp.replace(p)


def _embed(org_id, texts: list[str]) -> list[list[float]] | None:
    """Gemini 임베딩(상한 경로·비용 기록). 쓸 수 없으면 None(→ LEXICAL)."""
    from . import gemini_budget
    from .db import SessionLocal
    from .providers import test_ai
    s = get_settings()
    key = test_ai.api_key("test_gemini")
    if not texts or not key or not (s.test_ai_enabled or TRANSPORT is not None) or not s.gemini_embedding_model:
        return None
    out: list[list[float]] = []
    kw = {"transport": TRANSPORT} if TRANSPORT is not None else {}
    lane = None
    try:
        with httpx.Client(timeout=httpx.Timeout(60.0, connect=10.0), **kw) as c:
            for i in range(0, len(texts), BATCH):
                chunk = texts[i:i + BATCH]
                # 지시서 §3: 묶음마다 예약 → 정산(대량 색인도 상한 안)
                lane = gemini_budget.acquire(org_id, key, [s.gemini_embedding_model],
                                             gemini_budget.estimate(s.gemini_embedding_model, sum(len(t) for t in chunk), 0), purpose="embedding")
                if lane["mode"] == "BLOCKED":
                    return None
                r = c.post(f"{test_ai.BASE_URL}/embeddings", headers={"Authorization": f"Bearer {lane['key']}"},
                           json={"model": s.gemini_embedding_model, "input": chunk})   # 차원은 받은 뒤 앞 DIM 개로 잘라 정규화
                if r.status_code != 200:
                    return None
                doc = r.json()
                vecs = [d["embedding"] for d in sorted(doc.get("data") or [], key=lambda d: d.get("index", 0))]
                if len(vecs) != len(chunk):
                    return None
                out += [_norm(v) for v in vecs]
                toks = int((doc.get("usage") or {}).get("prompt_tokens") or 0)
                gemini_budget.settle(lane, org_id, s.gemini_embedding_model, toks or sum(len(t) for t in chunk), 0,
                                     usage_known=bool(toks), purpose="embedding")
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return None
    finally:
        if lane:
            gemini_budget.release(lane)
    return out


def _reports(db, org_id, allowed) -> list[ServiceReport]:
    q = select(ServiceReport).where(ServiceReport.org_id == org_id)
    return [r for r in db.scalars(q) if allowed is None or r.customer_id in allowed]


def refresh(db, org_id, limit: int = 500) -> dict:
    """빠지거나 바뀐 리포트 벡터를 채운다(한 번에 최대 limit 건). 반환: 상태."""
    reps = _reports(db, org_id, None)
    with _LOCK:
        data = _load(org_id)
        todo = [(str(r.report_id), _text(r)) for r in reps if _text(r) and data.get(str(r.report_id), ("",))[0] != _h(_text(r))][:limit]
        live = {str(r.report_id) for r in reps}
        stale = [k for k in data if k not in live]
    if not todo and not stale:
        return {"indexed": len(data), "added": 0}
    vecs = _embed(org_id, [t for _, t in todo]) if todo else []
    if vecs is None:
        return {"indexed": len(data), "added": 0, "embedding": "UNAVAILABLE"}
    with _LOCK:
        for (rid, t), v in zip(todo, vecs):
            data[rid] = (_h(t), v)
        for k in stale:
            data.pop(k, None)
        _save(org_id, data)
    return {"indexed": len(data), "added": len(vecs)}


def _grams(t: str) -> Counter:
    t = re.sub(r"[^0-9a-z가-힣]+", "", (t or "").lower())
    return Counter([t[i:i + 2] for i in range(len(t) - 1)] + [t[i:i + 3] for i in range(len(t) - 2)])


def _cos_counter(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    dot = sum(v * b.get(k, 0) for k, v in a.items())
    return dot / (math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values())) or 1)


def search(db, org_id, allowed, query: str, k: int = 10, model: str | None = None) -> dict:
    from . import cbr
    q = (query or "").strip()
    if not q:
        return {"method": None, "items": []}
    reps = _reports(db, org_id, allowed)
    if model:
        mk = re.sub(r"[\s\-_]", "", model).upper()
        devs = {d.device_id: d for d in db.scalars(select(Device).where(Device.org_id == org_id))}
        reps = [r for r in reps if r.device_id in devs and re.sub(r"[\s\-_]", "", devs[r.device_id].model or "").upper() == mk]
    refresh(db, org_id)
    qv = _embed(org_id, [q[:2000]])
    with _LOCK:
        data = dict(_load(org_id))
    syn = [(s.code, s.label, [w.lower() for w in (s.synonyms or [])]) for s in cbr.symptom_dict(db, org_id)]
    qcodes = {c for c, _l, ws in syn if any(w in q.lower() for w in ws)}
    labels = {c: l for c, l, _ in syn}
    qg = _grams(q)
    scored = []
    for r in reps:
        t = _text(r)
        if not t:
            continue
        rcodes = {c for c, _l, ws in syn if any(w in t.lower() for w in ws)}
        same = qcodes & rcodes
        if qv and str(r.report_id) in data:
            v = data[str(r.report_id)][1]
            sim = sum(a * b for a, b in zip(qv[0], v))
            method = "EMBEDDING"
        else:
            sim = _cos_counter(qg, _grams(t))
            method = "LEXICAL"
        score = sim + (0.25 if same else 0)
        scored.append((score, sim, method, r, same))
    scored.sort(key=lambda x: -x[0])
    floor = 0.55 if qv else 0.12
    top = [x for x in scored if x[1] >= floor or x[4]][:k]
    cust = {c.customer_id: c.canonical_name for c in db.scalars(select(Customer).where(Customer.org_id == org_id))} if top else {}
    devs = {d.device_id: d for d in db.scalars(select(Device).where(Device.device_id.in_([x[3].device_id for x in top if x[3].device_id])))} if top else {}
    std = {m.model_id: m.standard_name for m in db.scalars(select(EquipmentModel).where(EquipmentModel.org_id == org_id))} if devs else {}
    items = [{"report_id": str(r.report_id), "code": f"SR-{r.report_no:04d}", "date": r.occurred_at.isoformat() if r.occurred_at else None,
              "customer": cust.get(r.customer_id), "model": (std.get(devs[r.device_id].model_id) or devs[r.device_id].model) if r.device_id in devs else None,
              "symptom": r.symptom, "cause": r.confirmed_cause or r.suspected_cause, "action": r.action, "outcome": r.outcome,
              "similarity": round(sim, 3), "method": method, "same_symptom_class": [labels.get(c, c) for c in sorted(same)],
              "link": f"/reports/{r.report_id}"} for score, sim, method, r, same in top]
    return {"method": "EMBEDDING" if qv else "LEXICAL", "query_symptom_class": [labels.get(c, c) for c in sorted(qcodes)], "items": items,
            "note": "유사도는 계산값(근거 = 각 원본 리포트). 비슷한 사례가 같은 원인이라는 뜻은 아니다 — 조치 전 원본 확인."}
