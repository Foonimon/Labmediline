"""검증 규칙 엔진 (rules-0.1.0, 기획서 v2.2 §11 오류 코드 체계 기반 초기 제안).

심각도: CRITICAL(점수 무관 차단) / MAJOR(보완 필요, 승인 차단) / MINOR(비차단 경고)
"""
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal

from ..ingest.extract import KNOWN_ANALYTES, norm_key, parse_date, parse_decimal


def _hflag(name: str) -> bool:
    from ..harness.versions import flag  # 하네스 버전 스위치(회귀 재실행·활성 버전)

    return flag(name)

RULE_VERSION = "rules-0.1.0"

ALLOWED_UNITS = {
    "HbA1c": {"%", "mmol/mol"},
    "CRP": {"mg/L", "mg/dL"},
    "TSH": {"uIU/mL", "mIU/L", "μIU/mL"},
    "T4": {"ng/dL", "pmol/L"},
}
UNCONFIRMED = {"미확인", "확인필요", "원문확인필요", "없음"}

DOC_REQUIRED = ["visit_date", "hospital", "model", "action"]
CHAT_REQUIRED = ["visit_date", "hospital", "symptom"]


@dataclass
class Finding:
    code: str
    severity: str
    message: str
    target: str | None = None
    expected: str | None = None
    actual: str | None = None
    page_no: int | None = None
    message_id: str | None = None

    @property
    def category(self) -> str:
        return self.code.split("-")[0]


def _num_tokens(text: str) -> set[str]:
    """공백 단위 토큰 중 완전한 숫자 토큰만 (날짜·Lot 번호 내부 숫자는 제외)."""
    out = set()
    for t in (text or "").split():
        d = parse_decimal(t)
        if d is not None:
            out.add(str(d.normalize()))
    return out


def _dnorm(v) -> str | None:
    if v is None:
        return None
    d = v if isinstance(v, Decimal) else parse_decimal(str(v))
    return str(d.normalize()) if d is not None else None


def run_rules(ctx: dict) -> list[Finding]:
    """ctx 구성:
    source_type: DOCUMENT | CHAT
    fields: {name: {raw, normalized, page_no, source_text, source_ref, origin, manual_verified}}
    rows: [{row_no, kind, analyte, level, lot, value_raw, value, unit, result, measured_at, page_no, source_text, origin, manual_verified}]
    sources: {page_no or message_id: text}
    identification: {customer: {...}, device: {...}}
    customer_id, device_id, duplicates: [report_no,...]
    """
    f: list[Finding] = []
    fields, rows, sources = ctx["fields"], ctx["rows"], ctx["sources"]
    is_doc = ctx["source_type"] == "DOCUMENT"
    is_chat = ctx["source_type"] == "CHAT"
    all_source_text = "\n".join(sources.values())

    def src_text_for(fd) -> str | None:
        key = fd.get("page_no") if is_doc else fd.get("source_ref")
        return sources.get(key) if key is not None else None

    # ---- EXT: 필수 정보 누락
    for name in CHAT_REQUIRED if is_chat else DOC_REQUIRED:
        fd = fields.get(name) or {}
        if not fd.get("normalized") and not fd.get("raw"):
            f.append(Finding("EXT-01", "MAJOR", f"필수 필드 누락: {name}", target=f"field:{name}"))
    vd = fields.get("visit_date") or {}
    if vd.get("raw") and not vd.get("normalized"):
        f.append(Finding("EXT-02", "MAJOR", "방문일을 날짜로 해석할 수 없음", target="field:visit_date", actual=vd.get("raw"), page_no=vd.get("page_no")))
    if vd.get("normalized"):
        d = parse_date(vd["normalized"])
        if d and d > datetime.now(timezone.utc).date():
            f.append(Finding("CON-04", "CRITICAL", "방문일이 미래 날짜", target="field:visit_date", actual=vd["normalized"]))

    # ---- SRC / HAL: 출처 부재 및 원문 불일치 (텍스트 필드)
    for name, fd in fields.items():
        val = fd.get("raw") or fd.get("normalized")
        if not val:
            continue
        st = src_text_for(fd)
        if fd.get("origin") == "MANUAL":
            if fd.get("manual_verified"):
                f.append(Finding("SRC-02", "MINOR", f"관리자 원본 확인 수기 정정값: {name}", target=f"field:{name}", actual=str(val), page_no=fd.get("page_no")))
            elif st and norm_key(str(val)) in norm_key(st):
                pass  # 수정값이 원문에 존재
            else:
                f.append(Finding("SRC-01", "MAJOR", f"원문에서 확인되지 않는 수정값(원본 확인 표시 없음): {name}", target=f"field:{name}", actual=str(val), page_no=fd.get("page_no")))
            continue
        if st is None or not fd.get("source_text"):
            f.append(Finding("SRC-01", "MAJOR", f"출처 위치 없음: {name}", target=f"field:{name}", actual=str(val)))
            continue
        if norm_key(fd["source_text"]) not in norm_key(st) or (fd.get("raw") and norm_key(fd["raw"]) not in norm_key(fd["source_text"])):
            f.append(Finding("HAL-01", "CRITICAL", f"원문에 없는 값: {name}", target=f"field:{name}", actual=str(val), page_no=fd.get("page_no")))

    # ---- ENT: 거래처/장비 식별
    ident = ctx.get("identification") or {}
    cust = ident.get("customer") or {}
    if not ctx.get("customer_id"):
        if cust.get("status") == "AMBIGUOUS":
            names = ", ".join(f"{c['name']}({c['region']})" for c in cust.get("candidates", []))
            f.append(Finding("ENT-01", "MAJOR", f"동명 거래처 식별 모호: {names}", target="customer", actual=(fields.get("hospital") or {}).get("raw")))
        elif cust.get("pending_master"):
            f.append(Finding("ENT-07", "MAJOR", "거래처 기준 데이터 승인 대기 — 승인 후 재검증하면 연결(미연결 보존)", target="customer"))
        else:
            f.append(Finding("ENT-01", "MAJOR", "거래처 미식별(승인된 기준 데이터 없음) — 미연결 보존", target="customer", actual=(fields.get("hospital") or {}).get("raw")))
    elif "FUZZY" in (cust.get("method") or "") and not ident.get("customer_confirmed"):
        # 유사도 매칭은 추론이므로 관리자 확인 전 승인 불가 (Owner 정책: 임의 추론 저장 금지)
        f.append(Finding("ENT-05", "MAJOR", "거래처 유사도 매칭(OCR 오인 가능) — 관리자 확인 필요", target="customer"))
    if "REGION_MISMATCH" in (cust.get("method") or ""):
        f.append(Finding("ENT-06", "MAJOR", "원문 지역과 등록 거래처 지역 불일치", target="customer"))
    dev = ident.get("device") or {}
    if dev.get("conflict") == "SERIAL_BELONGS_TO_OTHER_CUSTOMER":
        f.append(Finding("ENT-03", "CRITICAL", "일련번호가 다른 거래처의 장비로 등록됨(거래처 오인 위험)", target="device",
                         actual=(fields.get("serial") or {}).get("normalized")))
    if dev.get("model_conflict"):
        mc = dev["model_conflict"]
        f.append(Finding("ENT-04", "CRITICAL", "원문 장비 모델과 일련번호 등록 모델 불일치", target="device", expected=mc["registered"], actual=mc["written"]))
    if not ctx.get("device_id"):
        n = len(dev.get("candidates") or [])
        if dev.get("pending_master"):
            f.append(Finding("ENT-07", "MAJOR", "장비 기준 데이터 승인 대기 — 승인 후 재검증(미연결 보존)", target="device"))
        else:
            msg = "장비 미식별(일련번호 없음/미등록)" + (f" — 후보 {n}대" if n else "")
            f.append(Finding("ENT-02", "MAJOR", msg, target="device", actual=(fields.get("serial") or {}).get("raw")))
    elif dev.get("method") == "SERIAL_FUZZY" and not ident.get("device_confirmed"):
        f.append(Finding("ENT-05", "MAJOR", "일련번호 유사도 매칭 — 관리자 확인 필요", target="device"))

    # ---- NUM / EXT-03: QC·Cal 행
    visit = vd.get("normalized")
    table_vals: dict[str, set[str]] = {}
    for r in rows:
        tgt = f"{r['kind'].lower()}:{r['row_no']}"
        if r["kind"] == "QC":
            missing = [k for k in ("measured_at", "analyte", "value", "unit") if not r.get(k)]
        else:
            missing = [k for k in ("measured_at", "analyte", "result") if not r.get(k)]
        if missing:
            f.append(Finding("EXT-03", "MAJOR", f"{r['kind']} 행 {r['row_no']} 필수 값 누락: {', '.join(missing)}", target=tgt, page_no=r.get("page_no"), actual=r.get("source_text")))
        if r.get("analyte") and r["analyte"] not in KNOWN_ANALYTES:
            f.append(Finding("EXT-04", "MAJOR", f"알 수 없는 항목명: {r['analyte']}", target=tgt, page_no=r.get("page_no")))
        st_page = sources.get(r.get("page_no")) if is_doc else all_source_text
        if r["kind"] == "QC" and r.get("value") is not None:
            v = _dnorm(r["value"])
            table_vals.setdefault(r.get("analyte") or "?", set()).add(v)
            line_nums = _num_tokens(r.get("source_text") or "")
            line_ok = bool(r.get("source_text")) and st_page is not None and norm_key(r["source_text"]) in norm_key(st_page)
            if r.get("origin") == "MANUAL" and r.get("manual_verified"):
                f.append(Finding("SRC-02", "MINOR", f"QC 행 {r['row_no']} 관리자 원본 확인 수기 정정 수치", target=tgt, actual=v, page_no=r.get("page_no")))
            elif (not line_ok or v not in line_nums) and _hflag("rules.numeric_check"):
                orig = ", ".join(sorted(line_nums)) or None
                f.append(Finding("NUM-01", "CRITICAL", f"QC 행 {r['row_no']} 수치가 원본과 불일치", target=tgt, expected=orig, actual=v, page_no=r.get("page_no")))
            unit = r.get("unit")
            if unit and r.get("analyte") in ALLOWED_UNITS and unit not in ALLOWED_UNITS[r["analyte"]]:
                f.append(Finding("NUM-02", "MAJOR", f"QC 행 {r['row_no']} 단위 비정상: {unit}", target=tgt, expected="/".join(sorted(ALLOWED_UNITS[r["analyte"]])), actual=unit, page_no=r.get("page_no")))
            if unit and r.get("source_text") and r.get("origin") != "MANUAL" and norm_key(unit) not in norm_key(r["source_text"]):
                f.append(Finding("NUM-02", "MAJOR", f"QC 행 {r['row_no']} 단위가 원문과 불일치", target=tgt, actual=unit, page_no=r.get("page_no")))
        if r.get("measured_at") and visit and r["measured_at"] != visit:
            f.append(Finding("NUM-03", "MINOR", f"{r['kind']} 행 {r['row_no']} 측정일이 방문일과 다름", target=tgt, expected=visit, actual=r["measured_at"], page_no=r.get("page_no")))

    # ---- CON: 본문-표 수치 모순, 원인 상태 모순
    for name in ("symptom", "action", "outcome", "follow_up"):
        txt = (fields.get(name) or {}).get("normalized") or ""
        for analyte in KNOWN_ANALYTES:
            for m in re.finditer(re.escape(analyte) + r"\s*(-?\d+(?:[.,]\d+)?)", txt, re.I):
                v = _dnorm(m.group(1))
                if analyte in table_vals and v not in table_vals[analyte]:
                    f.append(Finding("CON-02", "MAJOR", f"본문({name}) {analyte} {v} 가 QC 표 값과 다름", target=f"field:{name}",
                                     expected=", ".join(sorted(table_vals[analyte])), actual=v, page_no=(fields.get(name) or {}).get("page_no")))
    cc = norm_key((fields.get("confirmed_cause") or {}).get("normalized") or "")
    oc = norm_key((fields.get("outcome") or {}).get("normalized") or "")
    if cc and cc not in UNCONFIRMED and "원인미확인" in oc:
        f.append(Finding("CON-01", "MAJOR", "확정 원인 기재와 결과(원인 미확인)가 모순", target="field:confirmed_cause"))

    # ---- SPLIT: 다쪽 SR 문서 분할을 자동으로 확정하지 못함(D-6) — 경고만, 검수자가 원본과 확인
    sr = (ctx.get("identification") or {}).get("split_review")
    if sr:
        f.append(Finding("SPLIT-01", "MINOR", {"PARTIAL_HEADERS": "일부 쪽에만 SR 양식 머리글 — 여러 리포트가 한 건으로 합쳐졌을 수 있음",
                                               "WHOLE_REPORT_EXISTS": "이미 문서 전체로 처리된 원본 — 쪽 분할은 사람 확인 후",
                                               "HEADER_MISSING_ON_REPROCESS": "재처리에서 일부 쪽 머리글 판독 실패 — 쪽 단위 유지"}.get(sr, sr), target="record"))
    # ---- SRC-CMP: 같은 원본 쪽의 전산화본·OCR 처리 버전 값이 다름(S3) — 경고, 검수자가 원본과 대조
    diff = [m["field"] for m in ((ctx.get("origin_compare") or {}).get("mismatches") or []) if m["kind"] == "DIFFERENT"]
    if diff:
        f.append(Finding("SRC-CMP-01", "MINOR", "전산화본·OCR 값 불일치: " + ", ".join(diff), target="record"))
    # ---- DUP
    for rn in ctx.get("duplicates") or []:
        f.append(Finding("DUP-01", "MAJOR", f"동일 거래처·장비·방문일의 승인 정본 존재 (SR-{rn:04d})", target="record"))
    return f
