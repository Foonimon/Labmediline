"""의미 기반 사례 검색(기획서 v2.4 §2 '필수 항목', Owner 2026-12-15 "꼭 필요해", 부록 A-2).

증상 표현이 달라도 비슷한 과거 수리 사례를 찾는다(예: "전원이 안 켜짐" → "부팅 불가").
- 1순위 EMBEDDING: Gemini 임베딩(OpenAI 호환 /embeddings, GEMINI_EMBEDDING_MODEL)으로 리포트(증상·원인·조치)와 질문을 벡터화해
  코사인 유사도로 찾는다. 하루 비용 상한 경로(gemini_budget)를 따르고 비용을 기록한다.
- 2순위 LEXICAL(키 없음·상한 차단·오류): 글자 2·3-gram 유사도 + 증상 사전(CBR 동의어 분류)이 같으면 가산.
- 저장(migration 없음 — pgvector 는 §19-D13 Owner 승인 대상): 저장 볼륨 파일 캐시 storage/semantic/<org>.json
  {report_id: [텍스트 해시, base64(float32 벡터)]}. 리포트 내용이 바뀌면 해시가 달라져 다시 계산. 지우면 다시 만들어짐(정본 아님).
- 결과는 원본 리포트(번호·id·날짜·거래처·모델·증상·조치·결과)를 근거로 함께 돌려준다. 거래처 권한 범위 안만.
- 지시서 §8.3(2026-12-16): 캐시 v2 = {v, model(임베딩 모델 ID), dim, items: {report_id: [내용 해시, 개정, 벡터]}}.
  모델·차원이 다른 캐시나 현재 리포트 내용과 해시가 다른 벡터는 쓰지 않는다(그 리포트는 키워드 비교).
  밀린 색인이 많으면 검색 응답을 기다리게 하지 않고 기존 작업 큐(SEMANTIC_REFRESH)로 넘긴다.
  결과 방식 표시: EMBEDDING(전부 벡터) · LEXICAL(전부 키워드) · HYBRID(섞임).
  질문 속 병원명·모델명(names.model_key — BS-360S = BS360S, ≠ BS-360E)을 찾아 범위를 좁히고 나머지(증상)로 비교한다.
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
from .names import display_forms, model_key, normalize_name

DIM = 768
BATCH = 64
CACHE_V = 2
SYNC_LIMIT = 32        # 밀린 색인이 이 이하면 검색 중 바로(한 묶음), 넘으면 작업 큐로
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


def _meta() -> dict:
    return {"v": CACHE_V, "model": get_settings().gemini_embedding_model or "", "dim": DIM}


def _load(org_id) -> dict:
    """{report_id: (내용 해시, 개정, 벡터)} — 다른 임베딩 모델·차원·예전 형식 캐시는 버린다(쓰지 않음)."""
    m = _meta()
    key = (str(org_id), m["model"], m["dim"])
    if key not in _MEM:
        p = _path(org_id)
        data = {}
        if p.exists():
            try:
                raw = json.loads(p.read_text())
                if isinstance(raw, dict) and all(raw.get(k) == m[k] for k in ("v", "model", "dim")):
                    data = {rid: (h, rev, _unpack(b)) for rid, (h, rev, b) in (raw.get("items") or {}).items()}
            except (ValueError, TypeError, struct.error):
                data = {}
        _MEM[key] = data
    return _MEM[key]


def _save(org_id, data: dict) -> None:
    p = _path(org_id)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({**_meta(), "items": {rid: [h, rev, _pack(v)] for rid, (h, rev, v) in data.items()}}))
    tmp.replace(p)


def available() -> bool:
    from .providers import test_ai
    s = get_settings()
    return bool(test_ai.api_key("test_gemini") and (s.test_ai_enabled or TRANSPORT is not None) and s.gemini_embedding_model)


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


def _todo(reps, data) -> list:
    return [r for r in reps if _text(r) and data.get(str(r.report_id), ("",))[0] != _h(_text(r))]


def refresh(db, org_id, limit: int = 500) -> dict:
    """빠지거나 바뀐 리포트 벡터를 채운다(한 번에 최대 limit 건). 내용이 같고 개정만 바뀐 리포트는 개정 번호만 갱신."""
    reps = _reports(db, org_id, None)
    with _LOCK:
        data = _load(org_id)
        todo = [(str(r.report_id), _text(r), r.revision) for r in _todo(reps, data)][:limit]
        live = {str(r.report_id) for r in reps}
        stale = [k for k in data if k not in live]
        bumped = 0
        for r in reps:
            hit = data.get(str(r.report_id))
            if hit and hit[0] == _h(_text(r)) and hit[1] != r.revision:
                data[str(r.report_id)] = (hit[0], r.revision, hit[2])
                bumped += 1
    if not todo and not stale and not bumped:
        return {"indexed": len(data), "added": 0}
    vecs = _embed(org_id, [t for _, t, _ in todo]) if todo else []
    if vecs is None:
        return {"indexed": len(data), "added": 0, "embedding": "UNAVAILABLE"}
    with _LOCK:
        for (rid, t, rev), v in zip(todo, vecs):
            data[rid] = (_h(t), rev, v)
        for k in stale:
            data.pop(k, None)
        _save(org_id, data)
    return {"indexed": len(data), "added": len(vecs)}


def _enqueue_refresh(org_id) -> bool:
    """밀린 색인을 기존 작업 큐로(10분 단위 키로 중복 없음). 검색 요청 세션과 분리된 세션에서 커밋."""
    from datetime import datetime, timezone
    from . import jobs
    from .db import SessionLocal
    try:
        with SessionLocal() as s2:
            jobs.enqueue(s2, org_id=org_id, kind="SEMANTIC_REFRESH", ref_id=None,
                         key=f"semantic-refresh:{org_id}:{datetime.now(timezone.utc):%Y%m%d%H}{datetime.now(timezone.utc).minute // 10}")
            s2.commit()
        return True
    except Exception:  # noqa: BLE001 — 색인 예약 실패가 검색을 막지 않게(이번 검색은 키워드 비교로)
        return False


def execute_refresh(db, j) -> None:
    from . import jobs
    refresh(db, j.org_id, limit=5000)
    jobs.complete_in_tx(db)
    db.commit()


def _grams(t: str) -> Counter:
    t = re.sub(r"[^0-9a-z가-힣]+", "", (t or "").lower())
    return Counter([t[i:i + 2] for i in range(len(t) - 1)] + [t[i:i + 3] for i in range(len(t) - 2)])


def _cos_counter(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    dot = sum(v * b.get(k, 0) for k, v in a.items())
    return dot / (math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values())) or 1)


def _model_name(d: Device | None, std: dict) -> str | None:
    if not d:
        return None
    return std.get(d.model_id).standard_name if d.model_id in std else d.model


def _detect(query: str, custs: dict, model_keys: set) -> tuple[set, str | None, str]:
    """질문 속 병원명·모델명 찾기 → (거래처 id 집합, 모델 키, 나머지 질문). 모델은 앞뒤가 영숫자가 아닌 곳만(BS360 ≠ BS360S)."""
    qn = normalize_name(query)
    hit_c: dict = {}
    forms = {cid: {normalize_name(f) for f in display_forms(c.canonical_name) + [c.canonical_name]} for cid, c in custs.items()}
    for cid, fs in forms.items():
        for fn in fs:
            if len(fn) >= 3 and fn in qn:
                hit_c[cid] = max(hit_c.get(cid, 0), len(fn))
    best = max(hit_c.values(), default=0)
    cids = {cid for cid, n in hit_c.items() if n == best}
    qk = model_key(query)
    mk = None
    for key in sorted(model_keys, key=len, reverse=True):
        if len(key) < 3:
            continue
        for m in re.finditer(re.escape(key), qk):
            a, b = m.start(), m.end()
            if (a == 0 or not re.match(r"[A-Z0-9]", qk[a - 1])) and (b == len(qk) or not re.match(r"[A-Z0-9]", qk[b])):
                mk = key
                break
        if mk:
            break
    rest = []
    for tok in query.split():
        tn = normalize_name(tok)
        if mk and mk in model_key(tok):
            continue
        if cids and any(len(fn) >= 3 and fn in tn for cid in cids for fn in forms[cid]):
            continue
        rest.append(tok)
    return cids, mk, " ".join(rest).strip()


def search(db, org_id, allowed, query: str, k: int = 10, model: str | None = None) -> dict:
    """증상 비교(임베딩 우선, 안 되면 키워드) + 질문 속 병원·모델로 범위 좁히기. 현재 원본과 다른 벡터는 쓰지 않는다."""
    from . import cbr
    q = (query or "").strip()
    if not q:
        return {"method": None, "items": []}
    reps = _reports(db, org_id, allowed)
    std = {m.model_id: m for m in db.scalars(select(EquipmentModel).where(EquipmentModel.org_id == org_id))}
    devs = {d.device_id: d for d in db.scalars(select(Device).where(Device.org_id == org_id))}
    custs = {c.customer_id: c for c in db.scalars(select(Customer).where(Customer.org_id == org_id))
             if allowed is None or c.customer_id in allowed}
    rep_mk = {r.report_id: model_key(_model_name(devs.get(r.device_id), std)) for r in reps if r.device_id in devs}
    cids, auto_mk, rest = _detect(q, custs, {v for v in rep_mk.values() if v})
    mk = model_key(model) if model else auto_mk
    filters = {"customer": [custs[c].canonical_name for c in cids] or None, "model": (model or auto_mk) if mk else None,
               "symptom_query": rest or None}
    if mk:
        reps = [r for r in reps if rep_mk.get(r.report_id) == mk]
    if cids:
        reps = [r for r in reps if r.customer_id in cids]
    sq = rest or q                       # 병원·모델을 뺀 나머지(증상)로 비교 — 없으면 원문
    use_vec = available()
    index_note = None
    if use_vec:
        with _LOCK:
            pend = len(_todo(_reports(db, org_id, None), _load(org_id)))
        if pend and pend <= SYNC_LIMIT:
            refresh(db, org_id, SYNC_LIMIT)
        elif pend:
            index_note = f"색인 대기 {pend}건은 작업 큐에서 계산 중 — 이번 결과에서는 키워드 비교" if _enqueue_refresh(org_id) else f"색인 대기 {pend}건(키워드 비교)"
    qv = _embed(org_id, [sq[:2000]]) if use_vec else None
    with _LOCK:
        data = dict(_load(org_id))
    syn = [(s.code, s.label, [w.lower() for w in (s.synonyms or [])]) for s in cbr.symptom_dict(db, org_id)]
    qcodes = {c for c, _l, ws in syn if any(w in sq.lower() for w in ws)}
    labels = {c: l for c, l, _ in syn}
    qg = _grams(sq)
    scored = []
    for r in reps:
        t = _text(r)
        if not t:
            continue
        rcodes = {c for c, _l, ws in syn if any(w in t.lower() for w in ws)}
        same = qcodes & rcodes
        hit = data.get(str(r.report_id))
        if qv and hit and hit[0] == _h(t):            # 현재 원본 내용과 같은 벡터만
            sim, method, floor = sum(a * b for a, b in zip(qv[0], hit[2])), "EMBEDDING", 0.55
        else:
            sim, method, floor = _cos_counter(qg, _grams(t)), "LEXICAL", 0.12
        if sim >= floor or same or (not rest and (mk or cids)):   # 병원·모델만 물으면 그 범위 전체
            scored.append((sim + (0.25 if same else 0) + (0.3 if method == "EMBEDDING" else 0), sim, method, r, same))
    scored.sort(key=lambda x: -x[0])
    top = scored[:k]
    used = {x[2] for x in top}
    overall = "HYBRID" if len(used) > 1 or (qv and index_note) else ("EMBEDDING" if used == {"EMBEDDING"} else "LEXICAL")
    if not top:
        overall = "EMBEDDING" if qv and not index_note else ("HYBRID" if qv else "LEXICAL")
    items = []
    for _score, sim, method, r, same in top:
        d = devs.get(r.device_id)
        m = std.get(d.model_id) if d and d.model_id in std else None
        items.append({"report_id": str(r.report_id), "code": f"SR-{r.report_no:04d}", "revision": r.revision,
                      "date": r.occurred_at.isoformat() if r.occurred_at else None, "customer": custs[r.customer_id].canonical_name if r.customer_id in custs else None,
                      "model": _model_name(d, std), "manufacturer": (m.manufacturer if m else (d.manufacturer if d else None)),
                      "symptom": r.symptom, "cause": r.confirmed_cause or r.suspected_cause, "action": r.action, "outcome": r.outcome,
                      "similarity": round(sim, 3), "method": method, "same_symptom_class": [labels.get(c, c) for c in sorted(same)],
                      "link": f"/reports/{r.report_id}"})
    return {"method": overall, "filters": filters, "index": index_note or ("임베딩 사용 불가 — 키워드 비교" if not use_vec else None),
            "query_symptom_class": [labels.get(c, c) for c in sorted(qcodes)], "items": items,
            "note": "유사도는 계산값(근거 = 각 원본 리포트의 현재 개정). 비슷한 사례가 같은 원인이라는 뜻은 아니다 — 조치 전 원본 확인. "
                    "method: EMBEDDING=의미 벡터, LEXICAL=글자 비교, HYBRID=섞임(일부 리포트 색인 전·변경 직후)."}
