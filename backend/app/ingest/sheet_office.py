"""엑셀 시트를 서식 그대로 PNG 로(Owner 2026-12-23: "시트에 있는 내용을 그대로 이미지로"): LibreOffice 로 시트마다 인쇄영역 1쪽 PDF → PNG → 흰 여백 제거.

- 통합 문서는 사본의 쪽 설정만 바꾼다(한 시트 = 한 쪽). 원본 파일은 건드리지 않는다.
- LibreOffice 가 없거나 변환이 어긋나면 빈 결과 → 호출부가 기존 표 그리기(sheet_render)로 대신한다.
"""
from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from PIL import Image, ImageChops

DPI = 200
TIMEOUT = 180
MAX_PX = 3200
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
RNS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _soffice() -> str | None:
    return shutil.which("soffice") or shutil.which("libreoffice")


def _convert(exe: str, src: Path, fmt: str, out: Path, home: Path) -> Path | None:
    # 올린 파일 안의 외부 링크가 밖으로 나가지 않게 프록시를 막힌 주소로 둔다
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(home), "LANG": "C.UTF-8", "http_proxy": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9"}
    subprocess.run([exe, f"-env:UserInstallation=file://{home}/lo", "--headless", "--norestore", "--convert-to", fmt, "--outdir", str(out), str(src)],
                   env=env, timeout=TIMEOUT, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    p = out / f"{src.stem}.{fmt.split(':')[0]}"
    return p if p.exists() else None


FONTS = """<?xml version="1.0"?><!DOCTYPE fontconfig SYSTEM "fonts.dtd"><fontconfig>%s</fontconfig>""" % "".join(
    f'<match target="pattern"><test name="family"><string>{a}</string></test><edit name="family" mode="assign" binding="strong"><string>{b}</string></edit></match>'
    for a, b in (("맑은 고딕", "NanumGothic"), ("Malgun Gothic", "NanumGothic"), ("돋움", "NanumGothic"), ("Dotum", "NanumGothic"), ("굴림", "NanumGothic"), ("Gulim", "NanumGothic"),
                 ("바탕", "NanumMyeongjo"), ("Batang", "NanumMyeongjo")))


def _row_heights(src: Path, want: set[str]) -> dict[str, dict[int, float]]:
    """서버 글꼴 폭 차이로 여러 줄 셀의 글자가 잘리지 않게, 모자란 행만 높인다 → {시트: {행: 높이pt}}."""
    import math
    import unicodedata
    import openpyxl
    from openpyxl.utils import get_column_letter as L
    wb = openpyxl.load_workbook(src, data_only=True)
    out: dict[str, dict[int, float]] = {}
    for ws in wb.worksheets:
        if ws.title not in want:
            continue
        base = ws.sheet_format.defaultRowHeight or 15
        cw = lambda c: ws.column_dimensions[L(c)].width if L(c) in ws.column_dimensions else (ws.sheet_format.defaultColWidth or 8.43)   # noqa: E731
        spans = {(m.min_row, m.min_col): m for m in ws.merged_cells.ranges}
        fix = out.setdefault(ws.title, {})
        for row in ws.iter_rows():
            for c in row:
                if not isinstance(c.value, str) or not ("\n" in c.value or (c.alignment and c.alignment.wrap_text)):
                    continue
                m = spans.get((c.row, c.column))
                last = m.max_row if m else c.row
                if not m and ws.row_dimensions[c.row].height is None:
                    continue   # 높이를 정하지 않은 행은 LibreOffice 가 알아서 맞춘다
                size = (c.font.sz if c.font and c.font.sz else 11)
                width = max(1.0, sum(cw(i) for i in range(c.column, (m.max_col if m else c.column) + 1)) * 11 / size - 1)
                units = lambda t: sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1.05 for ch in t)   # noqa: E731
                need = sum(max(1, math.ceil(units(t) / width)) for t in c.value.split("\n")) * size * 1.35 + 4
                have = sum(fix.get(r) or ws.row_dimensions[r].height or base for r in range(c.row, last + 1))
                if need > have:
                    fix[last] = (fix.get(last) or ws.row_dimensions[last].height or base) + need - have
    wb.close()
    return out


def _one_page_per_sheet(src: Path, dst: Path, want: set[str]) -> list[str]:
    """사본 xlsx: want 시트만 보이게, 시트마다 한 쪽에 맞춤. → 보이는 시트 이름(순서대로)."""
    from lxml import etree
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    heights = _row_heights(src, want)
    q = lambda t: f"{{{NS}}}{t}"   # noqa: E731
    with zipfile.ZipFile(src) as zi:
        wb = etree.fromstring(zi.read("xl/workbook.xml"), parser)
        rels = {r.get("Id"): r.get("Target") for r in etree.fromstring(zi.read("xl/_rels/workbook.xml.rels"), parser)}
        shown, parts = [], {}
        for s in wb.iter(q("sheet")):
            if s.get("name") in want and s.get("state", "visible") == "visible":
                shown.append(s.get("name"))
                t = rels.get(s.get(f"{{{RNS}}}id")) or ""
                parts[t.lstrip("/") if t.startswith("/") else "xl/" + t] = s.get("name")
            else:
                s.set("state", "hidden")
        first = next((i for i, s in enumerate(wb.iter(q("sheet"))) if s.get("name") in shown), 0)
        for v in wb.iter(q("workbookView")):
            v.set("activeTab", str(first))
            v.attrib.pop("firstSheet", None)
        with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zo:
            for it in zi.infolist():
                data = zi.read(it.filename)
                if it.filename == "xl/workbook.xml":
                    data = etree.tostring(wb, xml_declaration=True, encoding="UTF-8", standalone=True)
                elif it.filename in parts:
                    x = etree.fromstring(data, parser)
                    for tag in ("rowBreaks", "colBreaks", "headerFooter"):
                        for e in x.findall(q(tag)):
                            x.remove(e)
                    fix = heights.get(parts[it.filename]) or {}
                    for r in x.iter(q("row")):
                        if (r.get("r") or "").isdigit() and int(r.get("r")) in fix:
                            r.set("ht", f"{min(fix[int(r.get('r'))], 409):.1f}")
                            r.set("customHeight", "1")
                    pr = x.find(q("sheetPr"))
                    if pr is None:
                        pr = etree.Element(q("sheetPr"))
                        x.insert(0, pr)
                    fit = pr.find(q("pageSetUpPr"))
                    if fit is None:
                        fit = etree.SubElement(pr, q("pageSetUpPr"))
                    fit.set("fitToPage", "1")
                    ps = x.find(q("pageSetup"))
                    if ps is None:
                        ps = etree.Element(q("pageSetup"))
                        after = [e for e in x if etree.QName(e).localname in ("pageMargins", "printOptions", "hyperlinks", "dataValidations", "conditionalFormatting",
                                                                             "phoneticPr", "mergeCells", "autoFilter", "sheetProtection", "sheetData")]
                        after[-1].addnext(ps)
                    ps.attrib.pop("scale", None)
                    ps.set("fitToWidth", "1")
                    ps.set("fitToHeight", "1")
                    data = etree.tostring(x, xml_declaration=True, encoding="UTF-8", standalone=True)
                zo.writestr(it, data)
    return shown


def _trim(png: Path) -> tuple[bytes, int, int]:
    im = Image.open(png).convert("RGB")
    box = ImageChops.difference(im, Image.new("RGB", im.size, "white")).convert("L").point(lambda v: 255 if v > 12 else 0).getbbox()
    if box:
        m = 16
        im = im.crop((max(0, box[0] - m), max(0, box[1] - m), min(im.width, box[2] + m), min(im.height, box[3] + m)))
    im.thumbnail((MAX_PX, MAX_PX))
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue(), im.width, im.height


def render(path: Path, mime: str, want: list[str]) -> dict[str, tuple[bytes, int, int]]:
    """시트 이름 → (PNG, 폭, 높이). 변환할 수 없거나 쪽과 시트가 1:1 로 맞지 않으면 빈 dict."""
    exe = _soffice()
    if not exe or not want:
        return {}
    from pypdf import PdfReader
    with tempfile.TemporaryDirectory(prefix="sheet-") as tmp:
        t = Path(tmp)
        (t / ".config" / "fontconfig").mkdir(parents=True)
        (t / ".config" / "fontconfig" / "fonts.conf").write_text(FONTS, encoding="utf-8")
        try:
            src = t / "in.xlsx"
            if mime.endswith("sheet"):
                shutil.copyfile(path, src)
            else:   # 옛 .xls → 사본을 xlsx 로
                old = t / "in.xls"
                shutil.copyfile(path, old)
                if not _convert(exe, old, "xlsx", t, t):
                    return {}
            book = t / "book.xlsx"
            names = _one_page_per_sheet(src, book, set(want))
            pdf = _convert(exe, book, "pdf", t, t) if names else None
            if not pdf or len(PdfReader(str(pdf)).pages) != len(names):   # 인쇄영역이 여러 개이거나 빈 시트가 있으면 어느 시트인지 단정하지 않는다
                return {}
            subprocess.run(["pdftoppm", "-r", str(DPI), "-png", str(pdf), str(t / "p")], timeout=TIMEOUT, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            shots = sorted(t.glob("p-*.png"), key=lambda p: int(re.sub(r"\D", "", p.stem)))
            return {n: _trim(p) for n, p in zip(names, shots)} if len(shots) == len(names) else {}
        except (subprocess.SubprocessError, OSError, KeyError, IndexError, ValueError, zipfile.BadZipFile) as e:
            print(f"[sheet_office] fallback — {type(e).__name__}", flush=True)
            return {}
