"""페이지 텍스트 확보: PDF 텍스트 레이어 우선, 이미지/스캔 페이지는 로컬 Tesseract OCR.

외부 서비스로 원본/텍스트를 전송하지 않는다.
"""
import csv
import html
import io
import os
import re
import subprocess
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageOps

from ..config import get_settings

TIMEOUT = 180


class OcrError(Exception):
    pass


@dataclass
class PageResult:
    text: str
    words: list = field(default_factory=list)
    text_source: str = "OCR"
    engine: str = ""
    engine_version: str = ""
    confidence: float | None = None
    width: int = 0
    height: int = 0
    rotation: float = 0.0
    view_image: Path | None = None


def _run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    try:
        env = os.environ | {"OMP_THREAD_LIMIT": "1"}  # 다중 worker/프로세스 동시 실행 시 스레드 경합 방지
        return subprocess.run(cmd, capture_output=True, timeout=TIMEOUT, check=True, env=env, **kw)
    except subprocess.CalledProcessError as e:
        raise OcrError(f"{cmd[0]} 실패: {e.stderr.decode(errors='ignore')[:300]}") from e
    except subprocess.TimeoutExpired as e:
        raise OcrError(f"{cmd[0]} 시간 초과") from e


@lru_cache
def tesseract_version() -> str:
    out = _run(["tesseract", "--version"]).stdout.decode(errors="ignore")
    return out.splitlines()[0].strip() if out else "tesseract"


@lru_cache
def poppler_version() -> str:
    p = subprocess.run(["pdftotext", "-v"], capture_output=True)
    txt = (p.stderr or p.stdout).decode(errors="ignore")
    return txt.splitlines()[0].strip() if txt else "pdftotext"


def page_count(path: Path, mime: str) -> int:
    if mime != "application/pdf":
        with Image.open(path) as im:
            im.verify()
        return 1
    out = _run(["pdfinfo", str(path)]).stdout.decode(errors="ignore")
    m = re.search(r"^Pages:\s+(\d+)", out, re.M)
    if not m:
        raise OcrError("PDF 페이지 수를 읽을 수 없음")
    return int(m.group(1))


def _deskew_angle(gray: Image.Image) -> float:
    small = gray.resize((max(1, gray.width // 4), max(1, gray.height // 4)))
    bw = small.point(lambda v: 255 if v < 140 else 0)
    best_a, best_s = 0.0, -1.0
    for a10 in range(-40, 41, 2):
        a = a10 / 10
        r = bw.rotate(a, resample=Image.BILINEAR, fillcolor=0)
        hist = r.resize((1, r.height), resample=Image.BOX)  # 행별 평균
        rows = list(hist.tobytes())
        s = sum((rows[i] - rows[i - 1]) ** 2 for i in range(1, len(rows)))
        if s > best_s:
            best_a, best_s = a, s
    return best_a


BLANK_INK_RATIO = 0.0004  # 배경보다 뚜렷이 어두운 픽셀 비율이 이 값 미만이면 빈 페이지(글자 한 줄도 이보다 훨씬 큼)


def is_blank_image(img: Image.Image) -> bool:
    """스캔/렌더 이미지가 실제로 빈 페이지인지 판정한다. OCR 실패(글자는 있는데 못 읽음)와 구별하기 위한 것으로,
    배경(중앙값 밝기)보다 60 이상 어두운 픽셀이 거의 없을 때만 True. 작은 이미지는 축소하지 않고 그대로 센다."""
    g = ImageOps.grayscale(img)
    if g.width * g.height > 2_000_000:
        f = max(1, int((g.width * g.height / 2_000_000) ** 0.5))
        g = g.resize((max(1, g.width // f), max(1, g.height // f)), Image.BOX)
    hist = g.histogram()
    total = sum(hist)
    if not total:
        return True
    acc, bg = 0, 255
    for v, c in enumerate(hist):
        acc += c
        if acc * 2 >= total:
            bg = v
            break
    ink = sum(hist[: max(0, bg - 60)])
    return ink / total < BLANK_INK_RATIO


def preprocess(img: Image.Image) -> tuple[Image.Image, float]:
    gray = ImageOps.grayscale(img)
    gray = ImageOps.autocontrast(gray, cutoff=1)
    angle = _deskew_angle(gray)
    if angle:
        gray = gray.rotate(angle, resample=Image.BICUBIC, fillcolor=255)
    return gray, angle


def _tesseract_tsv(img_path: Path, psm: int = 6, base: Path | None = None) -> tuple[str, list, float | None]:
    s = get_settings()
    base = base or img_path.with_suffix("")
    _run(["tesseract", str(img_path), str(base), "-l", s.ocr_langs, "--psm", str(psm), "txt", "tsv"])  # 1회 인식으로 텍스트(띄어쓰기 보존)+좌표
    out = base.with_suffix(".tsv").read_text(encoding="utf-8", errors="ignore")
    plain = base.with_suffix(".txt").read_text(encoding="utf-8", errors="ignore")
    reader = csv.DictReader(io.StringIO(out), delimiter="\t", quoting=csv.QUOTE_NONE)
    words, lines, confs = [], {}, []
    for row in reader:
        if row.get("level") != "5":
            continue
        txt = (row.get("text") or "").strip()
        if not txt:
            continue
        conf = float(row["conf"]) if row.get("conf") not in (None, "", "-1") else None
        key = (int(row["block_num"]), int(row["par_num"]), int(row["line_num"]))
        bbox = [int(row["left"]), int(row["top"]), int(row["width"]), int(row["height"])]
        line_idx = list(lines).index(key) if key in lines else len(lines)
        lines.setdefault(key, []).append((txt, bbox))
        words.append({"text": txt, "conf": conf, "bbox": bbox, "line": line_idx})
        if conf is not None:
            confs.append(conf)
    text = "\n".join(ln.rstrip() for ln in plain.splitlines() if ln.strip())
    return text, words, (sum(confs) / len(confs) if confs else None)


def _pdf_text_layer(path: Path, page_no: int) -> tuple[str, list, int, int]:
    text = _run(["pdftotext", "-layout", "-f", str(page_no), "-l", str(page_no), str(path), "-"]).stdout.decode("utf-8", errors="ignore")
    bbox_html = _run(["pdftotext", "-bbox", "-f", str(page_no), "-l", str(page_no), str(path), "-"]).stdout.decode("utf-8", errors="ignore")
    m = re.search(r'<page width="([\d.]+)" height="([\d.]+)"', bbox_html)
    w, h = (int(float(m.group(1))), int(float(m.group(2)))) if m else (0, 0)
    words, line_keys = [], {}
    for wm in re.finditer(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>', bbox_html):
        x0, y0, x1, y1 = (float(wm.group(i)) for i in range(1, 5))
        key = round(y0 / 3)
        idx = line_keys.setdefault(key, len(line_keys))
        words.append({"text": html.unescape(wm.group(5)), "conf": None, "bbox": [int(x0), int(y0), int(x1 - x0), int(y1 - y0)], "line": idx})
    # 레이아웃 공백 정리 (열 간격은 단일 공백으로)
    text = "\n".join(re.sub(r"[ \t]{2,}", "  ", ln).rstrip() for ln in text.splitlines()).strip()
    return text, words, w, h


def _render_pdf_page(path: Path, page_no: int, dpi: int, out_prefix: Path) -> Path:
    _run(["pdftoppm", "-r", str(dpi), "-f", str(page_no), "-l", str(page_no), "-gray", "-png", "-singlefile", str(path), str(out_prefix)])
    return out_prefix.with_suffix(".png")


def save_view(img: Image.Image, dest: Path) -> None:
    """열람용 쪽 이미지 저장: 가로가 view_image_max_width 를 넘으면 비율 유지 축소 + PNG 최적화(OCR 은 원해상도로 이미 끝난 뒤).
    좌표 환산은 쪽 width/height 비율이라 축소해도 오버레이가 맞는다. 임시 파일에 쓴 뒤 rename — 쓰다 실패해도 기존 이미지 유지."""
    import os
    mx = get_settings().view_image_max_width
    if mx and img.width > mx:
        img = img.resize((mx, max(1, round(img.height * mx / img.width))), Image.LANCZOS)
    tmp = dest.with_name(dest.name + ".tmp")
    try:
        img.save(tmp, "PNG", optimize=True)
        os.replace(tmp, dest)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise


def process_page(path: Path, mime: str, page_no: int, workdir: Path) -> PageResult:
    s = get_settings()
    if mime == "application/pdf":
        text, words, w, h = _pdf_text_layer(path, page_no)
        compact = re.sub(r"\s", "", text)
        if len(compact) >= s.text_layer_min_chars:
            # 텍스트 레이어 사용: 뷰어용 이미지만 렌더링 (PDF pt 좌표와 비율 동일)
            view = _render_pdf_page(path, page_no, 100, workdir / f"view-{page_no}")
            return PageResult(text=text, words=words, text_source="TEXT_LAYER", engine="pdftotext", engine_version=poppler_version(),
                              confidence=None, width=w, height=h, view_image=view)
        import tempfile
        with tempfile.TemporaryDirectory() as td:   # OCR 용 고해상도 중간 이미지는 저장 볼륨에 남기지 않는다(운영 볼륨 가득 참, Owner 2026-12-09)
            img = Image.open(_render_pdf_page(path, page_no, s.ocr_dpi, Path(td) / f"raster-{page_no}"))
            img.load()
    else:
        img = Image.open(path)
        img.load()
    blank = is_blank_image(img)  # 전처리(자동 대비)가 잡음을 키우기 전의 원본 이미지로 판정
    proc, angle = preprocess(img)
    scale = s.ocr_upscale if proc.width < 2000 else 1.0  # 저해상도 스캔 확대 (정답셋 평가로 결정, DECISIONS 참조)
    if scale != 1.0:
        proc = proc.resize((int(proc.width * scale), int(proc.height * scale)), Image.LANCZOS)
    import tempfile
    proc_path = workdir / f"view-{page_no}.png"
    with tempfile.TemporaryDirectory() as td2:   # OCR 입력·tesseract 출력(.tsv/.txt)은 임시 폴더 — 볼륨에는 열람 이미지만 남긴다
        ocr_in = Path(td2) / f"ocr-{page_no}.png"
        proc.save(ocr_in, "PNG")
        text, words, conf = _tesseract_tsv(ocr_in)
    save_view(proc, proc_path)
    if blank and not text.strip():  # 인식된 글자가 없고 이미지도 실제로 비어 있음 → 오류가 아니라 '빈 페이지'
        return PageResult(text="", words=[], text_source="BLANK", engine=f"tesseract({s.ocr_langs},psm6)", engine_version=tesseract_version(),
                          confidence=None, width=proc.width, height=proc.height, rotation=angle, view_image=proc_path)
    return PageResult(text=text, words=words, text_source="OCR", engine=f"tesseract({s.ocr_langs},psm6)", engine_version=tesseract_version(),
                      confidence=conf, width=proc.width, height=proc.height, rotation=angle, view_image=proc_path)


# ------------------------------------------------------------------ 강화 OCR (SR 재분석 전용, Owner 2026-12-08)
# 업로드 기본 경로(process_page)는 바꾸지 않는다. 관리자 'OCR 재분석'에서만 사용:
#   고해상도 렌더링(ocr_reprocess_dpi) → 방향 판정(tesseract OSD) → 넓은 범위(±10°) 기울기 보정 →
#   전처리 2종(대비 보정 / 배경 평탄화+이진화) × psm(6, 4) 중 'SR 필드 라벨 인식 수 + 평균 신뢰도'가 가장 높은 결과 선택.
# 로컬 도구(poppler·tesseract·Pillow)만 사용 — 원본·텍스트를 외부로 보내지 않는다. 결정적(같은 입력 → 같은 결과).
ENHANCED_ENGINE = "tesseract-enhanced-1.0"


def _osd_rotation(img_path: Path) -> tuple[int, float]:
    """tesseract OSD: (시계 방향 회전 필요 각도 0/90/180/270, 방향 신뢰도). 판정 불가면 (0, 0)."""
    try:
        out = _run(["tesseract", str(img_path), "-", "--psm", "0", "-l", "osd"]).stdout.decode(errors="ignore")
    except OcrError:
        return 0, 0.0
    rot = re.search(r"Rotate:\s*(\d+)", out)
    conf = re.search(r"Orientation confidence:\s*([\d.]+)", out)
    return (int(rot.group(1)) if rot else 0), (float(conf.group(1)) if conf else 0.0)


def _deskew_wide(gray: Image.Image) -> float:
    """±10° 거친 탐색(1°) 후 ±1° 정밀 탐색(0.2°) — 기본 경로(±4°)보다 넓다."""
    small = gray.resize((max(1, gray.width // 4), max(1, gray.height // 4)))
    bw = small.point(lambda v: 255 if v < 140 else 0)

    def sharp(a: float) -> float:
        r = bw.rotate(a, resample=Image.BILINEAR, fillcolor=0)
        rows = list(r.resize((1, r.height), resample=Image.BOX).tobytes())
        return sum((rows[i] - rows[i - 1]) ** 2 for i in range(1, len(rows)))

    best = max(range(-10, 11), key=lambda a: (sharp(a), -abs(a)))
    fine = max((best + d / 10 for d in range(-10, 11, 2)), key=lambda a: (sharp(a), -abs(a)))
    return round(fine, 1)


def _otsu(gray: Image.Image) -> int:
    hist = gray.histogram()[:256]
    total = sum(hist)
    sum_all = sum(i * h for i, h in enumerate(hist))
    wb = sb = 0
    best_t, best_v = 128, -1.0
    for t in range(256):
        wb += hist[t]
        if wb == 0:
            continue
        wf = total - wb
        if wf == 0:
            break
        sb += t * hist[t]
        mb, mf = sb / wb, (sum_all - sb) / wf
        v = wb * wf * (mb - mf) ** 2
        if v > best_v:
            best_t, best_v = t, v
    return best_t


def flatten_binarize(gray: Image.Image) -> Image.Image:
    """배경 평탄화(조명 얼룩·저대비 제거) 후 Otsu 이진화. numpy 없이 Pillow 만 사용."""
    from PIL import ImageChops, ImageFilter

    k = max(1, min(gray.width, gray.height) // 60)
    small = gray.resize((max(1, gray.width // k), max(1, gray.height // k)), Image.BOX)
    bg = small.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(2)).resize(gray.size, Image.BILINEAR)
    flat = ImageOps.autocontrast(ImageOps.invert(ImageChops.subtract(bg, gray)), cutoff=1)
    t = _otsu(flat)
    return flat.point(lambda v: 255 if v > t else 0)


def score_text(text: str, words: list, conf: float | None) -> tuple:
    """SR 양식 기준 판독 품질: (필수 필드 수, 전체 필드 수, 평균 신뢰도). 값을 만들지 않고 라벨 인식 결과만 센다."""
    from ..validation.rules import DOC_REQUIRED
    from .extract import extract

    ex = extract([(1, text or "", words)])
    found = {k for k, v in ex.fields.items() if v.get("raw")}
    return (len(found & set(DOC_REQUIRED)), len(found), round(conf or 0.0, 2))


def process_page_enhanced(path: Path, mime: str, page_no: int, workdir: Path, *, heartbeat=None) -> PageResult:
    """강화 OCR 1쪽. 텍스트 레이어 PDF 는 기본 경로와 같다(OCR 불필요). heartbeat: 각 tesseract 실행 전 호출(업무 lease 연장)."""
    s = get_settings()
    beat = heartbeat or (lambda: None)
    if mime == "application/pdf":
        text, _, _, _ = _pdf_text_layer(path, page_no)
        if len(re.sub(r"\s", "", text)) >= s.text_layer_min_chars:
            return process_page(path, mime, page_no, workdir)
        import tempfile
        with tempfile.TemporaryDirectory() as td:   # 중간 이미지는 임시 폴더(볼륨 미사용)
            img = Image.open(_render_pdf_page(path, page_no, s.ocr_reprocess_dpi, Path(td) / f"rx-raster-{page_no}"))
            img.load()
    else:
        img = Image.open(path)
        img.load()
    gray = ImageOps.autocontrast(ImageOps.grayscale(img), cutoff=1)
    if gray.width < 2000:  # 저해상도 이미지 원본 확대(이미지는 렌더링 DPI 를 올릴 수 없음)
        f = 2400 / gray.width
        gray = gray.resize((int(gray.width * f), int(gray.height * f)), Image.LANCZOS)
    flat = flatten_binarize(gray)  # 방향·기울기 판정은 평탄화 이진 영상으로(저대비·조명 얼룩에서도 판정되도록)
    import tempfile
    scratch_td = tempfile.TemporaryDirectory()   # 강화 OCR 중간 산출물 전부 임시 폴더 — 예외가 나도 볼륨에 남지 않는다
    scratch = Path(scratch_td.name)
    probe = scratch / f"rx-osd-{page_no}.png"
    flat.save(probe, "PNG")
    beat()
    rot, rconf = _osd_rotation(probe)
    if rot and rconf >= s.ocr_osd_min_confidence:
        gray, flat = (im.rotate(-rot, expand=True, fillcolor=255) for im in (gray, flat))  # OSD 'Rotate' = 시계 방향 회전 필요 각도
    else:
        rot = 0
    angle = _deskew_wide(flat)
    if angle:
        gray = gray.rotate(angle, resample=Image.BICUBIC, fillcolor=255)
        flat = flatten_binarize(gray)
    variants = {"contrast": gray, "flat": flat}
    best = None
    for vname, vimg in variants.items():
        vpath = scratch / f"rx-{vname}-{page_no}.png"
        vimg.save(vpath, "PNG")
        for psm in (6, 4):
            beat()
            text, words, conf = _tesseract_tsv(vpath, psm=psm, base=scratch / f"rx-{vname}-{page_no}-psm{psm}")
            sc = score_text(text, words, conf)
            if best is None or sc > best[0]:
                best = (sc, vname, psm, text, words, conf)
    sc, vname, psm, text, words, conf = best
    view = workdir / f"view-{page_no}.png"
    save_view(variants[vname], view)
    scratch_td.cleanup()
    for f in workdir.glob(f"rx-*-{page_no}*"):  # 이전 버전이 남긴 중간 산출물 정리(최종 view 만 보존)
        f.unlink(missing_ok=True)
    return PageResult(text=text, words=words, text_source="OCR",
                      engine=f"{ENHANCED_ENGINE}({s.ocr_langs},{vname},psm{psm},{s.ocr_reprocess_dpi}dpi,rot{rot})",
                      engine_version=tesseract_version(), confidence=conf, width=gray.width, height=gray.height,
                      rotation=angle, view_image=view)
