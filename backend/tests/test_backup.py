"""P1-T7 논리 백업·분리 복원 시험(Owner 2026-12-03 결정 6). 격리 QA DB, PostgreSQL 18 도구 필요(없으면 건너뜀).
운영 DB 와 분리된 임시 클러스터에 복원 → 스냅샷 지문 대조 → 원본 파일·참조 검사. 결과는 구조화 요약만."""
import json

import pytest
from sqlalchemy import text

from app import backup
from app.db import SessionLocal
from app.ingest import storage

pytestmark = pytest.mark.skipif(not backup.available(), reason="PostgreSQL 18 도구 없음")


def test_dump_restore_check_matches_snapshot_and_checks_references():
    r = backup.run(restore=True, reason="test")
    d, rc = r["dump"], r["restore"]
    f = backup.backup_dir() / d["file"]
    assert f.exists() and backup._sha256(f) == d["sha256"] and d["list_ok"] and d["toc_entries"] > 0
    assert rc["revision_match"] and rc["tables"][0] == rc["tables"][1] and rc["rows"][0] == rc["rows"][1]
    assert rc["count_mismatch"] == [] and rc["hash_mismatch"] == []
    refs = rc["references"]
    with SessionLocal() as db:   # 원본 파일 존재 검사 결과가 실제 상태와 같다(QA 의 합성 문서는 파일 없이 만든 것이 있음)
        rows = db.execute(text("select storage_key from documents where storage_key is not null")).all()
    missing = sum(1 for (k,) in rows if not storage.original_path(k).exists())
    assert refs["documents_checked"] == len(rows) and refs["original_files_missing"] == missing
    assert r["ok"] is (missing == 0 and all(v == 0 for k, v in refs.items() if k not in ("documents_checked", "original_files_missing")))
    assert len(list(backup.backup_dir().glob("db-*.dump"))) <= backup.KEEP


def test_summary_is_structured_only_and_daily_due_logic():
    with SessionLocal() as db:
        s = backup.summary(db)
        assert s and set(s["dump"]) == {"bytes", "sha256", "revision", "rows", "list_ok"} and "last_restore" in s
        assert not backup.due(db) or s["last_at"][:10] != __import__("datetime").datetime.now().strftime("%Y-%m-%d")
    blob = json.dumps(s, ensure_ascii=False)
    assert "canonical_name" not in blob and "content" not in blob


def test_second_concurrent_run_is_skipped():
    assert backup._run_lock.acquire(blocking=False)
    try:
        assert backup.run(restore=False)["status"] == "SKIPPED"
    finally:
        backup._run_lock.release()
