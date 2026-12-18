"""운영 시작 시 migration 직전 백업(Owner 2026-12-18): 대기 migration 이 있으면 백업·복원 시험이 통과해야만 진행(0), 아니면 보류(1)."""
from scripts import pre_migration_backup as pm


def _patch(monkeypatch, tmp_path, cur, head, available=True, result=None):
    calls = []
    monkeypatch.setattr(pm, "revisions", lambda: (cur, head))
    monkeypatch.setattr(pm.backup, "available", lambda: available)
    monkeypatch.setattr(pm.backup, "backup_dir", lambda: tmp_path)

    def run(**kw):
        calls.append(kw)
        if result and result.get("ok"):
            (tmp_path / result["dump"]["file"]).write_bytes(b"PGDMP")
        return result or {"ok": False, "error": "x"}
    monkeypatch.setattr(pm.backup, "run", run)
    return calls


def test_no_pending_migration_skips_backup(monkeypatch, tmp_path):
    calls = _patch(monkeypatch, tmp_path, "0021", "0021")
    assert pm.main() == 0 and calls == []


def test_empty_database_proceeds_without_backup(monkeypatch, tmp_path):
    calls = _patch(monkeypatch, tmp_path, None, "0021")
    assert pm.main() == 0 and calls == []


def test_pending_migration_blocked_without_tools(monkeypatch, tmp_path):
    calls = _patch(monkeypatch, tmp_path, "0020", "0021", available=False)
    assert pm.main() == 1 and calls == []


def test_pending_migration_blocked_when_backup_or_restore_fails(monkeypatch, tmp_path):
    calls = _patch(monkeypatch, tmp_path, "0020", "0021", result={"ok": False, "error": "pg_dump 실패"})
    assert pm.main() == 1 and calls[0]["restore"] is True and "0020->0021" in calls[0]["reason"]


def test_pending_migration_proceeds_and_keeps_copy(monkeypatch, tmp_path):
    ok = {"ok": True, "dump": {"file": "db-20261218T000000Z.dump", "bytes": 5, "sha256": "ab" * 32, "tables": 85, "rows": 10}}
    _patch(monkeypatch, tmp_path, "0020", "0021", result=ok)
    assert pm.main() == 0
    kept = list((tmp_path / "premigration").glob("*.dump"))
    assert [k.name for k in kept] == ["0020-to-0021-db-20261218T000000Z.dump"]
