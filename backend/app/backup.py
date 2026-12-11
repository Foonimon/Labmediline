"""운영 DB 논리 백업·검증 (P1-T7 / Owner 2026-12-03 결정 6).

- 매일: PostgreSQL 18 pg_dump(-Fc)를 운영 DB 의 한 시점 스냅샷(pg_export_snapshot)으로 만든다. 같은 스냅샷에서 revision·테이블별 행 수·핵심 표
  내용 해시를 함께 기록하고, 파일 sha256 과 pg_restore --list 로 덤프가 읽히는지 확인한다.
- 전체 복원 시험: 최초 1회, 이후 7일마다, 그리고 관리자 수동 실행(중요 변경 전). 운영 DB 와 분리된 임시 PostgreSQL 18 클러스터를
  이 컨테이너 안(임시 폴더)에 잠깐 띄워 복원 → 스냅샷 기록과 대조 → 원본 파일 참조(문서 sha256·파일 존재)와 정본↔문서 참조 검사 → 클러스터 삭제.
  상시 가동 서버를 추가하지 않는다.
- 결과는 audit_logs(action backup.check)에 구조화 요약(건수·해시 일치 여부·시간)만 남긴다. 업무 원문은 결과에 없다. Hermes 는 이 요약만 본다.
- 덤프 파일은 원본 저장소 볼륨의 _backups 폴더에 최근 KEEP 개만 둔다(Raw 정책: 백업 보관 ≤ 3개월).
"""
import hashlib
import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url

from .config import get_settings

log = logging.getLogger("backup")
KEY_TABLES = ("customers", "devices", "service_reports", "record_candidates", "extracted_fields", "documents", "qc_results", "cal_events",
              "work_activities", "master_change_requests")
KEEP = 2
RETRY_AFTER = timedelta(hours=2)   # 실패한 날은 이 간격으로 재시도(성공하면 그날은 끝)
LOW_SPACE_FACTOR = 1.5           # 덤프 예상 크기 대비 필요한 여유 배수
RESTORE_EVERY = timedelta(days=7)
_run_lock = threading.Lock()


def pg_bin(name: str) -> str:
    return str(Path(get_settings().pg_bin_dir) / name)


def available() -> bool:
    s = get_settings()
    return s.database_url.startswith("postgresql") and all(Path(pg_bin(n)).exists() for n in ("pg_dump", "pg_restore", "initdb", "pg_ctl"))


def _libpq_env(url: str) -> dict:
    u = make_url(url)
    env = dict(os.environ)
    env.update({"PGHOST": u.host or "localhost", "PGPORT": str(u.port or 5432), "PGUSER": u.username or "", "PGDATABASE": u.database or ""})
    if u.password:
        env["PGPASSWORD"] = u.password
    return env


def _fingerprint(conn) -> dict:
    """테이블별 행 수 + 핵심 표 내용 지문. 지문은 행 해시의 합(순서 무관·상수 메모리) — 표 전체를 한 문자열로 모으지 않는다."""
    tables = [r[0] for r in conn.execute(text("select table_name from information_schema.tables where table_schema='public' and table_type='BASE TABLE' order by 1"))]
    counts, hashes = {}, {}
    for t in tables:
        if t in KEY_TABLES:  # 행 수와 지문을 한 번의 스캔으로
            n, h = conn.execute(text(f'select count(*), coalesce(sum(hashtextextended(x::text, 0)::numeric), 0)::text from "{t}" x')).one()
            counts[t], hashes[t] = n, h
        else:
            counts[t] = conn.execute(text(f'select count(*) from "{t}"')).scalar()
    rev = conn.execute(text("select string_agg(version_num, ',') from alembic_version")).scalar()
    return {"revision": rev, "tables": len(tables), "rows": sum(counts.values()), "counts": counts, "hashes": hashes}


def backup_dir() -> Path:
    d = Path(get_settings().storage_dir) / "_backups"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class LowSpaceError(RuntimeError):
    """덤프를 쓸 여유 공간이 없다 — 쓰지 않고 실패로 기록한다(가득 찬 볼륨에 부분 파일을 만들지 않음)."""


def _dumps() -> list[Path]:
    return sorted(backup_dir().glob("db-*.dump"))


def _drop(p: Path) -> None:
    p.unlink(missing_ok=True)
    p.with_suffix(".json").unlink(missing_ok=True)


def _expected_dump_bytes(conn) -> int:
    """다음 덤프 예상 크기: 직전 덤프 크기, 없으면 DB 크기의 1/3(압축 덤프는 보통 이보다 작다)."""
    prev = [p.stat().st_size for p in _dumps()[-1:]]
    if prev:
        return prev[0]
    return int(conn.execute(text("select pg_database_size(current_database())")).scalar() / 3)


def ensure_space(expected: int) -> dict:
    """쓰기 전 여유 공간 확인. 부족하면 가장 오래된 덤프부터 지워 확보하되 최신 1개는 항상 남긴다. 그래도 부족하면 LowSpaceError."""
    need = int(expected * LOW_SPACE_FACTOR)
    freed = []
    while shutil.disk_usage(backup_dir()).free < need and len(_dumps()) > 1:
        old = _dumps()[0]
        freed.append(old.name)
        _drop(old)
    free = shutil.disk_usage(backup_dir()).free
    if free < need:
        raise LowSpaceError(f"백업 공간 부족: 필요 약 {need // 1_000_000}MB, 여유 {free // 1_000_000}MB — 저장 볼륨을 늘리거나 정리해야 합니다")
    return {"need_bytes": need, "free_bytes": free, "freed": freed}


def dump() -> dict:
    """스냅샷 기준 덤프 + 같은 스냅샷의 지문. 임시 파일에 쓰고 검증한 뒤 rename — 도중 실패해도 기존 덤프는 그대로.
    반환: 덤프 경로·sha256·크기·지문."""
    s = get_settings()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = backup_dir() / f"db-{stamp}.dump"
    tmp = out.with_name(out.name + ".tmp")
    for stale in backup_dir().glob("db-*.dump.tmp"):  # 이전 실행이 남긴 임시 파일
        stale.unlink(missing_ok=True)
    eng = create_engine(s.database_url)
    t0 = time.time()
    try:
        with eng.connect().execution_options(isolation_level="REPEATABLE READ") as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            space = ensure_space(_expected_dump_bytes(conn))
            snap = conn.execute(text("select pg_export_snapshot()")).scalar()
            fp = _fingerprint(conn)
            r = subprocess.run([pg_bin("pg_dump"), "-Fc", "--no-owner", "--no-privileges", f"--snapshot={snap}", "-f", str(tmp)],
                               env=_libpq_env(s.database_url), capture_output=True, text=True, timeout=1800)
            conn.rollback()
    finally:
        eng.dispose()
    if r.returncode:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("pg_dump 실패: " + r.stderr.strip()[-300:])
    lst = subprocess.run([pg_bin("pg_restore"), "--list", str(tmp)], capture_output=True, text=True, timeout=300)
    if lst.returncode:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("pg_restore --list 실패: 덤프를 읽을 수 없음 — 이전 덤프 유지")
    sha = _sha256(tmp)
    size = tmp.stat().st_size
    os.replace(tmp, out)   # 검증된 파일만 정식 이름으로
    man = {"file": out.name, "sha256": sha, "bytes": size, "dump_sec": round(time.time() - t0, 1), "list_ok": True, "space": space,
           "toc_entries": len([ln for ln in lst.stdout.splitlines() if ln and not ln.startswith(";")]), "fingerprint": fp}
    (out.with_suffix(".json")).write_text(json.dumps(man, ensure_ascii=False))
    for old in _dumps()[:-KEEP]:  # 최근 KEEP 개만 보관(새 덤프가 확정된 뒤에만 회전)
        _drop(old)
    return man


def _as_postgres(cmd: list[str], **kw):
    """initdb/pg_ctl 은 root 로 실행할 수 없다 → 컨테이너가 root 면 postgres 사용자로."""
    if os.geteuid() == 0:
        cmd = ["runuser", "-u", "postgres", "--"] + cmd
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def _references(conn) -> dict:
    """복원 DB 에서 정본↔원본 참조 검사 + 원본 파일 존재·sha256 대조(파일은 볼륨의 실제 원본, 읽기만)."""
    from .ingest import storage
    orphan = {
        "service_reports_missing_document": "select count(*) from service_reports sr where sr.source_document_id is not null and not exists (select 1 from documents d where d.document_id = sr.source_document_id)",
        "candidates_missing_document": "select count(*) from record_candidates c where c.document_id is not null and not exists (select 1 from documents d where d.document_id = c.document_id)",
        "pages_missing_document": "select count(*) from pages p where not exists (select 1 from documents d where d.document_id = p.document_id)",
        "reports_missing_candidate": "select count(*) from service_reports sr where sr.candidate_id is not null and not exists (select 1 from record_candidates c where c.candidate_id = sr.candidate_id)",
    }
    out = {k: conn.execute(text(q)).scalar() for k, q in orphan.items()}
    missing = mismatched = checked = 0
    for key, sha in conn.execute(text("select storage_key, sha256 from documents where storage_key is not null")):
        p = storage.original_path(key)
        checked += 1
        if not p.exists():
            missing += 1
        elif _sha256(p) != sha:
            mismatched += 1
    out.update({"documents_checked": checked, "original_files_missing": missing, "original_files_hash_mismatch": mismatched})
    return out


def restore_check(man: dict) -> dict:
    """임시 PostgreSQL 18 클러스터(이 컨테이너 임시 폴더)에 복원해 덤프 시점 지문과 대조. 끝나면 클러스터 삭제."""
    dumpfile = backup_dir() / man["file"]
    work = Path(tempfile.mkdtemp(prefix="lml-restore-"))
    data, sock = work / "data", work / "sock"
    sock.mkdir()
    if os.geteuid() == 0:
        shutil.chown(work, "postgres"); shutil.chown(sock, "postgres")
        os.chmod(dumpfile, 0o644)
    t0 = time.time()
    try:
        r = _as_postgres([pg_bin("initdb"), "-D", str(data), "-U", "postgres", "--auth=trust", "-E", "UTF8", "--no-instructions"], timeout=300)
        if r.returncode:
            raise RuntimeError("initdb 실패: " + r.stderr[-300:])
        r = _as_postgres([pg_bin("pg_ctl"), "-D", str(data), "-w", "-l", str(work / "pg.log"), "-o",
                          f"-c listen_addresses='' -c unix_socket_directories={sock} -c port=5439 -c fsync=off", "start"], timeout=120)
        if r.returncode:
            raise RuntimeError("임시 PostgreSQL 시작 실패: " + r.stderr[-300:])
        url = f"postgresql+psycopg://postgres@/restore_check?host={sock}&port=5439"
        env = dict(os.environ, PGHOST=str(sock), PGPORT="5439", PGUSER="postgres")
        subprocess.run([pg_bin("createdb"), "restore_check"], env=env, check=True, capture_output=True, timeout=60)
        r = subprocess.run([pg_bin("pg_restore"), "-d", "restore_check", "--no-owner", "--no-privileges", "--exit-on-error", str(dumpfile)],
                           env=env, capture_output=True, text=True, timeout=1800)
        if r.returncode:
            raise RuntimeError("pg_restore 실패: " + r.stderr.strip()[-300:])
        restore_sec = round(time.time() - t0, 1)
        eng = create_engine(url)
        with eng.connect() as conn:
            fp = _fingerprint(conn)
            refs = _references(conn)
        eng.dispose()
    finally:
        if (data / "PG_VERSION").exists():
            _as_postgres([pg_bin("pg_ctl"), "-D", str(data), "-m", "immediate", "stop"], timeout=60)
        shutil.rmtree(work, ignore_errors=True)
    src = man["fingerprint"]
    return {"restore_sec": restore_sec, "revision_match": fp["revision"] == src["revision"], "tables": [src["tables"], fp["tables"]],
            "rows": [src["rows"], fp["rows"]], "count_mismatch": [t for t in src["counts"] if src["counts"][t] != fp["counts"].get(t)],
            "hash_mismatch": [t for t in src["hashes"] if src["hashes"][t] != fp["hashes"].get(t)], "references": refs}


def last_check(db, *, restore_only=False):
    from .models import AuditLog
    q = select(AuditLog).where(AuditLog.action == "backup.check").order_by(AuditLog.created_at.desc())
    for a in db.scalars(q.limit(30)):
        if not restore_only or (a.detail or {}).get("restore"):
            return a
    return None


def run(*, restore: bool | None = None, actor_id=None, reason: str = "daily") -> dict:
    """덤프(+필요 시 복원 시험) 1회. 동시 실행 방지. 결과를 audit_logs 에 구조화 요약으로 남기고 반환."""
    from .audit import audit
    from .db import SessionLocal
    from .models import Org
    if not _run_lock.acquire(blocking=False):
        return {"status": "SKIPPED", "reason": "이미 실행 중"}
    try:
        with SessionLocal() as db:
            if restore is None:
                last = last_check(db, restore_only=True)
                restore = last is None or datetime.now(timezone.utc) - last.created_at > RESTORE_EVERY or not (last.detail or {}).get("ok")
        res: dict = {"reason": reason, "at": datetime.now(timezone.utc).isoformat()}
        try:
            man = dump()
            res["dump"] = {k: man[k] for k in ("file", "sha256", "bytes", "dump_sec", "list_ok", "toc_entries")} | \
                          {"revision": man["fingerprint"]["revision"], "tables": man["fingerprint"]["tables"], "rows": man["fingerprint"]["rows"]}
            ok = man["list_ok"]
            if restore:
                rc = restore_check(man)
                res["restore"] = rc
                refs = rc["references"]
                ok = ok and rc["revision_match"] and not rc["count_mismatch"] and not rc["hash_mismatch"] and \
                    all(refs[k] == 0 for k in refs if k != "documents_checked")
            res["ok"] = bool(ok)
        except Exception as e:  # noqa: BLE001 — 실패도 기록(재시도는 다음 주기)
            res.update({"ok": False, "error": f"{type(e).__name__}: {str(e)[:300]}"})
        with SessionLocal() as db:
            org = db.scalar(select(Org.org_id).order_by(Org.created_at).limit(1))
            if org:
                audit(db, org_id=org, actor_id=actor_id, action="backup.check", target_type="backup", target_id=None, detail=res)
                db.commit()
        log.info("backup.check ok=%s restore=%s", res.get("ok"), bool(res.get("restore")))
        return res
    finally:
        _run_lock.release()


def due_decision(last_created_at, last_ok: bool | None, now_kst: datetime, now_utc: datetime | None = None) -> bool:
    """순수 판정: KST 03시 이전이면 아니오. 기록이 없으면 예. 성공했다면 그 성공이 오늘 이전일 때만 예.
    실패했다면 마지막 시도로부터 RETRY_AFTER 가 지나면 예(실패한 날도 다시 시도)."""
    if now_kst.hour < 3:
        return False
    if last_created_at is None:
        return True
    if last_ok:
        return last_created_at.astimezone(ZoneInfo("Asia/Seoul")).date() < now_kst.date()
    return (now_utc or datetime.now(timezone.utc)) - last_created_at >= RETRY_AFTER


def due(db) -> bool:
    """매일 KST 03시 이후 1회. 그날 성공이 없으면(실패 포함) RETRY_AFTER 간격으로 재시도."""
    last = last_check(db)
    return due_decision(last.created_at if last else None, bool((last.detail or {}).get("ok")) if last else None,
                        datetime.now(ZoneInfo("Asia/Seoul")))


def alert(db) -> dict | None:
    """관리자에게 보일 경고: 최근 백업이 실패했거나 성공한 지 36시간이 지났으면 반환(없으면 None)."""
    from .models import AuditLog
    last = last_check(db)
    if last is None:
        return {"level": "WARN", "code": "BACKUP_NEVER", "message": "아직 백업이 한 번도 실행되지 않았습니다"}
    q = select(AuditLog).where(AuditLog.action == "backup.check").order_by(AuditLog.created_at.desc()).limit(60)
    ok_row = next((a for a in db.scalars(q) if (a.detail or {}).get("ok")), None)
    age = (datetime.now(timezone.utc) - ok_row.created_at) if ok_row else None
    if not (last.detail or {}).get("ok"):
        return {"level": "CRIT", "code": "BACKUP_FAILED", "message": "최근 백업 실패: " + str((last.detail or {}).get("error") or "검증 불일치")[:200],
                "last_ok_at": ok_row.created_at.isoformat() if ok_row else None}
    if age and age > timedelta(hours=36):
        return {"level": "WARN", "code": "BACKUP_STALE", "message": "마지막 성공 백업이 36시간 이상 지났습니다", "last_ok_at": ok_row.created_at.isoformat()}
    return None


def summary(db) -> dict | None:
    """Hermes·관리자용 구조화 요약(덤프 내용 없음)."""
    last, lr = last_check(db), last_check(db, restore_only=True)
    if not last:
        return None
    d = last.detail or {}
    out = {"alert": alert(db), "last_at": last.created_at.isoformat(), "ok": d.get("ok"), "error": d.get("error"),
           "dump": {k: (d.get("dump") or {}).get(k) for k in ("bytes", "sha256", "revision", "rows", "list_ok")}}
    if lr:
        r = (lr.detail or {}).get("restore") or {}
        out["last_restore"] = {"at": lr.created_at.isoformat(), "ok": (lr.detail or {}).get("ok"), "revision_match": r.get("revision_match"),
                               "count_mismatch": len(r.get("count_mismatch") or []), "hash_mismatch": len(r.get("hash_mismatch") or []),
                               "references": r.get("references")}
    return out
