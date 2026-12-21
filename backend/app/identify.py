"""거래처·장비 식별 (조직 범위 + 직원 접근 범위 내 파라미터 SQL).

반환 status: OK | AMBIGUOUS | EMPTY | DENIED
"""
import difflib
import re
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from .ingest.extract import norm_key
from .models import Customer, CustomerAlias, Device


def _cust_dict(c: Customer) -> dict:
    return {"customer_id": str(c.customer_id), "name": c.canonical_name, "region": c.region}


def _dev_dict(d: Device) -> dict:
    return {"device_id": str(d.device_id), "model": d.model, "serial_no": d.serial_no, "customer_id": str(d.customer_id)}


def _alias_rows(db: Session, org_id) -> list[tuple[CustomerAlias, Customer]]:
    q = select(CustomerAlias, Customer).join(Customer, Customer.customer_id == CustomerAlias.customer_id).where(
        CustomerAlias.org_id == org_id, Customer.active.is_(True)
    )
    return list(db.execute(q).all())


def resolve_customer(db: Session, org_id, name: str | None, region: str | None = None, allowed: set | None = None) -> dict:
    if not name:
        return {"status": "EMPTY", "candidates": [], "method": None}
    key = norm_key(name)
    rows = _alias_rows(db, org_id)
    custs = {}
    for a, c in rows:
        if a.normalized == key or norm_key(c.canonical_name) == key:
            custs[c.customer_id] = c
    method = "EXACT"
    if not custs:
        names = {a.normalized: c for a, c in rows} | {norm_key(c.canonical_name): c for _, c in rows}
        close = difflib.get_close_matches(key, list(names), n=3, cutoff=0.8)
        for k in close:
            custs[names[k].customer_id] = names[k]
        method = "FUZZY"
    if region and len(custs) > 1:
        rk = norm_key(region)
        narrowed = {i: c for i, c in custs.items() if norm_key(c.region) == rk or rk in norm_key(c.region) or norm_key(c.region) in rk}
        if narrowed:
            custs = narrowed
    elif region and len(custs) == 1:
        c = next(iter(custs.values()))
        rk = norm_key(region)
        if rk and not (rk in norm_key(c.region) or norm_key(c.region) in rk):
            method = method + "+REGION_MISMATCH"
    cands = list(custs.values())
    if allowed is not None:
        visible = [c for c in cands if c.customer_id in allowed]
        if cands and not visible:
            return {"status": "DENIED", "candidates": [], "method": method}
        cands = visible
    if not cands:
        return {"status": "EMPTY", "candidates": [], "method": method}
    if len(cands) > 1:
        return {"status": "AMBIGUOUS", "candidates": [_cust_dict(c) for c in cands], "method": method}
    return {"status": "OK", "customer_id": str(cands[0].customer_id), "candidates": [_cust_dict(cands[0])], "method": method}


def find_customer_mentions(db: Session, org_id, text: str) -> list[dict]:
    """자유 대화문에서 별칭 언급을 찾는다 (긴 별칭 우선). 같은 별칭이 여러 거래처면 모두 반환."""
    from .names import display_forms

    t = norm_key(text)
    rows = _alias_rows(db, org_id)
    # 저장된 별칭 + 거래처명에서 바로 계산한 부르는 이름(재적재 없이 규칙 개선 반영: '…병원_시약*' → '…병원')
    keys: list[tuple[str, Customer]] = [(a.normalized, c) for a, c in rows]
    for c in {c.customer_id: c for _, c in rows}.values():
        keys.extend((norm_key(f), c) for f in display_forms(c.canonical_name))
    found: dict[str, list[Customer]] = {}
    for k0, c in sorted(keys, key=lambda r: -len(r[0])):
        if len(k0) >= 3 and k0 in t:
            # 더 긴 별칭에 이미 포함된 짧은 별칭은 무시
            if any(k0 in k and k0 != k for k in found):
                continue
            found.setdefault(k0, [])
            if c not in found[k0]:
                found[k0].append(c)
    if not found:  # 부분 이름: 등록명 'JS노송병원*' 을 직원은 '노송병원'으로 부름 → 기관명 토큰이 별칭 안에 들어 있으면 후보(여러 곳이면 planner 가 되묻는다)
        for tok in dict.fromkeys(norm_key(m) for m in PART_RE.findall(text)):
            if len(tok) < 4:
                continue
            for a, c in rows:
                if a.normalized and tok in a.normalized and tok != a.normalized:
                    found.setdefault(tok, [])
                    if c not in found[tok]:
                        found[tok].append(c)
    out = []
    for alias, cs in found.items():
        out.append({"alias": alias, "customers": cs})
    return out


PART_RE = re.compile(r"[가-힣A-Za-z0-9]{2,}?(?:요양병원|병원|의원|내과|외과|소아과|이비인후과|산부인과|정형외과|의료원|센터|클리닉|검진원)")


def devices_for(db: Session, customer_id) -> list[Device]:
    return list(db.scalars(select(Device).where(Device.customer_id == customer_id).order_by(Device.model, Device.serial_no)))


def device_customer_at(db: Session, device: Device, on_date=None):
    """장비 이전 이력(TRANSFER)을 반영한 특정 일자의 설치 거래처."""
    from .models import DeviceEvent

    evs = list(db.scalars(select(DeviceEvent).where(DeviceEvent.device_id == device.device_id, DeviceEvent.event_type == "TRANSFER").order_by(DeviceEvent.event_date)))
    if not evs or on_date is None:
        return device.customer_id
    cust = evs[0].from_customer_id or device.customer_id
    for e in evs:
        if e.event_date <= on_date:
            cust = e.to_customer_id
    return cust


def resolve_device(db: Session, org_id, customer_id, model: str | None, serial: str | None, on_date=None) -> dict:
    if serial:
        key = serial.upper().replace(" ", "")
        d = db.scalar(select(Device).where(Device.org_id == org_id, Device.serial_no == key))
        method = "SERIAL"
        if d is None:
            serials = {x.serial_no: x for x in db.scalars(select(Device).where(Device.org_id == org_id))}
            close = difflib.get_close_matches(key, list(serials), n=1, cutoff=0.85)
            if close:
                d = serials[close[0]]
                method = "SERIAL_FUZZY"
        if d is None:
            return {"status": "EMPTY", "candidates": [], "method": method, "reason": "serial_not_found"}
        res = {"status": "OK", "device_id": str(d.device_id), "candidates": [_dev_dict(d)], "method": method}
        if customer_id and str(device_customer_at(db, d, on_date)) != str(customer_id):
            res["conflict"] = "SERIAL_BELONGS_TO_OTHER_CUSTOMER"
        if model and d.model.upper() != model.upper():
            from .names import same_model
            if same_model(model, d.model):   # Owner 2026-12-21: 분류명 생략·표기 차이는 같은 장비로 추론 보완(모델 코드가 다르면 불일치 유지)
                res["model_inferred"] = {"written": model, "registered": d.model, "note": "분류명·표기 차이 — 등록 장비 모델로 추론 보완"}
            else:
                res["model_conflict"] = {"written": model, "registered": d.model}
        return res
    if not customer_id:
        return {"status": "EMPTY", "candidates": [], "method": None, "reason": "no_customer"}
    from .names import same_model
    devs = [d for d in devices_for(db, uuid.UUID(str(customer_id))) if not model or d.model.upper() == model.upper() or same_model(model, d.model)]
    if not devs:
        return {"status": "EMPTY", "candidates": [], "method": "MODEL", "reason": "no_device_for_model"}
    # 일련번호 없이 모델만으로는 확정하지 않는다 (동일 모델 복수 장비 가능). 후보만 제시.
    return {"status": "AMBIGUOUS" if len(devs) > 1 else "NEEDS_CONFIRM", "candidates": [_dev_dict(d) for d in devs], "method": "MODEL"}


# ---- 대략적인 거래처 찾기(정확·기관명 부분 일치로 못 찾았을 때만): 부분 이름 · 초성 · 오타 1글자 ----
_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_PARTICLE = re.compile(r"(?:에서는|에서|으로|에게|한테|이랑|하고|까지|부터|은|는|이|가|을|를|에|의|도|로|랑|야|요)$")
_STOP = {"지금", "그럼", "그리고", "장비", "이름", "뭐지", "뭐야", "알려줘", "확인", "혹시", "어디", "무슨", "어떤", "모델", "시리얼", "제조사", "병원", "의원",
         "센터", "거래처", "기억해", "오늘", "내일", "어제", "이번", "다음", "결과", "리포트", "서비스", "점검", "수리", "방문", "교체", "설치", "생화학", "혈액학",
         "면역", "소변", "검사", "분석기", "장비는", "몇대", "어떻게", "있어", "없어", "해줘", "줘", "우리", "회사"}


def choseong(s: str) -> str:
    out = []
    for ch in s:
        o = ord(ch) - 0xAC00
        out.append(_CHO[o // 588] if 0 <= o < 11172 else ch)
    return "".join(out)


def _tokens(text: str) -> list[str]:
    toks = []
    for w in re.findall(r"[가-힣ㄱ-ㅎA-Za-z0-9]+", text):
        w = norm_key(w)
        for _ in range(2):
            w2 = _PARTICLE.sub("", w)
            if len(w2) >= 2:
                w = w2
        if len(w) >= 2 and w not in _STOP and not w.isdigit():
            toks.append(w)
    return sorted(dict.fromkeys(toks), key=len, reverse=True)


def fuzzy_customer_mentions(db: Session, org_id, text: str, limit: int = 5) -> list[dict]:
    """반환: [{"alias": 입력 토큰, "customers": [...], "method": PARTIAL|CHOSEONG|TYPO}] — 가장 그럴듯한 토큰 1개만."""
    from .names import display_forms

    rows = _alias_rows(db, org_id)
    forms: list[tuple[str, Customer]] = []
    for a, c in rows:
        forms.append((a.normalized, c))
        forms.extend((norm_key(f), c) for f in display_forms(c.canonical_name))
    for tok in _tokens(text):
        method = "CHOSEONG" if re.fullmatch(r"[ㄱ-ㅎ]+", tok) else "PARTIAL"
        hit: list[Customer] = []
        for f, c in forms:
            key = choseong(f) if method == "CHOSEONG" else f
            if f and tok in key and c not in hit:
                hit.append(c)
        if not hit and method == "PARTIAL" and len(tok) >= 3 and re.search(r"[가-힣]", tok):  # 오타 1글자 정도
            n = len(tok)
            for f, c in forms:
                if c in hit or len(f) < n:
                    continue
                if any(difflib.SequenceMatcher(None, tok, f[i:i + n]).ratio() >= (0.75 if n >= 4 else 0.66) for i in range(len(f) - n + 1)):
                    hit.append(c)
            method = "TYPO"
        if hit and len(hit) <= (3 if len(tok) == 2 else limit):
            return [{"alias": tok, "customers": hit, "method": method}]
    return []


def learn_alias(db: Session, org_id, customer_id, alias: str) -> bool:
    """직원이 되묻기에서 고른 거래처에 그때 쓴 이름을 별칭으로 저장(다음부터 바로 찾음). 이미 있으면 무시."""
    k = norm_key(alias)
    if len(k) < 2 or re.fullmatch(r"[ㄱ-ㅎ]+", k):
        return False
    if db.scalar(select(CustomerAlias).where(CustomerAlias.customer_id == customer_id, CustomerAlias.normalized == k)):
        return False
    db.add(CustomerAlias(org_id=org_id, customer_id=customer_id, alias=alias.strip()[:200], normalized=k))
    return True
