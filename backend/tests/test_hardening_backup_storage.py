"""2026-12 점검 1·2번(백업·저장 공간) 수정 시험. 외부 서비스 없이 격리 PG·임시 폴더로 실제 동작을 확인한다."""
import errno
import os
import subprocess
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from PIL import Image
from sqlalchemy import select, text

from app import backup
from app.config import get_settings
from app.db import SessionLocal, engine
from app.ingest import ocr, storage
from app.models import AuditLog, Org

KST = ZoneInfo("Asia/Seoul")
needs_pg = pytest.mark.skipif(not backup.available(), reason="PostgreSQL 도구 없음")


# ---------------------------------------------------------------- 1. 백업
@needs_pg
def test_dump_writes_temp_then_renames_and_rotates_only_after_success(tmp_path, monkeypatch):
    monkeypatch.setattr(backup, "backup_dir", lambda: tmp_path)
    m1 = backup.dump(); time.sleep(1.1); m2 = backup.dump(); time.sleep(1.1); m3 = backup.dump()
    names = sorted(p.name for p in tmp_path.iterdir())
    assert not [n for n in names if n.endswith(".tmp")]                       # 임시 파일 없음
    assert [n for n in names if n.endswith(".dump")] == sorted([m2["file"], m3["file"]])   # 최근 KEEP(2)개만
    assert backup._sha256(tmp_path / m3["file"]) == m3["sha256"] and m3["list_ok"]
    assert isinstance(m3["fingerprint"]["hashes"]["customers"], str)           # 스트리밍 행 해시 합


@needs_pg
def test_failed_dump_keeps_previous_dumps_and_leaves_no_partial_file(tmp_path, monkeypatch):
    monkeypatch.setattr(backup, "backup_dir", lambda: tmp_path)
    good = backup.dump()
    real_run = subprocess.run

    def fake_run(cmd, *a, **kw):
        if str(cmd[0]).endswith("pg_dump"):
            Path(cmd[cmd.index("-f") + 1]).write_bytes(b"partial")       # 부분 파일을 쓰다가 실패
            return subprocess.CompletedProcess(cmd, 1, "", "pg_dump: error: No space left on device")
        return real_run(cmd, *a, **kw)

    monkeypatch.setattr(backup.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match="pg_dump 실패"):
        backup.dump()
    assert [p.name for p in tmp_path.iterdir() if p.suffix == ".dump"] == [good["file"]]   # 기존 덤프 유지
    assert not list(tmp_path.glob("*.tmp"))


def test_low_space_frees_oldest_but_never_the_newest(tmp_path, monkeypatch):
    monkeypatch.setattr(backup, "backup_dir", lambda: tmp_path)
    for n in ("db-20260101T000000Z", "db-20260102T000000Z"):
        (tmp_path / f"{n}.dump").write_bytes(b"x" * 10); (tmp_path / f"{n}.json").write_text("{}")
    monkeypatch.setattr(backup.shutil, "disk_usage", lambda p: type("D", (), {"free": 5, "total": 100, "used": 95})())
    with pytest.raises(backup.LowSpaceError, match="백업 공간 부족"):
        backup.ensure_space(1_000_000)
    assert [p.name for p in tmp_path.glob("*.dump")] == ["db-20260102T000000Z.dump"]   # 오래된 것만 지우고 최신 1개는 보존


def test_enough_space_deletes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(backup, "backup_dir", lambda: tmp_path)
    (tmp_path / "db-20260101T000000Z.dump").write_bytes(b"x")
    monkeypatch.setattr(backup.shutil, "disk_usage", lambda p: type("D", (), {"free": 10**12})())
    assert backup.ensure_space(1000)["freed"] == [] and len(list(tmp_path.glob("*.dump"))) == 1


def test_due_decision_retries_failed_days_but_not_successful_ones():
    now_kst = datetime(2026, 12, 11, 10, 0, tzinfo=KST)
    now = now_kst.astimezone(timezone.utc)
    d = backup.due_decision
    assert d(None, None, now_kst, now) is True                                                  # 기록 없음
    assert d(now - timedelta(hours=3), False, now_kst, now) is True                             # 실패 후 3시간 → 재시도
    assert d(now - timedelta(minutes=10), False, now_kst, now) is False                         # 방금 실패 → 대기
    assert d(now - timedelta(hours=1), True, now_kst, now) is False                             # 오늘 성공
    assert d(now - timedelta(days=1), True, now_kst, now) is True                               # 어제 성공
    assert d(None, None, datetime(2026, 12, 11, 2, 0, tzinfo=KST), now) is False                # KST 03시 이전


def _audit_backup(ok: bool, error: str | None = None, created=None) -> int:
    with SessionLocal() as db:
        org = db.scalar(select(Org.org_id).order_by(Org.created_at).limit(1))
        a = AuditLog(org_id=org, action="backup.check", target_type="backup", detail={"ok": ok, **({"error": error} if error else {}), "hardening": True},
                     created_at=created or datetime.now(timezone.utc))
        db.add(a); db.commit()
        return a.audit_id


def test_alert_levels_follow_latest_result():
    ids = []
    try:
        ids.append(_audit_backup(True))
        with SessionLocal() as db:
            assert backup.alert(db) is None
        ids.append(_audit_backup(False, "백업 공간 부족"))
        with SessionLocal() as db:
            a = backup.alert(db)
            assert a["level"] == "CRIT" and a["code"] == "BACKUP_FAILED" and "백업 공간 부족" in a["message"] and a["last_ok_at"]
            assert backup.summary(db)["alert"]["code"] == "BACKUP_FAILED"                # Hermes·관리자 요약에도 실림
    finally:
        with SessionLocal() as db:
            db.execute(text("delete from audit_logs where audit_id = any(:i)"), {"i": ids}); db.commit()


def test_fingerprint_is_streaming_row_hash_and_detects_a_changed_row():
    with engine.connect() as c:
        fp1, fp2 = backup._fingerprint(c), backup._fingerprint(c)
        assert fp1 == fp2 and set(fp1["hashes"]) <= set(backup.KEY_TABLES) and fp1["counts"]["customers"] > 0
        c.execute(text("update customers set canonical_name = canonical_name || 'x' where customer_id = (select customer_id from customers limit 1)"))
        assert backup._fingerprint(c)["hashes"]["customers"] != fp1["hashes"]["customers"]
        assert backup._fingerprint(c)["counts"] == fp1["counts"]
        c.rollback()


# ---------------------------------------------------------------- 2. 저장 공간
def _du(free_mb, total_mb=500):
    used = total_mb - free_mb
    return lambda p: type("D", (), {"free": free_mb * 10**6, "total": total_mb * 10**6, "used": used * 10**6})()


def test_put_original_refuses_when_reserve_would_be_violated(tmp_path, monkeypatch):
    st = storage.LocalStorage(tmp_path)
    monkeypatch.setattr(storage.shutil, "disk_usage", _du(free_mb=50))      # 예비(기본 100MB) 미만
    with pytest.raises(storage.StorageFullError, match="No space left"):
        st.put_original("originals/ab/abc.pdf", b"%PDF-1.4 x")
    assert not list(tmp_path.rglob("*.pdf")) and not list(tmp_path.rglob("*.tmp"))


def test_put_original_removes_partial_tmp_on_write_failure(tmp_path, monkeypatch):
    st = storage.LocalStorage(tmp_path)
    monkeypatch.setattr(storage.shutil, "disk_usage", _du(free_mb=400))
    real = Path.write_bytes

    def boom(self, data):
        real(self, data[:3]); raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(Path, "write_bytes", boom)
    with pytest.raises(storage.StorageFullError):
        st.put_original("originals/ab/abd.pdf", b"%PDF-1.4 body")
    monkeypatch.undo()
    assert not list(tmp_path.rglob("*.tmp")) and not (tmp_path / "originals/ab/abd.pdf").exists()


def test_upload_returns_507_not_500_and_registers_nothing_when_storage_full(admin, monkeypatch):
    body = b"%PDF-1.4\n% hardening " + uuid.uuid4().bytes
    monkeypatch.setattr(storage.shutil, "disk_usage", _du(free_mb=10))
    r = admin.post("/api/imports", files={"files": ("full.pdf", body, "application/pdf")},
                   data={"batch_name": "공간부족", "data_type": "SERVICE_REPORT", "attested": "true"})
    assert r.status_code == 507 and r.json()["detail"]["code"] == "STORAGE_FULL"
    with SessionLocal() as db:
        assert db.scalar(text("select count(*) from documents where sha256 = :h"), {"h": storage.sha256_bytes(body)}) == 0


def test_usage_levels_warn_and_crit(tmp_path, monkeypatch):
    monkeypatch.setattr(storage.shutil, "disk_usage", _du(free_mb=200))     # 60%
    assert storage.usage(tmp_path)["level"] == "OK"
    monkeypatch.setattr(storage.shutil, "disk_usage", _du(free_mb=75))      # 85%
    assert storage.usage(tmp_path)["level"] == "WARN"
    monkeypatch.setattr(storage.shutil, "disk_usage", _du(free_mb=20))      # 96%
    u = storage.usage(tmp_path)
    assert u["level"] == "CRIT" and u["used_percent"] == 96.0


def test_monitor_storage_endpoint_is_admin_only(admin, staff_a):
    r = admin.get("/api/monitor/storage")
    assert r.status_code == 200 and r.json()["storage"]["level"] in ("OK", "WARN", "CRIT") and "backup_alert" in r.json()
    assert staff_a.get("/api/monitor/storage").status_code == 403


def test_save_view_downsizes_keeps_aspect_and_leaves_no_tmp(tmp_path, monkeypatch):
    img = Image.effect_noise((3000, 4000), 40).convert("L")
    full = tmp_path / "full.png"; img.save(full, "PNG")
    out = tmp_path / "view-1.png"
    ocr.save_view(img, out)
    w, h = Image.open(out).size
    mx = get_settings().view_image_max_width
    assert w == mx and abs(h / w - 4000 / 3000) < 0.01
    assert out.stat().st_size < full.stat().st_size * 0.5            # 가로 축소로 용량이 절반 미만
    assert not list(tmp_path.glob("*.tmp"))
    small = Image.new("L", (800, 1000), 255); ocr.save_view(small, tmp_path / "view-2.png")
    assert Image.open(tmp_path / "view-2.png").size == (800, 1000)   # 작은 이미지는 그대로


def test_cleanup_stale_removes_only_old_leftovers(tmp_path):
    def touch(rel, age_min):
        p = tmp_path / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b"x" * 100)
        t = time.time() - age_min * 60; os.utime(p, (t, t)); return p
    old = [touch("originals/ab/abc.pdf.tmp", 120), touch("derived/d1/rx-osd-1.png", 120), touch("derived/d1/rx-flat-1-psm6.tsv", 120),
           touch("derived/d1/view-1.tsv", 120), touch("derived/d1/view-1.txt", 120)]
    keep = [touch("originals/ab/abc.pdf", 9999), touch("derived/d1/view-1.png", 9999), touch("derived/d1/rx-osd-2.png", 1),
            touch("derived/d1/reprocess/prev-view-1-run.png", 9999), touch("_backups/db-1.dump", 9999), touch("signed_reports/s.pdf", 9999)]
    res = storage.cleanup_stale(tmp_path)
    assert res["removed"] == len(old) and res["freed_bytes"] == 100 * len(old)
    assert not any(p.exists() for p in old) and all(p.exists() for p in keep)


@pytest.mark.skipif(subprocess.run(["which", "tesseract"], capture_output=True).returncode != 0, reason="tesseract 없음")
def test_ocr_page_leaves_only_the_view_image_on_the_volume(tmp_path):
    img = Image.new("L", (2480, 3508), 255)
    from PIL import ImageDraw
    ImageDraw.Draw(img).text((200, 200), "SERVICE REPORT 2026 HARDENING TEST LINE", fill=0)
    src = tmp_path / "in.png"; img.save(src)
    wd = tmp_path / "derived"; wd.mkdir()
    r = ocr.process_page(src, "image/png", 1, wd)
    assert sorted(p.name for p in wd.iterdir()) == ["view-1.png"]            # .tsv/.txt/rx-* 없음
    assert Image.open(wd / "view-1.png").width <= get_settings().view_image_max_width and r.width == 2480
