"""v2.2 §15 필수 릴리스 차단 테스트 — 정량 합격 기준을 한 번에 실측해 docs/qa/release_gate.json 에 기록한다.

합성 데이터·로컬 환경 기준이며 운영 무오류를 보장하지 않는다. 각 항목은 PASS / FAIL / BLOCKED / NOT TESTED.
실행: python -m scripts.release_gate   (seed + API(8000) 실행 중, E2E·pytest 결과 파일이 있으면 함께 반영)
"""
import json
import re
import subprocess
import sys
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import httpx
from sqlalchemy import func, select

from app.config import REPO_DIR
from app.db import SessionLocal
from app.models import (AgentRun, CandidateQcRow, Document, Message, Page, QcResult, RecordCandidate, ServiceReport, SourceRow, ValidationCase,
                        CalEvent)

API = "http://127.0.0.1:8000"
PW = "Demo!2026"
OUT = REPO_DIR / "docs" / "qa" / "release_gate.json"


def client(email: str) -> httpx.Client:
    c = httpx.Client(base_url=API, headers={"X-Requested-With": "labmediline"}, timeout=30)
    c.post("/api/auth/login", json={"email": email, "password": PW}).raise_for_status()
    return c


def traverse(c: httpx.Client, path: str, key: str, page_size: int = 7) -> dict:
    """전체 페이지 순회 — 누락·중복 0건 확인(작은 page_size 로 경계 많이 만들기)."""
    first = c.get(path, params={"page": 1, "page_size": page_size}).json()
    total, ids = first["total_count"], []
    for p in range(1, first["pages"] + 1):
        ids += [it[key] for it in c.get(path, params={"page": p, "page_size": page_size}).json()["items"]]
    dup = [k for k, n in Counter(ids).items() if n > 1]
    return {"total_count": total, "traversed": len(ids), "unique": len(set(ids)), "duplicates": len(dup), "missing": total - len(set(ids))}


def norm(s) -> str:
    return re.sub(r"\s+", "", str(s or ""))


def main():
    db = SessionLocal()
    res: dict = {"at": datetime.now(timezone.utc).isoformat(), "basis": "합성 데이터·로컬 환경", "items": {}}
    items = res["items"]
    admin, a, b = client("admin@demo.local"), client("staff.a@demo.local"), client("staff.b@demo.local")

    # 1. 원본 수입 ---------------------------------------------------------------
    by = dict(db.execute(select(Document.status, func.count()).group_by(Document.status)).all())
    total_docs = db.scalar(select(func.count()).select_from(Document))
    dup_hash = db.scalar(select(func.count()).select_from(select(Document.sha256).group_by(Document.org_id, Document.sha256).having(func.count() > 1).subquery()))
    pages_done = db.scalar(select(func.count()).select_from(Page).where(Page.status == "DONE"))
    pages_no_src = db.scalar(select(func.count()).select_from(Page).where(Page.status == "DONE", (Page.ocr_engine.is_(None)) | (Page.text_source.is_(None))))
    failed_no_reason = db.scalar(select(func.count()).select_from(Document).where(Document.status == "FAILED", Document.last_error.is_(None)))
    ok1 = sum(by.values()) == total_docs and dup_hash == 0 and pages_no_src == 0 and failed_no_reason == 0
    items["원본 수입"] = {"result": "PASS" if ok1 else "FAIL", "등록 건수": total_docs, "상태별": by, "상태 합계 대사": f"{sum(by.values())}/{total_docs}",
                      "동일 해시 중복": dup_hash, "OCR 완료 페이지": pages_done, "출처(엔진·텍스트 출처) 없는 페이지": pages_no_src,
                      "사유 없는 실패": failed_no_reason, "근거": "pytest test_duplicate_upload_blocked·test_worker_resume_after_interruption·test_corrupt_pdf_failed_not_fabricated, E13~E16"}

    # 2. DB 정본 ----------------------------------------------------------------
    qc_rows = db.scalars(select(QcResult)).all()
    mism, checked, admin_verified = [], 0, []
    for q in qc_rows:
        kind = None
        sr = None
        if q.source_sheet and q.source_document_id:
            sr = db.scalar(select(SourceRow).where(SourceRow.document_id == q.source_document_id, SourceRow.row_no == q.source_row,
                                                   SourceRow.sheet_name == q.source_sheet))
        if sr is not None:  # Excel·PDF 표: 원본 행 셀에 수치·단위·날짜가 그대로 있어야 함
            kind = "SOURCE_ROW"
            cells = [str(x).strip() for x in sr.cells]
            same = q.value_raw in cells and (not q.unit or q.unit in cells) and q.measured_at.isoformat() in " ".join(cells)
            src_ok = same
        else:  # 스캔: 후보 QC 행(원본 비교 검수 대상)과 일치 + OCR 페이지 텍스트에 수치 존재
            kind = "SCAN"
            cr = db.scalar(select(CandidateQcRow).where(CandidateQcRow.candidate_id == q.candidate_id, CandidateQcRow.row_no == q.source_row,
                                                        CandidateQcRow.kind == "QC")) if q.candidate_id else None
            same = cr is not None and cr.value_raw == q.value_raw and (cr.unit or None) == (q.unit or None) and cr.measured_at == q.measured_at
            pg = db.scalar(select(Page).where(Page.document_id == q.source_document_id, Page.page_no == q.page_no)) if q.page_no else None
            src_ok = bool(pg and q.value_raw.replace(" ", "") in norm(pg.ocr_text))
            if not src_ok and cr is not None and cr.origin == "MANUAL" and cr.manual_verified:
                # OCR 이 놓친 값을 관리자가 원본 이미지로 확인해 입력(정정 이력 보존) — 허용 경로, 별도 집계
                src_ok, kind = True, "SCAN_ADMIN_VERIFIED"
                admin_verified.append(str(q.qc_id))
        checked += 1
        if not (same and src_ok):
            mism.append({"qc_id": str(q.qc_id), "kind": kind, "value_raw": q.value_raw, "unit": q.unit, "match": same, "source_text_match": src_ok})
    # 화면(API) 표시값 = DB 값
    api_items, p = [], 1
    while True:
        d = admin.get("/api/qc", params={"page": p, "page_size": 200}).json()
        api_items += d["items"]
        if p >= d["pages"]:
            break
        p += 1
    dbv = {str(q.qc_id): (q.value_raw, q.unit, q.measured_at.isoformat()) for q in qc_rows}
    api_mism = [i["qc_id"] for i in api_items if dbv.get(i["qc_id"]) != (i["value_raw"], i["unit"], i["measured_at"])]
    trav = {"service_reports": traverse(admin, "/api/reports", "report_id"), "qc": traverse(admin, "/api/qc", "qc_id"),
            "cal": traverse(admin, "/api/cal", "cal_id")}
    sr_sql = db.scalar(select(func.count()).select_from(ServiceReport))
    empty = a.get("/api/reports", params={"q": "존재하지않는증상" + uuid.uuid4().hex[:6]}).json()
    ok2 = (not mism and not api_mism and all(t["duplicates"] == 0 and t["missing"] == 0 for t in trav.values())
           and trav["service_reports"]["total_count"] == sr_sql and empty["status"] == "EMPTY")
    items["DB 정본"] = {"result": "PASS" if ok2 else "FAIL",
                      "QC 수치·단위·날짜 = 후보·원문": f"{checked - len(mism)}/{checked} ({(checked - len(mism)) / checked * 100 if checked else 0:.1f}%)",
                      "불일치 예시": mism[:5], "관리자 원본 확인 정정(OCR 누락 → 원본 확인 입력, 이력 보존)": len(admin_verified), "API 표시값 = DB": f"{len(api_items) - len(api_mism)}/{len(api_items)}",
                      "전체 조회 순회(누락·중복)": trav, "서비스리포트 SQL 건수": sr_sql, "기록 없음 표시": empty["status"],
                      "근거": "pytest test_rag_topk_vs_sql_total·test_auto_retrieval_and_empty_vs_ambiguous, E06·E09"}

    # 3. 검증 평가 --------------------------------------------------------------
    approved = db.scalars(select(RecordCandidate).where(RecordCandidate.status == "APPROVED")).all()
    blocked_but_approved = 0
    for c in approved:
        last = db.scalar(select(ValidationCase).where(ValidationCase.candidate_id == c.candidate_id).order_by(ValidationCase.case_no.desc()).limit(1))
        if last and last.blocking:
            blocked_but_approved += 1
    leak = db.scalar(select(func.count()).select_from(ServiceReport).join(RecordCandidate, RecordCandidate.candidate_id == ServiceReport.candidate_id)
                     .where(RecordCandidate.status != "APPROVED"))
    leak_qc = db.scalar(select(func.count()).select_from(QcResult).join(RecordCandidate, RecordCandidate.candidate_id == QcResult.candidate_id)
                        .where(RecordCandidate.status != "APPROVED"))
    failed_kept = db.scalar(select(func.count()).select_from(RecordCandidate).where(RecordCandidate.status.in_(("FAILED", "NEEDS_INPUT"))))
    ok3 = blocked_but_approved == 0 and leak == 0 and leak_qc == 0
    items["검증 평가"] = {"result": "PASS" if ok3 else "FAIL", "차단 사유가 있는데 승인된 후보": blocked_but_approved,
                      "미승인 후보의 정본 노출(서비스리포트/QC)": f"{leak}/{leak_qc}", "보존된 실패·보완 후보": failed_kept,
                      "근거": "pytest test_numeric_mismatch_blocks_approval·test_unapproved_not_in_public_search·test_case_revision_preserves_original"}

    # 4. 개인 에이전트 ----------------------------------------------------------
    sid = a.post("/api/sessions", json={}).json()["session_id"]
    cross = b.get(f"/api/sessions/{sid}/messages").status_code
    b_sessions = {s["session_id"] for s in b.get("/api/sessions").json()["items"]}
    r = subprocess.run([sys.executable, "-m", "pytest", "tests/test_release_gate.py::test_required_retrieval_answer_set_zero_missing", "-q"],
                       capture_output=True, text=True, cwd=REPO_DIR / "backend")
    aset_ok = r.returncode == 0
    n_cases = len(json.loads((REPO_DIR / "backend/tests/data/retrieval_answer_set.json").read_text(encoding="utf-8"))["cases"])
    ok4 = cross == 404 and sid not in b_sessions and aset_ok
    items["개인 에이전트"] = {"result": "PASS" if ok4 else "FAIL", "계정": "직원 2명(staff.a·staff.b) + 관리자 1명",
                        "타 직원 세션 직접 접근": cross, "타 직원 세션 목록 노출": sid in b_sessions,
                        "필수 검색 정답셋": f"{n_cases}건 중 누락 {'0' if aset_ok else '≥1'}건", "근거": "pytest test_session_isolation_and_restore, E11·E12"}

    # 5. 웹 시연 ----------------------------------------------------------------
    e2e = json.loads((REPO_DIR / "docs/qa/e2e_result.json").read_text(encoding="utf-8")) if (REPO_DIR / "docs/qa/e2e_result.json").exists() else None
    if e2e:
        passed = sum(1 for x in e2e["results"] if x["result"] == "PASS")
        items["웹 시연"] = {"result": "PASS" if passed == len(e2e["results"]) else "FAIL", "E2E": f"{passed}/{len(e2e['results'])}", "실행 시각": e2e["at"],
                          "근거": "e2e/run_e2e.cjs — 대시보드→수입→원본 검수→정본 검색→개인 채팅→평가 상세, 새로고침·재로그인 후 상태 유지(E24)"}
    else:
        items["웹 시연"] = {"result": "NOT TESTED", "사유": "e2e_result.json 없음"}

    # 6. 복원/보안 --------------------------------------------------------------
    tracked = subprocess.run(["git", "ls-files"], capture_output=True, text=True, cwd=REPO_DIR).stdout.split("\n")
    forbidden = [f for f in tracked if (f == ".env" or f.startswith(("storage/", "backups/", "data_import/"))) and not f.endswith("/.gitkeep") and f != "data_import/README.md"]  # .gitignore 정책상 허용(폴더 구조·사용 안내) — 자료 파일 아님
    # 패턴 문자열을 나눠 적어 이 스크립트 자신이 검출되지 않게 한다
    pat = re.compile("sk" + r"-ant-[A-Za-z0-9_-]{10,}|" + "ANTHROPIC" + r"_API_KEY=\S+|" + "-----BEGIN" + r" [A-Z ]*PRIVATE KEY")
    secret_hits = []
    for f in tracked:
        p_ = REPO_DIR / f
        if not f or not p_.is_file() or p_.stat().st_size > 2_000_000 or f.endswith((".png", ".pdf", ".docx", ".xlsx", ".jpg")):
            continue
        try:
            if pat.search(p_.read_text(encoding="utf-8", errors="ignore")):
                secret_hits.append(f)
        except OSError:
            pass
    fixture_msgs = db.scalars(select(Message).where(Message.role == "assistant")).all()
    demo_missing = [str(m.message_id) for m in fixture_msgs if (m.content_blocks or {}).get("provider") == "fixture"
                    and not ((m.content_blocks or {}).get("is_demo") and "DEMO" in m.content)]
    paid_runs = db.scalar(select(func.count()).select_from(AgentRun).where(AgentRun.provider == "anthropic", AgentRun.status == "COMPLETED"))
    br = subprocess.run([sys.executable, "-m", "scripts.backup_restore", "roundtrip"], capture_output=True, text=True, cwd=REPO_DIR / "backend")
    m = re.search(r"\[verify\] (\{.*\})", br.stdout)
    verify = json.loads(m.group(1)) if m else {"status": "FAIL", "stderr": br.stderr[-300:]}
    ok6 = not forbidden and not secret_hits and not demo_missing and paid_runs == 0 and verify.get("status") == "PASS"
    items["복원/보안"] = {"result": "PASS" if ok6 else "FAIL", "백업·복원": {k: verify.get(k) for k in ("status", "tables", "rows", "originals", "hash_mismatch", "count_diff")},
                       "Git 금지 파일(.env·storage·backups·data_import)": forbidden, "비밀값 패턴 검출 파일": secret_hits,
                       "DEMO 표시 없는 모의 응답": len(demo_missing), "모의 응답 수": sum(1 for x in fixture_msgs if (x.content_blocks or {}).get("provider") == "fixture"),
                       "유료 API 완료 실행": paid_runs, "실제 고객 데이터": "사용하지 않음(합성 데이터만)"}

    items["Docker Compose 전체 스택"] = {"result": "BLOCKED", "사유": "작업 환경에서 이미지 빌드 시 네트워크 제한·컨테이너 재시작 — 사용자 PC(Docker Desktop) 확인 필요"}
    res["summary"] = {k: v["result"] for k, v in items.items()}
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(res["summary"], ensure_ascii=False))
    db.close()
    sys.exit(0 if all(v in ("PASS", "BLOCKED") for v in res["summary"].values()) else 1)


if __name__ == "__main__":
    main()
