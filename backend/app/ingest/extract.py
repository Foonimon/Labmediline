"""서식 기반 필드 추출 (서비스리포트 서식 v1).

- OCR/텍스트 레이어 결과만 입력으로 사용한다. 원문에 없으면 null.
- 각 필드에 page_no, 원문 라인(source_text), bbox, confidence 를 연결한다.
- 거래처/장비 식별은 DB 마스터(별칭/일련번호)로 후보를 제시할 뿐 임의 확정하지 않는다.
"""
import difflib
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

SCHEMA_VERSION = "service-report-schema-1.0"
EXTRACTOR_VERSION = "form-parser-1.0"

FIELDS = [
    ("visit_date", "방문일"),
    ("hospital", "병원명"),
    ("model", "장비 모델"),
    ("serial", "일련번호"),
    ("technician", "담당자"),
    ("symptom", "증상"),
    ("suspected_cause", "추정 원인"),
    ("confirmed_cause", "확정 원인"),
    ("action", "조치"),
    ("outcome", "결과"),
    ("follow_up", "후속 조치"),
]
FIELD_KO = dict(FIELDS)
# Owner 2026-12-08: 여러 줄로 쓰는 서술 항목 — OCR 원문 줄 나눔을 그대로 보존(다음 라벨·구역 전까지 이어지는 줄 포함)
MULTILINE_FIELDS = {"symptom", "suspected_cause", "confirmed_cause", "action", "outcome", "follow_up"}
_STOP_RE = re.compile(r"(서명|\bsignature\b|확인자|고객\s*확인)", re.I)


def norm_text(v: str | None) -> str | None:
    """서술 값 정리: 줄 나눔은 유지하고 줄 안의 연속 공백만 하나로, 빈 줄은 뺀다."""
    if v is None:
        return None
    lines = [re.sub(r"[ \t\u00a0]+", " ", ln).strip() for ln in str(v).replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    out = "\n".join(ln for ln in lines if ln)
    return out or None
KNOWN_ANALYTES = ["HbA1c", "CRP", "TSH", "T4"]
KNOWN_MODELS = ["DPH20", "AFIAS-6", "LX-7180", "LX-7810"]  # OCR 표기 보정용 후보 (정확 일치 우선)
DATE_RE = re.compile(r"(\d{4})\s*[-./]\s*(\d{1,2})\s*[-./]\s*(\d{1,2})")
NUM_RE = re.compile(r"^-?\d+(?:[.,]\d+)?$")


def _label_re(label: str) -> re.Pattern:
    chars = [re.escape(c) for c in label if not c.isspace()]
    return re.compile(r"^\s*" + r"\s*".join(chars) + r"\s*[:;：.]?\s*(.*)$")


LABEL_RES = [(k, _label_re(lbl)) for k, lbl in FIELDS]


def norm_key(s: str) -> str:
    return re.sub(r"[\s()\[\]·.,\-_/]", "", s or "").lower()


# Owner 2026-12-14: 직원 입력 '26.12.12'·'26년 12월 12일'·'20261212' 도 날짜로(값 전체가 날짜일 때만 — 문장 속 숫자 오인 방지)
_DATE_WHOLE = [re.compile(r"^\s*(\d{2}|\d{4})\s*[-./]\s*(\d{1,2})\s*[-./]\s*(\d{1,2})\s*\.?\s*$"),
               re.compile(r"^\s*(\d{2}|\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일?\s*$"),
               re.compile(r"^\s*(\d{4})(\d{2})(\d{2})\s*$")]


def parse_date(s: str | None) -> date | None:
    if not s:
        return None
    m = DATE_RE.search(s)
    if not m:
        m = next((x for x in (r.match(s) for r in _DATE_WHOLE) if x), None)
        if not m:
            return None
    y = int(m.group(1))
    if y < 100:
        y += 2000
    try:
        return date(y, int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def parse_decimal(s: str | None) -> Decimal | None:
    if s is None:
        return None
    s = s.strip().replace(",", ".")
    if not NUM_RE.match(s):
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def _closest(token: str, choices: list[str], cutoff: float) -> str | None:
    m = difflib.get_close_matches(token, choices, n=1, cutoff=cutoff)
    return m[0] if m else None


@dataclass
class Line:
    page_no: int
    idx: int
    text: str
    bbox: list | None
    conf: float | None


@dataclass
class Extraction:
    fields: dict = field(default_factory=dict)  # name -> dict(raw, normalized, page_no, bbox, source_text, confidence)
    rows: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


def page_lines(page_no: int, text: str, words: list | None) -> list[Line]:
    groups: dict[int, list] = {}
    for w in words or []:
        groups.setdefault(w["line"], []).append(w)
    by_compact = {}
    for ws in groups.values():
        compact = norm_key("".join(w["text"] for w in ws))
        xs = [w["bbox"][0] for w in ws]
        ys = [w["bbox"][1] for w in ws]
        x2 = [w["bbox"][0] + w["bbox"][2] for w in ws]
        y2 = [w["bbox"][1] + w["bbox"][3] for w in ws]
        confs = [w["conf"] for w in ws if w.get("conf") is not None]
        by_compact.setdefault(compact, ([min(xs), min(ys), max(x2) - min(xs), max(y2) - min(ys)], (sum(confs) / len(confs)) if confs else None))
    out = []
    for i, ln in enumerate((text or "").splitlines()):
        if not ln.strip():
            continue
        bbox, conf = by_compact.get(norm_key(ln), (None, None))
        out.append(Line(page_no, i, ln.strip(), bbox, conf))
    return out


def _src(line: Line) -> dict:
    return {"page_no": line.page_no, "bbox": line.bbox, "source_text": line.text, "confidence": round(line.conf, 2) if line.conf is not None else None}


def _normalize_field(name: str, raw: str | None):
    if raw is None:
        return None
    if name == "visit_date":
        d = parse_date(raw)
        return d.isoformat() if d else None
    if name == "model":
        tok = raw.strip().upper().replace(" ", "")
        return _closest(tok, KNOWN_MODELS, 0.75) or tok
    if name == "serial":
        return raw.strip().upper().replace(" ", "")
    return norm_text(raw)


def _parse_qc_row(line: Line, row_no: int) -> dict:
    toks = line.text.split()
    row = {"row_no": row_no, "kind": "QC", "analyte": None, "level": None, "lot": None, "value_raw": None, "value": None,
           "unit": None, "measured_at": None, "page_no": line.page_no, "bbox": line.bbox, "source_text": line.text}
    if toks and DATE_RE.search(toks[0]):
        d = parse_date(toks[0])
        row["measured_at"] = d.isoformat() if d else None
        toks = toks[1:]
    if toks:
        row["analyte"] = _closest(toks[0], KNOWN_ANALYTES, 0.6) or toks[0]
        toks = toks[1:]
    if toks and re.fullmatch(r"[Ll]\s*\d", toks[0]):
        row["level"] = toks[0].upper()
        toks = toks[1:]
    # 값: 마지막 숫자 토큰
    vi = None
    for i in range(len(toks) - 1, -1, -1):
        if NUM_RE.match(toks[i].replace(",", ".")):
            vi = i
            break
    if vi is not None:
        row["value_raw"] = toks[vi]
        dv = parse_decimal(toks[vi])
        row["value"] = str(dv) if dv is not None else None
        if vi > 0:
            row["lot"] = " ".join(toks[:vi])
        if vi + 1 < len(toks):
            row["unit"] = " ".join(toks[vi + 1:])
    elif toks:
        row["lot"] = toks[0]
    return row


def _parse_cal_row(line: Line, row_no: int) -> dict:
    toks = line.text.split()
    row = {"row_no": row_no, "kind": "CAL", "analyte": None, "level": None, "lot": None, "value_raw": None, "value": None,
           "unit": None, "result": None, "measured_at": None, "page_no": line.page_no, "bbox": line.bbox, "source_text": line.text}
    if toks and DATE_RE.search(toks[0]):
        d = parse_date(toks[0])
        row["measured_at"] = d.isoformat() if d else None
        toks = toks[1:]
    if toks:
        row["analyte"] = _closest(toks[0], KNOWN_ANALYTES, 0.6) or toks[0]
        toks = toks[1:]
    if toks:
        row["lot"] = toks[0]
        toks = toks[1:]
    if toks:
        row["result"] = " ".join(toks)
    return row


SR_TITLE_KEYS = ("서비스리포트", "servicereport")
_HEADER_LABELS = ("visit_date", "hospital")


def is_sr_header_page(text: str | None) -> bool:
    """SR 양식 머리글이 있는 쪽인지(쪽 분할 판정, D-6). 양식 제목 + 방문일·병원명 라벨이 모두 있어야 한다. 추측 없음."""
    if not text:
        return False
    if not any(k in norm_key(text) for k in SR_TITLE_KEYS):
        return False
    res = dict(LABEL_RES)
    lines = text.splitlines()
    return all(any(res[n].match(ln) for ln in lines) for n in _HEADER_LABELS)


def extract(pages: list[tuple[int, str, list | None]]) -> Extraction:
    """pages: [(page_no, text, words)]"""
    ex = Extraction()
    section = None
    qc_no = cal_no = 0
    cur = None   # 이어 붙이는 중인 여러 줄 서술 항목
    for page_no, text, words in pages:
        cur = None   # 쪽이 바뀌면 이어 붙이지 않음
        for line in page_lines(page_no, text, words):
            t = line.text
            compact = norm_key(t)
            if t.startswith("[") or t.startswith("|"):
                cur = None
                if "cal" in compact:
                    section = "CAL"
                    continue
                if "결과" in compact:
                    section = "QC"
                    continue
            if section in ("QC", "CAL"):
                if compact.startswith("측정일") or compact.startswith("수행일") or "측정값" in compact or ("항목" in compact and "lot" in compact):
                    continue
                if "기록없음" in compact:
                    continue
                if not re.search(r"\d", t):
                    continue
                if section == "QC":
                    qc_no += 1
                    ex.rows.append(_parse_qc_row(line, qc_no))
                else:
                    cal_no += 1
                    ex.rows.append(_parse_cal_row(line, cal_no))
                continue
            matched = None
            for name, rx in LABEL_RES:
                if name in ex.fields:
                    continue
                m = rx.match(t)
                if m:
                    raw = m.group(1).strip() or None
                    ex.fields[name] = {"raw": raw, "normalized": _normalize_field(name, raw), **_src(line)}
                    matched = name
                    break
            if matched:
                cur = matched if matched in MULTILINE_FIELDS else None
                continue
            if any(rx.match(t) for _, rx in LABEL_RES) or _STOP_RE.search(t):
                cur = None   # 이미 읽은 라벨이 다시 나오거나 서명란 → 이어 붙이기 끝
                continue
            if cur and t.strip():
                f = ex.fields[cur]
                f["raw"] = (f["raw"] + "\n" if f["raw"] else "") + t.strip()
                f["normalized"] = _normalize_field(cur, f["raw"])
                f["source_text"] = (f["source_text"] or "") + "\n" + t
                if f.get("bbox") and line.bbox:   # 원문 표시 영역은 이어진 줄까지 합친다
                    a, b = f["bbox"], line.bbox
                    x1, y1 = min(a[0], b[0]), min(a[1], b[1])
                    x2, y2 = max(a[0] + a[2], b[0] + b[2]), max(a[1] + a[3], b[1] + b[3])
                    f["bbox"] = [x1, y1, x2 - x1, y2 - y1]
                if line.conf is not None and f.get("confidence") is not None:
                    f["confidence"] = round(min(f["confidence"], line.conf), 2)
    for name, _ in FIELDS:
        if name not in ex.fields:
            ex.fields[name] = {"raw": None, "normalized": None, "page_no": None, "bbox": None, "source_text": None, "confidence": None}
            ex.warnings.append(f"label_not_found:{name}")
    return ex


def split_hospital(raw: str | None) -> tuple[str | None, str | None]:
    if not raw:
        return None, None
    m = re.match(r"^(.*?)\s*[(\[]\s*(.*?)\s*[)\]]?\s*$", raw)
    if m and m.group(2):
        return m.group(1).strip(), m.group(2).strip()
    return raw.strip(), None
