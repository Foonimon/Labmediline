"""합성 한국어 서비스리포트 스캔 fixture 생성기.

출력: fixtures/synthetic/scans/*.png|jpg|pdf, fixtures/synthetic/ground_truth.json
정답셋(ground_truth.json)은 OCR 정확도 평가에만 사용하며 파이프라인은 읽지 않는다.
사용: python -m scripts.gen_synthetic
"""
import json
import random
import shutil
import zlib
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from app.config import REPO_DIR, get_settings  # noqa: F401
from scripts.fixture_data import FIELD_LABELS, REPORTS, SPECIAL_FILES

OUT = get_settings().fixtures_dir
SCANS = OUT / "scans"
FONT = "/usr/share/fonts/truetype/nanum/NanumGothic.ttf"
FONT_B = "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf"
W, H = 1654, 2339  # A4 @ 200dpi


def _font(size, bold=False):
    return ImageFont.truetype(FONT_B if bold else FONT, size)


def _page_canvas():
    img = Image.new("L", (W, H), 255)
    return img, ImageDraw.Draw(img)


def _header(d, r, page, pages):
    d.text((120, 110), "서비스 리포트  SERVICE REPORT", font=_font(56, True), fill=0)
    d.text((120, 200), f"문서번호: {r['doc_no']}    페이지 {page}/{pages}", font=_font(30), fill=40)
    d.text((120, 245), "가상의료기기(주) 기술부 — 합성 데모 문서 (실제 고객 아님)", font=_font(26), fill=90)
    d.line((120, 300, W - 120, 300), fill=0, width=3)


def _fields(d, r, y):
    for key, label in FIELD_LABELS:
        val = r.get(key)
        d.text((120, y), f"{label}:", font=_font(36, True), fill=0)
        if val:
            d.text((420, y), str(val), font=_font(36), fill=0)
        else:
            d.line((420, y + 40, 1100, y + 40), fill=150, width=2)  # 빈칸
        y += 78
    return y


def _tables(d, r, y):
    font = _font(32)
    d.text((120, y), "[QC 결과]", font=_font(38, True), fill=0)
    y += 64
    cols = [120, 420, 640, 800, 1060, 1300]
    for x, t in zip(cols, ["측정일", "항목", "Level", "Lot", "측정값", "단위"]):
        d.text((x, y), t, font=_font(32, True), fill=0)
    y += 56
    if not r["qc"]:
        d.text((120, y), "기록 없음", font=font, fill=0)
        y += 56
    for row in r["qc"]:
        for x, t in zip(cols, row):
            d.text((x, y), t, font=font, fill=0)
        y += 56
    y += 40
    d.text((120, y), "[Cal 기록]", font=_font(38, True), fill=0)
    y += 64
    ccols = [120, 420, 640, 900]
    for x, t in zip(ccols, ["수행일", "항목", "Lot", "결과"]):
        d.text((x, y), t, font=_font(32, True), fill=0)
    y += 56
    if not r["cal"]:
        d.text((120, y), "기록 없음", font=font, fill=0)
        y += 56
    for row in r["cal"]:
        for x, t in zip(ccols, row):
            d.text((x, y), t, font=font, fill=0)
        y += 56
    return y


def _degrade(img: Image.Image, quality: str, seed: int) -> Image.Image:
    rnd = random.Random(seed)
    if quality in ("skew", "noisy", "poor"):
        angle = {"skew": 1.6, "noisy": -0.8, "poor": 2.5}[quality]
        img = img.rotate(angle, resample=Image.BICUBIC, expand=False, fillcolor=255)
    if quality in ("noisy", "poor"):
        px = img.load()
        n = 60000 if quality == "noisy" else 260000
        for _ in range(n):
            x, y = rnd.randrange(W), rnd.randrange(H)
            px[x, y] = rnd.choice((0, 80, 160, 230))
    if quality == "poor":
        img = img.filter(ImageFilter.GaussianBlur(2.4)).resize((W // 3, H // 3)).resize((W, H))
        img = img.point(lambda v: 120 + v * 0.45)  # 저대비
    return img


def render_pages(r) -> list[Image.Image]:
    pages = r.get("pages", 1)
    out = []
    if pages == 1:
        img, d = _page_canvas()
        _header(d, r, 1, 1)
        y = _fields(d, r, 360)
        _tables(d, r, y + 40)
        out.append(img)
    else:
        img, d = _page_canvas()
        _header(d, r, 1, 2)
        _fields(d, r, 360)
        out.append(img)
        img2, d2 = _page_canvas()
        _header(d2, r, 2, 2)
        _tables(d2, r, 360)
        out.append(img2)
    return [_degrade(p, r["quality"], i + zlib.crc32(r["file"].encode()) % 1000) for i, p in enumerate(out)]


def render_text_pdf(r, path: Path):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    pdfmetrics.registerFont(TTFont("NanumGothic", FONT))
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    y = h - 60
    c.setFont("NanumGothic", 20)
    c.drawString(50, y, "서비스 리포트  SERVICE REPORT")
    y -= 26
    c.setFont("NanumGothic", 11)
    c.drawString(50, y, f"문서번호: {r['doc_no']}    페이지 1/1")
    y -= 16
    c.drawString(50, y, "가상의료기기(주) 기술부 — 합성 데모 문서 (실제 고객 아님)")
    y -= 30
    c.setFont("NanumGothic", 13)
    for key, label in FIELD_LABELS:
        c.drawString(50, y, f"{label}: {r.get(key) or ''}")
        y -= 24
    y -= 10
    c.drawString(50, y, "[QC 결과]")
    y -= 22
    c.drawString(50, y, "측정일 항목 Level Lot 측정값 단위")
    y -= 20
    for row in r["qc"] or []:
        c.drawString(50, y, " ".join(row))
        y -= 20
    if not r["qc"]:
        c.drawString(50, y, "기록 없음")
        y -= 20
    y -= 10
    c.drawString(50, y, "[Cal 기록]")
    y -= 22
    c.drawString(50, y, "수행일 항목 Lot 결과")
    y -= 20
    for row in r["cal"] or []:
        c.drawString(50, y, " ".join(row))
        y -= 20
    if not r["cal"]:
        c.drawString(50, y, "기록 없음")
    c.showPage()
    c.save()


def main():
    if SCANS.exists():
        shutil.rmtree(SCANS)
    SCANS.mkdir(parents=True)
    truth = []
    for r in REPORTS:
        path = SCANS / r["file"]
        if r["render"] == "pdf_text":
            render_text_pdf(r, path)
        else:
            pages = render_pages(r)
            if r["render"] == "png":
                pages[0].save(path, "PNG", optimize=True)
            elif r["render"] == "jpg":
                pages[0].convert("RGB").save(path, "JPEG", quality=72)
            elif r["render"] == "pdf_scan":
                pages[0].convert("RGB").save(path, "PDF", resolution=200, save_all=True, append_images=[p.convert("RGB") for p in pages[1:]])
        truth.append({k: v for k, v in r.items() if k not in ("render",)} | {"render": r["render"]})
    for s in SPECIAL_FILES:
        path = SCANS / s["file"]
        if s["kind"] == "duplicate_of":
            shutil.copyfile(SCANS / s["of"], path)
        elif s["kind"] == "corrupt":
            path.write_bytes(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n1 0 obj << /Type /Catalog >>\n" + bytes(random.Random(7).randrange(256) for _ in range(2048)))
    (OUT / "ground_truth.json").write_text(json.dumps({"reports": truth, "special": SPECIAL_FILES}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"generated {len(REPORTS) + len(SPECIAL_FILES)} files in {SCANS}")


if __name__ == "__main__":
    main()
