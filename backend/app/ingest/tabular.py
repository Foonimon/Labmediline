"""Excel(.xlsx/.xls) 시트·열 구조 분석과 PDF 표 행 추출, 열 매핑 제안.

원본 셀 값은 문자열로 보존(표시값 기준)하며 원본 추적은 sheet_name + row_no(1-based) + 열 위치로 한다.
"""
import datetime as dt
import re
from decimal import Decimal
from pathlib import Path

from ..datatypes import FIELD_SPECS, SYNONYMS, required_fields
from .extract import norm_key

MAX_ROWS = 20000
MAX_COLS = 60


def _cell_str(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, dt.datetime):
        return v.date().isoformat() if v.time() == dt.time(0) else v.isoformat(sep=" ")
    if isinstance(v, dt.date):
        return v.isoformat()
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, float):
        if v.is_integer():
            return str(int(v))
        return format(Decimal(repr(v)).normalize(), "f")
    s = str(v).strip()
    return s or None


def read_excel(path: Path, mime: str) -> dict[str, list[tuple[int, list]]]:
    """→ {sheet: [(row_no, [cells...]), ...]} 빈 행 제외."""
    out = {}
    if mime.endswith("sheet"):
        import openpyxl

        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        for ws in wb.worksheets:
            rows = []
            for i, r in enumerate(ws.iter_rows(values_only=True, max_col=MAX_COLS), start=1):
                if i > MAX_ROWS:
                    break
                cells = [_cell_str(v) for v in r]
                while cells and cells[-1] is None:
                    cells.pop()
                if any(c is not None for c in cells):
                    rows.append((i, cells))
            out[ws.title] = rows
        wb.close()
    else:
        import xlrd

        wb = xlrd.open_workbook(str(path))
        for sh in wb.sheets():
            rows = []
            for i in range(min(sh.nrows, MAX_ROWS)):
                cells = []
                for j in range(min(sh.ncols, MAX_COLS)):
                    c = sh.cell(i, j)
                    if c.ctype == xlrd.XL_CELL_DATE:
                        v = xlrd.xldate.xldate_as_datetime(c.value, wb.datemode)
                    elif c.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                        v = None
                    else:
                        v = c.value
                    cells.append(_cell_str(v))
                while cells and cells[-1] is None:
                    cells.pop()
                if any(x is not None for x in cells):
                    rows.append((i + 1, cells))
            out[sh.name] = rows
    return out


def pdf_rows_from_page(page_no: int, text: str, words: list | None, text_source: str) -> list[tuple[int, list]]:
    """PDF 페이지의 표 행 추출. 텍스트 레이어는 2칸 이상 공백, OCR 은 단어 bbox 간격으로 열 분리."""
    rows = []
    if text_source == "TEXT_LAYER" or not words:
        for i, ln in enumerate((text or "").splitlines(), start=1):
            cells = [c.strip() for c in re.split(r"\s{2,}|\t|\|", ln) if c.strip()]
            if len(cells) >= 2:
                rows.append((i, cells))
        return rows
    lines: dict[int, list] = {}
    for w in words:
        lines.setdefault(w["line"], []).append(w)
    for ln_no in sorted(lines):
        ws = sorted(lines[ln_no], key=lambda w: w["bbox"][0])
        heights = sorted(w["bbox"][3] for w in ws)
        gap_th = max(30, heights[len(heights) // 2] * 1.5)
        cells, cur, last_x2 = [], [], None
        for w in ws:
            x, _, wd, _ = w["bbox"]
            if last_x2 is not None and x - last_x2 > gap_th:
                cells.append(" ".join(cur))
                cur = []
            cur.append(w["text"])
            last_x2 = x + wd
        if cur:
            cells.append(" ".join(cur))
        if len(cells) >= 2:
            rows.append((ln_no + 1, cells))
    return rows


def _match_field(header: str, fields: list[str]) -> str | None:
    h = norm_key(header)
    if not h:
        return None
    for f in fields:
        if h in [norm_key(s) for s in SYNONYMS.get(f, [])]:
            return f
    return None


def detect_header(rows: list[tuple[int, list]], record_types: list[str]) -> tuple[int | None, int]:
    """첫 10행 중 동의어 일치 열이 가장 많은 행(≥2)을 머리글로 본다. → (row_index, matches)"""
    all_fields = {f for rt in record_types for f, _, _ in FIELD_SPECS[rt]}
    best = (None, 0)
    for idx, (_, cells) in enumerate(rows[:10]):
        n = sum(1 for c in cells if c and _match_field(c, list(all_fields)))
        if n >= 2 and n > best[1]:
            best = (idx, n)
    return best


def suggest_mapping(headers: list, record_types: list[str]) -> dict:
    """→ {record_type, mapping{field: col}, missing_required, score}. 동의어 일치만 제안하며 추정 매핑은 하지 않는다."""
    best = None
    for rt in record_types:
        fields = [f for f, _, _ in FIELD_SPECS[rt]]
        mapping = {}
        for col, h in enumerate(headers):
            if h is None:
                continue
            f = _match_field(h, [x for x in fields if x not in mapping])
            if f:
                mapping[f] = col
        req = required_fields(rt)
        missing = [f for f in req if f not in mapping]
        score = len(mapping) + 2 * (len(req) - len(missing))
        # QC 와 CAL 구분: 측정값 열이 있으면 QC
        if rt == "CAL" and "value" in [_match_field(h, ["value"]) for h in headers if h]:
            score -= 5
        cand = {"record_type": rt, "mapping": mapping, "missing_required": missing, "score": score}
        if best is None or cand["score"] > best["score"]:
            best = cand
    return best
