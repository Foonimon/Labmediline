"""Hermes 중앙 채팅 사진(Owner 2026-12-14): Owner ↔ Hermes 사진 주고받기.

- Owner 가 올린 사진: 서버 storage/hermes_chat/{id}.jpg 에 보관(긴 변 2000px JPEG 로 줄임, EXIF 제거). Owner 만 열람.
  지시를 보낼 때 Hermes 에 이미지로 함께 보낸다(비전).
- Hermes 가 보여 주는 사진: 원본 문서 쪽 이미지(이미 있는 열람 이미지)를 지시 응답에 첨부(show_to_owner) — 새 파일을 만들지 않는다.
"""
import base64
import io
import re
import uuid
from pathlib import Path

from .config import get_settings

MAX_BYTES = 15 * 1024 * 1024
MAX_SIDE = 2000
ID_RE = re.compile(r"^[0-9a-f]{32}$")


class MediaError(ValueError):
    pass


def _dir() -> Path:
    d = Path(get_settings().storage_dir) / "hermes_chat"
    d.mkdir(parents=True, exist_ok=True)
    return d


def path(image_id: str) -> Path:
    if not ID_RE.match(image_id or ""):
        raise MediaError("사진 번호 형식 오류")
    p = _dir() / f"{image_id}.jpg"
    if not p.exists():
        raise MediaError("사진 없음")
    return p


def save(data: bytes) -> str:
    from PIL import Image, ImageOps
    if not data or len(data) > MAX_BYTES:
        raise MediaError("사진은 15MB 이하만 올릴 수 있습니다")
    try:
        im = Image.open(io.BytesIO(data))
        im = ImageOps.exif_transpose(im)   # 휴대폰 사진 회전 반영
        im = im.convert("RGB")
    except Exception:
        raise MediaError("이미지 파일이 아닙니다(JPG·PNG·WEBP 등)")
    im.thumbnail((MAX_SIDE, MAX_SIDE))
    image_id = uuid.uuid4().hex
    tmp = _dir() / f"{image_id}.tmp"
    im.save(tmp, "JPEG", quality=85)   # 저장 시 EXIF(위치 등) 미포함
    tmp.rename(_dir() / f"{image_id}.jpg")
    return image_id


def data_url(image_id: str) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(path(image_id).read_bytes()).decode()
