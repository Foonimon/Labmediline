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


def _tesseract_tsv(img_path: Path) -> tuple[str, list, float | None]:
    s = get_settings()
    base = img_path.with_suffix("")
    _run(["tesseract", str(img_path), str(base), "-l", s.ocr_langs, "--psm", "6", "txt", "tsv"])  # 1회 인식으로 텍스트(띄어쓰기 보존)+좌표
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
        raster = _render_pdf_page(path, page_no, s.ocr_dpi, workdir / f"raster-{page_no}")
        img = Image.open(raster)
    else:
        img = Image.open(path)
        img.load()
    blank = is_blank_image(img)  # 전처리(자동 대비)가 잡음을 키우기 전의 원본 이미지로 판정
    proc, angle = preprocess(img)
    scale = s.ocr_upscale if proc.width < 2000 else 1.0  # 저해상도 스캔 확대 (정답셋 평가로 결정, DECISIONS 참조)
    if scale != 1.0:
        proc = proc.resize((int(proc.width * scale), int(proc.height * scale)), Image.LANCZOS)
    proc_path = workdir / f"view-{page_no}.png"
    proc.save(proc_path, "PNG")
    text, words, conf = _tesseract_tsv(proc_path)
    if blank and not text.strip():  # 인식된 글자가 없고 이미지도 실제로 비어 있음 → 오류가 아니라 '빈 페이지'
        return PageResult(text="", words=[], text_source="BLANK", engine=f"tesseract({s.ocr_langs},psm6)", engine_version=tesseract_version(),
                          confidence=None, width=proc.width, height=proc.height, rotation=angle, view_image=proc_path)
    return PageResult(text=text, words=words, text_source="OCR", engine=f"tesseract({s.ocr_langs},psm6)", engine_version=tesseract_version(),
                      confidence=conf, width=proc.width, height=proc.height, rotation=angle, view_image=proc_path)
