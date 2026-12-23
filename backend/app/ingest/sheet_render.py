"""엑셀 매뉴얼·시약 파라미터 표(Owner 2026-12-18): 시트(탭)마다 '화면을 캡처한 것 같은' PNG 와 원문 글자를 만든다.

- 시트 1개가 길면 행 묶음(ROWS_PER_IMAGE)마다 이미지 1장. 열 머리(A,B,…)·행 번호는 엑셀 그대로 보여 준다.
- 한 화면에 들어오는 시트(OFFICE_MAX_ROWS·OFFICE_MAX_COLS 이하)는 sheet_office 가 엑셀 서식·인쇄영역 그대로 1장으로 만든다. 그 밖·변환 불가 시트는 아래 표 그리기.
- 이미지에는 가독성을 위해 열·글자 수를 제한하지만, 페이지 글자(검색·AI 근거)에는 모든 열 값을 넣는다.
- 빈 행은 건너뛰고(행 번호는 원래 번호), 수식은 엑셀이 저장해 둔 계산값을 쓴다.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .tabular import read_excel

VERSION = "sheet-render-2"
ROWS_PER_IMAGE = 45
MAX_IMAGE_COLS = 26
OFFICE_MAX_ROWS = 90        # 이보다 긴 시트는 한 장에 담으면 글자가 너무 작아진다
OFFICE_MAX_COLS = 40
LINE_H = 19
MAX_IMAGES = 120          # 통합 문서 1개당 이미지(=페이지) 상한
MAX_CELL_PX = 360
MIN_CELL_PX = 56
FONT_PX = 15
ROW_H = 26
PAD = 7
HEAD_H = 24
TITLE_H = 34
ROWNO_W = 52
FONT_CANDIDATES = ("/usr/share/fonts/truetype/nanum/NanumGothic.ttf", "/usr/share/fonts/truetype/nanum/NanumBarunGothic.ttf",
                   "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc")


@dataclass
class SheetPage:
    sheet: str
    sheet_index: int
    sheet_count: int
    part: int
    parts: int
    first_row: int
    last_row: int
    text: str
    png: bytes
    width: int
    height: int
    exact: bool = False     # 엑셀 서식 그대로(sheet_office)인가, 표 그리기인가


@lru_cache(maxsize=4)
def _font(px: int, bold: bool = False):
    paths = (FONT_CANDIDATES[0].replace("NanumGothic.ttf", "NanumGothicBold.ttf"),) + FONT_CANDIDATES if bold else FONT_CANDIDATES
    for p in paths:
        if Path(p).exists():
            return ImageFont.truetype(p, px)
    return ImageFont.load_default()


def col_name(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _fit(draw, text: str, font, width: int) -> str:
    if draw.textlength(text, font=font) <= width:
        return text
    while text and draw.textlength(text + "…", font=font) > width:
        text = text[:-1]
    return text + "…"


def _wrap(draw, text: str, font, width: int) -> list[str]:
    out = []
    for line in str(text).replace("\r", "").split("\n"):
        cur = ""
        for ch in line:
            if cur and draw.textlength(cur + ch, font=font) > width:
                out.append(cur)
                cur = ""
            cur += ch
        out.append(cur)
    return out or [""]


def _longest(draw, text: str, font) -> float:
    return max((draw.textlength(x[:60], font=font) for x in text.replace("\r", "").split("\n")), default=0)


def _render(title: str, rows: list[tuple[int, list]], ncols: int, widths: list[int], note: str) -> tuple[bytes, int, int]:
    import io
    f, fb, fs = _font(FONT_PX), _font(FONT_PX, True), _font(FONT_PX - 2)
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    w = max(ROWNO_W + sum(widths) + 1, min(int(probe.textlength(title.replace("\n", " "), font=fb)) + 24, 1100))   # 좁은 시트도 제목이 보이게
    body = [[_wrap(probe, cells[j], f, widths[j] - 2 * PAD) if j < len(cells) and cells[j] else None for j in range(ncols)] for _, cells in rows]
    heights = [max(ROW_H, max((len(x) for x in r if x), default=1) * LINE_H + 7) for r in body]
    tops = [sum(heights[:i]) for i in range(len(rows) + 1)]
    title = title.replace("\n", " ")
    h = TITLE_H + HEAD_H + tops[-1] + (22 if note else 0) + 1
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)
    grid, head_bg, head_fg, ink = (214, 218, 223), (240, 242, 245), (90, 96, 105), (25, 28, 32)
    d.rectangle([0, 0, w, TITLE_H], fill=(33, 115, 70))                         # 엑셀 느낌의 제목 띠
    d.text((10, 8), _fit(d, title, fb, w - 20), font=fb, fill="white")
    y0 = TITLE_H
    tw = ROWNO_W + sum(widths)   # 표 폭(이미지가 더 넓으면 오른쪽은 빈 여백)
    d.rectangle([0, y0, tw, y0 + HEAD_H], fill=head_bg)
    x = ROWNO_W
    for j in range(ncols):
        d.text((x + widths[j] // 2, y0 + HEAD_H // 2), col_name(j), font=fs, fill=head_fg, anchor="mm")
        x += widths[j]
    for i, (row_no, cells) in enumerate(rows):
        y, rh = y0 + HEAD_H + tops[i], heights[i]
        d.rectangle([0, y, ROWNO_W, y + rh], fill=head_bg)
        d.text((ROWNO_W // 2, y + rh // 2), str(row_no), font=fs, fill=head_fg, anchor="mm")
        x = ROWNO_W
        for j in range(ncols):
            v = cells[j] if j < len(cells) and cells[j] is not None else ""
            if v:
                num = v.replace(",", "").replace(".", "", 1).lstrip("-").isdigit()
                lines = body[i][j]
                ty = y + rh / 2 - (len(lines) - 1) * LINE_H / 2
                for k, t in enumerate(lines):
                    if num:
                        d.text((x + widths[j] - PAD, ty + k * LINE_H), t, font=f, fill=ink, anchor="rm")
                    else:
                        d.text((x + PAD, ty + k * LINE_H), t, font=f, fill=ink, anchor="lm")
            x += widths[j]
    # 격자
    yb = y0 + HEAD_H + tops[-1]
    for i in range(len(rows) + 2):
        yy = y0 + (0 if i == 0 else HEAD_H + tops[i - 1])
        d.line([0, yy, tw, yy], fill=grid)
    x = 0
    for xx in [0, ROWNO_W] + [ROWNO_W + sum(widths[: j + 1]) for j in range(ncols)]:
        d.line([xx, y0, xx, yb], fill=grid)
    if note:
        d.text((8, yb + 4), note, font=fs, fill=head_fg)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue(), w, h


def render_workbook(path: Path, mime: str, filename: str) -> list[SheetPage]:
    """통합 문서 → 시트(탭)·행 묶음별 페이지. 내용 있는 시트가 없으면 빈 목록."""
    book = read_excel(path, mime)
    sheets = [(name, rows) for name, rows in book.items() if rows]
    from . import sheet_office
    exact = sheet_office.render(path, mime, [n for n, rows in sheets if rows[-1][0] <= OFFICE_MAX_ROWS and max(len(c) for _, c in rows) <= OFFICE_MAX_COLS])
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    f = _font(FONT_PX)
    out: list[SheetPage] = []
    for si, (name, rows) in enumerate(sheets, 1):
        ncols_all = max(len(c) for _, c in rows)
        ncols = min(ncols_all, MAX_IMAGE_COLS)
        widths = []
        for j in range(ncols):
            longest = max((_longest(probe, c[j], f) for _, c in rows[:500] if j < len(c) and c[j]), default=0)
            widths.append(int(min(MAX_CELL_PX, max(MIN_CELL_PX, longest + 2 * PAD + 2))))
        chunks = [rows] if name in exact else [rows[k:k + ROWS_PER_IMAGE] for k in range(0, len(rows), ROWS_PER_IMAGE)]
        for pi, chunk in enumerate(chunks, 1):
            if len(out) >= MAX_IMAGES:
                return out
            part = f" · {pi}/{len(chunks)}" if len(chunks) > 1 else ""
            title = f"{filename} — 시트 {si}/{len(sheets)}: {name}{part} (행 {chunk[0][0]}–{chunk[-1][0]})"
            note = f"열 {ncols_all}개 중 {ncols}개만 이미지에 표시(나머지 값은 본문 글자에 있음)" if ncols_all > ncols else ""
            png, w, h = exact.get(name) or _render(title, chunk, ncols, widths, note)
            lines = [f"파일명: {filename}", f"[엑셀 시트 {si}/{len(sheets)}: {name}{part}]"]   # 파일명 줄 = 제목 근거(HAL-01 대조)
            for row_no, cells in chunk:
                vals = [f"{col_name(j)}:{v}" for j, v in enumerate(cells) if v]
                if vals:
                    lines.append(f"{row_no}행 | " + " | ".join(vals))
            out.append(SheetPage(sheet=name, sheet_index=si, sheet_count=len(sheets), part=pi, parts=len(chunks),
                                 first_row=chunk[0][0], last_row=chunk[-1][0], text="\n".join(lines), png=png, width=w, height=h, exact=name in exact))
    return out
