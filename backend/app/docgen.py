"""업무 자료 파일 생성(지시서 §21, 2026-12-16) — 채팅에서 요청하면 실제 파일을 만들고 내려받게 한다.

- 형식: XLSX(openpyxl) · DOCX(python-docx) · PPTX(python-pptx) · PDF(reportlab, 나눔고딕) · MD.
- 내용(표·수치)은 AI 가 이번 대화에서 조회한 회사 데이터나 사용자가 준 자료로 채운다. 조회하지 않은 기록 번호가 들어 있으면 만들지 않는다(fact_check).
- 저장: 저장 볼륨 storage/generated/<user_id>/<file_id>.<ext> + 메타(.json). 회사 정본(DB)에 자동 등록하지 않는다 — 생성 완료·다운로드 가능·DB 등록 여부를 따로 표시.
- 내려받기: 만든 본인만. 파일 1개 20MB, 사용자별 최근 200개 유지(오래된 생성 파일부터 정리 — 원본·정본 아님).
"""
from __future__ import annotations

import io
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .config import get_settings

FORMATS = {"XLSX": "xlsx", "DOCX": "docx", "PPTX": "pptx", "PDF": "pdf", "MD": "md"}
MIME = {"xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation", "pdf": "application/pdf", "md": "text/markdown; charset=utf-8",
        "png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}
MAX_BYTES = 20 * 1024 * 1024
KEEP = 200


class DocError(ValueError):
    pass


def _dir(user_id) -> Path:
    d = Path(get_settings().storage_dir) / "generated" / str(user_id)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe_name(title: str, ext: str) -> str:
    t = re.sub(r"[\\/:*?\"<>|\r\n\t]+", " ", title or "문서").strip()[:60] or "문서"
    return f"{t}.{ext}"


def _clean_sections(sections) -> list[dict]:
    out = []
    for s in (sections or [])[:40]:
        s = s or {}
        tbl = s.get("table") or None
        if tbl and not (tbl.get("columns") or tbl.get("rows")):
            tbl = None
        if tbl:
            cols = [str(c)[:100] for c in (tbl.get("columns") or [])][:30]
            rows = [[("" if v is None else v) if isinstance(v, (int, float)) else str(v)[:1000] for v in (r or [])][:30] for r in (tbl.get("rows") or [])[:2000]]
            tbl = {"columns": cols, "rows": rows} if cols or rows else None
        out.append({"heading": str(s.get("heading") or "")[:200], "paragraphs": [str(p)[:5000] for p in (s.get("paragraphs") or [])][:50],
                    "bullets": [str(b)[:1000] for b in (s.get("bullets") or [])][:50], "table": tbl})
    return out


def _text(title, sections, note) -> str:
    parts = [title, note or ""]
    for s in sections:
        parts += [s["heading"], *s["paragraphs"], *s["bullets"]]
        if s["table"]:
            parts += [" ".join(map(str, s["table"]["columns"]))] + [" ".join(map(str, r)) for r in s["table"]["rows"]]
    return "\n".join(parts)


def _md(title, sections, note) -> bytes:
    lines = [f"# {title}", ""]
    for s in sections:
        if s["heading"]:
            lines += [f"## {s['heading']}", ""]
        lines += [*s["paragraphs"], *(f"- {b}" for b in s["bullets"]), ""]
        if s["table"]:
            cols = s["table"]["columns"] or [f"열{i + 1}" for i in range(max(len(r) for r in s["table"]["rows"]))]
            lines += ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
            lines += ["| " + " | ".join(str(v).replace("|", "/") for v in r) + " |" for r in s["table"]["rows"]] + [""]
    if note:
        lines += ["---", f"근거: {note}"]
    return "\n".join(lines).encode("utf-8")


def _xlsx(title, sections, note) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "요약"
    ws.append([title])
    ws["A1"].font = Font(bold=True, size=14)
    if note:
        ws.append([f"근거: {note}"])
    for s in sections:
        ws.append([])
        if s["heading"]:
            ws.append([s["heading"]])
            ws.cell(ws.max_row, 1).font = Font(bold=True)
        for p in s["paragraphs"] + [f"• {b}" for b in s["bullets"]]:
            ws.append([p])
    for i, s in enumerate([s for s in sections if s["table"]], 1):
        sh = wb.create_sheet(re.sub(r"[\[\]:*?/\\]", " ", s["heading"] or f"표{i}")[:28] or f"표{i}")
        if s["table"]["columns"]:
            sh.append(s["table"]["columns"])
            for c in sh[1]:
                c.font = Font(bold=True)
        for r in s["table"]["rows"]:
            sh.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _docx(title, sections, note) -> bytes:
    import docx
    d = docx.Document()
    d.add_heading(title, 0)
    for s in sections:
        if s["heading"]:
            d.add_heading(s["heading"], 1)
        for p in s["paragraphs"]:
            d.add_paragraph(p)
        for b in s["bullets"]:
            d.add_paragraph(b, style="List Bullet")
        if s["table"]:
            cols = s["table"]["columns"]
            ncol = max([len(cols)] + [len(r) for r in s["table"]["rows"]]) or 1
            t = d.add_table(rows=0, cols=ncol)
            t.style = "Table Grid"
            for r in ([cols] if cols else []) + s["table"]["rows"]:
                cells = t.add_row().cells
                for i, v in enumerate(r[:ncol]):
                    cells[i].text = "" if v is None else str(v)
    if note:
        d.add_paragraph(f"근거: {note}")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _pptx(title, sections, note) -> bytes:
    from pptx import Presentation
    from pptx.util import Inches, Pt
    p = Presentation()
    s0 = p.slides.add_slide(p.slide_layouts[0])
    s0.shapes.title.text = title
    s0.placeholders[1].text = note or ""
    for s in sections:
        sl = p.slides.add_slide(p.slide_layouts[5] if s["table"] else p.slide_layouts[1])
        sl.shapes.title.text = s["heading"] or title
        if s["table"]:
            cols = s["table"]["columns"]
            rows = s["table"]["rows"][:15]
            ncol = max([len(cols)] + [len(r) for r in rows]) or 1
            nrow = len(rows) + (1 if cols else 0)
            tb = sl.shapes.add_table(max(1, nrow), ncol, Inches(0.4), Inches(1.5), Inches(9.2), Inches(0.4) * max(1, nrow)).table
            for ri, r in enumerate(([cols] if cols else []) + rows):
                for ci, v in enumerate(r[:ncol]):
                    tb.cell(ri, ci).text = "" if v is None else str(v)
                    for para in tb.cell(ri, ci).text_frame.paragraphs:
                        for run in para.runs:
                            run.font.size = Pt(11)
        else:
            body = sl.placeholders[1].text_frame
            items = s["paragraphs"] + s["bullets"]
            body.text = items[0] if items else ""
            for it in items[1:20]:
                body.add_paragraph().text = it
    buf = io.BytesIO()
    p.save(buf)
    return buf.getvalue()


def _pdf(title, sections, note) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from reportlab.lib import colors
    from . import sr_pdf
    sr_pdf._register_fonts()
    base = ParagraphStyle("b", fontName=sr_pdf.FONT, fontSize=10, leading=14)
    h1 = ParagraphStyle("h1", parent=base, fontName=sr_pdf.FONT_B, fontSize=16, leading=22)
    h2 = ParagraphStyle("h2", parent=base, fontName=sr_pdf.FONT_B, fontSize=12, leading=17, spaceBefore=8)
    esc = lambda t: str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")   # noqa: E731
    story = [Paragraph(esc(title), h1), Spacer(1, 6)]
    for s in sections:
        if s["heading"]:
            story.append(Paragraph(esc(s["heading"]), h2))
        story += [Paragraph(esc(p), base) for p in s["paragraphs"]] + [Paragraph("• " + esc(b), base) for b in s["bullets"]]
        if s["table"]:
            data = ([s["table"]["columns"]] if s["table"]["columns"] else []) + s["table"]["rows"][:300]
            t = Table([[Paragraph(esc(v), base) for v in r] for r in data], repeatRows=1 if s["table"]["columns"] else 0)
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            story += [Spacer(1, 4), t]
    if note:
        story += [Spacer(1, 8), Paragraph("근거: " + esc(note), base)]
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, title=title).build(story)
    return buf.getvalue()


RENDER = {"md": _md, "xlsx": _xlsx, "docx": _docx, "pptx": _pptx, "pdf": _pdf}


def create(user, fmt: str, title: str, sections, source_note: str = "", trace: list | None = None, context: str = "") -> dict:
    fmt = (fmt or "").upper()
    if fmt not in FORMATS:
        raise DocError(f"형식은 {', '.join(FORMATS)} 중 하나")
    title = (title or "").strip()[:120] or "업무 자료"
    secs = _clean_sections(sections)
    if not secs:
        raise DocError("내용(sections)이 없습니다")
    from .harness import fact_check
    bad = fact_check.unbacked_ids(_text(title, secs, source_note), trace or [], context)
    if bad:
        raise DocError(f"이번 대화에서 조회하지 않은 기록 번호가 들어 있어 만들지 않았습니다: {', '.join(bad)} — 조회해 확인하거나 빼고 다시 요청")
    ext = FORMATS[fmt]
    try:
        data = RENDER[ext](title, secs, source_note)
    except ImportError as e:
        raise DocError(f"{fmt} 생성 모듈이 서버에 없습니다({e.name}) — 관리자 확인 필요")
    if len(data) > MAX_BYTES:
        raise DocError("파일이 20MB 를 넘어 만들지 않았습니다 — 범위를 줄여 다시 요청")
    fid = uuid.uuid4().hex
    d = _dir(user.user_id)
    (d / f"{fid}.{ext}").write_bytes(data)
    meta = {"file_id": fid, "filename": _safe_name(title, ext), "format": fmt, "ext": ext, "size": len(data), "title": title,
            "created_at": datetime.now(timezone.utc).isoformat(), "user_id": str(user.user_id), "source_note": source_note[:500], "db_registered": False}
    (d / f"{fid}.json").write_text(json.dumps(meta, ensure_ascii=False))
    metas = sorted(d.glob("*.json"), key=lambda p: p.stat().st_mtime)
    for old in metas[:-KEEP]:   # 생성 파일 용량 관리(원본·정본 아님)
        for p in d.glob(old.stem + ".*"):
            p.unlink(missing_ok=True)
    return {**meta, "url": f"/api/files/generated/{fid}", "status": "CREATED", "download": "AVAILABLE",
            "note": "생성 파일만 — 회사 DB(정본)에 등록되지 않았습니다"}


def get(user, file_id: str) -> tuple[Path, dict]:
    if not re.fullmatch(r"[0-9a-f]{32}", file_id or ""):
        raise FileNotFoundError
    d = _dir(user.user_id)
    mp = d / f"{file_id}.json"
    if not mp.exists():
        raise FileNotFoundError
    meta = json.loads(mp.read_text())
    if meta.get("user_id") != str(user.user_id):
        raise FileNotFoundError
    return d / f"{file_id}.{meta['ext']}", meta


def save_binary(user, data: bytes, ext: str, title: str, fmt: str, extra: dict | None = None) -> dict:
    """생성 이미지 등 바이너리 저장(같은 보관 규칙·본인만 내려받기)."""
    if ext not in MIME:
        raise DocError("지원하지 않는 파일 형식")
    if len(data) > MAX_BYTES:
        raise DocError("파일이 20MB 를 넘습니다")
    fid = uuid.uuid4().hex
    d = _dir(user.user_id)
    (d / f"{fid}.{ext}").write_bytes(data)
    meta = {"file_id": fid, "filename": _safe_name(title, ext), "format": fmt, "ext": ext, "size": len(data), "title": title,
            "created_at": datetime.now(timezone.utc).isoformat(), "user_id": str(user.user_id), "db_registered": False, **(extra or {})}
    (d / f"{fid}.json").write_text(json.dumps(meta, ensure_ascii=False))
    return {**meta, "url": f"/api/files/generated/{fid}", "status": "CREATED", "download": "AVAILABLE"}

