"""데이터 통합 관리 서비스 (integration-0.1.0).

흐름: 원본 파일 → (Excel 시트 행 | PDF 표 행 | PDF 라벨 문서) → source_rows(추출 데이터, 원본과 분리)
      → import_mappings(열→필드, 관리자 수정 가능) → record_candidates(행 1건 = 후보 1건, 출처 셀 연결)
      → 검증(규칙·점수) → 관리자 수정·승인 → 정본(master/이력) + memory_versions/outbox

정책:
- 거래처·장비 기준 데이터는 승인된 master 에서만 연결한다. 이름·모델명 일치만으로 병합하지 않는다.
- 식별 불가·충돌 데이터는 추론 저장하지 않고 미연결/검증 실패로 보존한다 (삭제 없음).
"""
import re
from pathlib import Path
import unicodedata
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import text, and_, func, select
from sqlalchemy.orm import Session

from .audit import audit
from .config import get_settings
from .datatypes import DATA_TYPES, EVENT_TYPES, FIELD_SPECS, HISTORY_TYPES, MASTER_TYPES, field_names, required_fields
from .ingest import tabular
from .ingest.extract import DATE_RE, KNOWN_ANALYTES, norm_key, parse_date, parse_decimal
from .models import (
    CalEvent,
    Consultation,
    Customer,
    CustomerAlias,
    CustomerNameHistory,
    Device,
    DeviceEvent,
    Document,
    EquipmentModel,
    ExtractedField,
    ImportMapping,
    KnowledgeChunk,
    KnowledgeDocument,
    MemoryVersion,
    Outbox,
    Page,
    QcResult,
    RecordCandidate,
    SourceRow,
)
from .validation.rules import ALLOWED_UNITS, Finding

INTEGRATION_VERSION = "integration-0.1.0"
SCHEMA_VERSION = "integration-schema-1.0"
FINAL = ("APPROVED", "REGISTERED", "REJECTED", "SUPERSEDED")


def col_letter(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


# ------------------------------------------------------------------ normalization
def standardize_model(db: Session, org_id, raw: str | None) -> tuple[str | None, str | None, uuid.UUID | None]:
    if not raw:
        return None, None, None
    k = norm_key(raw)
    for m in db.scalars(select(EquipmentModel).where(EquipmentModel.org_id == org_id)):
        if k == norm_key(m.standard_name) or k in [norm_key(x) for x in m.synonyms or []]:
            return m.standard_name, m.manufacturer, m.model_id
    return None, None, None


MANUAL_SCAN_PAGES = 5  # 모델·버전은 표지·목차·개정 이력이 있는 앞쪽 몇 쪽에서만 찾는다(본문 전체에서 찾으면 우연히 언급된 모델이 섞인다)
_ALNUM = r"A-Za-z0-9"


_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2015\u2212\uff0d\ufe63"), "-")


def _fold(s: str) -> str:
    """모델명 비교용 정규화: 전각→반각(NFKC), 비분리 하이픈·엔대시 등 각종 하이픈을 '-' 로(PDF 가 'XL‑1000' 처럼 U+2011 을 쓰는 경우가 실제로 있다)."""
    return unicodedata.normalize("NFKC", s).translate(_DASHES)


def _model_pattern(name: str) -> re.Pattern:
    """승인된 Master 의 표준명·동의어를 그대로(구분자 -, 공백, _ 는 서로 호환) 찾는 경계 일치 정규식. 앞뒤가 영숫자이면 일치하지 않는다(퍼지 병합 없음)."""
    parts = [re.escape(x) for x in re.split(r"[\s\-_]+", _fold(name).strip()) if x]
    return re.compile(rf"(?<![{_ALNUM}])" + r"[\s\-_]?".join(parts) + rf"(?![{_ALNUM}])", re.I)


def detect_manual_models(db: Session, org_id, texts: dict) -> list[dict]:
    """매뉴얼 앞쪽 몇 쪽에서 승인된 장비 모델(Master)을 찾는다. 반환: [{model, page_no, line}] — 표준명 기준, 같은 모델은 한 번.
    1쪽에서 발견되거나 앞쪽 전체에서 2회 이상 나오면 채택(숫자만 있는 짧은 모델명이 본문 숫자와 우연히 겹치는 오탐을 줄인다)."""
    pages = sorted(n for n in texts if n <= MANUAL_SCAN_PAGES)
    found: list[dict] = []
    for m in db.scalars(select(EquipmentModel).where(EquipmentModel.org_id == org_id).order_by(EquipmentModel.standard_name)):
        pats = [_model_pattern(x) for x in [m.standard_name, *(m.synonyms or [])] if x and len(x.strip()) >= 2]
        hits: list[tuple[int, str]] = []
        for pn in pages:
            for ln in (texts.get(pn) or "").splitlines():
                if any(pt.search(_fold(ln)) for pt in pats):
                    hits.append((pn, ln.strip()))   # 근거 줄은 원문 그대로 저장(HAL-01 이 쪽 원문에서 대조)
        if hits and (any(pn == 1 for pn, _ in hits) or len(hits) >= 2):
            found.append({"model": m.standard_name, "page_no": hits[0][0], "line": hits[0][1]})
    return found


_VER_TOKEN = r"([A-Za-z]?\d[\w.\-]*)"
_VERSION_RES = [re.compile(r"(?<![A-Za-z가-힣])(?:Version|Ver\.?|Rev(?:ision)?\.?|버전|개정)\s*[:：]?\s*(?:v\.?\s*)?" + _VER_TOKEN, re.I),
                re.compile(r"(?<![A-Za-z0-9])[vV]\s?(\d+(?:\.\d+)+)(?![\w])")]
_DATE_LIKE = re.compile(r"^\d{4}[.\-/]\d{1,2}([.\-/]\d{1,2})?$|^\d{6,8}$")


def detect_manual_version(texts: dict) -> dict | None:
    """문서 버전. 앞쪽 몇 쪽에서 '버전/Ver./Rev./개정/v1.2' 뒤의 숫자 포함 토큰만 채택한다(숫자 없는 단어·날짜는 제외).
    반환 {version, page_no, line} — 실제로 발견된 쪽·줄을 근거로 돌려준다(HAL-01 이 그 쪽에서 원문 대조)."""
    for pn in sorted(n for n in texts if n <= MANUAL_SCAN_PAGES):
        for ln in (texts.get(pn) or "").splitlines():
            for rx in _VERSION_RES:
                for mt in rx.finditer(ln):
                    tok = mt.group(1).rstrip(".-_")
                    if tok and any(c.isdigit() for c in tok) and not _DATE_LIKE.match(tok) and len(tok) <= 20:
                        return {"version": tok, "page_no": pn, "line": ln.strip()}
    return None


YM_FIELDS = ("installed_ym", "manufactured_ym")
SERIAL_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?$")
SERIAL_DECIMAL_RE = re.compile(r"^\d+\.\d+$|^\d+(?:\.\d+)?E[+-]?\d+$", re.I)


def normalize_ym(v: str) -> str | None:
    """년월 정규화 → 'YYYY-MM'. 해석이 모호하면 None(원문은 raw_value 에 보존, 임의 해석 금지).
    허용: 2023-05, 2023.05, 2023/5, 202305, 23.05, 2023-05-01(일자 포함), 2023년 5월. 모호: 2023.1(1월?10월?) 같은 소수 한 자리."""
    s = v.strip()
    m = re.fullmatch(r"(\d{4})[-./년 ]\s*(\d{1,2})(?:월)?(?:[-./]\d{1,2})?(?:\s+\d{2}:\d{2}(?::\d{2})?)?", s)
    if m and re.fullmatch(r"\d{4}\.\d", s):
        return None  # 2023.1 — 소수 표기로 0 이 사라졌을 수 있음
    if not m:
        m = re.fullmatch(r"(\d{4})(\d{2})", s) or re.fullmatch(r"(\d{2})[-./](\d{1,2})", s)
        if m and len(m.group(1)) == 2:
            y = 2000 + int(m.group(1))
            return f"{y:04d}-{int(m.group(2)):02d}" if 1 <= int(m.group(2)) <= 12 else None
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    return f"{y:04d}-{mo:02d}" if 1990 <= y <= 2100 and 1 <= mo <= 12 else None


def serial_corruption(raw: str | None) -> str | None:
    """Excel 자동 변환으로 손상됐을 가능성이 높은 시리얼 형태(날짜·소수·지수 표기)."""
    if not raw:
        return None
    s = str(raw).strip()
    if SERIAL_DATE_RE.match(s):
        return "날짜 형식(엑셀이 시리얼을 날짜로 변환했을 가능성)"
    if SERIAL_DECIMAL_RE.match(s):
        return "소수·지수 형식(엑셀이 숫자로 변환해 자릿수 손실 가능)"
    if re.fullmatch(r"\d{11,}", s) and re.search(r"0{4,}$", s):
        return "긴 숫자 끝자리가 0(엑셀 지수 표기 1.23E+11 등으로 자릿수가 잘렸을 가능성)"
    return None


def normalize(db: Session, org_id, record_type: str, field: str, raw: str | None):
    if raw is None or str(raw).strip() == "":
        return None
    v = str(raw).strip()
    if field in YM_FIELDS:
        return normalize_ym(v)
    if field in ("installed_at", "event_date", "visit_date", "measured_at", "performed_at", "occurred_at", "name_changed_on", "revised_on"):
        d = parse_date(v)
        return d.isoformat() if d else None
    if field in ("serial_no", "serial", "replaced_by_serial"):
        return v.upper().replace(" ", "")
    if field == "level" and record_type == "QC":  # OCR 이 'L1' 을 'l1' 로 읽는 경우 — 수준 표기는 대문자로 통일
        return v.upper().replace(" ", "")
    if field == "model":
        std, _, _ = standardize_model(db, org_id, v)
        return std or v
    if field in ("value", "reference_low", "reference_high"):
        d = parse_decimal(v)
        return str(d) if d is not None else None
    if field == "event_type":
        return EVENT_TYPES.get(v.upper()) or EVENT_TYPES.get(v)
    if field == "analyte":
        for a in KNOWN_ANALYTES:
            if norm_key(a) == norm_key(v):
                return a
        return v
    if field == "customer_code":
        m = re.search(r"(\d+)", v)
        return f"CUS-{int(m.group(1)):06d}" if m else None
    from .ingest.extract import norm_text
    return norm_text(v)   # Owner 2026-12-08: 서술 항목 줄 나눔 유지(줄 안 공백만 정리)


# ------------------------------------------------------------------ identification (strict)
def _customer_by_code(db, org_id, code: str | None) -> Customer | None:
    if not code:
        return None
    m = re.search(r"(\d+)", code)
    return db.scalar(select(Customer).where(Customer.org_id == org_id, Customer.customer_code == int(m.group(1)))) if m else None


def _customers_by_name(db, org_id, name: str | None, region: str | None) -> list[Customer]:
    """등록 명칭·별칭 '정확 일치'만 사용 (유사도 추론 금지)."""
    if not name:
        return []
    k = norm_key(name)
    q = select(Customer).join(CustomerAlias, CustomerAlias.customer_id == Customer.customer_id, isouter=True).where(Customer.org_id == org_id)
    rows = {c.customer_id: c for c in db.scalars(q) if norm_key(c.canonical_name) == k}
    for a, c in db.execute(select(CustomerAlias, Customer).join(Customer, Customer.customer_id == CustomerAlias.customer_id).where(
            CustomerAlias.org_id == org_id, CustomerAlias.normalized == k)):
        rows[c.customer_id] = c
    cs = list(rows.values())
    if region and len(cs) > 1:
        rk = norm_key(region)
        cs = [c for c in cs if rk and (rk in norm_key(c.region) or norm_key(c.region) in rk)] or cs
    elif region and len(cs) == 1:
        rk = norm_key(region)
        if rk and not (rk in norm_key(cs[0].region) or norm_key(cs[0].region) in rk):
            return []
    return cs


def _pending_master(db, org_id, record_type: str, key_field: str, value: str | None) -> bool:
    if not value:
        return False
    q = (select(func.count()).select_from(ExtractedField).join(RecordCandidate, RecordCandidate.candidate_id == ExtractedField.candidate_id)
         .where(RecordCandidate.org_id == org_id, RecordCandidate.record_type == record_type, RecordCandidate.status.not_in(FINAL),
                ExtractedField.field_name == key_field, func.upper(ExtractedField.normalized_value) == value.upper()))
    return db.scalar(q) > 0


def resolve_customer_ref(db, org_id, code, name, region) -> dict:
    if code:
        c = _customer_by_code(db, org_id, code)
        if c:
            if name and norm_key(name) not in {norm_key(c.canonical_name)} | {a.normalized for a in db.scalars(select(CustomerAlias).where(CustomerAlias.customer_id == c.customer_id))}:
                return {"status": "CONFLICT", "customer_id": str(c.customer_id), "reason": "code_name_mismatch",
                        "candidates": [{"customer_id": str(c.customer_id), "name": c.canonical_name, "region": c.region}]}
            return {"status": "OK", "customer_id": str(c.customer_id), "method": "CODE", "candidates": [{"customer_id": str(c.customer_id), "name": c.canonical_name, "region": c.region}]}
        return {"status": "EMPTY", "method": "CODE", "reason": "code_not_found", "pending_master": False}
    cs = _customers_by_name(db, org_id, name, region)
    if len(cs) == 1:
        return {"status": "OK", "customer_id": str(cs[0].customer_id), "method": "EXACT_NAME", "candidates": [{"customer_id": str(cs[0].customer_id), "name": cs[0].canonical_name, "region": cs[0].region}]}
    if len(cs) > 1:
        return {"status": "AMBIGUOUS", "method": "EXACT_NAME", "candidates": [{"customer_id": str(c.customer_id), "name": c.canonical_name, "region": c.region} for c in cs]}
    return {"status": "EMPTY", "method": "EXACT_NAME", "pending_master": _pending_master(db, org_id, "CUSTOMER", "name", name)}


def resolve_device_ref(db, org_id, serial, on_date: str | None = None) -> dict:
    """시리얼 정확 일치만. on_date 가 있으면 이전 이력을 반영한 그 시점의 설치 거래처를 반환."""
    from .identify import device_customer_at

    if not serial:
        return {"status": "EMPTY", "reason": "no_serial"}
    d = db.scalar(select(Device).where(Device.org_id == org_id, Device.serial_no == serial.upper()))
    if not d:
        return {"status": "EMPTY", "reason": "serial_not_found", "pending_master": _pending_master(db, org_id, "EQUIPMENT", "serial_no", serial)}
    cust = device_customer_at(db, d, parse_date(on_date))
    return {"status": "OK", "device_id": str(d.device_id), "customer_id": str(cust), "current_customer_id": str(d.customer_id), "model": d.model,
            "serial_no": d.serial_no, "device_status": d.status, "as_of": on_date}


def identify_record(db: Session, cand: RecordCandidate, f: dict) -> dict:
    rt, org = cand.record_type, cand.org_id
    ident: dict = {"policy": "strict-master-only"}
    cust_id = dev_id = None
    if rt == "CUSTOMER":
        target = _customer_by_code(db, org, f.get("customer_code"))
        if f.get("customer_code") and not target:
            ident["customer"] = {"status": "EMPTY", "reason": "code_not_found"}
        elif target:
            ident["customer"] = {"status": "OK", "customer_id": str(target.customer_id), "method": "CODE", "action": "UPDATE_EXISTING"}
            cust_id = target.customer_id
        else:
            same = [c for c in _customers_by_name(db, org, f.get("name"), None)]
            exact = [c for c in same if norm_key(c.region) == norm_key(f.get("region") or "")]
            ident["customer"] = {"status": "NEW", "action": "CREATE",
                                 "exact_existing": [{"customer_id": str(c.customer_id), "name": c.canonical_name, "region": c.region} for c in exact],
                                 "similar_existing": [{"customer_id": str(c.customer_id), "name": c.canonical_name, "region": c.region} for c in same if c not in exact]}
    elif rt == "EQUIPMENT":
        cref = resolve_customer_ref(db, org, f.get("customer_code"), f.get("customer_name"), f.get("customer_region"))
        ident["customer"] = cref
        cust_id = uuid.UUID(cref["customer_id"]) if cref["status"] == "OK" else None
        dref = resolve_device_ref(db, org, f.get("serial_no"))
        ident["existing_device"] = dref if dref["status"] == "OK" else None
        std, manu, mid = standardize_model(db, org, f.get("model"))
        ident["model"] = {"standard": std, "manufacturer": manu, "model_id": str(mid) if mid else None, "raw": f.get("model")}
    elif rt == "EQUIPMENT_EVENT":
        dref = resolve_device_ref(db, org, f.get("serial_no"))
        ident["device"] = dref
        dev_id = uuid.UUID(dref["device_id"]) if dref["status"] == "OK" else None
        cust_id = uuid.UUID(dref["customer_id"]) if dev_id else None
        for k in ("from_customer", "to_customer"):
            if f.get(k):
                ident[k] = resolve_customer_ref(db, org, f[k] if re.match(r"(?i)cus-?\d", f[k]) else None, None if re.match(r"(?i)cus-?\d", f[k]) else f[k], None)
        if f.get("replaced_by_serial"):
            ident["replaced_by"] = resolve_device_ref(db, org, f.get("replaced_by_serial"))
    elif rt in ("QC", "CAL"):
        dref = resolve_device_ref(db, org, f.get("serial_no"), f.get("measured_at") or f.get("performed_at"))
        ident["device"] = dref
        if dref["status"] == "OK":
            dev_id, cust_id = uuid.UUID(dref["device_id"]), uuid.UUID(dref["customer_id"])
            ident["customer"] = {"status": "OK", "customer_id": dref["customer_id"], "method": "VIA_DEVICE"}
    elif rt == "CONSULTATION":
        cref = resolve_customer_ref(db, org, f.get("customer_code"), f.get("customer_name"), f.get("customer_region"))
        ident["customer"] = cref
        cust_id = uuid.UUID(cref["customer_id"]) if cref["status"] == "OK" else None
        if f.get("serial_no"):
            dref = resolve_device_ref(db, org, f.get("serial_no"), f.get("occurred_at"))
            ident["device"] = dref
            if dref["status"] == "OK":
                dev_id = uuid.UUID(dref["device_id"])
                if cust_id and dref["customer_id"] != str(cust_id):
                    ident["device"]["conflict"] = "SERIAL_BELONGS_TO_OTHER_CUSTOMER"
    elif rt == "SERVICE_REPORT":  # Excel 서비스리포트
        cref = resolve_customer_ref(db, org, f.get("customer_code"), f.get("hospital"), f.get("region"))
        ident["customer"] = cref
        cust_id = uuid.UUID(cref["customer_id"]) if cref["status"] == "OK" else None
        dref = resolve_device_ref(db, org, f.get("serial"), f.get("visit_date"))
        dev = {"status": dref["status"], "candidates": [], "method": "SERIAL"}
        if dref["status"] == "OK":
            dev_id = uuid.UUID(dref["device_id"])
            dev["device_id"] = dref["device_id"]
            if cust_id and dref["customer_id"] != str(cust_id):
                dev["conflict"] = "SERIAL_BELONGS_TO_OTHER_CUSTOMER"
            if f.get("model") and dref["model"].upper() != (f.get("model") or "").upper():
                from .names import same_model
                if same_model(f.get("model"), dref["model"]):
                    # Owner 2026-12-21: 원문에 분류명(예: 생화학분석기)이 빠졌거나 띄어쓰기·하이픈만 다르면 같은 장비 — 등록 모델로 추론 보완해 통과.
                    # 모델 코드가 다르면(BS-360S ≠ BS-360E) 그대로 불일치(ENT-04).
                    dev["model_inferred"] = {"written": f.get("model"), "registered": dref["model"], "note": "분류명·표기 차이 — 등록 장비 모델로 추론 보완"}
                else:
                    dev["model_conflict"] = {"written": f.get("model"), "registered": dref["model"]}
        dev["pending_master"] = dref.get("pending_master", False)
        ident["device"] = dev
    return {"ident": ident, "customer_id": cust_id, "device_id": dev_id}


# ------------------------------------------------------------------ candidate creation
def _fields_dict(db, cand) -> dict:
    return {f.field_name: f for f in db.scalars(select(ExtractedField).where(ExtractedField.candidate_id == cand.candidate_id))}


def norm_values(db, cand) -> dict:
    return {k: f.normalized_value for k, f in _fields_dict(db, cand).items()}


def create_row_candidate(db: Session, doc: Document, mapping: ImportMapping, row: SourceRow, record_type: str, source_type: str) -> RecordCandidate:
    cand = RecordCandidate(org_id=doc.org_id, lineage_id=uuid.uuid4(), version=1, source_type=source_type, record_type=record_type,
                           document_id=doc.document_id, sheet_name=row.sheet_name, row_no=row.row_no, mapping_id=mapping.mapping_id,
                           status="VALIDATING", schema_version=SCHEMA_VERSION, extractor_version=INTEGRATION_VERSION)
    db.add(cand)
    db.flush()
    for field, col in (mapping.mapping or {}).items():
        if field not in field_names(record_type):
            continue
        raw = row.cells[col] if col is not None and col < len(row.cells) else None
        ref = f"{row.sheet_name}!{col_letter(col)}{row.row_no}"
        db.add(ExtractedField(candidate_id=cand.candidate_id, field_name=field, raw_value=raw, normalized_value=normalize(db, doc.org_id, record_type, field, raw),
                              source_text=raw, source_ref=ref, sheet_name=row.sheet_name, row_no=row.row_no, page_no=row.page_no))
    for field in field_names(record_type):  # 매핑되지 않은 필드는 null 로 명시 (미기재 ≠ 추정)
        if field not in (mapping.mapping or {}):
            db.add(ExtractedField(candidate_id=cand.candidate_id, field_name=field, sheet_name=row.sheet_name, row_no=row.row_no))
    db.flush()
    return cand


def create_label_candidate(db: Session, doc: Document, record_type: str, fields: dict, page_texts: dict) -> RecordCandidate:
    cand = RecordCandidate(org_id=doc.org_id, lineage_id=uuid.uuid4(), version=1, source_type="DOCUMENT", record_type=record_type,
                           document_id=doc.document_id, status="VALIDATING", schema_version=SCHEMA_VERSION, extractor_version=INTEGRATION_VERSION)
    db.add(cand)
    db.flush()
    for field in field_names(record_type):
        fd = fields.get(field) or {}
        raw = fd.get("raw")
        db.add(ExtractedField(candidate_id=cand.candidate_id, field_name=field, raw_value=raw,
                              normalized_value=fd.get("normalized", normalize(db, doc.org_id, record_type, field, raw)),
                              page_no=fd.get("page_no"), source_text=fd.get("source_text"), bbox=fd.get("bbox"),
                              confidence=Decimal(str(fd["confidence"])) if fd.get("confidence") is not None else None))
    db.flush()
    return cand


# ------------------------------------------------------------------ document processing
def _store_rows(db, doc, sheet, rows, page_no=None, header_idx=None):
    for i, (row_no, cells) in enumerate(rows):
        db.add(SourceRow(document_id=doc.document_id, sheet_name=sheet, row_no=row_no, page_no=page_no, cells=cells, is_header=(i == header_idx)))


DATE_FIELDS = {"measured_at", "performed_at", "visit_date", "occurred_at", "event_date", "installed_at"}


def _infer_date_columns(sug: dict, headers: list, data_rows: list) -> None:
    """OCR 이 헤더 글자를 잘못 읽어(예: '측정일'→'Sag') 필수 날짜 열이 빠진 경우, 값의 70% 이상이 날짜인 미배정 열 1개를 그 필드로 제안.
    (이미지·스캔 표 전용 보정, 제안일 뿐이며 관리자가 매핑 화면에서 확인·수정 후 적용)"""
    used = set(sug["mapping"].values())
    for f in [x for x in sug["missing_required"] if x in DATE_FIELDS]:
        cands = []
        for ci in range(len(headers)):
            if ci in used:
                continue
            vals = [r[1][ci] for r in data_rows if ci < len(r[1]) and str(r[1][ci] or "").strip()]
            if len(vals) >= 2 and sum(1 for v in vals if parse_date(str(v))) / len(vals) >= 0.7:
                cands.append(ci)
        if len(cands) == 1:
            sug["mapping"][f] = cands[0]
            used.add(cands[0])
            sug["missing_required"] = [x for x in sug["missing_required"] if x != f]


def _make_mapping(db, doc, sheet, rows, record_types) -> ImportMapping:
    hidx, _ = tabular.detect_header(rows, record_types)
    prev = db.scalar(select(func.max(ImportMapping.version)).where(ImportMapping.document_id == doc.document_id, ImportMapping.sheet_name == sheet)) or 0
    if hidx is None:
        m = ImportMapping(document_id=doc.document_id, sheet_name=sheet, version=prev + 1, record_type=None, header_row=None, headers=None,
                          mapping={}, status="INCOMPLETE", missing_required=["header_not_detected"])
    else:
        headers = rows[hidx][1]
        sug = tabular.suggest_mapping(headers, record_types)
        if sug["missing_required"] and sug["record_type"]:
            _infer_date_columns(sug, headers, rows[hidx + 1:])
        m = ImportMapping(document_id=doc.document_id, sheet_name=sheet, version=prev + 1, record_type=sug["record_type"], header_row=rows[hidx][0],
                          headers=headers, mapping=sug["mapping"], status="SUGGESTED" if not sug["missing_required"] else "INCOMPLETE",
                          missing_required=sug["missing_required"])
    db.add(m)
    db.flush()
    return m


def process_tabular_document(db: Session, doc: Document, sheets: dict[str, list], page_of: dict | None = None) -> dict:
    record_types = DATA_TYPES[doc.data_type]["record_types"]
    stats = {"sheets": 0, "rows": 0, "candidates": 0, "incomplete_mappings": 0}
    for sheet, rows in sheets.items():
        if not rows:
            continue
        stats["sheets"] += 1
        hidx, _ = tabular.detect_header(rows, record_types)
        _store_rows(db, doc, sheet, rows, page_no=(page_of or {}).get(sheet), header_idx=hidx)
        stats["rows"] += len(rows) - (1 if hidx is not None else 0)
        db.flush()
        m = _make_mapping(db, doc, sheet, rows, record_types)
        if doc.data_type == "COMPARISON" and get_settings().hermes_enabled:   # 비교검사: 양식이 매번 달라 Hermes 가 판독(Owner 2026-12-08)
            from . import comparison_hermes
            comparison_hermes.enqueue(db, doc, sheet)
            continue
        if m.status == "SUGGESTED":
            stats["candidates"] += apply_mapping(db, m, user=None)
        else:
            stats["incomplete_mappings"] += 1
    return stats


def process_excel(db: Session, doc: Document, path) -> dict:
    sheets = tabular.read_excel(path, doc.mime)
    doc.page_count = len(sheets)
    return process_tabular_document(db, doc, sheets)


def process_pdf_tables(db: Session, doc: Document, pages: list[Page]) -> dict:
    sheets, page_of = {}, {}
    for p in pages:
        sheet = f"p{p.page_no}"
        sheets[sheet] = tabular.pdf_rows_from_page(p.page_no, p.ocr_text, p.words, p.text_source)
        page_of[sheet] = p.page_no
    return process_tabular_document(db, doc, sheets, page_of)


LABELS_CONSULT = [("occurred_at", "일자"), ("customer_code", "거래처코드"), ("customer_name", "거래처명"), ("customer_region", "지역"),
                  ("serial_no", "시리얼번호"), ("channel", "유형"), ("staff", "담당자"), ("content", "내용")]


def _label_fields(pages: list[Page], labels) -> dict:
    from .ingest.extract import _label_re, page_lines

    res = [(k, _label_re(lbl)) for k, lbl in labels]
    out = {}
    for p in pages:
        lines = page_lines(p.page_no, p.ocr_text, p.words)
        for i, ln in enumerate(lines):
            for k, rx in res:
                if k in out:
                    continue
                m = rx.match(ln.text)
                if m:
                    raw = m.group(1).strip() or None
                    src = ln.text
                    if k == "content" and raw:  # 내용은 다음 라벨 전까지 이어지는 줄 포함
                        extra = [x.text for x in lines[i + 1:]]
                        raw = " ".join([raw] + extra).strip()
                        src = "\n".join([ln.text] + extra)
                    out[k] = {"raw": raw, "page_no": p.page_no, "source_text": src, "bbox": ln.bbox, "confidence": ln.conf}
                    break
    return out


# ------------------------------------------------------------------ MANUAL 제목 추출(표지 첫머리) — PROPOSED(Owner 12-09 지시: 제목 추출 개선)
# 이전: 1쪽 첫 줄 그대로 → 회사·부서명, 문서번호('File No.'), 문장 조각, 같은 표지를 쓰는 여러 지침서의 공통 문구가 제목이 되어 검색 결과를 구분할 수 없었다.
# 지금: 1쪽(DOCX·HWP 는 첫 구간) 첫머리에서 제목답지 않은 줄을 건너뛰고 표지 구간(목차·장·번호 항목·표·버전 줄 직전까지)의 줄을 최대 TITLE_MAX_PIECES 개 합친다.
# 모든 조각은 원문 줄의 부분 문자열이라 근거 검증(HAL-01: source_text 첫 줄이 해당 쪽 원문에 있어야 함)을 그대로 통과한다. 고를 줄이 없으면 이전처럼 첫 줄.
TITLE_SCAN_LINES, TITLE_MAX_PIECES, TITLE_MAX_CHARS = 14, 3, 120
_T_CUT = re.compile(r"\s*(?:file\s*no|rev(?:ision)?\.?\s*(?:no|date)|page\s*\d)\b.*$", re.I)                         # 줄 끝의 양식 문구('… Rev. No. 1')만 잘라낸다
_T_SKIP = re.compile(r"machine\s+translated|\btel\b|\bfax\b|https?://|www\.|[\w.]+@[\w.]+|copyright|all\s+rights\s+reserved|^[\W\d_]*$", re.I)
_T_ORG = re.compile(r"㈜|\(주\)|주식회사|\b(?:co\.?,?\s*ltd|ltd|inc|corp|gmbh)\b|(?:팀|부서|사업부|연구소|병원|의학과|센터|재단|협회|대학교?|지사|지점|메디칼|메디컬|메디텍|바이오|테크|코리아)\s*$", re.I)
_T_STOP = re.compile(r"목\s*차|^(?:contents?|table\s+of\s+contents?)\b|^제\s*\d+\s*[장절편]|^chapter\s*\d+|^\d+(?:\.\d+)*\s*[.)]\s*\S|^[ⅠⅡⅢⅣⅤIVX]+\s*[.)]\s*\S|^[가-힣]\s*[.)]\s*\S"
                     r"|^[-–—•▪▶▷■□●○※*➀-➉①-⑩]\s*\S|\||^ver(?:sion)?\.?\s*\d|^rev\.?\s*[a-z]?\d|^개정\s*\d|(?:19|20)\d{2}\s*[.\-/년]\s*\d{1,2}", re.I)
_T_SENT = re.compile(r"(?:다|요|죠|까|세요|니다)[.!?]?$|[.…]{2,}$|[.!?]$")
_T_WORDY = re.compile(r"[가-힣]{2}|[A-Za-z]{4}")      # 덧붙이는 줄에는 뜻 있는 단어가 있어야 한다(OCR 이 만든 'MEK SAA' 같은 조각 방지)


def extract_manual_title(page_text: str) -> tuple[str, str] | None:
    """표지 첫머리에서 제목을 만든다 → (제목, 근거 줄들(줄바꿈 연결)). 본문이 비면 None."""
    raw = [re.sub(r"\s+", " ", ln).strip() for ln in (page_text or "").splitlines() if ln.strip()]
    if not raw:
        return None
    picked: list[str] = []
    base_hangul = False
    for ln in raw[:TITLE_SCAN_LINES]:
        ln = _T_CUT.sub("", ln).strip()
        if not ln or _T_SKIP.search(ln) or _T_ORG.search(ln) and len(ln) <= 40:
            continue                                                  # 회사·부서·연락처·양식 문구·숫자뿐인 줄은 건너뛴다
        if _T_STOP.search(ln):
            break                                                     # 목차·장·번호 항목·표·버전 줄: 표지 구간 끝
        if len(ln) > 60 or _T_SENT.search(ln):
            if picked:
                break
            continue                                                  # 문장은 제목이 아니다(제목을 못 찾으면 아래에서 첫 줄로 되돌아간다)
        if picked:
            if len(ln) > 40 or not _T_WORDY.search(ln) or (base_hangul and not re.search(r"[가-힣\d]", ln)):
                continue                                              # 한글 제목 뒤의 영문 번역·긴 줄·뜻 없는 조각은 건너뛴다
            if norm_key(ln) in norm_key(" ".join(picked)):
                continue
        else:
            base_hangul = bool(re.search(r"[가-힣]", ln))
        picked.append(ln)
        if len(picked) >= TITLE_MAX_PIECES or len(" · ".join(picked)) >= TITLE_MAX_CHARS:
            break
    if not picked:
        picked = [raw[0]]
    return " · ".join(picked)[:TITLE_MAX_CHARS * 2], "\n".join(picked)


def process_pdf_document(db: Session, doc: Document, pages: list[Page]) -> dict:
    texts = {p.page_no: p.ocr_text or "" for p in pages}
    if doc.data_type == "CONSULTATION":
        flds = _label_fields(pages, LABELS_CONSULT)
        for k, fd in flds.items():
            fd["normalized"] = normalize(db, doc.org_id, "CONSULTATION", k, fd["raw"])
        create_label_candidate(db, doc, "CONSULTATION", flds, texts)
        return {"candidates": 1}
    # MANUAL / SOP: 제목·종류·적용 모델·버전 + 페이지 텍스트 (승인 후 검색 조각 생성)
    from .ingest import storage as _st
    excel = doc.mime in _st.EXCEL_MIMES
    stem = re.sub(r"[_\s]+", " ", Path(doc.filename).stem).strip()
    tt = (stem, f"파일명: {doc.filename}") if excel and stem else extract_manual_title(texts.get(1) or "")   # 엑셀 표는 표지가 없다 → 파일명이 제목
    meta = _label_fields(pages, [("manufacturer", "제조사"), ("revised_on", "개정일"), ("hw_version", "하드웨어"), ("sw_version", "소프트웨어"), ("scope", "적용 범위"),
                                 ("models", "적용 모델")])
    alltext = "\n".join(texts.values())
    found = detect_manual_models(db, doc.org_id, texts)  # 승인된 Master 모델만(퍼지 병합 없음). 표시는 표준명
    models = [f["model"] for f in found]
    ver = detect_manual_version(texts)
    # 문서 종류: 시약 파라미터(파일명·본문에 parameter/파라미터) > SOP > 매뉴얼
    kind = ("PARAMETER" if re.search(r"parameter|파라미터", doc.filename + "\n" + alltext[:4000], re.I)
            else "SOP" if re.search(r"SOP|표준\s*작업", alltext) else "MANUAL")
    flds = {"title": {"raw": tt[0] if tt else None, "normalized": tt[0] if tt else None, "page_no": 1 if tt else None, "source_text": tt[1] if tt else None},
            "doc_kind": {"raw": kind, "normalized": kind, "page_no": None, "source_text": None},
            "models": {"raw": ", ".join(models) or None, "normalized": ", ".join(models) or None,
                       "page_no": found[0]["page_no"] if found else None, "source_text": found[0]["line"] if found else None},
            "doc_version": {"raw": ver["version"] if ver else None, "normalized": ver["version"] if ver else None, "page_no": ver["page_no"] if ver else None,
                            "source_text": ver["line"] if ver else None}}
    for k2, fd in meta.items():
        if k2 == "models":
            continue
        flds[k2] = fd | {"normalized": (parse_date(fd["raw"]).isoformat() if k2 == "revised_on" and parse_date(fd["raw"]) else fd["raw"])}
    create_label_candidate(db, doc, "MANUAL", flds, texts)
    return {"candidates": 1}


def apply_mapping(db: Session, mapping: ImportMapping, user) -> int:
    """매핑 적용: 해당 시트의 미승인 후보는 SUPERSEDED 처리(보존) 후 재생성. 이미 승인된 행은 재생성하지 않는다(중복 방지)."""
    doc = db.get(Document, mapping.document_id)
    rt = mapping.record_type
    if rt not in DATA_TYPES[doc.data_type]["record_types"]:
        raise ValueError("이 업로드 유형에 허용되지 않는 기록 유형")
    old = db.scalars(select(RecordCandidate).where(RecordCandidate.document_id == doc.document_id, RecordCandidate.sheet_name == mapping.sheet_name,
                                                   RecordCandidate.status.not_in(FINAL))).all()
    for c in old:
        c.status = "SUPERSEDED"
        c.change_reason = f"매핑 v{mapping.version} 재적용"
    approved_rows = set(db.scalars(select(RecordCandidate.row_no).where(RecordCandidate.document_id == doc.document_id,
                                                                         RecordCandidate.sheet_name == mapping.sheet_name, RecordCandidate.status == "APPROVED")))
    for m in db.scalars(select(ImportMapping).where(ImportMapping.document_id == doc.document_id, ImportMapping.sheet_name == mapping.sheet_name,
                                                    ImportMapping.mapping_id != mapping.mapping_id, ImportMapping.status == "APPLIED")):
        m.status = "SUPERSEDED"
    rows = db.scalars(select(SourceRow).where(SourceRow.document_id == doc.document_id, SourceRow.sheet_name == mapping.sheet_name,
                                              SourceRow.row_no > (mapping.header_row or 0), SourceRow.is_header.is_(False)).order_by(SourceRow.row_no)).all()
    if rt == "COMPARISON":   # Owner 2026-12-08: 비교검사는 후보·승인 대신 별도 구조로 바로 저장(재적용 시 이전 묶음 보존)
        from . import comparison
        missing = [f for f in required_fields(rt) if f not in mapping.mapping]
        if missing:
            mapping.status, mapping.missing_required = "INCOMPLETE", missing
            return 0
        n = comparison.import_sheet(db, doc, mapping, rows, user)
        mapping.status, mapping.missing_required = "APPLIED", []
        doc.status = "APPROVED"   # 비교검사는 후보 승인 단계가 없음(구조화 저장 = 반영)
        audit(db, org_id=doc.org_id, actor_id=user.user_id if user else None, action="integration.apply_mapping", target_type="document",
              target_id=doc.document_id, detail={"sheet": mapping.sheet_name, "version": mapping.version, "record_type": rt, "comparison_results": n})
        return n
    from . import candidates as svc

    n = 0
    source_type = "EXCEL" if doc.mime in ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/vnd.ms-excel") else "PDF_TABLE"
    for r in rows:
        if r.row_no in approved_rows:
            continue
        mapped_vals = [r.cells[c] for c in mapping.mapping.values() if c is not None and c < len(r.cells) and r.cells[c]]
        if not mapped_vals:
            continue
        cand = create_row_candidate(db, doc, mapping, r, rt, source_type)
        svc.validate(db, cand)
        n += 1
        if n % 100 == 0 and doc.status == "PROCESSING":  # worker 처리 중: 작업 점유(lease) 갱신 — 긴 Excel 처리 중 다른 worker 의 중복 회수 방지
            db.execute(text("UPDATE documents SET lease_until = now() + interval '5 minutes' WHERE document_id = :d"), {"d": doc.document_id})
            db.commit()
    mapping.status = "APPLIED"
    mapping.missing_required = [f for f in required_fields(rt) if f not in mapping.mapping]
    doc.status = "NEEDS_REVIEW"
    audit(db, org_id=doc.org_id, actor_id=user.user_id if user else None, action="integration.apply_mapping", target_type="document",
          target_id=doc.document_id, detail={"sheet": mapping.sheet_name, "version": mapping.version, "record_type": rt, "candidates": n})
    return n


# ------------------------------------------------------------------ validation (non-service-report record types)
def _today():
    return datetime.now(timezone.utc).date()


DUP_BODY_SIMILARITY = 0.8   # 제목·버전이 같은 매뉴얼을 '같은 문서'로 보는 본문 유사도(8자 조각 Jaccard) 하한 — PROPOSED(Owner 12-09 결정: 본문까지 비교)


def _shingles(text: str, n: int = 8) -> set[str]:
    t = re.sub(r"\s+", "", text or "")
    return {t[i:i + n] for i in range(max(1, len(t) - n + 1))} if t else set()


def body_similarity(a: str, b: str) -> float | None:
    """두 본문의 겹침 비율(0~1). 한쪽이 비어 비교할 수 없으면 None(호출 쪽이 이전처럼 제목·버전만으로 판정)."""
    sa, sb = _shingles(a), _shingles(b)
    if not sa or not sb:
        return None
    return len(sa & sb) / len(sa | sb)


def record_findings(db: Session, cand: RecordCandidate, sources: dict) -> list[Finding]:
    F: list[Finding] = []
    rt = cand.record_type
    flds = _fields_dict(db, cand)
    v = {k: f.normalized_value for k, f in flds.items()}
    fields_raw = {k: f.raw_value for k, f in flds.items()}
    doc_type = db.get(Document, cand.document_id).data_type if cand.document_id else None
    ident = cand.identification or {}
    # EXT: 필수 누락 / 형식 오류
    for req in required_fields(rt):
        f = flds.get(req)
        if not f or not (f.normalized_value or f.raw_value):
            F.append(Finding("EXT-01", "MAJOR", f"필수 필드 누락: {req}", target=f"field:{req}"))
        elif f.raw_value and not f.normalized_value:
            F.append(Finding("EXT-02", "MAJOR", f"형식 해석 불가: {req}", target=f"field:{req}", actual=f.raw_value))
    for k, f in flds.items():
        if f.raw_value and not f.normalized_value and k not in required_fields(rt) and k not in YM_FIELDS:  # 년월은 EXT-07(경고, 원문 보존)
            F.append(Finding("EXT-02", "MAJOR", f"형식 해석 불가: {k}", target=f"field:{k}", actual=f.raw_value))
    # SRC/HAL: 원본 셀·페이지 대조
    for k, f in flds.items():
        val = f.raw_value or f.normalized_value
        if not val:
            continue
        if f.origin == "MANUAL":
            if f.manual_verified:
                F.append(Finding("SRC-02", "MINOR", f"관리자 원본 확인 수기 정정값: {k}", target=f"field:{k}", actual=str(val)))
            else:
                src = sources.get(f.source_ref) if f.source_ref else sources.get(f.page_no)
                if not (src and norm_key(str(val)) in norm_key(src)):
                    F.append(Finding("SRC-01", "MAJOR", f"원본에서 확인되지 않는 수정값(원본 확인 표시 없음): {k}", target=f"field:{k}", actual=str(val)))
            continue
        if f.source_ref:
            src = sources.get(f.source_ref)
            if src is None or norm_key(src) != norm_key(f.raw_value or ""):
                F.append(Finding("HAL-01", "CRITICAL", f"원본 셀과 불일치: {k} ({f.source_ref})", target=f"field:{k}", expected=src, actual=f.raw_value))
        elif f.page_no is not None:
            src = sources.get(f.page_no)
            if not src or not f.source_text or norm_key(f.source_text.split("\n")[0]) not in norm_key(src):
                F.append(Finding("HAL-01", "CRITICAL", f"원문에 없는 값: {k}", target=f"field:{k}", page_no=f.page_no))
        elif rt == "MANUAL" and k in ("doc_kind", "models"):
            pass  # 문서 전체에서 파생된 분류값 (원문 위치 없음, 비차단)
        else:
            F.append(Finding("SRC-01", "MAJOR", f"출처 위치 없음: {k}", target=f"field:{k}"))
    for k in ("installed_at", "event_date", "measured_at", "performed_at", "occurred_at"):
        d = parse_date(v.get(k))
        if d and d > _today():
            F.append(Finding("CON-04", "CRITICAL", f"미래 날짜: {k}", target=f"field:{k}", actual=v.get(k)))

    def cust_findings(cref: dict | None, label="거래처"):
        cref = cref or {}
        st = cref.get("status")
        if st == "AMBIGUOUS":
            F.append(Finding("ENT-01", "MAJOR", f"{label} 식별 모호(동명): " + ", ".join(f"{c['name']}({c['region']})" for c in cref.get("candidates", [])), target="customer"))
        elif st == "CONFLICT":
            F.append(Finding("ENT-08", "CRITICAL", f"{label} 코드와 명칭이 서로 다른 거래처를 가리킴", target="customer"))
        elif st != "OK":
            if cref.get("pending_master"):
                F.append(Finding("ENT-07", "MAJOR", f"{label} 기준 데이터 승인 대기 — 승인 후 재검증하면 연결됩니다(미연결 보존)", target="customer"))
            else:
                F.append(Finding("ENT-01", "MAJOR", f"{label} 미식별(승인된 기준 데이터에 없음) — 미연결 보존", target="customer"))

    def dev_findings(dref: dict | None):
        dref = dref or {}
        if dref.get("status") != "OK":
            if dref.get("pending_master"):
                F.append(Finding("ENT-07", "MAJOR", "장비 기준 데이터 승인 대기 — 승인 후 재검증(미연결 보존)", target="device"))
            else:
                F.append(Finding("ENT-02", "MAJOR", "장비 미식별(시리얼번호 없음/미등록) — 미연결 보존", target="device", actual=v.get("serial_no")))
        elif dref.get("conflict"):
            F.append(Finding("ENT-03", "CRITICAL", "시리얼번호가 다른 거래처의 장비로 등록됨", target="device"))

    others = select(RecordCandidate).where(RecordCandidate.org_id == cand.org_id, RecordCandidate.record_type == rt,
                                           RecordCandidate.status.not_in(FINAL), RecordCandidate.lineage_id != cand.lineage_id)

    def in_batch_dup(keys: list[str]):
        """같은 키의 다른 승인 대기 후보 — SQL 1회(키별 조인)로 조회. 이전 구현은 후보마다 전체 대기 후보·필드를 읽어 행 수의 제곱으로 느려졌다(2,000행 실측)."""
        from sqlalchemy.orm import aliased

        vals = [v.get(k) for k in keys]
        if not all(vals):
            return
        q = select(RecordCandidate.sheet_name, RecordCandidate.row_no).where(
            RecordCandidate.org_id == cand.org_id, RecordCandidate.record_type == rt, RecordCandidate.status.not_in(FINAL),
            RecordCandidate.lineage_id != cand.lineage_id)
        for k, x in zip(keys, vals):
            ef = aliased(ExtractedField)
            q = q.join(ef, (ef.candidate_id == RecordCandidate.candidate_id) & (ef.field_name == k) & (func.upper(ef.normalized_value) == str(x).upper()))
        o = db.execute(q.limit(1)).first()
        if o:
            F.append(Finding("DUP-03", "MAJOR", f"동일 키의 다른 승인 대기 후보 존재 ({o.sheet_name or ''}!{o.row_no or ''})", target="record"))

    if rt == "CUSTOMER":
        c = ident.get("customer") or {}
        dec = ident.get("decision")
        if c.get("status") == "EMPTY":
            F.append(Finding("ENT-01", "MAJOR", "거래처코드가 기준 데이터에 없음", target="customer"))
        if c.get("exact_existing") and dec != "LINK_EXISTING":
            F.append(Finding("DUP-01", "MAJOR", "동일 명칭·지역 거래처가 이미 존재 — 기존 거래처 연결(별칭/갱신) 또는 반려 결정 필요", target="customer"))
        if c.get("similar_existing") and not dec:
            F.append(Finding("DUP-02", "MAJOR", "동일 명칭(다른 지역/별칭) 거래처 존재 — 자동 병합 금지, 신규 확정 또는 기존 연결 결정 필요", target="customer"))
        elif not dec and v.get("name") and not c.get("exact_existing"):
            for o in db.scalars(others):
                ov = norm_values(db, o)
                if norm_key(ov.get("name") or "") == norm_key(v["name"]) and norm_key(ov.get("region") or "") != norm_key(v.get("region") or ""):
                    F.append(Finding("DUP-02", "MAJOR", f"같은 명칭의 다른 지역 거래처 후보가 함께 대기 중({ov.get('region') or '지역 없음'}) — 자동 병합 금지, 신규 확정 결정 필요", target="customer"))
                    break
        in_batch_dup(["name", "region"])
    elif rt == "EQUIPMENT":
        cust_findings(ident.get("customer"), "설치 거래처")
        m = ident.get("model") or {}
        master_upload = doc_type in ("EQUIPMENT", "MASTER_COMBINED")
        if v.get("model") and not m.get("standard"):
            if master_upload:  # 장비 Master 원본이 모델 목록의 출처 — 원문 표기 그대로 신규 표준 모델로 등록(유사명 병합 없음)
                F.append(Finding("EXT-06", "MINOR", f"표준 모델 목록에 없는 모델명: {v.get('model')} — 승인 시 원문 표기 그대로 신규 표준 모델로 등록", target="field:model"))
            else:
                F.append(Finding("EXT-06", "MAJOR", f"표준 모델 목록에 없는 모델명: {v.get('model')} (자동 표준화 불가)", target="field:model"))
        raw_sn = (fields_raw.get("serial_no") or "")
        bad = serial_corruption(raw_sn)
        if bad:
            F.append(Finding("ENT-08", "MAJOR", f"시리얼 형식 손상 의심 — {bad}. 원본(장비 명판·계약서)으로 확인 후 정정", target="field:serial_no", actual=raw_sn))
        for ymf, label in (("installed_ym", "설치(세팅) 년월"), ("manufactured_ym", "제조 년월")):
            if fields_raw.get(ymf) and not v.get(ymf):
                F.append(Finding("EXT-07", "MINOR", f"{label} 해석 불가·모호 — 원문 보존: {fields_raw.get(ymf)}", target=f"field:{ymf}"))
        ex = ident.get("existing_device")
        if ex:
            if cand.customer_id and ex["customer_id"] != str(cand.customer_id):
                F.append(Finding("CON-06", "CRITICAL", "이미 다른 거래처에 등록된 시리얼 — 이전 이력(EQUIPMENT_EVENT)으로 등록해야 함", target="device"))
            else:
                F.append(Finding("DUP-01", "MAJOR", "동일 시리얼 장비가 이미 등록됨", target="device"))
        in_batch_dup(["serial_no"])
    elif rt == "EQUIPMENT_EVENT":
        dev_findings(ident.get("device"))
        et = v.get("event_type")
        d = ident.get("device") or {}
        if et == "TRANSFER":
            fc, tc = ident.get("from_customer") or {}, ident.get("to_customer") or {}
            cust_findings(tc, "신규 거래처")
            if fc.get("status") == "OK" and d.get("status") == "OK" and fc["customer_id"] != d["customer_id"]:
                F.append(Finding("CON-07", "CRITICAL", "이전 거래처가 장비의 현재 설치 거래처와 다름", target="device"))
        if et == "REPLACE" and (ident.get("replaced_by") or {}).get("status") != "OK":
            F.append(Finding("ENT-02", "MAJOR", "교체 장비 시리얼 미등록", target="field:replaced_by_serial"))
        if d.get("device_status") == "DISPOSED":
            F.append(Finding("CON-10", "MAJOR", "폐기된 장비에 대한 이력", target="device"))
    elif rt in ("QC", "CAL"):
        dev_findings(ident.get("device"))
        dt_field = "measured_at" if rt == "QC" else "performed_at"
        dd = parse_date(v.get(dt_field))
        if v.get("analyte") and v["analyte"] not in KNOWN_ANALYTES:
            F.append(Finding("EXT-04", "MAJOR", f"알 수 없는 항목명: {v['analyte']}", target="field:analyte"))
        if cand.device_id and dd:
            dev = db.get(Device, cand.device_id)
            if dev.installed_at and dd < dev.installed_at:
                F.append(Finding("CON-09", "MAJOR", "설치일 이전의 측정 기록", target="field:" + dt_field, expected=f">= {dev.installed_at}", actual=dd.isoformat()))
            if dev.status == "DISPOSED":
                F.append(Finding("CON-10", "MAJOR", "폐기된 장비의 기록", target="device"))
        if rt == "QC":
            unit, an = v.get("unit"), v.get("analyte")
            if unit and an in ALLOWED_UNITS and unit not in ALLOWED_UNITS[an]:
                F.append(Finding("NUM-02", "MAJOR", f"단위 비정상: {unit}", target="field:unit", expected="/".join(sorted(ALLOWED_UNITS[an])), actual=unit))
            lo, hi = parse_decimal(v.get("reference_low")), parse_decimal(v.get("reference_high"))
            if lo is not None and hi is not None and lo > hi:
                F.append(Finding("CON-08", "MAJOR", "기준 하한이 상한보다 큼", target="field:reference_low"))
            if cand.device_id and dd and an and v.get("value"):
                same = db.scalars(select(QcResult).where(QcResult.device_id == cand.device_id, QcResult.measured_at == dd, QcResult.analyte == an,
                                                         QcResult.level.is_not_distinct_from(v.get("level")), QcResult.lot.is_not_distinct_from(v.get("lot")))).all()
                val = Decimal(v["value"])
                if any(q.value == val for q in same):
                    F.append(Finding("DUP-01", "MAJOR", "동일 장비·일자·항목·Level·Lot·값의 승인 QC 존재", target="record"))
                elif same:
                    F.append(Finding("CON-05", "MAJOR", "기존 승인 QC 와 동일 조건 다른 값 (모순)", target="field:value",
                                     expected=", ".join(str(q.value) for q in same), actual=v["value"]))
            in_batch_dup(["serial_no", "measured_at", "analyte", "level", "lot", "value"])
        else:
            if cand.device_id and dd and v.get("analyte"):
                if db.scalar(select(func.count()).select_from(CalEvent).where(CalEvent.device_id == cand.device_id, CalEvent.performed_at == dd,
                                                                              CalEvent.analyte == v["analyte"], CalEvent.result == v.get("result"))):
                    F.append(Finding("DUP-01", "MAJOR", "동일 Cal 기록 존재", target="record"))
            in_batch_dup(["serial_no", "performed_at", "analyte", "lot"])
    elif rt == "CONSULTATION":
        cust_findings(ident.get("customer"))
        d = ident.get("device")
        if d and d.get("status") != "OK":
            F.append(Finding("ENT-02", "MAJOR", "기재된 시리얼 장비 미식별 — 미연결 보존", target="device"))
        elif d and d.get("conflict"):
            F.append(Finding("ENT-03", "CRITICAL", "시리얼번호가 다른 거래처의 장비", target="device"))
        if cand.customer_id and parse_date(v.get("occurred_at")) and v.get("content"):
            if db.scalar(select(func.count()).select_from(Consultation).where(Consultation.customer_id == cand.customer_id,
                                                                              Consultation.occurred_at == parse_date(v["occurred_at"]), Consultation.content == v["content"])):
                F.append(Finding("DUP-01", "MAJOR", "동일 상담 기록 존재", target="record"))
    elif rt == "MANUAL":
        # 제목·버전만으로는 서로 다른 문서를 같은 문서로 오판한다(제목이 첫 줄 그대로라 '○○ 지침서' 같은 일반어이고 버전이 비는 경우가 흔함, 실자료 27건 중 12건 오탐).
        # 제목·버전이 같은 승인 문서 중 본문까지 거의 같은 것(유사도 DUP_BODY_SIMILARITY 이상)이 있을 때만 차단한다. 자기 자신(이미 승인된 후보)은 제외.
        text_now = "\n".join(str(sources[k]) for k in sorted(sources, key=str)) if sources else ""
        for k in db.scalars(select(KnowledgeDocument).where(KnowledgeDocument.org_id == cand.org_id, KnowledgeDocument.title == v.get("title"),
                                                            KnowledgeDocument.doc_version.is_not_distinct_from(v.get("doc_version")),
                                                            KnowledgeDocument.candidate_id != cand.candidate_id).limit(10)):
            sim = body_similarity(text_now, "\n".join(c.text for c in db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.knowledge_id == k.knowledge_id).order_by(KnowledgeChunk.page_no))))
            if sim is None or sim >= DUP_BODY_SIMILARITY:
                F.append(Finding("DUP-01", "MAJOR", "동일 제목·버전의 승인 매뉴얼 존재" + ("" if sim is None else f"(본문 유사도 {sim:.0%})"), target="record"))
                break
    return F


def sources_for(db: Session, cand: RecordCandidate) -> dict:
    if cand.sheet_name is not None and cand.row_no is not None:
        out = {}
        for r in db.scalars(select(SourceRow).where(SourceRow.document_id == cand.document_id, SourceRow.sheet_name == cand.sheet_name, SourceRow.row_no == cand.row_no)):
            for i, c in enumerate(r.cells):
                out[f"{r.sheet_name}!{col_letter(i)}{r.row_no}"] = c or ""
        return out
    return {p.page_no: p.ocr_text or "" for p in db.scalars(select(Page).where(Page.document_id == cand.document_id))}


# ------------------------------------------------------------------ approval (canonical writes)
def _memory(db, cand, user, subject_type, subject_id, summary, payload):
    db.add(MemoryVersion(org_id=cand.org_id, subject_type=subject_type, subject_id=subject_id, version=1, summary=summary[:2000], approved_by=user.user_id))
    ev = Outbox(org_id=cand.org_id, event_type=f"{subject_type.lower()}.approved", dedupe_key=f"{subject_type.lower()}.approved:{subject_id}", payload=payload | {"summary": summary[:500]})
    db.add(ev)
    db.flush()
    from .memory_delivery import deliver

    deliver(db, ev)


CUSTOMER_ATTRS = ("account_manager", "check_flag", "note")
DEVICE_ATTRS = ("installed_ym", "manufactured_ym", "category_major", "category", "acquisition_type", "team", "account_manager", "note")


def _attrs(v: dict, keys) -> dict:
    """정본 열이 없는 원본 열을 추가 속성으로 보존(값이 있는 것만)."""
    return {k: v[k] for k in keys if v.get(k)}


def approve_record(db: Session, cand: RecordCandidate, user) -> dict:
    rt = cand.record_type
    v = norm_values(db, cand)
    ident = cand.identification or {}
    result: dict = {"record_type": rt}
    if rt == "CUSTOMER":
        target = None
        if (ident.get("customer") or {}).get("status") == "OK":
            target = db.get(Customer, uuid.UUID(ident["customer"]["customer_id"]))
        elif ident.get("decision") == "LINK_EXISTING" and ident.get("target_customer_id"):
            target = db.get(Customer, uuid.UUID(ident["target_customer_id"]))
        aliases = [a.strip() for a in re.split(r"[;,/]", v.get("aliases") or "") if a.strip()]
        if v.get("previous_name"):
            aliases.append(v["previous_name"])
        if target is None:
            target = Customer(org_id=cand.org_id, canonical_name=v["name"], region=v.get("region") or "", source_candidate_id=cand.candidate_id,
                              attributes=_attrs(v, CUSTOMER_ATTRS) or None)
            db.add(target)
            db.flush()
            aliases.append(v["name"])
            if v.get("previous_name"):
                db.add(CustomerNameHistory(customer_id=target.customer_id, old_name=v["previous_name"], new_name=v["name"],
                                           changed_on=parse_date(v.get("name_changed_on")), candidate_id=cand.candidate_id))
            result["action"] = "CREATED"
        else:
            if v.get("name") and v["name"] != target.canonical_name:
                db.add(CustomerNameHistory(customer_id=target.customer_id, old_name=target.canonical_name, new_name=v["name"],
                                           changed_on=parse_date(v.get("name_changed_on")), candidate_id=cand.candidate_id))
                aliases.append(target.canonical_name)
                target.canonical_name = v["name"]
            aliases.append(v.get("name") or target.canonical_name)
            result["action"] = "UPDATED"
        existing = {a.normalized for a in db.scalars(select(CustomerAlias).where(CustomerAlias.customer_id == target.customer_id))}
        for a in aliases:
            k = norm_key(a)
            if k and k not in existing:
                db.add(CustomerAlias(org_id=cand.org_id, customer_id=target.customer_id, alias=a, normalized=k))
                existing.add(k)
        cand.customer_id = target.customer_id
        result["customer_code"] = f"CUS-{target.customer_code:06d}" if target.customer_code else None
        _memory(db, cand, user, "CUSTOMER", target.customer_id, f"거래처 {target.canonical_name}({target.region}) {result['action']}", {"customer_id": str(target.customer_id)})
    elif rt == "EQUIPMENT":
        m = ident.get("model") or {}
        if not m.get("standard") and v.get("model"):  # 장비 Master 원본의 원문 모델명을 신규 표준 모델로 등록(정규화 키가 같은 기존 모델이 있으면 재사용)
            std, manu, mid = standardize_model(db, cand.org_id, v["model"])
            if not std:
                em = EquipmentModel(org_id=cand.org_id, manufacturer=v.get("manufacturer") or "미상", standard_name=v["model"], synonyms=[])
                db.add(em)
                db.flush()
                std, manu, mid = em.standard_name, em.manufacturer, em.model_id
            m = {"standard": std, "manufacturer": manu, "model_id": str(mid)}
        d = Device(org_id=cand.org_id, customer_id=cand.customer_id, model=m.get("standard") or v["model"], manufacturer=m.get("manufacturer") or v.get("manufacturer"),
                   model_id=uuid.UUID(m["model_id"]) if m.get("model_id") else None, serial_no=v["serial_no"],
                   installed_at=parse_date(v.get("installed_at")), status="ACTIVE", source_candidate_id=cand.candidate_id,
                   attributes=_attrs(v, DEVICE_ATTRS) or None)
        db.add(d)
        db.flush()
        if d.installed_at:
            db.add(DeviceEvent(device_id=d.device_id, event_type="INSTALL", event_date=d.installed_at, to_customer_id=d.customer_id, candidate_id=cand.candidate_id))
        cand.device_id = d.device_id
        result["device_id"] = str(d.device_id)
        _memory(db, cand, user, "DEVICE", d.device_id, f"장비 {d.model} {d.serial_no} 등록", {"device_id": str(d.device_id), "customer_id": str(d.customer_id)})
    elif rt == "EQUIPMENT_EVENT":
        dev = db.get(Device, cand.device_id)
        et = v["event_type"]
        ev = DeviceEvent(device_id=dev.device_id, event_type=et, event_date=parse_date(v["event_date"]), note=v.get("note"), candidate_id=cand.candidate_id,
                         from_customer_id=dev.customer_id)
        if et == "TRANSFER":
            to = uuid.UUID(ident["to_customer"]["customer_id"])
            ev.to_customer_id = to
            dev.customer_id = to
            dev.status = "ACTIVE"
        elif et == "REPLACE":
            ev.replaced_by_device_id = uuid.UUID(ident["replaced_by"]["device_id"])
            dev.status = "REPLACED"
        elif et == "DISPOSE":
            dev.status = "DISPOSED"
        db.add(ev)
        _memory(db, cand, user, "DEVICE_EVENT", dev.device_id, f"장비 {dev.serial_no} {et} {v['event_date']}", {"device_id": str(dev.device_id), "customer_id": str(dev.customer_id)})
    elif rt == "QC":
        q = QcResult(org_id=cand.org_id, device_id=cand.device_id, measured_at=parse_date(v["measured_at"]), analyte=v["analyte"], level=v.get("level"), lot=v.get("lot"),
                     value=Decimal(v["value"]), value_raw=_fields_dict(db, cand)["value"].raw_value or v["value"], unit=v.get("unit"),
                     reference_low=parse_decimal(v.get("reference_low")), reference_high=parse_decimal(v.get("reference_high")),
                     source_document_id=cand.document_id, page_no=_fields_dict(db, cand)["value"].page_no, source_row=cand.row_no or 0,
                     source_sheet=cand.sheet_name, candidate_id=cand.candidate_id)
        db.add(q)
        db.flush()
        _memory(db, cand, user, "QC_RESULT", q.qc_id, f"QC {v['analyte']} {v['measured_at']}", {"device_id": str(cand.device_id), "customer_id": str(cand.customer_id)})
    elif rt == "CAL":
        c = CalEvent(org_id=cand.org_id, device_id=cand.device_id, performed_at=parse_date(v["performed_at"]), analyte=v["analyte"], lot=v.get("lot"),
                     result=v["result"], source_document_id=cand.document_id, source_row=cand.row_no or 0, source_sheet=cand.sheet_name, candidate_id=cand.candidate_id)
        db.add(c)
        db.flush()
        _memory(db, cand, user, "CAL_EVENT", c.cal_id, f"Cal {v['analyte']} {v['performed_at']} {v['result']}", {"device_id": str(cand.device_id), "customer_id": str(cand.customer_id)})
    elif rt == "CONSULTATION":
        f = _fields_dict(db, cand)
        c = Consultation(org_id=cand.org_id, customer_id=cand.customer_id, device_id=cand.device_id, occurred_at=parse_date(v["occurred_at"]), channel=v.get("channel"),
                         content=v["content"], staff=v.get("staff"), candidate_id=cand.candidate_id, source_document_id=cand.document_id,
                         source_sheet=cand.sheet_name, source_row=cand.row_no, page_no=f["content"].page_no, approved_by=user.user_id)
        db.add(c)
        db.flush()
        _memory(db, cand, user, "CONSULTATION", c.consult_id, f"상담 {v['occurred_at']} {v['content'][:80]}", {"customer_id": str(cand.customer_id)})
    elif rt == "MANUAL":
        k = KnowledgeDocument(org_id=cand.org_id, title=v["title"], doc_kind=v.get("doc_kind"), models=[m.strip() for m in (v.get("models") or "").split(",") if m.strip()],
                              doc_version=v.get("doc_version"), manufacturer=v.get("manufacturer"), hw_version=v.get("hw_version"), sw_version=v.get("sw_version"),
                              revised_on=parse_date(v.get("revised_on")), scope=v.get("scope"),
                              source_document_id=cand.document_id, candidate_id=cand.candidate_id, approved_by=user.user_id)
        db.add(k)
        db.flush()
        for p in db.scalars(select(Page).where(Page.document_id == cand.document_id).order_by(Page.page_no)):
            if (p.ocr_text or "").strip():  # 빈 페이지(BLANK)는 검색 조각을 만들지 않는다
                db.add(KnowledgeChunk(knowledge_id=k.knowledge_id, page_no=p.page_no, text=p.ocr_text))
        db.flush()
        from . import cbr

        result["guidelines"] = str(cbr.extract_guidelines(db, k))
        cbr.recompute_validity(db, cand.org_id)
        _memory(db, cand, user, "KNOWLEDGE", k.knowledge_id, f"매뉴얼/SOP {v['title']}", {})
    else:
        raise ValueError(rt)
    if rt in ("QC", "CAL", "CONSULTATION") and cand.device_id:
        from . import cbr

        db.flush()
        cbr.rebuild_device(db, cand.device_id)  # 후속 기록 → 재발 관찰 기간(last_checked) 갱신
    return result


def refresh_document_status(db: Session, document_id) -> None:
    doc = db.get(Document, document_id)
    pending = db.scalar(select(func.count()).select_from(RecordCandidate).where(RecordCandidate.document_id == document_id, RecordCandidate.status.not_in(FINAL)))
    approved = db.scalar(select(func.count()).select_from(RecordCandidate).where(RecordCandidate.document_id == document_id, RecordCandidate.status == "APPROVED"))
    incomplete = db.scalar(select(func.count()).select_from(ImportMapping).where(ImportMapping.document_id == document_id, ImportMapping.status == "INCOMPLETE"))
    registered = db.scalar(select(func.count()).select_from(RecordCandidate).where(
        RecordCandidate.document_id == document_id, RecordCandidate.status == "REGISTERED"))
    if pending == 0 and incomplete == 0 and doc.status in ("NEEDS_REVIEW",):
        doc.status = "REGISTERED" if registered else ("APPROVED" if approved else "REJECTED")


# ------------------------------------------------------------------ statistics
def file_stats(db: Session, doc: Document) -> dict:
    total_rows = db.scalar(select(func.count()).select_from(SourceRow).where(SourceRow.document_id == doc.document_id, SourceRow.is_header.is_(False)))
    cands = db.execute(select(RecordCandidate.status, func.count()).where(RecordCandidate.document_id == doc.document_id, RecordCandidate.status != "SUPERSEDED")
                       .group_by(RecordCandidate.status)).all()
    by = {s: n for s, n in cands}
    n_c = sum(by.values())
    failed = by.get("FAILED", 0) + by.get("NEEDS_INPUT", 0)
    unlinked = db.scalar(select(func.count()).select_from(RecordCandidate).where(
        RecordCandidate.document_id == doc.document_id, RecordCandidate.status.not_in(FINAL), RecordCandidate.record_type.in_(HISTORY_TYPES),
        RecordCandidate.customer_id.is_(None)))
    denom = total_rows if total_rows else (1 if n_c else 0)
    return {"rows": total_rows, "candidates": n_c, "by_status": by,
            "extraction_rate": round(n_c / denom * 100, 1) if denom else None,
            "validation_fail_rate": round(failed / n_c * 100, 1) if n_c else None,
            "pending_approval": by.get("VERIFIED", 0) + failed, "approved": by.get("APPROVED", 0), "unlinked": unlinked}


def overview(db: Session, org_id) -> dict:
    cust = db.scalar(select(func.count()).select_from(Customer).where(Customer.org_id == org_id))
    dev = db.scalar(select(func.count()).select_from(Device).where(Device.org_id == org_id))
    from .models import ServiceReport

    from .direct_records import trusted
    reports = db.scalar(select(func.count()).select_from(ServiceReport).where(trusted(ServiceReport),ServiceReport.org_id == org_id))
    hist = select(RecordCandidate).where(RecordCandidate.org_id == org_id, RecordCandidate.record_type.in_(HISTORY_TYPES), RecordCandidate.status.not_in(["SUPERSEDED", "REJECTED"]))
    hist_total = db.scalar(select(func.count()).select_from(hist.subquery()))
    linked = db.scalar(select(func.count()).select_from(hist.where(
        RecordCandidate.customer_id.is_not(None),
        (RecordCandidate.device_id.is_not(None)) | (RecordCandidate.record_type.in_(["CONSULTATION"]))
        # 승인 뒤 리포트에서 장비를 연결한 경우(후보 원본은 그대로 두므로 정본 리포트 기준으로도 센다)
        | select(ServiceReport.report_id).where(ServiceReport.candidate_id == RecordCandidate.candidate_id, ServiceReport.device_id.is_not(None)).exists()).subquery()))
    unlinked = hist_total - linked
    failed = db.scalar(select(func.count()).select_from(RecordCandidate).where(RecordCandidate.org_id == org_id, RecordCandidate.status.in_(["FAILED", "NEEDS_INPUT"])))
    pending = db.scalar(select(func.count()).select_from(RecordCandidate).where(RecordCandidate.org_id == org_id, RecordCandidate.status == "VERIFIED"))
    master_pending = db.scalar(select(func.count()).select_from(RecordCandidate).where(RecordCandidate.org_id == org_id, RecordCandidate.record_type.in_(MASTER_TYPES),
                                                                                        RecordCandidate.status.not_in(FINAL)))
    steps = []
    for dt_key, meta in sorted(DATA_TYPES.items(), key=lambda x: x[1]["order"]):
        docs = db.scalar(select(func.count()).select_from(Document).where(Document.org_id == org_id, Document.data_type == dt_key))
        rts = meta["record_types"]
        appr = db.scalar(select(func.count()).select_from(RecordCandidate).where(RecordCandidate.org_id == org_id, RecordCandidate.record_type.in_(rts), RecordCandidate.status == "APPROVED"))
        pend = db.scalar(select(func.count()).select_from(RecordCandidate).where(RecordCandidate.org_id == org_id, RecordCandidate.record_type.in_(rts), RecordCandidate.status.not_in(FINAL)))
        steps.append({"data_type": dt_key, "order": meta["order"], "label": meta["label"], "folder": meta["folder"], "files": docs, "approved": appr, "pending": pend})
    return {"customers": cust, "devices": dev, "service_reports": reports, "history_candidates": hist_total, "linked": linked, "unlinked": unlinked,
            "link_rate": round(linked / hist_total * 100, 1) if hist_total else None, "validation_failed": failed, "pending_approval": pending,
            "master_pending": master_pending, "master_ready": cust > 0 and dev > 0 and master_pending == 0, "steps": steps}
