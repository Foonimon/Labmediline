"""Owner 2026-12-23: 엑셀 문서를 시트별 이미지로 저장해 두고 직원 AI 가 검사명으로 바로 꺼내 보여 준다."""
import io
import uuid
from types import SimpleNamespace

import openpyxl
import pytest
from openpyxl.styles import Alignment, PatternFill
from PIL import Image
from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.harness import material_tools as mt
from app.hermes_owner_actions import make_sheet_images
from app.ingest import sheet_office, sheet_render, storage, worker
from app.models import Document, ImportBatch, KnowledgeDocument, Page, User

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _book(names, tag) -> bytes:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for i, n in enumerate(names):
        ws = wb.create_sheet(n)
        ws.merge_cells("B2:E2")
        ws["B2"] = f"합성 {n} {tag}"
        ws["B2"].fill = PatternFill("solid", fgColor=("FF0000", "00FF00", "0000FF")[i % 3])
        for r in range(3, 12):
            ws.cell(r, 2, f"항목{r}")
            ws.cell(r, 3, r / 10)
        ws["D5"] = "1차 시약\n2차 시약"
        ws["D5"].alignment = Alignment(wrap_text=True)
        ws.row_dimensions[5].height = 12
        ws["J3"] = "인쇄영역 밖"
        ws.print_area = "B2:E11"
    hid = wb.create_sheet("숨김")
    hid["A1"], hid.sheet_state = "숨긴 값", "hidden"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _doc(db, u, data, dtype, status="NEEDS_REVIEW", err=None):
    b = ImportBatch(org_id=u.org_id, name="합성", created_by=u.user_id)
    db.add(b)
    db.flush()
    h = uuid.uuid4().hex * 2
    key = f"syn/{h}.xlsx"
    p = storage.original_path(key)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    d = Document(org_id=u.org_id, batch_id=b.batch_id, filename=f"합성_파라미터_{h[:6]}.xlsx", data_type=dtype, storage_key=key, sha256=h, mime=XLSX,
                 size_bytes=len(data), status=status, last_error=err)
    db.add(d)
    db.commit()
    return d


def _users(db):
    return (db.scalar(select(User).where(User.email == "admin@demo.local")), db.scalar(select(User).where(User.email == "staff.a@demo.local")))


@pytest.mark.skipif(not sheet_office._soffice(), reason="LibreOffice 없음")
def test_exact_render_maps_each_sheet_and_crops_to_print_area(tmp_path):
    p = tmp_path / "a.xlsx"
    p.write_bytes(_book(["CREA", "ALT", "GLU"], "x"))
    out = sheet_office.render(p, XLSX, ["CREA", "ALT", "GLU", "숨김"])
    assert list(out) == ["CREA", "ALT", "GLU"]                       # 숨긴 시트 제외
    for n, ch in zip(out, range(3)):                                  # 시트와 이미지가 뒤바뀌지 않는다(제목 색으로 확인)
        px = Image.open(io.BytesIO(out[n][0])).convert("RGB").getpixel((24, 24))
        assert px[ch] > 200 and sum(px) - px[ch] < 60, (n, px)


def test_wrong_print_area_is_extended_to_connected_content(tmp_path):
    from openpyxl.styles import Border, Side
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "GLU(II)"
    t = Side(style="thin")
    for r in range(1, 60):
        for c in range(1, 9):
            ws.cell(r, c, f"v{r}-{c}" if r < 45 and c < 8 else None).border = Border(t, t, t, t)
    ws["B66"] = "아래쪽 구역"                                           # 빈 줄 6개 아래의 다음 구역도 같은 자료
    ws["P5"] = "멀리 떨어진 메모"
    ws.print_area = ["A1:D20", "A21:D40"]                              # 오른쪽·아래가 잘리고 두 쪽으로 나뉜 인쇄영역
    p = tmp_path / "a.xlsx"
    wb.save(p)
    assert sheet_office._areas(p, {"GLU(II)"}, {}) == {"GLU(II)": "$A$1:$H$66"}
    assert sheet_office._areas(p, {"GLU(II)"}, {"GLU(II)": [(58, 9, 62, 10)]}) == {"GLU(II)": "$A$1:$J$66"}   # 도형 포함
    if sheet_office._soffice():
        assert list(sheet_office.render(p, XLSX, ["GLU(II)"])) == ["GLU(II)"]                                     # 한 장으로


def test_other_device_sheet_is_never_returned():
    a, b = "X" + uuid.uuid4().hex[:5].upper() + "-280", "Y" + uuid.uuid4().hex[:5].upper() + "-900"
    with SessionLocal() as db:
        owner, st = _users(db)
        ids = {}
        for dev, sheet in ((a, "GLU(II)"), (b, "GLU")):
            d = _doc(db, st, _book([sheet], dev), "QC_CAL")
            ids[dev] = d.doc_no
            make_sheet_images(db, owner, {"document_code": str(d.doc_no)})
        hit = lambda q: [d.doc_no for d, _, _ in mt.sheet_hits(db, st.org_id, q)]   # noqa: E731
        assert hit(f"{a} GLU") == [ids[a]] and hit(f"{b} GLU") == [ids[b]] and hit(f"{a.replace('-', '')} GLU 시트") == [ids[a]]
        assert hit("ZZ-777 GLU") == []
        ctx = SimpleNamespace(db=db, user=st, allowed=set(), run_id=None, trace_id="t")
        out = mt.show_source_pages(ctx, mt.ShowPagesIn(query=f"{a} 글루코스"))
        assert out["status"] == "OK" or any(x["document_code"] == f"DOC-{ids[a]:04d}" for x in out["available_sheets"])


def test_multiline_cell_no_longer_fails_and_fallback_keeps_all_lines(tmp_path, monkeypatch):
    monkeypatch.setattr(sheet_office, "_soffice", lambda: None)
    p = tmp_path / "a.xlsx"
    p.write_bytes(_book(["CREA"], "x"))
    res = sheet_render.render_workbook(p, XLSX, "합성.xlsx")
    assert "1차 시약" in res[0].text and "2차 시약" in res[0].text and res[0].png[:4] == b"\x89PNG"


def test_action_saves_images_and_staff_ai_finds_by_test_name(staff_a):
    tag = "T" + uuid.uuid4().hex[:7].upper()
    with SessionLocal() as db:
        owner, st = _users(db)
        d = _doc(db, st, _book([f"{tag}CREA", f"{tag}ALT"], tag), "QC_CAL")
        ctx = SimpleNamespace(db=db, user=st, allowed=set(), run_id=None, trace_id="t")
        assert staff_a.get(f"/api/sources/documents/{d.document_id}/pages/1/image").status_code in (403, 404)
        assert not mt.sheet_hits(db, st.org_id, f"{tag}CREA")
        r = make_sheet_images(db, owner, {"document_code": f"DOC-{d.doc_no:04d}"})
        assert r["images"] >= 2 and [s["sheet"] for s in r["sheets"]][:2] == [f"{tag}CREA", f"{tag}ALT"], r
        db.refresh(d)
        assert (d.data_type, d.status) == ("QC_CAL", "NEEDS_REVIEW")       # 유형·상태는 그대로
        out = mt.show_source_pages(ctx, mt.ShowPagesIn(query=f"{tag}ALT 시트"))
        recs = out["records"]
        assert out["status"] == "OK" and [x["page_no"] for x in recs] == [2], out
        img = staff_a.get(recs[0]["url"])
        assert img.status_code == 200 and img.content[:4] == b"\x89PNG"
        assert mt.show_source_pages(ctx, mt.ShowPagesIn(query="없는검사명ZZQ"))["status"] == "EMPTY"


def test_failed_manual_is_reprocessed_on_worker_start_once(monkeypatch):
    monkeypatch.setattr(get_settings(), "manual_auto_register", True)
    tag = "M" + uuid.uuid4().hex[:7].upper()
    with SessionLocal() as db:
        owner, st = _users(db)
        d = _doc(db, st, _book([f"{tag}CREA"], tag), "MANUAL", "FAILED", "INVALID_FILE: 합성")
        did, no = d.document_id, d.doc_no
    monkeypatch.setattr(get_settings(), "hermes_owner_email", "admin@demo.local")
    monkeypatch.setattr(get_settings(), "sheet_image_docs", str(no))
    calls = []
    from app import hermes_owner_actions as oa
    real = oa.make_sheet_images
    monkeypatch.setattr(oa, "make_sheet_images", lambda *a: calls.append(1) or real(*a))
    worker.share_requested_sheets()
    worker.share_requested_sheets()
    assert len(calls) == 1                                                  # 재시작해도 한 번만
    worker.process(did)
    with SessionLocal() as db:
        d = db.get(Document, did)
        assert d.status in ("NEEDS_REVIEW", "APPROVED") and not d.last_error, d.last_error
        assert db.scalar(select(Page.text_source).where(Page.document_id == did, Page.page_no == 1)) == "EXCEL_SHEET"
        assert db.scalar(select(KnowledgeDocument.knowledge_id).where(KnowledgeDocument.source_document_id == did))
        assert [x[1] for x in mt.sheet_hits(db, d.org_id, f"{tag}CREA")] == [1]
        # 등록이 끝난 매뉴얼의 후보 상태가 되돌아가도 중복 등록하지 않는다
        from app import candidates as svc
        from app.models import RecordCandidate
        c = db.scalar(select(RecordCandidate).where(RecordCandidate.document_id == did, RecordCandidate.status == "APPROVED"))
        c.status = "VERIFIED"
        db.commit()
        assert svc.approve(db, c.candidate_id, user=_users(db)[0]).get("already") and c.status == "APPROVED"
        db.rollback()
