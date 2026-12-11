"""비공개 원본 파일 저장소 인터페이스.

- StorageBackend 계약: put_original / open_path / exists / derived_dir
- MVP: LocalStorage (로컬 볼륨, 해시 기반 경로, 읽기 전용 0440)
- 정식 배포: SupabaseStorage (private bucket + 짧은 만료 서명 URL) — 승인 후 구현, 현재 비활성
원본은 덮어쓰거나 삭제하지 않는다.
"""
import errno
import hashlib
import os
import shutil
import stat
import time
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


class StorageFullError(OSError):
    """저장 공간 부족. 메시지에 'No space left' 를 유지한다(실패 문서 재시도 필터가 이 문구로 공간 부족 실패를 가른다)."""

    def __init__(self, detail: str = ""):
        super().__init__(errno.ENOSPC, f"No space left on device (STORAGE_FULL){': ' + detail if detail else ''}")


def ensure_free(root: Path, need_bytes: int) -> None:
    """need_bytes 를 쓴 뒤에도 storage_min_free_mb 가 남는지 확인. 부족하면 StorageFullError."""
    free = shutil.disk_usage(root).free
    reserve = get_settings().storage_min_free_mb * 1_000_000
    if free - need_bytes < reserve:
        raise StorageFullError(f"여유 {free // 1_000_000}MB, 필요 {need_bytes // 1_000_000}MB + 예비 {reserve // 1_000_000}MB")


def usage(root: Path) -> dict:
    """저장 볼륨 사용률과 경고 단계(OK/WARN/CRIT)."""
    s = get_settings()
    du = shutil.disk_usage(root)
    pct = round(du.used * 100 / du.total, 1) if du.total else 0.0
    level = "CRIT" if pct >= s.storage_crit_percent else "WARN" if pct >= s.storage_warn_percent else "OK"
    return {"total_mb": round(du.total / 1e6, 1), "used_mb": round(du.used / 1e6, 1), "free_mb": round(du.free / 1e6, 1), "used_percent": pct,
            "level": level, "min_free_mb": s.storage_min_free_mb}


def cleanup_stale(root: Path, older_than_minutes: int | None = None) -> dict:
    """실패한 쓰기가 남긴 임시 파일 정리: originals 의 *.tmp, derived 의 rx-* 중간 산출물·tesseract 부산물(view-*.tsv/.txt)(오래된 것만). 원본·열람 이미지는 건드리지 않는다."""
    limit = time.time() - 60 * (get_settings().stale_tmp_minutes if older_than_minutes is None else older_than_minutes)
    removed = freed = 0
    for sub, match in (("originals", lambda n: n.endswith(".tmp")), ("derived", lambda n: n.startswith("rx-") or (n.startswith("view-") and n.endswith((".tsv", ".txt", ".tmp"))))):
        base = Path(root) / sub
        if not base.exists():
            continue
        for dp, _, fs in os.walk(base):
            for f in fs:
                fp = Path(dp) / f
                try:
                    st = fp.stat()
                    if match(f) and st.st_mtime < limit:
                        fp.unlink()
                        removed += 1
                        freed += st.st_size
                except OSError:
                    pass
    return {"removed": removed, "freed_bytes": freed}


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
        ensure_free(self.root, len(data))
        tmp = path.with_suffix(path.suffix + ".tmp")
        try:
            tmp.write_bytes(data)
            os.replace(tmp, path)
        except OSError as e:
            tmp.unlink(missing_ok=True)   # 부분 파일을 남기지 않는다
            if e.errno == errno.ENOSPC:
                raise StorageFullError("쓰는 중 공간 소진") from e
            raise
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
