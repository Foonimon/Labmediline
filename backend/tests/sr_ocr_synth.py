"""합성 한국어 서비스리포트 스캔 이미지/PDF 생성(시험 전용). 실제 회사 자료 없음."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT = "/usr/share/fonts/truetype/nanum/NanumGothic.ttf"
FONT_B = "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf"
W, H = 1654, 2339  # A4 @ 200dpi
LABELS = [("visit_date", "방문일"), ("hospital", "병원명"), ("model", "장비 모델"), ("serial", "일련번호"), ("technician", "담당자"),
          ("symptom", "증상"), ("action", "조치"), ("outcome", "결과")]


def _f(size, bold=False):
    return ImageFont.truetype(FONT_B if bold else FONT, size)


def render(values: dict) -> Image.Image:
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    d.text((120, 110), "서비스 리포트  SERVICE REPORT", font=_f(56, True), fill=0)
    d.text((120, 220), "합성 시험 문서 (실제 고객 아님)", font=_f(26), fill=90)
    d.line((120, 290, W - 120, 290), fill=0, width=3)
    y = 360
    for key, label in LABELS:
        d.text((120, y), f"{label}:", font=_f(34, True), fill=0)
        if values.get(key):
            d.text((420, y), str(values[key]), font=_f(34), fill=0)
        y += 80
    return img


def degrade(img: Image.Image, *, angle: float = 0.0, upside_down: bool = False, low_contrast: bool = False) -> Image.Image:
    """스캔 열화 모의: 큰 기울기(기본 경로 탐색 범위 ±4° 밖), 거꾸로 스캔, 저대비+조명 얼룩+흐림."""
    if angle:
        img = img.rotate(angle, resample=Image.BICUBIC, expand=False, fillcolor=255)
    if upside_down:
        img = img.rotate(180)
    if low_contrast:
        # 저대비(글자 145~ / 배경 ~205) + 왼→오 조명 그라데이션 + 약한 흐림
        grad = Image.linear_gradient("L").rotate(90).resize(img.size)
        img = img.point(lambda v: 145 + v * 0.24)
        img = Image.blend(img, grad.point(lambda v: 150 + v * 0.3), 0.35)
        img = img.filter(ImageFilter.GaussianBlur(1.2))
    return img


def to_pdf(img: Image.Image, path: Path, dpi: int = 200) -> Path:
    """텍스트 레이어 없는 스캔 PDF."""
    img.convert("L").save(path, "PDF", resolution=dpi)
    return path
