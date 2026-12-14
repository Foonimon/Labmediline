"""서비스 리포트지(SERVICE REPORT) PDF 생성 — 승인 정본 1건을 종이 서비스 리포트 양식처럼 A4 1장 이상으로 그린다.

- 실제 회사 로고·양식 이미지는 쓰지 않는다(깨끗한 일반 양식). 값은 정본 그대로, 미기재는 '미기재'로 표시.
- 한글 글꼴: 나눔고딕(fonts-nanum, Docker 이미지에 포함). 없으면 명확한 오류(네모 글자 PDF 를 만들지 않음).
"""
from __future__ import annotations

import io
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image as RLImage, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

FONT_DIRS = (Path("/usr/share/fonts/truetype/nanum"), Path("/usr/share/fonts/nanum"))
FONT, FONT_B = "NanumGothic", "NanumGothicBold"
KST = timezone(timedelta(hours=9))
INK, LINE, HEAD_BG = colors.HexColor("#1f2937"), colors.HexColor("#6b7280"), colors.HexColor("#eef1f5")
_registered = False


class PdfFontMissing(RuntimeError):
    pass


def _register_fonts() -> None:
    global _registered
    if _registered:
        return
    for d in FONT_DIRS:
        reg, bold = d / "NanumGothic.ttf", d / "NanumGothicBold.ttf"
        if reg.exists():
            pdfmetrics.registerFont(TTFont(FONT, str(reg)))
            pdfmetrics.registerFont(TTFont(FONT_B, str(bold if bold.exists() else reg)))
            _registered = True
            return
    raise PdfFontMissing("한글 글꼴(NanumGothic)이 서버에 없습니다 — fonts-nanum 설치 필요")


def _styles():
    base = ParagraphStyle("b", fontName=FONT, fontSize=9.5, leading=13.5, textColor=INK)
    return {
        "title": ParagraphStyle("t", parent=base, fontName=FONT_B, fontSize=18, leading=22, alignment=1),
        "sub": ParagraphStyle("s", parent=base, fontSize=10, leading=13, alignment=1, textColor=LINE),
        "label": ParagraphStyle("l", parent=base, fontName=FONT_B, fontSize=9, leading=12),
        "val": base,
        "empty": ParagraphStyle("e", parent=base, textColor=colors.HexColor("#9ca3af")),
        "sec": ParagraphStyle("h", parent=base, fontName=FONT_B, fontSize=10.5, leading=14, spaceBefore=6, spaceAfter=3),
        "foot": ParagraphStyle("f", parent=base, fontSize=7.5, leading=10, textColor=LINE),
        "cell": ParagraphStyle("c", parent=base, fontSize=8.5, leading=11),
    }


def _p(text, st, empty_st=None):
    if text is None or str(text).strip() == "":
        return Paragraph("미기재", empty_st or st)
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), st)


SERVICE_TYPES = [("장비설치", "Installation", r"설치|install"), ("장비점검", "P.M", r"점검|정기|P\.?M\b|preventive"),
                 ("수리", "Repair", r"수리|교체|교환|조정|repair|replace"), ("장비교육", "Training", r"교육|training")]
EXTRA_TYPE_SLOTS = 3   # Owner 2026-12-09: 아랫줄 3칸은 항목 미정 — 빈칸


def _service_types(r: dict) -> set[str]:
    """정본에 '서비스 구분' 칸이 없어 기록 문장(증상·원인·조치·결과)의 낱말로만 표시한다(추정, 해당 없으면 빈칸)."""
    import re
    text = " ".join(str(r.get(k) or "") for k in ("symptom", "suspected_cause", "confirmed_cause", "action", "outcome", "follow_up"))
    return {ko for ko, _, rx in SERVICE_TYPES if re.search(rx, text, re.I)}


def _wrap(text: str, width: float, font: str, size: float) -> list[str]:
    """측정 폭으로 줄 나눔(Owner 2026-12-14: 긴 줄이 두 칸에 걸쳐 줄선과 어긋남 → 나뉜 줄마다 한 칸). 공백에서 우선 끊고, 긴 낱말은 글자 단위."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    out, cur = [], ""
    for tok in re.split(r"(\s+)", text):
        if not tok:
            continue
        cand = cur + tok
        if stringWidth(cand, font, size) <= width:
            cur = cand
            continue
        if cur.strip():
            out.append(cur.rstrip())
            cur = tok.lstrip()
        else:
            cur = tok.lstrip()
        while stringWidth(cur, font, size) > width:   # 한 낱말이 한 줄보다 길면 글자 단위
            i = len(cur)
            while i > 1 and stringWidth(cur[:i], font, size) > width:
                i -= 1
            out.append(cur[:i]); cur = cur[i:]
    if cur.strip():
        out.append(cur.rstrip())
    return out or [""]


def _lines(parts: list[str], n: int, width: float | None = None, font: str | None = None, size: float = 9.5) -> list[str]:
    out = []
    for p in parts:
        for ln in str(p).splitlines():
            if ln.strip():
                out.extend(_wrap(ln.strip(), width, font, size) if width and font else [ln.strip()])
    return (out + [""] * n)[:max(n, len(out))]


def render_service_report_pdf(r: dict, signature: dict | None = None) -> bytes:
    """r: records._report_dict 결과 + qc/cal·장비 제조사/설치일·회사명(선택). PDF bytes 반환.
    양식(Owner 2026-12-09): SERVICE ASSIGNMENT — 서비스 구분(4칸+빈 3칸) · 장비/병원 정보 · 고장내역 · 수리내역/점검확인 · 부품 · 청구금액 · 의뢰/완료일 · 고객확인.
    signature: {"png": bytes, "signer": 고객 성명(선택), "date": "YYYY-MM-DD"} — 고객확인 칸에 휴대폰 터치 서명."""
    _register_fonts()
    S = _styles()
    code = r.get("code") or "SR-?"
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm, bottomMargin=14 * mm,
                            title=f"{code} Service Assignment", author="Labmediline")
    W = A4[0] - 28 * mm
    cen = ParagraphStyle("cen", parent=S["label"], alignment=1)
    lab = ParagraphStyle("lab", parent=S["label"], alignment=1, fontName=FONT, fontSize=9.5)
    val = ParagraphStyle("v", parent=S["val"], fontSize=9.5)
    sec = ParagraphStyle("sec2", parent=S["label"], alignment=1, fontName=FONT_B, fontSize=11)
    small = ParagraphStyle("sm", parent=S["val"], fontSize=8, leading=10, alignment=1)
    T = lambda t, st=val: Paragraph(escape(str(t or "")).replace("\n", "<br/>"), st)  # noqa: E731
    story = [Paragraph("SERVICE ASSIGNMENT", ParagraphStyle("tt", parent=S["title"], fontSize=21, leading=24)),
             Paragraph(f"{escape(code)} · rev {r.get('revision') or 1}", ParagraphStyle("ts", parent=S["sub"], fontSize=8.5)), Spacer(1, 2 * mm)]

    # 1) 서비스 구분: 4칸 + 아랫줄 빈 3칸
    on = _service_types(r)
    box = lambda checked: "■" if checked else "□"  # noqa: E731
    top = [Paragraph(f"{box(ko in on)} {ko}<br/>{en}", cen) for ko, en, _ in SERVICE_TYPES]
    bottom = [Paragraph("□ ________________", cen) for _ in range(EXTRA_TYPE_SLOTS)] + [Paragraph("", cen)]
    t = Table([top, bottom], colWidths=[W / 4] * 4, rowHeights=[12 * mm, 9 * mm])
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1.0, INK), ("LINEBELOW", (0, 0), (-1, 0), 0.4, LINE),
                           ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    story.append(t)

    # 2) 장비·병원 정보
    lw, vw = W * 0.17, W * 0.33
    dev = r.get("device_model") or ""
    info = [[T("장 비 명", lab), T(dev), T("설 치 날 자", lab), T(r.get("installed_at") or "")],
            [T("제 조 원", lab), T(r.get("manufacturer") or ""), T("일련번호/제조년월", lab), T(r.get("serial_no") or "")],
            [T("병 원 명", lab), T(r.get("customer_name") or ""), T("전 화 번 호", lab), T("")],
            [T("주 소", lab), T(r.get("customer_region") or ""), T("", lab), T("")]]
    t = Table(info, colWidths=[lw, vw, lw, vw], rowHeights=[7.5 * mm] * 4)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, LINE), ("BOX", (0, 0), (-1, -1), 1.0, INK), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                           ("SPAN", (1, 3), (3, 3))]))
    story.append(t)

    def ruled(title, lines, n):
        rows = [[T(title, sec)]] + [[T(x)] for x in _lines(lines, n, W - 16 - 4, FONT, 9.5)]   # 좌우 여백 8pt·여유 4pt
        tt = Table(rows, colWidths=[W], rowHeights=[7 * mm] + [6.2 * mm] * (len(rows) - 1))
        tt.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1.0, INK), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
                                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
        return tt

    # 3) 고장내역 / 4) 수리내역·점검확인 (줄 나눔 그대로, 칸이 모자라면 줄을 늘린다)
    fault = [r.get("symptom") or ""]
    for k, lb in (("suspected_cause", "추정 원인"), ("confirmed_cause", "확정 원인")):
        if r.get(k):
            fault.append(f"{lb}: {r[k]}")
    story.append(ruled("고장내역", fault, 5))
    work = [r.get("action") or ""]
    if r.get("outcome"):
        work.append(f"결과: {r['outcome']}")
    if r.get("follow_up"):
        work.append(f"후속 조치: {r['follow_up']}")
    for x in r.get("qc") or []:
        work.append(f"QC {x.get('measured_at') or ''} {x.get('analyte') or ''} {x.get('level') or ''} Lot {x.get('lot') or '-'} : {x.get('value_raw') or ''} {x.get('unit') or ''}")
    for x in r.get("cal") or []:
        work.append(f"Calibration {x.get('performed_at') or ''} {x.get('analyte') or ''} Lot {x.get('lot') or '-'} : {x.get('result') or ''}")
    story.append(ruled("수리내역/점검확인", work, 8))

    # 5) 부품(빈 5줄 + 계) · 청구금액
    pw = [W * 0.14, W * 0.18, W * 0.3, W * 0.1, W * 0.13, W * 0.15]
    parts = [[T("부품", cen), T("부품번호", cen), T("품 명", cen), T("수량", cen), T("단 가", cen), T("금 액", cen)]]
    parts += [[""] + [""] * 5 for _ in range(5)]
    parts += [["", T("계", cen), "", "", "", ""]]
    t = Table(parts, colWidths=pw, rowHeights=[6.5 * mm] * len(parts))
    t.setStyle(TableStyle([("GRID", (1, 0), (-1, -1), 0.4, LINE), ("BOX", (0, 0), (-1, -1), 1.0, INK), ("LINEAFTER", (0, 0), (0, -1), 0.5, LINE),
                           ("SPAN", (0, 0), (0, -1)), ("SPAN", (1, -1), (2, -1)), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    story.append(t)
    t = Table([[T("청구금액 (VAT 포함)", sec), T("원", ParagraphStyle("won", parent=val, alignment=2))]], colWidths=[W * 0.62, W * 0.38], rowHeights=[9 * mm])
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1.0, INK), ("LINEAFTER", (0, 0), (0, 0), 0.5, LINE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    story.append(t)

    # 6) 의뢰일·완료일·엔지니어 확인·고객확인(서명)
    done = r.get("occurred_at") or ""
    sp = "\u00a0"
    ymd = lambda d: f"{d[:4]} 년{sp*3}{d[5:7]} 월{sp*3}{d[8:10]} 일" if d and len(d) >= 10 else f"{sp*12}년{sp*10}월{sp*10}일"  # noqa: E731
    cust_sig = ""
    if signature and signature.get("png"):
        img = RLImage(io.BytesIO(signature["png"]))
        ratio = img.imageWidth / max(1, img.imageHeight)
        h = 11 * mm
        img.drawHeight, img.drawWidth = h, min(h * ratio, W * 0.3)
        cust_sig = img
    signer = (signature or {}).get("signer") or ""
    rows = [[T("의 뢰 일", lab), T(ymd(""), cen), T("엔지니어확인", cen)],
            [T("완 료 일", lab), T(ymd(done), cen), T(r.get("technician") or "", cen)],
            [T("고 객 확 인", lab), T(f"소속: {r.get('customer_name') or ''}"), [T(f"담당: {signer}"), cust_sig] if cust_sig else T(f"담당: {signer}")]]
    t = Table(rows, colWidths=[W * 0.14, W * 0.5, W * 0.36], rowHeights=[8 * mm, 9 * mm, 15 * mm if cust_sig else 9 * mm])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, LINE), ("BOX", (0, 0), (-1, -1), 1.0, INK), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    story.append(t)
    gen = datetime.now(KST).strftime("%Y-%m-%d %H:%M KST")
    story += [Spacer(1, 2 * mm), Table([[Paragraph(f"승인 기록 {escape(code)}에서 {gen} 생성" + (f" · 고객 서명 {escape(signature.get('date') or '')}" if signature else ""), S["foot"]),
                                         Paragraph(escape(r.get("org_name") or ""), ParagraphStyle("org", parent=S["foot"], alignment=2, fontName=FONT_B, fontSize=9))]],
                                       colWidths=[W * 0.7, W * 0.3])]
    doc.build(story)
    return buf.getvalue()


def _grid(label_cols=(), header=False, min_pad=4) -> TableStyle:
    cmds = [("GRID", (0, 0), (-1, -1), 0.6, LINE), ("BOX", (0, 0), (-1, -1), 1.0, INK), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), min_pad), ("BOTTOMPADDING", (0, 0), (-1, -1), min_pad), ("LEFTPADDING", (0, 0), (-1, -1), 6)]
    for c in label_cols:
        cmds.append(("BACKGROUND", (c, 0), (c, -1), HEAD_BG))
    if header:
        cmds.append(("BACKGROUND", (0, 0), (-1, 0), HEAD_BG))
    return TableStyle(cmds)
