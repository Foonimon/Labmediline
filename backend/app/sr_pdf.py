"""서비스 리포트지(SERVICE REPORT) PDF 생성 — 승인 정본 1건을 종이 서비스 리포트 양식처럼 A4 1장 이상으로 그린다.

- 실제 회사 로고·양식 이미지는 쓰지 않는다(깨끗한 일반 양식). 값은 정본 그대로, 미기재는 '미기재'로 표시.
- 한글 글꼴: 나눔고딕(fonts-nanum, Docker 이미지에 포함). 없으면 명확한 오류(네모 글자 PDF 를 만들지 않음).
"""
from __future__ import annotations

import io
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


def render_service_report_pdf(r: dict, signature: dict | None = None) -> bytes:
    """r: records._report_dict 결과 + qc/cal 목록(선택). PDF bytes 반환.
    signature(Owner 2026-12-09): {"png": bytes, "signer": 고객 성명(선택), "date": "YYYY-MM-DD"} — 고객 확인 칸에 휴대폰 터치 서명을 넣는다."""
    _register_fonts()
    S = _styles()
    code = r.get("code") or "SR-?"
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm, bottomMargin=16 * mm,
                            title=f"SERVICE REPORT {code}", author="Labmediline", subject=f"Service Report {code}", creator="Labmediline")
    W = doc.width
    story = []

    # 머리글: 제목 + 문서번호/개정
    head = Table([[Paragraph("SERVICE REPORT", S["title"])], [Paragraph("서비스 리포트", S["sub"])]], colWidths=[W])
    head.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1.2, INK), ("BACKGROUND", (0, 0), (-1, -1), HEAD_BG),
                              ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    story += [head, Spacer(1, 3 * mm)]
    meta = Table([[Paragraph("문서번호 Report No.", S["label"]), Paragraph(escape(code), S["val"]),
                   Paragraph("개정 Rev.", S["label"]), Paragraph(str(r.get("revision") or 1), S["val"])]],
                 colWidths=[W * 0.22, W * 0.38, W * 0.15, W * 0.25])
    meta.setStyle(_grid(label_cols=(0, 2)))
    story += [meta, Spacer(1, 3 * mm)]

    # 방문·장비 정보
    hospital = r.get("customer_name") or ""
    if r.get("customer_region"):
        hospital = f"{hospital} ({r['customer_region']})"
    info_rows = [
        [("방문일 Visit Date", r.get("occurred_at")), ("담당 엔지니어 Engineer", r.get("technician"))],
        [("병원명 Hospital", hospital), ("장비 모델 Model", r.get("device_model"))],
        [("일련번호 S/N", r.get("serial_no")), ("결과 근거", {"STAFF_REPORTED": "직원 보고", "DOCUMENTED": "원본 문서 기재"}.get(r.get("outcome_verification") or "", None))],
    ]
    info = Table([[_p(a[0], S["label"]), _p(a[1], S["val"], S["empty"]), _p(b[0], S["label"]), _p(b[1], S["val"], S["empty"])] for a, b in info_rows],
                 colWidths=[W * 0.2, W * 0.3, W * 0.2, W * 0.3])
    info.setStyle(_grid(label_cols=(0, 2)))
    story += [Paragraph("1. 방문 · 장비 정보", S["sec"]), info]

    # 서비스 내용
    body_rows = [("증상 Symptom", r.get("symptom")), ("추정 원인 Suspected Cause", r.get("suspected_cause")),
                 ("확정 원인 Confirmed Cause", r.get("confirmed_cause")), ("조치 내용 Action", r.get("action")),
                 ("결과 Result", r.get("outcome")), ("후속 조치 Follow-up", r.get("follow_up"))]
    body = Table([[_p(k, S["label"]), _p(v, S["val"], S["empty"])] for k, v in body_rows], colWidths=[W * 0.24, W * 0.76])
    body.setStyle(_grid(label_cols=(0,), min_pad=6))
    story += [Paragraph("2. 서비스 내용", S["sec"]), body]

    qc = r.get("qc") or []
    if qc:
        rows = [[Paragraph(h, S["label"]) for h in ("측정일", "항목", "Level", "Lot", "값", "단위")]]
        rows += [[_p(x.get("measured_at"), S["cell"]), _p(x.get("analyte"), S["cell"]), _p(x.get("level") or "—", S["cell"]),
                  _p(x.get("lot") or "—", S["cell"]), _p(x.get("value_raw"), S["cell"]), _p(x.get("unit") or "—", S["cell"])] for x in qc]
        t = Table(rows, colWidths=[W * 0.17, W * 0.2, W * 0.12, W * 0.19, W * 0.16, W * 0.16], repeatRows=1)
        t.setStyle(_grid(header=True))
        story += [Paragraph("3. QC 결과 (원본 기재값)", S["sec"]), t]
    cal = r.get("cal") or []
    if cal:
        rows = [[Paragraph(h, S["label"]) for h in ("수행일", "항목", "Lot", "결과")]]
        rows += [[_p(x.get("performed_at"), S["cell"]), _p(x.get("analyte"), S["cell"]), _p(x.get("lot") or "—", S["cell"]),
                  _p(x.get("result"), S["cell"])] for x in cal]
        t = Table(rows, colWidths=[W * 0.2, W * 0.3, W * 0.25, W * 0.25], repeatRows=1)
        t.setStyle(_grid(header=True))
        story += [Paragraph(f"{4 if qc else 3}. Calibration", S["sec"]), t]

    # 서명란(고객/엔지니어)
    sig_label = ParagraphStyle("sl", parent=S["label"], alignment=1)
    cust_cell, cust_date = Paragraph("성명 / 서명 :", S["val"]), Paragraph("날짜 :", S["val"])
    if signature and signature.get("png"):
        img = RLImage(io.BytesIO(signature["png"]))
        ratio = img.imageWidth / max(1, img.imageHeight)
        h = 17 * mm
        img.drawHeight, img.drawWidth = h, min(h * ratio, W / 2 - 14 * mm)
        img.hAlign = "LEFT"
        cust_cell = [Paragraph(f"성명 : {escape(signature.get('signer') or '')}", S["val"]), Paragraph("서명 :", S["val"]), img]
        cust_date = Paragraph(f"날짜 : {escape(signature.get('date') or '')}", S["val"])
    sig = Table([[Paragraph("고객 확인 Customer", sig_label), Paragraph("담당 엔지니어 Engineer", sig_label)],
                 [cust_cell, Paragraph(f"성명 : {escape(r.get('technician') or '')}<br/><br/>서명 :", S["val"])],
                 [cust_date, Paragraph("날짜 :", S["val"])]],
                colWidths=[W / 2, W / 2], rowHeights=[None, 30 * mm if signature else 24 * mm, 9 * mm])
    sig.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.6, LINE), ("BOX", (0, 0), (-1, -1), 1.0, INK),
                             ("BACKGROUND", (0, 0), (-1, 0), HEAD_BG), ("VALIGN", (0, 1), (-1, -1), "TOP"),
                             ("TOPPADDING", (0, 0), (-1, -1), 5), ("LEFTPADDING", (0, 0), (-1, -1), 6)]))
    story += [Spacer(1, 5 * mm), KeepTogether([Paragraph("확인 및 서명", S["sec"]), sig])]

    gen = datetime.now(KST).strftime("%Y-%m-%d %H:%M KST")
    story += [Spacer(1, 3 * mm), Paragraph(f"본 문서는 시스템 승인 기록({escape(code)}, rev {r.get('revision') or 1})에서 {gen}에 생성되었습니다. "
                                           "미기재 항목은 원본 기록에 값이 없는 항목입니다.", S["foot"])]

    def _page(canv, d):
        canv.saveState()
        canv.setFont(FONT, 7.5)
        canv.setFillColor(LINE)
        canv.drawString(16 * mm, 9 * mm, f"{code} · SERVICE REPORT")
        canv.drawRightString(A4[0] - 16 * mm, 9 * mm, f"{d.page} 쪽")
        canv.restoreState()

    doc.build(story, onFirstPage=_page, onLaterPages=_page)
    return buf.getvalue()


def _grid(label_cols=(), header=False, min_pad=4) -> TableStyle:
    cmds = [("GRID", (0, 0), (-1, -1), 0.6, LINE), ("BOX", (0, 0), (-1, -1), 1.0, INK), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), min_pad), ("BOTTOMPADDING", (0, 0), (-1, -1), min_pad), ("LEFTPADDING", (0, 0), (-1, -1), 6)]
    for c in label_cols:
        cmds.append(("BACKGROUND", (c, 0), (c, -1), HEAD_BG))
    if header:
        cmds.append(("BACKGROUND", (0, 0), (-1, 0), HEAD_BG))
    return TableStyle(cmds)
