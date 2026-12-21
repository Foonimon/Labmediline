"""Owner 2026-12-21: 모든 직원에게 데이터 통합 관리 권한(설정 staff_data_integration), 매뉴얼은 검수 통과 시 자동 등록(manual_auto_register),
등록된 매뉴얼은 Gemini 도구(search_manuals → read_manual_page)로 찾아 전체 쪽을 읽고 답한다."""
import io
import time
import uuid
from datetime import datetime, timedelta, timezone

import openpyxl
from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.harness import tools
from app.ingest import worker
from app.models import AuditLog, Document, ImportBatch, KnowledgeDocument, RecordCandidate, User
from app.security import allowed_customer_ids

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _book(tag: str) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "생화학 파라미터"
    ws.append(["항목", "시약명", "주파장(nm)", "반응시간(s)", "검체량(uL)"])
    ws.append([f"합성ALT{tag}", "합성 ALT 시약", 340, 600, 2.5])
    ws.append([f"합성AST{tag}", "합성 AST 시약", 340, 600, 2.0])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _wait_processed(doc):
    """백그라운드 worker(시험 환경 기동 스크립트)가 처리할 때까지 대기 — 기존 업로드 시험과 같은 방식."""
    for _ in range(240):
        with SessionLocal() as db:
            d = db.get(Document, doc)
            if d.status not in ("QUEUED", "PROCESSING"):
                return d.status
        time.sleep(0.25)
    raise AssertionError("worker timeout")


def _locked_doc(email: str, name: str, data: bytes) -> uuid.UUID:
    """경합 없는 처리 시험용: 업로드 등록 직후 이 시험이 처리 중으로 잡아 둔다(백그라운드 worker 가 가져가지 않음)."""
    from app.api.imports import register_file
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email))
        b = ImportBatch(org_id=u.org_id, name="[시험] 매뉴얼 자동 등록", created_by=u.user_id)
        db.add(b); db.flush()
        res = register_file(db, u, b, name, data, "MANUAL")
        d = db.get(Document, uuid.UUID(res["document_id"]))
        d.status, d.locked_by, d.lease_until = "PROCESSING", "pytest", datetime.now(timezone.utc) + timedelta(minutes=10)
        db.commit()
        return d.document_id


def test_staff_data_integration_flag(staff_a, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "staff_data_integration", False)
    assert staff_a.get("/api/integration/overview").status_code == 403                       # 꺼져 있으면 기존 규칙(관리자만)
    assert staff_a.post("/api/imports", data={"data_type": "MANUAL", "attested": "true"},
                        files={"files": ("x.xlsx", _book("off"), XLSX)}).status_code == 403
    monkeypatch.setattr(s, "staff_data_integration", True)
    for path in ("/api/integration/overview", "/api/integration/folders", "/api/documents", "/api/imports", "/api/candidates"):
        assert staff_a.get(path).status_code == 200, path
    tag = uuid.uuid4().hex[:6]
    r = staff_a.post("/api/imports", data={"data_type": "MANUAL", "attested": "true", "batch_name": "직원 업로드"},
                     files={"files": (f"합성_파라미터_{tag}.xlsx", _book(tag), XLSX)})
    assert r.status_code == 200, r.text
    doc = uuid.UUID(r.json()["results"][0]["document_id"])
    assert _wait_processed(doc) == "NEEDS_REVIEW"
    with SessionLocal() as db:
        c = db.scalar(select(RecordCandidate).where(RecordCandidate.document_id == doc, RecordCandidate.record_type == "MANUAL"))
        assert c.status == "VERIFIED"
    assert staff_a.get(f"/api/candidates/{c.candidate_id}").status_code == 200               # 검수 화면 열람
    assert staff_a.get(f"/api/sources/documents/{doc}/pages/1/image").status_code == 200
    ok = staff_a.post(f"/api/candidates/{c.candidate_id}/approve", json={"expected_version": c.version})
    assert ok.status_code == 200, ok.text                                                    # 직원 승인 → 등록
    with SessionLocal() as db:
        assert db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.source_document_id == doc)) is not None


def test_manual_auto_register_and_gemini_reads_full_page(staff_b, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "manual_auto_register", True)
    tag = uuid.uuid4().hex[:6]
    doc = _locked_doc("staff.b@demo.local", f"합성_BS360S_파라미터_{tag}.xlsx", _book(tag))
    worker.process(doc)                                                                      # 실제 worker 경로(자동 등록 훅 포함)
    with SessionLocal() as db:
        k = db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.source_document_id == doc))
        assert k is not None and k.doc_kind == "PARAMETER"                                    # 등록 버튼 없이 자동 등록
        u = db.scalar(select(User).where(User.email == "staff.b@demo.local"))
        assert k.approved_by == u.user_id
        a = db.scalar(select(AuditLog).where(AuditLog.action == "manual.auto_register", AuditLog.target_id == str(doc)))
        assert a and a.detail["via"] == "worker" and a.detail["knowledge_id"] == str(k.knowledge_id)
        mine = next(m for m in staff_b.get("/api/manuals").json()["mine"] if m["document_id"] == str(doc))
        assert mine["state"] == "REGISTERED"
        # Gemini 도구: 검색(발췌) → 쪽 전체 읽기
        ctx = tools.ToolContext(db, u, allowed_customer_ids(db, u), "manual-read-test")
        hit = tools.execute(ctx, "search_manuals", {"query": f"합성AST{tag} 파장", "limit": 3})
        rec = next(x for x in hit["records"] if x["knowledge_id"] == str(k.knowledge_id))
        assert rec["source_format"] == "EXCEL" and rec["locator"] == "엑셀 1번째 시트 이미지"
        page = tools.execute(ctx, "read_manual_page", {"knowledge_id": rec["knowledge_id"], "page_no": rec["page_no"]})
        assert page["status"] == "OK" and page["scope"]["page_count"] == 1
        text = page["records"][0]["text"]
        assert f"A:합성AST{tag}" in text and "C:340" in text and "D:600" in text                  # 표 한 줄 전체(발췌 아님)
        assert tools.execute(ctx, "read_manual_page", {"knowledge_id": str(uuid.uuid4()), "page_no": 1})["status"] == "EMPTY"
        db.rollback()
