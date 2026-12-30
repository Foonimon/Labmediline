"""거래처·장비 기준 정보 정정/추가 요청 (Owner 2026-11-28).

배경: 고객사 Master(2026-02-06)는 Owner 가 직접 만든 초안이다. 직원이 채팅 중 잘못된 정보를 발견하면
채팅에서 바로 정정 요청을 만들고, 관리자 승인 시에만 정본(customers·devices)에 반영한다.
- 모델·규칙 추출기는 DB 를 직접 바꾸지 않는다: 요청 초안(DRAFT) → 직원 확인(PROPOSED) → 관리자 승인(APPLIED).
- 반영 직전 정본 값과 요청 당시 값이 다르면 반영하지 않는다(STALE, 다시 확인).
- 이전 값은 요청·감사 로그·이력 테이블(거래처명 변경 이력, 장비 이전 이벤트)에 보존한다. 원본 파일·후보는 건드리지 않는다.
- 미연결(설치처 미식별) 보류 장비는 그대로 둔다. 이후 이 요청(장비 추가)이나 검수 화면 정정으로 연결한다.
"""
import re
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .audit import audit
from .identify import find_customer_mentions, resolve_customer
from .ingest.extract import norm_key
from .models import (
    Customer,
    CustomerAlias,
    CustomerNameHistory,
    Device,
    DeviceEvent,
    EquipmentModel,
    MasterChangeRequest,
    User,
)

PARSER_VERSION = "rules-mc-1.0"

# 필드 정의: (대상, 키) → 표시명. attr:* 는 attributes JSON 키.
FIELDS = {
    "CUSTOMER": {"canonical_name": "거래처명", "region": "지역", "attr:account_manager": "담당자", "attr:note": "비고", "attr:check_flag": "확인 표시",
                 "active": "사용 여부(true/false)"},
    "DEVICE": {"serial_no": "S/N(일련번호)", "model": "장비명(모델)", "manufacturer": "제조사", "customer_id": "설치처(거래처)",
               "attr:installed_ym": "세팅(설치) 년월", "attr:manufactured_ym": "제조년월", "attr:category_major": "장비대분류",
               "attr:acquisition_type": "도입 형태", "attr:account_manager": "담당자", "attr:note": "비고", "status": "상태"},
}
CREATE_REQUIRED = {"CUSTOMER": ["canonical_name"], "DEVICE": ["customer_id", "model", "serial_no"]}
DEVICE_STATUS = {"ACTIVE", "INACTIVE", "DISPOSED"}

FIELD_HINTS = [  # (정규식, 대상, 필드)
    (r"s\s*/\s*n|시리얼|일련\s*번호|serial", "DEVICE", "serial_no"),
    (r"설치\s*(?:처|병원|된\s*병원|거래처)|어느\s*병원에\s*있", "DEVICE", "customer_id"),
    (r"세팅\s*(?:년월|일)|설치\s*(?:년월|일자|일|날짜)", "DEVICE", "attr:installed_ym"),
    (r"제조\s*(?:년월|일)", "DEVICE", "attr:manufactured_ym"),
    (r"도입\s*형태|임대|구매\s*형태", "DEVICE", "attr:acquisition_type"),
    (r"제조사", "DEVICE", "manufacturer"),
    (r"장비\s*명|모델\s*명|모델이|모델을|장비\s*(?:를|을|가|이)?\s*\S+\s*(?:으로|로)\s*(?:바꿔|바꿨|바뀌|교체|변경)|(?:으로|로)\s*(?:장비\s*)?교체", "DEVICE", "model"),
    (r"거래처\s*(?:명|이름)|병원\s*(?:명|이름)|상호", "CUSTOMER", "canonical_name"),
    (r"지역", "CUSTOMER", "region"),
    (r"담당\s*자|담당\s*직원", None, "attr:account_manager"),
]
CORRECT_WORDS = ["잘못", "틀렸", "틀려", "틀린", "정정", "수정해", "수정 해", "수정 요청", "바꿔", "바꿨", "바뀌었", "바뀜", "교체했", "교체됐", "교체 했", "변경했", "변경됐", "변경해", "변경 해", "고쳐", "아니고", "아니라", "오기", "오타"]
CREATE_RE = re.compile(r"(?:장비|거래처|병원)\s*(?:를|을)?\s*(?:새로\s*)?(?:추가|등록|신규\s*등록)\s*(?:해|요청|부탁)|신규\s*(?:거래처|장비)|새\s*(?:거래처|장비)\s*(?:등록|추가)|새로\s*설치")
REPLACE_RE = re.compile(r"교체|바꿨|바뀌었|바뀜|새\s*장비|새로\s*들어|들어왔|변경됐|변경했")
TYPO_RE = re.compile(r"잘못|틀렸|틀려|틀린|오타|오기|아니고|아니라")
INFO_RE = re.compile(r"(?:정보|등록\s*내용|마스터|master)\s*(?:가|이)?\s*(?:잘못|틀)", re.I)
PARTICLE_TAIL = re.compile(r"(?:이에요|예요|입니다|이야|이다|이고|으로|라고|이라고|야|임|로|이|가|을|를|은|는|에|요|임다)$")
NEW_VALUE_RES = [
    re.compile(r"(?:실제로?는|실제\s*값은|맞는\s*(?:건|거는|값은|번호는)|정확히는|올바른\s*(?:건|값은)|원래는|정확한\s*(?:건|값은))\s*[\"'“‘]?([^\s,.\"'”’]+)"),
    re.compile(r"[\"'“‘]?([^\s,.\"'”’]+?)[\"'”’]?\s*(?:으로|로)\s*(?:바꿔|바꿨|바뀌|교체|수정|변경|정정|고쳐)"),
]
SERIAL_RE = re.compile(r"(?:s\s*/\s*n|시리얼|일련\s*번호)\s*(?:은|는|이|가|:)?\s*([A-Za-z0-9][A-Za-z0-9\-]{3,})", re.I)
NOT_RE = re.compile(r"([^\s,.]+?)\s*(?:이|가)?\s*아니(?:고|라|구)\s*[\"'“‘]?([^\s,.\"'”’]+)")


def _clean(v: str | None) -> str | None:
    if not v:
        return None
    v = v.strip().strip("\"'“”‘’")
    for _ in range(2):
        v2 = PARTICLE_TAIL.sub("", v)
        if len(v2) >= 2:
            v = v2
    return v or None


def detect(text: str) -> str | None:
    """정정/추가 의도. 업무 증상 보고(QC 수치가 잘못 나왔어 등)와 구분하기 위해 필드 단서가 함께 있어야 UPDATE 로 본다."""
    t = text.lower()
    if CREATE_RE.search(text):
        return "CREATE"
    has_corr = any(w in t for w in CORRECT_WORDS)
    has_field = any(re.search(rx, t, re.I) for rx, _, _ in FIELD_HINTS)
    if has_corr and (has_field or INFO_RE.search(text)):
        return "UPDATE"
    return None


def _cur_value(obj, field: str):
    if obj is None:
        return None
    if field.startswith("attr:"):
        return (obj.attributes or {}).get(field[5:])
    v = getattr(obj, field)
    return str(v) if isinstance(v, uuid.UUID) else v


def _label(db: Session, target_type: str, obj) -> str | None:
    if obj is None:
        return None
    if target_type == "CUSTOMER":
        return f"{obj.canonical_name}" + (f" ({obj.region})" if obj.region else "")
    c = db.get(Customer, obj.customer_id)
    return f"{obj.model} {obj.serial_no} · {c.canonical_name if c else '?'}"


def parse(db: Session, org_id, allowed: set, text: str, session_ctx: dict | None) -> dict:
    """규칙 기반 요청 초안. 확신 없는 값은 비워 두고 직원이 카드에서 채운다(추측으로 채우지 않음)."""
    kind = detect(text) or "UPDATE"
    notes: list[str] = []
    out = {"kind": kind, "target_type": None, "target_id": None, "changes": {}, "notes": notes, "options": []}
    t = text.lower()
    # 대상 거래처
    cust = None
    ments = [c for m in find_customer_mentions(db, org_id, text) for c in m["customers"] if c.customer_id in allowed]
    ments = list({c.customer_id: c for c in ments}.values())
    if len(ments) == 1:
        cust = ments[0]
    elif len(ments) > 1:
        notes.append("언급된 거래처가 여러 곳 — 카드에서 대상 선택")
    elif (session_ctx or {}).get("customer_id"):
        cid = uuid.UUID(session_ctx["customer_id"])
        if cid in allowed:
            cust = db.get(Customer, cid)
            notes.append("앞선 대화의 거래처를 대상으로 사용")
    # 대상 장비: 문장에 있는 기존 S/N
    tk = norm_key(text)
    dev_q = select(Device).where(Device.org_id == org_id, Device.customer_id.in_(allowed))
    if cust:
        dev_q = dev_q.where(Device.customer_id == cust.customer_id)
    devs = list(db.scalars(dev_q))
    serial_hits = [d for d in devs if len(norm_key(d.serial_no)) >= 4 and norm_key(d.serial_no) in tk]
    hinted = [(tt, f) for rx, tt, f in FIELD_HINTS if re.search(rx, t, re.I)]
    field_target = next((tt for tt, _ in hinted if tt), None)
    from .harness.planner import detect_models as _dm
    model_hit = bool(cust and _dm(text, [d.model for d in devs if d.customer_id == cust.customer_id]))
    target_type = "DEVICE" if (serial_hits or field_target == "DEVICE" or "장비" in text or (model_hit and field_target != "CUSTOMER")) else "CUSTOMER" if (cust or field_target == "CUSTOMER") else None
    if kind == "CREATE":
        target_type = "DEVICE" if "장비" in text or "설치" in text else "CUSTOMER"
    out["target_type"] = target_type
    if kind == "UPDATE":
        if target_type == "DEVICE":
            dev = serial_hits[0] if len(serial_hits) == 1 else None
            if not dev and cust:
                from .harness.planner import detect_models
                models = detect_models(text, [d.model for d in devs])
                pool = [d for d in devs if d.customer_id == cust.customer_id and (not models or d.model in models)]
                if len(pool) == 1:
                    dev = pool[0]
                elif (session_ctx or {}).get("device_id") and any(str(d.device_id) == session_ctx["device_id"] for d in pool):
                    dev = next(d for d in pool if str(d.device_id) == session_ctx["device_id"])
                    notes.append("앞선 대화의 장비를 대상으로 사용")
                else:
                    out["options"] = [{"device_id": str(d.device_id), "label": f"{d.model} {d.serial_no}"} for d in pool[:30]]
                    if pool:
                        notes.append(f"대상 장비 후보 {len(pool)}대 — 카드에서 선택")
            out["target_id"] = str(dev.device_id) if dev else None
            target_obj = dev
        elif target_type == "CUSTOMER":
            out["target_id"] = str(cust.customer_id) if cust else None
            target_obj = cust
        else:
            target_obj = None
    else:
        target_obj = None
    # 필드·새 값
    field = next((f for tt, f in hinted if tt in (None, target_type)), None)
    new = None
    m = NOT_RE.search(text)
    if m:
        old_txt, new_txt = _clean(m.group(1)), _clean(m.group(2))
        if target_obj is not None and old_txt and field is None:  # "A 아니고 B": A 가 현재 값과 같은 필드 추정
            for f in FIELDS[target_type]:
                cv = _cur_value(target_obj, f)
                if cv is not None and norm_key(str(cv)) == norm_key(old_txt):
                    field = f
        new = new_txt
    for rx in NEW_VALUE_RES:
        if new:
            break
        mm = rx.search(text)
        if mm:
            new = _clean(mm.group(1))
    if field == "customer_id" and new:  # 설치처: 새 값은 거래처명 → ID
        r = resolve_customer(db, org_id, new, allowed=allowed)
        if r["status"] == "OK":
            out["changes"]["customer_id"] = {"new": r["customer_id"], "new_label": r["candidates"][0]["name"]}
            new = None
        else:
            notes.append(f"설치처 '{new}' 를 Master 에서 찾지 못함({r['status']}) — 카드에서 거래처 선택 또는 거래처 추가 요청")
            new = None
    if field and new and field != "customer_id":
        if field == "serial_no" and target_obj is not None and norm_key(new) == norm_key(target_obj.serial_no):
            notes.append("새 S/N 이 현재 값과 같아 비워 둠 — 카드에서 입력")
        else:
            out["changes"][field] = {"new": new}
    elif field and field not in out["changes"]:
        out["changes"][field] = {"new": None}
        notes.append("새 값을 문장에서 확정하지 못함 — 카드에서 입력")
    if kind == "CREATE" and target_type == "DEVICE":
        from .harness.planner import detect_models
        sm = SERIAL_RE.search(text)
        out["changes"]["serial_no"] = {"new": sm.group(1) if sm else None}
        models = detect_models(text, [d.model for d in devs] + [m.standard_name for m in db.scalars(select(EquipmentModel).where(EquipmentModel.org_id == org_id))])
        out["changes"]["model"] = {"new": models[0] if len(models) == 1 else None}
        if cust:
            out["changes"]["customer_id"] = {"new": str(cust.customer_id), "new_label": cust.canonical_name}
        notes[:] = [n for n in notes if "새 값" not in n] + [f"{FIELDS['DEVICE'][f]} 비어 있음 — 카드에서 입력" for f in CREATE_REQUIRED["DEVICE"]
                                                       if not (out["changes"].get(f) or {}).get("new")]
    if kind == "CREATE" and target_type == "CUSTOMER":
        nm = re.search(r"[\"'“‘]([^\"'”’]{2,60})[\"'”’]", text)
        out["changes"] = {"canonical_name": {"new": nm.group(1).strip() if nm else None}, "region": {"new": None}}
        notes[:] = [] if nm else ["새 거래처명을 따옴표로 적어 주시거나 카드에서 입력"]
    # 실제 장비 교체(“7180 → AU480 으로 바꿨어/교체했어”): 모델명 수정이 아니라 ① 기존 장비 상태 변경 + ② 새 장비 추가 요청 두 건
    if (kind == "UPDATE" and target_type == "DEVICE" and REPLACE_RE.search(text) and not TYPO_RE.search(text)
            and (out["changes"].get("model") or {}).get("new")
            and (target_obj is None or norm_key(out["changes"]["model"]["new"]) != norm_key(target_obj.model))):
        new_model = out["changes"]["model"]["new"]
        sm = SERIAL_RE.search(text)
        out["changes"] = {"status": {"new": "DISPOSED"}}
        out["replacement"] = {"model": {"new": new_model}, "serial_no": {"new": sm.group(1) if sm else None},
                              **({"customer_id": {"new": str(cust.customer_id), "new_label": cust.canonical_name}} if cust else {})}
        if target_obj is not None and (target_obj.attributes or {}).get("category_major"):
            out["replacement"]["attr:category_major"] = {"new": target_obj.attributes["category_major"]}
        notes[:] = [n for n in notes if "새 값" not in n and "항목" not in n]
        notes.append("장비 교체로 인식 — ① 기존 장비 상태 '폐기'(회수·타처 이전이면 '미사용'으로 바꿔 주세요) ② 새 장비 추가 요청을 따로 만들었습니다")
        return out
    if serial_hits and len(serial_hits) == 1:
        notes[:] = [n for n in notes if "여러 곳" not in n]
    if not field and kind == "UPDATE":
        notes.append("바꿀 항목을 문장에서 찾지 못함 — 카드에서 항목 선택")
    return out


def _resolve_model(db: Session, org_id, name: str):
    k = norm_key(name)
    for em in db.scalars(select(EquipmentModel).where(EquipmentModel.org_id == org_id)):
        if norm_key(em.standard_name) == k or any(norm_key(s) == k for s in (em.synonyms or [])):
            return em
    return None


def target_obj(db: Session, req: MasterChangeRequest):
    if not req.target_id:
        return None
    return db.get(Customer if req.target_type == "CUSTOMER" else Device, req.target_id)


def refresh_old(db: Session, req: MasterChangeRequest) -> None:
    """요청 당시 정본 값을 old 로 기록(승인 시 STALE 비교 기준)."""
    obj = target_obj(db, req)
    ch = {}
    for f, v in (req.changes or {}).items():
        ch[f] = {**v, "old": jsonish(_cur_value(obj, f)) if obj is not None else None}
    req.changes = ch


def jsonish(v):
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    if isinstance(v, uuid.UUID):
        return str(v)
    return v


def dealers() -> list[str]:
    from .config import get_settings
    return [x.strip() for x in (get_settings().dealer_names or "").split(",") if x.strip()]


def dealer_parts(name: str) -> tuple[str, str] | None:
    """'에이엔바이오(○○병원)' → ('에이엔바이오', '○○병원'). 대리점 거래처가 아니면 None."""
    m = re.match(r"^\s*([^()（）]+?)\s*[(（]\s*([^()（）]+?)\s*[)）]\s*$", name or "")
    if m and any(norm_key(d) == norm_key(m.group(1)) for d in dealers()):
        return m.group(1).strip(), m.group(2).strip()
    return None


def dealer_name_error(name: str) -> str | None:
    """Owner 2026-12-11: 대리점(에이엔바이오·지티바이오 등)은 병원명이 아니므로 '대리점명(병원명)' 형식으로만 등록."""
    key = norm_key(name)
    hit = next((d for d in dealers() if norm_key(d) and norm_key(d) in key), None)
    if hit and not dealer_parts(name):
        return f"대리점 거래처는 '대리점명(병원명)' 형식으로 입력하세요 — 예: {hit}(○○병원)"
    return None


def validate(db: Session, req: MasterChangeRequest, allowed: set) -> list[str]:
    errs = []
    if req.target_type not in FIELDS:
        return ["대상 유형(거래처/장비)을 선택하세요"]
    for f in req.changes or {}:
        if f not in FIELDS[req.target_type]:
            errs.append(f"허용되지 않은 항목: {f}")
    if req.kind == "UPDATE":
        obj = target_obj(db, req)
        if obj is None:
            errs.append("대상 거래처·장비를 선택하세요")
        elif (obj.customer_id not in allowed):
            errs.append("권한 범위 밖 대상")
        if not req.changes:
            errs.append("바꿀 항목을 하나 이상 입력하세요")
    else:
        for f in CREATE_REQUIRED[req.target_type]:
            if not (req.changes.get(f) or {}).get("new"):
                errs.append(f"필수 항목 누락: {FIELDS[req.target_type][f]}")
    for f, v in (req.changes or {}).items():
        nv = v.get("new")
        if nv in (None, "") and f in ("canonical_name", "serial_no", "model", "customer_id"):
            errs.append(f"{FIELDS[req.target_type].get(f, f)}: 새 값을 입력하세요")
        if f == "customer_id" and nv:
            try:
                if uuid.UUID(str(nv)) not in allowed:
                    errs.append("설치처: 권한 범위 밖 거래처")
            except ValueError:
                errs.append("설치처: 거래처를 목록에서 선택하세요")
        if f == "active" and nv is not None and str(nv).strip().lower() not in ("true", "false", "1", "0", "y", "n", "yes", "no", "사용", "미사용", "o", "x"):
            errs.append("사용 여부는 true/false")
        if f == "status" and nv and nv not in DEVICE_STATUS:
            errs.append("상태는 ACTIVE·INACTIVE·DISPOSED 중 하나")
        if f == "canonical_name" and req.target_type == "CUSTOMER" and nv:
            e = dealer_name_error(str(nv))
            if e:
                errs.append(e)
        if f == "serial_no" and nv:
            dup = db.scalar(select(Device).where(Device.org_id == req.org_id, Device.serial_no == str(nv).strip()))
            if dup and str(dup.device_id) != str(req.target_id):
                errs.append("같은 S/N 장비가 이미 있음")
    return errs


def replace_partner(db: Session, req: MasterChangeRequest) -> MasterChangeRequest | None:
    """장비 교체(REPLACE)의 신규 장비 CREATE 요청이면 짝인 기존 장비 상태 변경 요청을 돌려준다.
    REC-02(S-014 §2.8 미승인 변경 차단·현재/이전 장비 구분): 교체 짝의 신규 장비는 직원 직접 등록 대상이 아니라
    기존 장비 처리와 함께 관리자 승인 후 반영한다(승인 전 두 장비가 모두 현재 장비로 보이지 않게)."""
    if req.kind != "CREATE" or req.target_type != "DEVICE":
        return None
    return db.scalar(select(MasterChangeRequest).where(MasterChangeRequest.org_id == req.org_id,
                     MasterChangeRequest.parse_notes.contains([{"pair_request_id": str(req.request_id)}])))


def is_replace_pair(db: Session, req: MasterChangeRequest) -> bool:
    """장비 교체 짝(기존 장비 상태 변경 UPDATE 또는 신규 장비 CREATE)인지 — 두 요청은 함께 승인·반영(한쪽만 반영되면 장비 현황이 어긋남)."""
    if req.kind == "UPDATE" and any((n or {}).get("pair_request_id") for n in (req.parse_notes or []) if isinstance(n, dict)):
        return True
    return replace_partner(db, req) is not None


def duplicate_suspects(db: Session, req: MasterChangeRequest) -> list[dict]:
    """A33 §12: 신규 등록 전 중복 의심. 동일 이름이라는 이유로 자동 병합하지 않고, 직원에게 보여 주고 판단을 받는다."""
    new = {f: (v or {}).get("new") for f, v in (req.changes or {}).items()}
    out = []
    if req.target_type == "CUSTOMER" and new.get("canonical_name"):
        key = norm_key(str(new["canonical_name"]))
        for c in db.scalars(select(Customer).where(Customer.org_id == req.org_id)):
            if norm_key(c.canonical_name) == key or db.scalar(select(CustomerAlias.alias_id).where(
                    CustomerAlias.customer_id == c.customer_id, CustomerAlias.normalized == key).limit(1)):
                out.append({"customer_id": str(c.customer_id), "label": c.canonical_name + (f" ({c.region})" if c.region else "")})
    return out


class Stale(Exception):
    pass


def apply(db: Session, req: MasterChangeRequest, admin: User, note: str | None) -> dict:
    """승인 반영. 호출자는 트랜잭션을 커밋한다."""
    now = datetime.now(timezone.utc)
    result = {"before": {}, "after": {}}
    ch = req.changes or {}
    new = {f: v.get("new") for f, v in ch.items()}
    if req.kind == "UPDATE":
        obj = target_obj(db, req)
        for f, v in ch.items():  # 요청 이후 정본이 바뀌었으면 반영하지 않음
            cur = jsonish(_cur_value(obj, f))
            if str(cur if cur is not None else "") != str(v.get("old") if v.get("old") is not None else ""):
                raise Stale(f"{f}: 요청 당시 값 '{v.get('old')}' → 현재 '{cur}' (다시 확인 필요)")
        attrs = dict(obj.attributes or {})
        for f, nv in new.items():
            result["before"][f] = jsonish(_cur_value(obj, f))
            nv = str(nv).strip() if isinstance(nv, str) else nv
            if f.startswith("attr:"):
                attrs[f[5:]] = nv
            elif req.target_type == "CUSTOMER" and f == "canonical_name":
                old = obj.canonical_name
                clash = db.scalar(select(Customer).where(Customer.org_id == obj.org_id, Customer.canonical_name == nv, Customer.region == obj.region,
                                                         Customer.customer_id != obj.customer_id))
                if clash:
                    raise Stale("같은 이름·지역의 거래처가 이미 있음 — 병합은 자동으로 하지 않음")
                obj.canonical_name = nv
                db.add(CustomerNameHistory(customer_id=obj.customer_id, old_name=old, new_name=nv, changed_on=now.date()))
                for a in (old, nv):  # 옛 이름도 별칭으로 남겨 과거 기록·대화에서 계속 찾을 수 있게
                    if not db.scalar(select(CustomerAlias).where(CustomerAlias.customer_id == obj.customer_id, CustomerAlias.normalized == norm_key(a))):
                        db.add(CustomerAlias(org_id=obj.org_id, customer_id=obj.customer_id, alias=a, normalized=norm_key(a)))
            elif req.target_type == "DEVICE" and f == "customer_id":
                to = uuid.UUID(str(nv))
                db.add(DeviceEvent(device_id=obj.device_id, event_type="TRANSFER", event_date=now.date(), from_customer_id=obj.customer_id,
                                   to_customer_id=to, note=f"정정 요청 MC-{req.request_code:06d}: {req.reason or ''}"[:500]))
                obj.customer_id = to
            elif req.target_type == "DEVICE" and f == "model":
                em = _resolve_model(db, obj.org_id, nv)
                obj.model = em.standard_name if em else nv
                obj.model_id = em.model_id if em else None
            elif f == "active":
                nv = str(nv).strip().lower() in ("true", "1", "y", "yes", "사용", "o")
                obj.active = nv
            else:
                setattr(obj, f, nv)
            result["after"][f] = nv
        obj.attributes = attrs
        db.flush()
    else:
        if req.target_type == "CUSTOMER":
            name = str(new["canonical_name"]).strip()
            region = str(new.get("region") or "").strip()
            if db.scalar(select(Customer).where(Customer.org_id == req.org_id, Customer.canonical_name == name, Customer.region == region)):
                raise Stale("같은 이름·지역의 거래처가 이미 있음")
            attrs = {f[5:]: v for f, v in new.items() if f.startswith("attr:") and v}
            obj = Customer(org_id=req.org_id, canonical_name=name, region=region, attributes=attrs | {"source": f"MC-{req.request_code:06d}"})
            db.add(obj)
            db.flush()
            db.add(CustomerAlias(org_id=req.org_id, customer_id=obj.customer_id, alias=name, normalized=norm_key(name)))
            dp = dealer_parts(name)
            if dp and norm_key(dp[1]) != norm_key(name):   # 대리점(병원) → 병원명으로도 찾을 수 있게 별칭 추가(SR 병원명 식별)
                db.add(CustomerAlias(org_id=req.org_id, customer_id=obj.customer_id, alias=dp[1], normalized=norm_key(dp[1])))
        else:
            em = _resolve_model(db, req.org_id, str(new["model"]))
            attrs = {f[5:]: v for f, v in new.items() if f.startswith("attr:") and v}
            obj = Device(org_id=req.org_id, customer_id=uuid.UUID(str(new["customer_id"])), model=em.standard_name if em else str(new["model"]).strip(),
                         model_id=em.model_id if em else None, manufacturer=new.get("manufacturer") or (em.manufacturer if em else None),
                         serial_no=str(new["serial_no"]).strip(), attributes=attrs | {"source": f"MC-{req.request_code:06d}"})
            db.add(obj)
            db.flush()
            db.add(DeviceEvent(device_id=obj.device_id, event_type="INSTALL", event_date=now.date(), to_customer_id=obj.customer_id,
                               note=f"정정 요청 MC-{req.request_code:06d} 로 추가"))
        req.target_id = obj.customer_id if req.target_type == "CUSTOMER" else obj.device_id
        result["after"] = {f: v for f, v in new.items()}
        result["created_id"] = str(req.target_id)
    req.status, req.reviewed_by, req.reviewed_at, req.review_note = "APPLIED", admin.user_id, now, note
    req.applied = result
    audit(db, org_id=req.org_id, actor_id=admin.user_id, action="master_change.apply", target_type=req.target_type.lower(), target_id=req.target_id,
          detail={"request_code": req.request_code, "kind": req.kind, **result})
    return result


def _setup_id(db: Session, req: MasterChangeRequest) -> str | None:
    """거래처 등록과 함께 만든 세팅 업무 활동(요청자 본인 것만)."""
    from . import setup_activity
    a = setup_activity.find(db, req.target_id) if req.kind == "CREATE" and req.target_type == "CUSTOMER" and req.target_id else None
    return str(a.activity_id) if a and a.performer_user_id == req.requested_by else None


def to_dict(db: Session, req: MasterChangeRequest) -> dict:
    obj = target_obj(db, req)
    ch = {}
    for f, v in (req.changes or {}).items():
        d = dict(v)
        if f == "customer_id":
            for k in ("old", "new"):
                if d.get(k):
                    c = db.get(Customer, uuid.UUID(str(d[k])))
                    d[k + "_label"] = c.canonical_name if c else None
        d["label"] = FIELDS.get(req.target_type, {}).get(f, f)
        if obj is not None and req.status in ("DRAFT", "PROPOSED"):
            d["current"] = jsonish(_cur_value(obj, f))
        ch[f] = d
    u = db.get(User, req.requested_by)
    r = db.get(User, req.reviewed_by) if req.reviewed_by else None
    return {"request_id": str(req.request_id), "code": f"MC-{req.request_code:06d}", "kind": req.kind, "target_type": req.target_type,
            "target_id": str(req.target_id) if req.target_id else None, "target_label": _label(db, req.target_type, obj), "changes": ch,
            "reason": req.reason, "source": req.source, "session_id": str(req.session_id) if req.session_id else None, "status": req.status,
            "parse_notes": req.parse_notes or [], "setup_activity_id": _setup_id(db, req), "requested_by": u.name if u else None, "requested_by_id": str(req.requested_by), "reviewed_by": r.name if r else None,
            "reviewed_at": jsonish(req.reviewed_at), "review_note": req.review_note, "applied": req.applied,
            "created_at": jsonish(req.created_at), "fields": FIELDS.get(req.target_type, {})}


def grant_creator_scope(db: Session, req: MasterChangeRequest, user: User) -> None:
    """직원이 직접 신규 등록한 거래처는 그 직원의 조회 범위에 추가(범위가 지정된 직원만). 다른 직원·기존 거래처 권한은 바꾸지 않는다."""
    from .models import UserCustomerScope
    if req.kind != "CREATE" or req.target_type != "CUSTOMER" or not req.target_id or user.role == "ADMIN":
        return
    if db.scalar(select(UserCustomerScope).where(UserCustomerScope.user_id == user.user_id).limit(1)) and \
            not db.get(UserCustomerScope, (user.user_id, req.target_id)):
        db.add(UserCustomerScope(user_id=user.user_id, customer_id=req.target_id))
        db.flush()
