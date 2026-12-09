"""비공개 원본 파일 저장소 인터페이스.

- StorageBackend 계약: put_original / open_path / exists / derived_dir
- MVP: LocalStorage (로컬 볼륨, 해시 기반 경로, 읽기 전용 0440)
- 정식 배포: SupabaseStorage (private bucket + 짧은 만료 서명 URL) — 승인 후 구현, 현재 비활성
원본은 덮어쓰거나 삭제하지 않는다.
"""
import hashlib
import os
import stat
from pathlib import Path
from typing import Protocol

from ..config import get_settings
from .office import DOCX_MIME, HWP_MIME, OFFICE_MIMES  # noqa: F401 — OFFICE_MIMES 는 worker 가 storage 에서 가져다 쓴다

ALLOWED = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".xls": "application/vnd.ms-excel",
    ".docx": DOCX_MIME,      # 매뉴얼·지침서(MANUAL) 전용 — 텍스트 직접 추출(ingest/office.py)
    ".hwp": HWP_MIME,
}
MAGIC = {
    "application/pdf": [b"%PDF"],
    "image/png": [b"\x89PNG"],
    "image/jpeg": [b"\xff\xd8\xff"],
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": [b"PK\x03\x04"],
    "application/vnd.ms-excel": [b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"],
    DOCX_MIME: [b"PK\x03\x04"],
    HWP_MIME: [b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"],   # 내용 검증(FileHeader 서명)은 register_file 의 office.sniff
}
EXCEL_MIMES = {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/vnd.ms-excel"}


class StorageBackend(Protocol):
    name: str

    def put_original(self, key: str, data: bytes) -> None: ...
    def open_path(self, key: str) -> Path: ...
    def exists(self, key: str) -> bool: ...
    def derived_dir(self, document_id: str) -> Path: ...


class LocalStorage:
    name = "local"

    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root.resolve() not in p.parents:
            raise ValueError("invalid storage key")
        return p

    def put_original(self, key: str, data: bytes) -> None:
        path = self._resolve(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            return  # 같은 해시 원본은 덮어쓰지 않음
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, path)
        os.chmod(path, stat.S_IRUSR | stat.S_IRGRP)

    def open_path(self, key: str) -> Path:
        return self._resolve(key)

    def exists(self, key: str) -> bool:
        return self._resolve(key).exists()

    def derived_dir(self, document_id: str) -> Path:
        p = self.root / "derived" / document_id
        p.mkdir(parents=True, exist_ok=True)
        return p


class SupabaseStorage:
    """정식 배포용 (미구현·비활성). 회사 명의 프로젝트·리전·보안 승인 후 구현한다.
    put_original → private bucket 업로드, open_path → 로컬 캐시 다운로드, 열람은 짧은 만료 서명 URL."""

    name = "supabase"

    def __init__(self, *_, **__):
        raise RuntimeError("SupabaseStorage 는 배포 승인 후 구현 예정입니다 (STORAGE_BACKEND=local 사용)")


_backend: StorageBackend | None = None


def backend() -> StorageBackend:
    global _backend
    if _backend is None:
        s = get_settings()
        _backend = SupabaseStorage() if s.storage_backend == "supabase" else LocalStorage(s.storage_dir)
    return _backend


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def detect_mime(filename: str, data: bytes) -> str | None:
    mime = ALLOWED.get(Path(filename).suffix.lower())
    if not mime or not any(data.startswith(m) for m in MAGIC[mime]):
        return None
    return mime


def originals_key(sha: str, filename: str) -> str:
    return f"originals/{sha[:2]}/{sha}{Path(filename).suffix.lower()}"


def save_original(key: str, data: bytes) -> None:
    backend().put_original(key, data)


def original_path(key: str) -> Path:
    return backend().open_path(key)


def derived_dir(document_id: str) -> Path:
    return backend().derived_dir(document_id)
