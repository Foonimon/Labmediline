"""규칙 기반 planner (planner-0.1.0): 대화문 + 세션 맥락 → 병원/장비 식별 → 필수 조회 계획.

중요한 검색을 모델 자유 판단에 맡기지 않는다. 병원·장비·업무 신호가 있으면 필수 조회를 선실행한다.
"""
import re
import uuid

from sqlalchemy.orm import Session

from ..identify import devices_for, find_customer_mentions
from ..ingest.extract import KNOWN_MODELS, norm_key

PLANNER_VERSION = "planner-0.1.0"

QC_WORDS = ["qc", "큐씨", "정도관리", "정도 관리", "control"]
CAL_WORDS = ["cal", "캘리", "보정", "교정", "calibration"]
ISSUE_WORDS = ["이상", "오류", "에러", "고장", "벗어", "초과", "불량", "문제", "증상", "재발", "안돼", "안 돼", "지연", "실패", "높", "낮", "튀"]
HISTORY_WORDS = ["이력", "기록", "전에", "이전", "지난", "히스토리", "언제"]
REGION_WORDS = ["서울", "강남", "수원", "경기", "인천", "연수", "부산", "해운대", "대전", "유성"]
LEXICON = ["QC", "HbA1c", "CRP", "TSH", "T4", "상한", "초과", "부팅", "카트리지", "인식", "터치", "프린터", "전송", "온도", "시약", "광학부", "lot", "재발"]


def _has(text: str, words) -> bool:
    t = text.lower()
    return any(w.lower() in t for w in words)


def detect_models(text: str, extra: list[str] | None = None) -> list[str]:
    """대화문 속 장비 모델명. extra: DB 에 등록된 해당 거래처 장비 모델(실자료 모델명) — 3자 이상, 긴 이름 우선."""
    # Match complete alphanumeric model tokens, including known hyphen/space variants;
    # do not match AU480 inside AU4800 or 3100 inside 13100.
    # Enumerate contiguous ASCII model-token spans, not arbitrary substrings.
    # This matches cobas e411 and LX 7180, but never AU480 within AU4800.
    tokens = set()
    max_len = max((len(k) for m in [*KNOWN_MODELS, *(extra or [])] for k in model_keys(m)), default=0)
    for match in re.finditer(r"[A-Za-z0-9]+(?:[- ][A-Za-z0-9]+)*", text):
        # Hyphenated tokens stay intact: a suffix cannot become a different model.
        parts = list(re.finditer(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", match.group()))
        for i, first in enumerate(parts):
            for last in parts[i:]:
                key = norm_key(match.group()[first.start():last.end()])
                if len(key) > max_len:
                    break
                tokens.add(key)
    out = [m for m in KNOWN_MODELS if norm_key(m) in tokens]
    for m in sorted(set(extra or []), key=lambda x: -len(norm_key(x))):
        if m in out:
            continue
        for k in model_keys(m):
            if k in tokens and not any(k == norm_key(o) for o in out if o not in (extra or [])):
                out.append(m)
                break
    return out


def model_keys(m: str) -> list[str]:
    """실자료 장비명('뇨화학분석기, UroMeter-720' 등)은 전체 이름과 쉼표·괄호로 나뉜 부분(4자 이상, 영문/숫자 포함)을 모두 키로 쓴다."""
    keys = [norm_key(m)]
    for part in re.split(r"[,(/]", m):
        k = norm_key(part)
        if len(k) >= 4 and re.search(r"[a-z0-9]", k) and k not in keys:
            keys.append(k)
    return [k for k in keys if len(k) >= 3]


def keywords(text: str) -> list[str]:
    t = text.lower()
    return [w for w in LEXICON if w.lower() in t]


# 거래처가 바뀌면 초기화하는 식별 키. 업무 상태(task·승인 대기·직전 모델·조회 범위 등)는
# 거래처 전환으로 지우지 않는다(A33 §3.2 — 복수 업무 목표·승인 대기 보존).
ENTITY_KEYS = ("customer_id", "device_id", "chosen")


def _switch_customer(ctx: dict, customer_id: str, **extra) -> dict:
    return {**{k: v for k, v in ctx.items() if k not in ENTITY_KEYS}, "customer_id": customer_id, **extra}


def plan(db: Session, org_id, allowed: set, text: str, session_ctx: dict | None, choice: dict | None = None) -> dict:
    ctx = dict(session_ctx or {})
    p = {"version": PLANNER_VERSION, "signals": {"qc": _has(text, QC_WORDS), "cal": _has(text, CAL_WORDS), "issue": _has(text, ISSUE_WORDS),
                                                  "history": _has(text, HISTORY_WORDS)},
         "customer": None, "devices": [], "status": "OK", "question": None, "options": [], "retrievals": [], "context_reused": False,
         "keywords": keywords(text)}
    # --- 거래처 식별
    if choice and choice.get("customer_id"):
        cid = uuid.UUID(choice["customer_id"])
        if cid not in allowed:
            p["status"] = "DENIED"
            return p
        ctx = _switch_customer(ctx, str(cid), chosen=True)
    mentions = find_customer_mentions(db, org_id, text) if not (choice and choice.get("customer_id")) else []
    if not mentions and not (choice and choice.get("customer_id")):
        from ..identify import fuzzy_customer_mentions  # 대략 찾기(부분 이름·초성·오타)

        fm = fuzzy_customer_mentions(db, org_id, text)
        if fm:
            hit_ids = {str(c.customer_id) for c in fm[0]["customers"]}
            cur = ctx.get("customer_id")
            # 대화 중 병원이 후보에 있고, 후보가 그 하나뿐이거나 직원이 이미 골랐던 병원이면 그대로 유지. 아니면 후보로 사용(여러 곳이면 되묻기)
            if cur and cur in hit_ids and (len(hit_ids) == 1 or ctx.get("chosen")):
                pass
            elif not cur or len(fm[0]["alias"]) >= 3:
                mentions = fm
                p["fuzzy"] = {"alias": fm[0]["alias"], "method": fm[0]["method"]}
    if mentions:
        cands = []
        for m in mentions:
            for c in m["customers"]:
                if c not in cands:
                    cands.append(c)
        # 같은 병원이 용도별로 나뉜 거래처(예: '…병원*' / '…병원_시약*')는 부르는 이름이 같으므로 함께 후보로 → 되묻기
        if cands and not (ctx.get("chosen") and ctx.get("customer_id") in {str(c.customer_id) for c in cands}):
            from ..identify import _alias_rows
            from ..ingest.extract import norm_key as _nk
            from ..names import display_forms as _df

            base = {_nk(f) for c in cands for f in _df(c.canonical_name)}
            for _, c2 in _alias_rows(db, org_id):
                if c2 not in cands and base & {_nk(f) for f in _df(c2.canonical_name)}:
                    cands.append(c2)
        # 지역 단서로 동명 병원 좁히기
        regions = [r for r in REGION_WORDS if r in text]
        if len(cands) > 1 and regions:
            narrowed = [c for c in cands if any(r in c.region for r in regions)]
            if narrowed:
                cands = narrowed
        visible = [c for c in cands if c.customer_id in allowed]
        if len(visible) > 1 and len(mentions) == 1 and ctx.get("chosen"):
            prior = [c for c in visible if str(c.customer_id) == ctx.get("customer_id")]
            if len(prior) == 1:
                visible = prior
                p["context_reused"] = True
        if cands and not visible:
            p["status"] = "DENIED"
            p["denied_names"] = sorted({c.canonical_name for c in cands})
            return p
        if len(visible) > 1:
            p["status"] = "AMBIGUOUS"
            p["question"] = (f"‘{p['fuzzy']['alias']}’ 와 비슷한 거래처가 여러 곳입니다. 어느 병원인가요? (고르시면 다음부터 이 이름으로 바로 찾습니다)"
                             if p.get("fuzzy") else "같은 이름의 거래처가 여러 곳입니다. 어느 병원인가요?")
            from sqlalchemy import func, select as _sel
            from ..models import Device as _Dv

            cnt = dict(db.execute(_sel(_Dv.customer_id, func.count()).where(_Dv.customer_id.in_([c.customer_id for c in visible])).group_by(_Dv.customer_id)).all())
            visible.sort(key=lambda c: -cnt.get(c.customer_id, 0))  # 장비 많은 곳 먼저
            p["options"] = [{"customer_id": str(c.customer_id), "label": c.canonical_name + (f" ({c.region})" if c.region else "") + f" · 장비 {cnt.get(c.customer_id, 0)}대"}
                            for c in visible]
            return p
        cust = visible[0]
        if ctx.get("customer_id") != str(cust.customer_id):
            ctx = _switch_customer(ctx, str(cust.customer_id))  # 변경 신호 → 재식별 (장비 맥락만 초기화)
    elif ctx.get("customer_id"):
        p["context_reused"] = True  # 앞선 턴의 확정 병원 ID 재사용
    if not ctx.get("customer_id"):
        p["status"] = "NO_CONTEXT"
        return p
    cid = uuid.UUID(ctx["customer_id"])
    if cid not in allowed:
        p["status"] = "DENIED"
        return p
    from ..models import Customer

    cust = db.get(Customer, cid)
    if not cust or cust.org_id != org_id or not cust.active:
        p["status"] = "DENIED"
        return p
    p["customer"] = {"customer_id": str(cust.customer_id), "name": cust.canonical_name, "region": cust.region}
    # --- 장비 식별
    devs = devices_for(db, cid)
    active_ids = {str(d.device_id) for d in devs if d.status == "ACTIVE"}
    if ctx.get("device_id") and ctx["device_id"] not in active_ids:
        ctx.pop("device_id", None)
    if choice and choice.get("device_id"):
        sel = [d for d in devs if str(d.device_id) == choice["device_id"] and d.status == "ACTIVE"]
        if sel:
            ctx["device_id"] = choice["device_id"]
    serial_hits = [d for d in devs if norm_key(d.serial_no) in norm_key(text)]
    models = detect_models(text, [d.model for d in devs])
    chosen = []
    if serial_hits:
        chosen = serial_hits
        ctx["device_id"] = str(serial_hits[0].device_id) if len(serial_hits) == 1 else None
    elif models:
        chosen = [d for d in devs if d.model in models]
        if len(chosen) == 1:
            ctx["device_id"] = str(chosen[0].device_id)
        elif ctx.get("device_id") and any(str(d.device_id) == ctx["device_id"] for d in chosen):
            chosen = [d for d in chosen if str(d.device_id) == ctx["device_id"]]
        else:
            ctx.pop("device_id", None)
            if len(chosen) > 1:
                p["device_question"] = f"{cust.canonical_name}에 {models[0]} 장비가 {len(chosen)}대 있습니다. 일련번호를 알려주시면 좁혀서 조회합니다. (아래에 장비별로 분리해 표시)"
                p["device_options"] = [{"device_id": str(d.device_id), "label": f"{d.model} {d.serial_no}"} for d in chosen]
    elif ctx.get("device_id"):
        chosen = [d for d in devs if str(d.device_id) == ctx["device_id"]]
    p["devices"] = [{"device_id": str(d.device_id), "model": d.model, "serial_no": d.serial_no} for d in chosen]
    # --- 필수 조회 계획 (병원 확정 시 항상 승인 이력, 장비+QC/Cal/이상 신호 시 QC·Cal 필수)
    sig = p["signals"]
    p["retrievals"].append({"tool": "search_service_history", "args": {"customer_id": str(cid), **({"device_id": p["devices"][0]["device_id"]} if len(p["devices"]) == 1 else {}), "limit": 10},
                            "reason": "병원 식별 → 승인 서비스 이력 필수 조회"})
    if chosen and (sig["qc"] or sig["issue"] or sig["history"] or models or serial_hits):
        for d in chosen:
            p["retrievals"].append({"tool": "get_qc_history", "args": {"device_id": str(d.device_id)}, "reason": f"{d.model} {d.serial_no} QC 필수 조회"})
    if chosen and (sig["cal"] or sig["qc"] or sig["issue"]):
        for d in chosen:
            p["retrievals"].append({"tool": "get_cal_history", "args": {"device_id": str(d.device_id)}, "reason": f"{d.model} {d.serial_no} Cal 조회"})
    p["retrievals"].append({"tool": "get_customer_profile", "args": {"customer_id": str(cid)}, "reason": "거래처 설치 장비·매출(참고) 조회", "as": "profile"})
    p["retrievals"].append({"tool": "search_consultations", "args": {"customer_id": str(cid), "limit": 5}, "reason": "거래처 상담·통화 이력 조회", "as": "consultations"})
    if (sig["issue"] or sig["qc"] or sig["cal"]) and p["keywords"]:
        p["retrievals"].append({"tool": "search_manuals", "args": {"query": " ".join(p["keywords"]), **({"model": chosen[0].model} if chosen else {}), "limit": 3},
                                "reason": "승인된 매뉴얼·SOP 조회", "as": "manuals"})
    if sig["issue"] and p["keywords"]:
        p["retrievals"].append({"tool": "search_service_history", "args": {"query": " ".join(p["keywords"]), "exclude_customer_id": str(cid), "limit": 3},
                                "reason": "권한 범위 내 타 거래처 유사 사례 (분리 표시)", "as": "similar_cases"})
    p["session_context"] = ctx
    return p


DRAFT_TRIGGERS = ["정상이라고", "연락 받았", "연락받았", "조치했", "교체했", "세척했", "점검했", "점검 후", "방문했", "기록해", "저장해", "해결", "다녀왔"]


def wants_draft(text: str) -> bool:
    return _has(text, DRAFT_TRIGGERS)


MEMORY_RE = re.compile(r"^\s*(?:기억해\s*(?:줘|둬)?|메모해\s*(?:줘|둬)?)\s*[:：]?\s*(.+)$", re.S)


def memory_command(text: str) -> str | None:
    m = MEMORY_RE.match(text)
    return m.group(1).strip()[:500] if m else None
