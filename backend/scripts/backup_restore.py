"""백업·복원 검증 (로컬). 운영 DB 를 변경하지 않는다.

  python -m scripts.backup_restore backup            # backups/<UTC시각>/ 에 db.dump + originals.tar + manifest.json
  python -m scripts.backup_restore verify <dir>      # 임시 DB(labmediline_restore_check)에 복원 → 행 수·원본 해시 대사 → 임시 DB 삭제

PostgreSQL 은 docker compose 의 db 컨테이너에서 pg_dump/pg_restore 를 실행한다(클라이언트 버전 일치).
"""
import hashlib
import json
import subprocess
import sys
import tarfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, inspect, text

from app.config import REPO_DIR, get_settings

BACKUPS = REPO_DIR / "backups"
CHECK_DB = "labmediline_restore_check"


def _compose(*args, inp: bytes | None = None, capture=True) -> bytes:
    s = get_settings()
    cmd = ["docker", "compose", "exec", "-T", "-e", f"PGPASSWORD={s.postgres_password}", "db", *args]
    return subprocess.run(cmd, cwd=REPO_DIR, input=inp, capture_output=capture, check=True).stdout


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _counts(url: str) -> dict:
    eng = create_engine(url)
    with eng.connect() as c:
        tables = [t for t in inspect(c).get_table_names() if t != "alembic_version"]
        out = {t: c.execute(text(f'select count(*) from "{t}"')).scalar() for t in sorted(tables)}
        out["__alembic__"] = c.execute(text("select version_num from alembic_version")).scalar()
    eng.dispose()
    return out


def backup() -> Path:
    s = get_settings()
    d = BACKUPS / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    d.mkdir(parents=True)
    dump = _compose("pg_dump", "-U", s.postgres_user, "-d", s.postgres_db, "-Fc")
    (d / "db.dump").write_bytes(dump)
    store = s.storage_dir
    files = sorted(p for p in (store / "originals").rglob("*") if p.is_file())
    manifest = {"created_at": datetime.now(timezone.utc).isoformat(), "db_counts": _counts(s.db_url()),
                "originals": {str(p.relative_to(store)): _sha(p) for p in files}, "db_dump_sha256": hashlib.sha256(dump).hexdigest()}
    with tarfile.open(d / "originals.tar", "w") as tar:
        for p in files:
            tar.add(p, arcname=str(p.relative_to(store)))
    (d / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[backup] {d} · DB {len(dump):,} bytes · 원본 {len(files)}개")
    return d


def verify(d: Path) -> dict:
    s = get_settings()
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    dump = (d / "db.dump").read_bytes()
    assert hashlib.sha256(dump).hexdigest() == m["db_dump_sha256"], "덤프 파일 해시 불일치"
    _compose("psql", "-U", s.postgres_user, "-d", "postgres", "-c", f'DROP DATABASE IF EXISTS "{CHECK_DB}"')
    _compose("psql", "-U", s.postgres_user, "-d", "postgres", "-c", f'CREATE DATABASE "{CHECK_DB}"')
    try:
        _compose("pg_restore", "-U", s.postgres_user, "-d", CHECK_DB, "--no-owner", inp=dump)
        url = s.db_url().rsplit("/", 1)[0] + f"/{CHECK_DB}"
        restored = _counts(url)
        diff = {k: (v, restored.get(k)) for k, v in m["db_counts"].items() if restored.get(k) != v}
        # 원본 파일: tar 에서 꺼낸 내용 해시 = manifest
        bad = []
        with tarfile.open(d / "originals.tar") as tar:
            for mem in tar.getmembers():
                h = hashlib.sha256(tar.extractfile(mem).read()).hexdigest()
                if m["originals"].get(mem.name) != h:
                    bad.append(mem.name)
            missing = set(m["originals"]) - {x.name for x in tar.getmembers()}
        # 복원 DB 의 documents.sha256 ↔ 원본 manifest 대사
        eng = create_engine(url)
        with eng.connect() as c:
            doc_shas = {r[0] for r in c.execute(text("select sha256 from documents"))}
        eng.dispose()
        manifest_shas = {Path(k).stem for k in m["originals"]}
        orphan_docs = doc_shas - manifest_shas
        result = {"tables": len(restored) - 1, "rows": sum(v for k, v in restored.items() if k != "__alembic__"), "count_diff": diff,
                  "originals": len(m["originals"]), "hash_mismatch": bad, "missing_files": sorted(missing), "documents_without_original": len(orphan_docs),
                  "alembic": restored["__alembic__"], "status": "PASS" if not (diff or bad or missing or orphan_docs) else "FAIL"}
    finally:
        _compose("psql", "-U", s.postgres_user, "-d", "postgres", "-c", f'DROP DATABASE IF EXISTS "{CHECK_DB}"')
    print(f"[verify] {json.dumps(result, ensure_ascii=False)}")
    return result


if __name__ == "__main__":
    if sys.argv[1:2] == ["backup"]:
        backup()
    elif sys.argv[1:2] == ["verify"]:
        r = verify(Path(sys.argv[2]))
        sys.exit(0 if r["status"] == "PASS" else 1)
    elif sys.argv[1:2] == ["roundtrip"]:
        r = verify(backup())
        sys.exit(0 if r["status"] == "PASS" else 1)
    else:
        print(__doc__)
