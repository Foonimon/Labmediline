"""P1-T7 백업·복구·롤백 훈련(격리 QA 전용 — 합성 데이터). 운영 DB·볼륨에는 쓰지 않는다.

1) DB: pg_dump(-Fc, 서버와 같은 18.x 도구) → 새 DB 로 pg_restore → alembic revision·테이블별 행 수·핵심 테이블 내용 해시 대조
2) 롤백: 복원 DB 에서 잘못된 변경(거래처 이름 일괄 변경)을 일으킨 뒤 같은 백업으로 다시 복원 → 원래 해시로 돌아오는지
3) 파일: 디렉터리(원본 파일 저장소·Hermes 데이터 폴더) tar 백업 → 다른 위치에 복원 → 파일별 sha256 대조
사용: python restore_drill.py --container lml_qa_pg18 --db labmediline_qa_full12 --user labmediline --dir <storage> --dir <hermes-home>
결과는 JSON 한 줄(PASS/FAIL 과 근거)로 출력한다. 비밀값·업무 원문은 출력하지 않는다(건수·해시만).
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import time

KEY_TABLES = ["customers", "devices", "service_reports", "record_candidates", "extracted_fields", "documents", "work_jobs",
              "master_change_requests", "audit_logs", "users"]


def sh(args, **kw):
    return subprocess.run(args, check=True, capture_output=True, text=kw.pop("text", True), **kw)


def psql(c, user, db, sql):
    return sh(["docker", "exec", c, "psql", "-U", user, "-d", db, "-v", "ON_ERROR_STOP=1", "-Atc", sql]).stdout.strip()


def fingerprint(c, user, db):
    tables = psql(c, user, db, "select table_name from information_schema.tables where table_schema='public' and table_type='BASE TABLE' order by 1").split()
    counts = {t: int(psql(c, user, db, f'select count(*) from "{t}"')) for t in tables}
    hashes = {}
    for t in KEY_TABLES:
        if t in tables:
            hashes[t] = psql(c, user, db, f'select md5(coalesce(string_agg(x::text, \'|\' order by x::text), \'\')) from "{t}" x')
    rev = psql(c, user, db, "select string_agg(version_num, ',') from alembic_version")
    return {"revision": rev, "tables": len(tables), "rows": sum(counts.values()), "counts": counts, "hashes": hashes}


def dir_manifest(path):
    out = {}
    for root, _, files in os.walk(path):
        for f in files:
            p = os.path.join(root, f)
            if os.path.islink(p) or not os.path.isfile(p):   # 소켓·FIFO 등 실행 중 생기는 비정규 파일 제외
                continue
            h = hashlib.sha256()
            with open(p, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            out[os.path.relpath(p, path)] = h.hexdigest()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--container", required=True)
    ap.add_argument("--db", required=True)
    ap.add_argument("--user", required=True)
    ap.add_argument("--dir", action="append", default=[])
    a = ap.parse_args()
    if "qa" not in a.db:
        sys.exit("격리 QA DB 이름(…qa…)만 허용")
    c, u, src = a.container, a.user, a.db
    drill = f"restore_drill_{int(time.time())}"
    report = {"db": {}, "rollback": {}, "dirs": []}
    t0 = time.time()
    before = fingerprint(c, u, src)
    dump = f"/tmp/{drill}.dump"
    sh(["docker", "exec", c, "pg_dump", "-U", u, "-Fc", "-f", dump, src])
    dump_size = int(sh(["docker", "exec", c, "stat", "-c", "%s", dump]).stdout)
    t_dump = time.time() - t0
    psql(c, u, "postgres", f'create database "{drill}"')
    try:
        t1 = time.time()
        sh(["docker", "exec", c, "pg_restore", "-U", u, "-d", drill, "--no-owner", "--exit-on-error", dump])
        t_restore = time.time() - t1
        after = fingerprint(c, u, drill)
        report["db"] = {"revision": [before["revision"], after["revision"]], "tables": [before["tables"], after["tables"]],
                        "rows": [before["rows"], after["rows"]], "count_mismatch": [t for t in before["counts"] if before["counts"][t] != after["counts"].get(t)],
                        "hash_mismatch": [t for t in before["hashes"] if before["hashes"][t] != after["hashes"].get(t)],
                        "dump_bytes": dump_size, "dump_sec": round(t_dump, 1), "restore_sec": round(t_restore, 1)}
        # 롤백: 잘못된 변경 → 같은 백업으로 복원
        good = after["hashes"].get("customers")
        psql(c, u, drill, "update customers set canonical_name = canonical_name || ' (잘못된 변경)'")
        bad = fingerprint(c, u, drill)["hashes"].get("customers")
        psql(c, u, "postgres", f'drop database "{drill}" with (force)')
        psql(c, u, "postgres", f'create database "{drill}"')
        sh(["docker", "exec", c, "pg_restore", "-U", u, "-d", drill, "--no-owner", "--exit-on-error", dump])
        back = fingerprint(c, u, drill)["hashes"].get("customers")
        report["rollback"] = {"changed_after_bad_update": bad != good, "restored_equals_backup": back == good}
    finally:
        psql(c, u, "postgres", f'drop database if exists "{drill}" with (force)')
        sh(["docker", "exec", c, "rm", "-f", dump])
    for d in a.dir:
        m1 = dir_manifest(d)
        with tempfile.TemporaryDirectory() as tmp:
            arc = os.path.join(tmp, "b.tar.gz")
            with tarfile.open(arc, "w:gz") as tf:
                tf.add(d, arcname=".", filter=lambda ti: ti if (ti.isfile() or ti.isdir()) else None)
            dest = os.path.join(tmp, "restored")
            os.makedirs(dest)
            with tarfile.open(arc, "r:gz") as tf:
                tf.extractall(dest, filter="data")
            m2 = dir_manifest(dest)
            report["dirs"].append({"dir": os.path.basename(d.rstrip("/")), "files": len(m1), "archive_bytes": os.path.getsize(arc),
                                   "missing": len(set(m1) - set(m2)), "changed": sum(1 for k in m1 if k in m2 and m1[k] != m2[k])})
    db = report["db"]
    ok = (db["revision"][0] == db["revision"][1] and not db["count_mismatch"] and not db["hash_mismatch"]
          and report["rollback"]["changed_after_bad_update"] and report["rollback"]["restored_equals_backup"]
          and all(x["missing"] == 0 and x["changed"] == 0 for x in report["dirs"]))
    print(json.dumps({"result": "PASS" if ok else "FAIL", **report}, ensure_ascii=False))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
