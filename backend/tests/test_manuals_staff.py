"""Owner 2026-12-18: 장비 매뉴얼·시약 파라미터를 직원도 등록. 탭이 여러 개인 엑셀은 시트별 캡처 이미지 + 셀 글자(검색)."""
import io
import uuid

import openpyxl
from sqlalchemy import select

from app.db import SessionLocal
from app.ingest import storage, worker
from app.models import Document, KnowledgeChunk, KnowledgeDocument, Page

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _book(tag: str) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "합성 BS-360S"
    ws.append(["항목", "시약명", "주파장(nm)", "반응시간(s)", "검체량(uL)", "단위"])
    for i in range(50):                                   # 45행 넘음 → 시트 1개가 이미지 2장
        ws.append([f"합성항목{i}", f"합성시약-{tag}-{i}", 340, 600, 2.5, "U/L"])
    ws2 = wb.create_sheet("Calibration")
    ws2.append(["항목", "Cal 종류", "포인트"])
    ws2.append([f"합성ALT-{tag}", "Linear", 2])
    wb.create_sheet("빈 시트")                             # 내용 없는 시트는 건너뜀
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_staff_registers_excel_parameter_sheet_as_images(staff_a, staff_b, monkeypatch):
    from app.ingest import sheet_office
    monkeypatch.setattr(sheet_office, "_soffice", lambda: None)   # 표 그리기 경로(긴 시트·변환 불가) — 서식 그대로 경로는 test_sheet_images.py
    tag = uuid.uuid4().hex[:6]
    name = f"합성_시약_파라미터_{tag}.xlsx"
    assert staff_a.post("/api/manuals", data={"attested": "false"}, files={"files": (name, _book(tag), XLSX)}).status_code == 422
    r = staff_a.post("/api/manuals", data={"attested": "true"}, files={"files": (name, _book(tag), XLSX)})
    assert r.status_code == 200, r.text
    res = r.json()["results"][0]
    assert res["outcome"] == "REGISTERED", res
    doc = uuid.UUID(res["document_id"])
    worker.process(doc)
    with SessionLocal() as db:
        d = db.get(Document, doc)
        assert d.status == "NEEDS_REVIEW", d.last_error
        pages = db.scalars(select(Page).where(Page.document_id == doc).order_by(Page.page_no)).all()
        assert len(pages) == 3 and all(p.text_source == "EXCEL_SHEET" for p in pages)      # 시트1 2장 + Calibration 1장
        assert "[엑셀 시트 1/2: 합성 BS-360S · 1/2]" in pages[0].ocr_text and f"B:합성시약-{tag}-0" in pages[0].ocr_text
        assert "Calibration" in pages[2].ocr_text
        for p in pages:
            png = (storage.derived_dir(str(doc)) / f"view-{p.page_no}.png").read_bytes()
            assert png[:8] == b"\x89PNG\r\n\x1a\n" and p.width and p.height

    mine = next(m for m in staff_a.get("/api/manuals").json()["mine"] if m["document_id"] == str(doc))
    assert mine["state"] == "READY" and mine["is_excel"], mine
    assert staff_b.post(f"/api/manuals/{doc}/register").status_code == 403                  # 남이 올린 건 등록 못 함
    assert staff_b.get(f"/api/sources/documents/{doc}/pages/1/image").status_code == 403    # 등록 전에는 올린 사람만 열람
    assert staff_a.get(f"/api/sources/documents/{doc}/pages/1/image").status_code == 200

    reg = staff_a.post(f"/api/manuals/{doc}/register")
    assert reg.status_code == 200, reg.text
    kid = reg.json()["knowledge_id"]
    with SessionLocal() as db:
        k = db.get(KnowledgeDocument, uuid.UUID(kid))
        assert k.title == f"합성 시약 파라미터 {tag}" and k.doc_kind == "PARAMETER"           # 엑셀은 파일명이 제목, 파라미터 종류 자동
        chunks = " ".join(db.scalars(select(KnowledgeChunk.text).where(KnowledgeChunk.knowledge_id == k.knowledge_id)))
        assert f"합성ALT-{tag}" in chunks                                                    # 셀 글자가 AI 매뉴얼 검색 조각으로
    item = next(i for i in staff_b.get("/api/manuals").json()["items"] if i["knowledge_id"] == kid)
    assert item["kind_label"] == "시약 파라미터" and item["is_excel"] and item["page_count"] == 3
    img = staff_b.get(f"/api/sources/documents/{doc}/pages/2/image")                       # 등록 후 전 직원 열람
    assert img.status_code == 200 and img.headers["content-type"] == "image/png"
    assert staff_b.get(f"/api/manuals/{kid}/original").status_code == 200
    assert staff_a.post(f"/api/manuals/{doc}/register").status_code in (200, 409)           # 다시 눌러도 중복 등록 없음
    with SessionLocal() as db:
        assert len(db.scalars(select(KnowledgeDocument).where(KnowledgeDocument.source_document_id == doc)).all()) == 1


def test_manual_upload_rejects_zip_and_too_many(staff_a):
    r = staff_a.post("/api/manuals", data={"attested": "true"}, files={"files": ("a.zip", b"PK\x03\x04xx", "application/zip")})
    assert r.status_code == 200 and r.json()["results"][0]["outcome"] == "REJECTED"
    many = [("files", (f"f{i}.pdf", b"%PDF-1.4", "application/pdf")) for i in range(21)]
    assert staff_a.post("/api/manuals", data={"attested": "true"}, files=many).status_code == 422
