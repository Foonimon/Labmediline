"""장비 설치·AS 신청서(엑셀): 양식 만들기 build() · 작성본 읽기 parse().

- 칸 위치가 아니라 이름(rq_<RequestIn 항목>)으로 읽는다. 양식 배치를 바꿔도 예전 작성본이 읽힌다.
- parse 는 로그인 없는 공개 화면에서 올라온 파일을 다룬다: 압축 크기를 먼저 확인하고, 값만 읽고, 칸 채우기에만 쓴다.
  동의는 돌려주지 않는다(신청 화면에서 직접 표시).
"""
from __future__ import annotations

import io
import math
import re
import unicodedata
import zipfile
from datetime import date, datetime

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Protection, Side
from openpyxl.utils import column_index_from_string
from openpyxl.utils.datetime import from_excel
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

from .config import get_settings
from .service_requests import CATEGORIES, PARTS, PRE_VISIT, STATES, TYPES, RequestIn, type_of

SHEET = "장비 설치·AS 신청서"
PREFIX = "rq_"
AGREE = "동의함"
MAX_BYTES = 2 * 1024 * 1024
MAX_UNZIPPED = 5 * 1024 * 1024
MAX_XML = 1024 * 1024            # 작성본은 보통 200KB 안쪽. XML 은 읽을 때 메모리·시간을 수십 배로 쓰므로 따로 좁게 막는다
MAX_ENTRIES = 100
_IMAGE = (b"\x89PNG\r\n", b"\xff\xd8\xff", b"GIF8")   # 확장자는 속일 수 있어 내용으로 가린다
_MAX_ROW, _MAX_COL = 200, 26     # 양식 칸이 있을 수 있는 범위
FIELDS = [k for k in RequestIn.model_fields if k not in ("client_key", "consent")]
_REQUIRED = [k for k in FIELDS if RequestIn.model_fields[k].is_required()]
_CHOICES = {"category": {k: f"{TYPES[type_of(k)]} - {v}" for k, v in CATEGORIES.items()}, "device_state": STATES, "pre_visit": PRE_VISIT, "want_guide": {"true": "받기", "false": "받지 않음"}, "visit1_part": PARTS, "visit2_part": PARTS}
_DATES = ("visit1_date", "visit2_date")
_MULTILINE = ("symptom", "tried")


class FormError(ValueError):
    """사용자에게 그대로 보여 줄 짧은 안내."""


def _limit(field: str, attr: str = "max_length") -> int | None:
    return next((v for m in RequestIn.model_fields[field].metadata if (v := getattr(m, attr, None)) is not None), None)


MAX_LEN = {k: _limit(k) or 20 for k in FIELDS}   # 연락처는 형식 규칙만 있어 신청 화면과 같은 20자


# ---------------------------------------------------------------- 양식 만들기
def build() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = SHEET
    wb.properties.creator, wb.properties.title = "", SHEET
    for col, w in zip("ABCD", (17, 31, 17, 31)):
        ws.column_dimensions[col].width = w
    line = Side(style="thin", color="A9B4C2")
    box = Border(left=line, right=line, top=line, bottom=line)
    fill = {k: PatternFill("solid", fgColor=v) for k, v in {"head": "1F3A5F", "label": "E9EEF5", "input": "FFFBE6"}.items()}

    def font(**k):
        return Font(name="맑은 고딕", **{"size": 10, "color": "1F2937", **k})

    def put(ref: str, text=None, *, bg=None, border=True, f=None, **align):
        """ref 가 범위면 합친다. 테두리는 합친 칸 전체에 준다."""
        first, _, last = ref.partition(":")
        for c in (c for row in ws[f"{first}:{last or first}"] for c in row):
            c.font = f or font()
            c.alignment = Alignment(**{"horizontal": "left", "vertical": "center", "wrap_text": True, "indent": 1, **align})
            if border:
                c.border = box
            if bg:
                c.fill = fill[bg]
        if last:
            ws.merge_cells(ref)
        ws[first] = text
        return ws[first]

    row = 0

    def height(h: float) -> int:
        nonlocal row
        row += 1
        ws.row_dimensions[row].height = h
        return row

    def text(value: str, h: float, f=None, **align):
        n = height(h)
        put(f"A{n}:D{n}", value, border=False, f=f, **{"indent": 0, **align})

    def section(title: str):
        height(7)
        n = height(20)
        put(f"A{n}:D{n}", title, bg="head", f=font(bold=True, size=11, color="FFFFFF"))

    def validate(cell, **k):
        dv = DataValidation(allow_blank=True, showErrorMessage=True, errorTitle="입력 확인", **k)
        ws.add_data_validation(dv)
        dv.add(cell)

    def field(name: str, ref: str, *, top: bool = False):
        c = put(ref, bg="input", vertical="top" if top else "center")
        c.number_format = "yyyy-mm-dd" if name in _DATES else "@"   # 텍스트 서식: 연락처·에러 코드 앞자리 0, '-' 로 시작하는 문장 보존
        for x in (x for r in ws[ref] for x in r) if ":" in ref else (c,):
            x.protection = Protection(locked=False)
        first, _, last = re.sub(r"([A-Z]+)(\d+)", r"$\1$\2", ref).partition(":")
        wb.defined_names[PREFIX + name] = DefinedName(PREFIX + name, attr_text=f"'{SHEET}'!{first}")
        options = list(_CHOICES[name].values()) if name in _CHOICES else [AGREE] if name == "consent" else None
        if options:
            validate(c, type="list", formula1=f'"{",".join(options)}"', error="목록에서 골라 주세요")
        elif name in _DATES:
            validate(c, type="date", operator="between", formula1="TODAY()", formula2="TODAY()+180",
                     error="오늘부터 6개월 안의 날짜를 2026-01-31 같은 형식으로 적어 주세요")
        else:
            lo = _limit(name, "min_length") or (8 if name == "phone" else 0)
            validate(c, type="textLength", operator="between", formula1=str(lo), formula2=str(MAX_LEN[name]),
                     error=f"{f'{lo}자 이상 ' if lo else ''}{MAX_LEN[name]}자 이하로 적어 주세요")

    def label(ref: str, name: str, value: str):
        info = RequestIn.model_fields[name]
        put(ref, value + (" *" if info.is_required() else ""), bg="label", f=font(bold=True))

    def pair(*items: tuple[str, str], h: float = 22):
        """한 줄에 1칸(가로 전체) 또는 2칸."""
        n = height(h)
        spots = [("A", f"B{n}:D{n}")] if len(items) == 1 else [("A", f"B{n}"), ("C", f"D{n}")]
        for (name, title), (lab, ref) in zip(items, spots):
            label(f"{lab}{n}", name, title)
            field(name, ref, top=name in _MULTILINE)

    text(SHEET, 34, font(bold=True, size=18, color="1F3A5F"), horizontal="center")
    text("노란 칸에 적어 주세요. * 표시는 꼭 적어야 합니다. 적어 주신 내용을 직원이 확인하고 연락드립니다.", 17)
    text("작성한 파일을 온라인 신청 화면에 올리면 신청 칸이 채워집니다. 내용을 확인하고 보내야 접수됩니다.\n사진은 신청 화면에서 따로 올려 주세요.", 30)
    text("환자 이름·등록번호 등 환자 정보는 적지 마세요. 사진에 보이면 가려 주세요.", 17, font(bold=True, color="B42318"))

    section("무엇을 요청하시나요? (설치 요청 / AS 요청)")
    pair(("category", "신청 구분"))
    section("신청하는 곳")
    pair(("hospital", "기관명(병원명)"), ("department", "부서(검사실)"))
    pair(("requester", "신청인"), ("phone", "연락처"))
    pair(("email", "이메일"))
    pair(("address", "방문 주소"), h=30)
    section("장비")
    pair(("model", "장비 모델명"), ("location", "설치 위치"))
    section("요청 내용")
    pair(("device_state", "장비 상태\n(AS 요청만)"), ("error_code", "에러 코드\n(AS 요청만)"), h=30)
    pair(("occurred", "언제부터, 얼마나\n자주(AS 요청만)"), h=30)
    pair(("symptom", "증상 또는\n설치 요청 내용"), h=118)
    pair(("tried", "직접 해 본 조치\n(AS 요청만)"), h=46)
    section("방문 희망일")
    pair(("pre_visit", "사전 방문 필요"), ("want_guide", "AI 사전 안내"))
    pair(("visit1_date", "1순위 날짜"), ("visit1_part", "1순위 시간"))
    pair(("visit2_date", "2순위 날짜"), ("visit2_part", "2순위 시간"))
    pair(("visit_note", "방문할 때\n참고할 점"), h=30)
    section("개인정보 수집·이용 동의")
    n = height(74)
    put(f"A{n}:D{n}", "항목: 신청인 이름, 연락처, 이메일(선택), 방문 주소, 첨부 사진\n목적: 신청 접수와 방문 연락. 증상 내용은 AI 사전 검토에 쓰이며 이름·연락처·주소·사진은 AI에 보내지 않습니다\n"
        f"보유 기간: 신청일부터 {get_settings().public_request_retention_days}일, 이후 삭제\n"
        "동의하지 않을 수 있으며, 이 경우 온라인 신청은 할 수 없습니다.", f=font(size=9))
    n = height(22)
    put(f"A{n}:C{n}", "위 내용에 동의합니다 *", bg="label", f=font(bold=True), horizontal="right")
    field("consent", f"D{n}")
    section("회사 기재란 (신청하는 분은 적지 않습니다)")
    for a, b in (("접수 번호", "접수 일시"), ("접수자", "담당 직원"), ("방문 예정일", None), ("처리 결과", None)):
        n = height(34 if a == "처리 결과" else 20)
        put(f"A{n}", a, bg="label", f=font(bold=True))
        if b:
            put(f"B{n}")
            put(f"C{n}", b, bg="label", f=font(bold=True))
            put(f"D{n}")
        else:
            put(f"B{n}:D{n}")

    ws.print_area = f"A1:D{row}"
    ws.page_setup.paperSize, ws.page_setup.orientation = ws.PAPERSIZE_A4, "portrait"
    ws.page_setup.fitToWidth = ws.page_setup.fitToHeight = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True
    for side in ("left", "right", "top", "bottom"):
        setattr(ws.page_margins, side, 0.45)
    ws.page_margins.header = ws.page_margins.footer = 0.2
    ws.sheet_view.showGridLines = False
    ws.protection.sheet = True
    ws.protection.formatRows = False   # 글이 길면 줄 높이는 늘릴 수 있게
    ws.sheet_view.selection[0].activeCell = ws.sheet_view.selection[0].sqref = "B7"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ---------------------------------------------------------------- 작성본 읽기
def _check_zip(data: bytes) -> None:
    """openpyxl 에 넘기기 전에 실제로 풀어 보며 크기를 센다(머리말에 적힌 크기는 믿지 않음)."""
    bad = FormError("엑셀 파일(.xlsx)을 열 수 없습니다. 내려받은 신청서 양식인지 확인해 주세요")
    big = FormError("파일이 너무 큽니다. 내려받은 신청서 양식에 적어서 올려 주세요")
    if len(data) > MAX_BYTES:
        raise big
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            if len(infos) > MAX_ENTRIES or sum(i.file_size for i in infos) > MAX_UNZIPPED:
                raise big
            if "[Content_Types].xml" not in z.namelist() or any(i.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) for i in infos):
                raise bad
            total = xml = 0
            for i in infos:
                with z.open(i) as f:
                    part = f.read(MAX_UNZIPPED - total + 1)
                total += len(part)
                if total > MAX_UNZIPPED:
                    raise big
                if part.startswith(_IMAGE):
                    continue
                xml += len(part)
                if xml > MAX_XML:
                    raise big
                if re.search(rb"<!(DOCTYPE|ENTITY)", part.replace(b"\0", b"")):
                    raise bad   # 엑셀은 쓰지 않는 선언(엔티티 폭탄)
    except FormError:
        raise
    except Exception:
        raise bad from None


_REF = re.compile(r"(?:'((?:[^']|'')+)'|([^'!\[\]:]+))!\$?([A-Z]{1,3})\$?([0-9]{1,7})(?::\$?([A-Z]{1,3})\$?([0-9]{1,7}))?")


def _target(ref: str) -> tuple[str, int, int] | None:
    """이름이 가리키는 (시트, 행, 열). 다른 파일이나 양식 밖, 신청 칸보다 넓은 범위는 쓰지 않는다."""
    m = _REF.fullmatch(ref or "") if len(ref or "") < 200 else None
    if not m or "[" in (sheet := (m[1] or m[2]).replace("''", "'")):
        return None
    col, r = column_index_from_string(m[3]), int(m[4])
    if not (1 <= r <= _MAX_ROW and col <= _MAX_COL):
        return None
    if m[5] and not (int(m[6]) == r and 0 <= column_index_from_string(m[5]) - col <= 2):   # 합친 칸(B:D)까지만
        return None
    return sheet, r, col


def _date(v) -> str | None:
    try:
        if isinstance(v, (int, float)):
            v = from_excel(v)
        if isinstance(v, date):   # datetime 포함
            return date(v.year, v.month, v.day).isoformat() if v.year >= 2000 else None
        m = re.match(r"(\d{4})(?:(\d{2})(\d{2})(?!\d)|\D{1,3}(\d{1,2})\D{1,3}(\d{1,2})(?!\d))", str(v).strip(), re.ASCII)
        return date(int(m[1]), int(m[2] or m[4]), int(m[3] or m[5])).isoformat() if m else None
    except (ValueError, OverflowError, TypeError):
        return None


def _text(field: str, v) -> str:
    if isinstance(v, bool):
        return ""
    if isinstance(v, float):
        if not math.isfinite(v):
            return ""
        v = int(v) if v.is_integer() else v
    if field == "phone" and isinstance(v, int) and 9 <= len(str(v)) <= 10:
        v = f"0{v}"   # 숫자로 저장되어 사라진 앞자리 0
    if isinstance(v, datetime):
        v = v.strftime("%Y-%m-%d" if (v.hour, v.minute) == (0, 0) else "%Y-%m-%d %H:%M")
    s = str(v).replace("_x000D_", "").replace("\r\n", "\n")
    s = "".join(c for c in s if c in "\n\t" or unicodedata.category(c) not in ("Cc", "Cf"))
    if field not in _MULTILINE:
        s = re.sub(r"\s+", " ", s)
    s = s.strip()
    return "" if s.startswith("=") else s[:MAX_LEN[field]].rstrip()


def parse(data: bytes) -> dict[str, str]:
    """작성본 → {항목: 값}. 빈 칸과 알아볼 수 없는 값은 뺀다(신청 화면에서 다시 고름)."""
    _check_zip(data)
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True, keep_links=False)
        spots = {k: t for k in FIELDS if (d := wb.defined_names.get(PREFIX + k)) is not None and (t := _target(d.attr_text))}
        sheets = {s for s, _, _ in spots.values()}
        if any(k not in spots for k in _REQUIRED if k != "pre_visit") or len(sheets) != 1 or not sheets <= {w.title for w in wb.worksheets}:
            raise FormError("장비 설치·AS 신청서 양식이 아닙니다. 신청 화면에서 양식을 내려받아 적어 주세요")
        rows = list(wb[sheets.pop()].iter_rows(min_row=1, max_row=_MAX_ROW, max_col=_MAX_COL))
        cells = {k: rows[r - 1][c - 1] for k, (_, r, c) in spots.items() if r <= len(rows) and c <= len(rows[r - 1])}
        raw = {k: c.value for k, c in cells.items() if c.value is not None and c.data_type != "e"}
    except FormError:
        raise
    except Exception:   # 깨진 파일은 openpyxl 이 여러 종류의 오류를 낸다
        raise FormError("엑셀 파일을 읽을 수 없습니다. 양식을 다시 내려받아 적어 주세요") from None
    out: dict[str, str] = {}
    for k, v in raw.items():
        if k in _DATES:
            s = _date(v)
        elif k in _CHOICES:
            label = re.sub(r"\s+", "", str(v))
            s = next((code for names in (_CHOICES[k], CATEGORIES if k == "category" else {}) for code, name in names.items() if re.sub(r"\s+", "", name) == label), None)   # 예전 양식의 '고장·이상'도 읽는다
        else:
            s = _text(k, v)
        if s:
            out[k] = s
    return out
