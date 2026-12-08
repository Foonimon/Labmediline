"""Owner 2026-12-08 장비 비교검사(타 기관 결과 vs 원내 결과) — 열 매핑 → comparison_studies/results 구조화 저장.
합성 데이터만(환자 이름은 합성이며 DB 에 저장되지 않아야 함). 수입 worker 필요."""
import io
import time
import uuid
from decimal import Decimal

from openpyxl import Workbook
from sqlalchemy import func, select

from app import comparison as cmp
from app.db import SessionLocal
from app.models import AuditLog, ComparisonResult, ComparisonStudy, Document, ImportMapping
from tests.conftest import client_for

FAKE_PATIENT = "합성환자" + uuid.uuid4().hex[:4]


def _book():
    w = Workbook(); q = w.active; q.title = "비교"
    q.append(["이원-원내 검체결과 비교"]); q.append([]); q.append([]); q.append([])
    q.append([f"{FAKE_PATIENT}(14)님"])
    hdr = ["검사장비", "검사명", "HL", "DP", "이원결과", "원내결과", "UNIT", "참고치"]
    q.append(hdr)
    q.append(["생화학장비\n(합성-240)", "T.protein (수탁)", None, None, 7.25, 7.7, "g/dL", "6.60 ~ 8.30"])
    q.append([None, "Albumin (수탁)", None, None, 3.98, 4.3, "g/dL", "3.50 ~ 5.20"])
    q.append([None, "AST (수탁)", None, None, 27, 26, "U/L", "≤40"])
    q.append([None, "Uric acid (수탁)", "L", None, 2.59, 2.5, "mg/dL", "2.60 ~ 6.00"])
    q.append([f"{FAKE_PATIENT}B(30)님"])                                 # 같은 시트 두 번째 검체
    q.append(hdr)
    q.append(["면역장비", "TSH", None, None, "<0.01", 0.02, "uIU/mL", "0.4 ~ 4.0"])
    buf = io.BytesIO(); w.save(buf)
    return buf.getvalue()


def _upload(admin):
    r = admin.post("/api/imports", data={"data_type": "COMPARISON", "attested": "true"},
                   files={"files": (f"comparison-{uuid.uuid4().hex}.xlsx", _book(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert r.status_code == 200, r.text
    doc = uuid.UUID(r.json()["results"][0]["document_id"])
    for _ in range(240):
        with SessionLocal() as db:
            d = db.get(Document, doc)
            m = db.scalar(select(ImportMapping).where(ImportMapping.document_id == doc).order_by(ImportMapping.version.desc()))
            if d.status not in ("QUEUED", "PROCESSING") and m:
                return doc, m.mapping_id
        time.sleep(0.25)
    raise AssertionError("worker timeout")


def test_parse_helpers():
    assert cmp.parse_range("6.60 ~ 8.30") == (Decimal("6.60"), Decimal("8.30"))
    assert cmp.parse_range("≤40") == (None, Decimal("40")) and cmp.parse_range("≥10") == (Decimal("10"), None)
    assert cmp.parse_range("음성") == (None, None) and cmp.num("<0.01") is None and cmp.num("7.25") == Decimal("7.25")


def test_comparison_sheet_mapped_and_stored_without_patient_names():
    admin = client_for("admin@demo.local")
    doc, mid = _upload(admin)
    with SessionLocal() as db:
        m = db.get(ImportMapping, mid)
        assert m.record_type == "COMPARISON"
        body = {"record_type": "COMPARISON", "header_row": m.header_row, "mapping": m.mapping}
        assert {"analyte", "external_value", "internal_value"} <= set(m.mapping)   # 머리글 자동 제안
    r = admin.put(f"/api/integration/mappings/{mid}", json=body)
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        studies = db.scalars(select(ComparisonStudy).where(ComparisonStudy.document_id == doc, ComparisonStudy.status == "ACTIVE")
                             .order_by(ComparisonStudy.sample_no)).all()
        assert [s.sample_label for s in studies] == ["검체 1", "검체 2"]              # 검체 2명 분리
        assert studies[0].external_lab == "이원" and studies[0].instrument.startswith("생화학장비") and "비교" in studies[0].title
        res = db.scalars(select(ComparisonResult).where(ComparisonResult.study_id == studies[0].study_id).order_by(ComparisonResult.seq)).all()
        assert [x.analyte for x in res] == ["T.protein (수탁)", "Albumin (수탁)", "AST (수탁)", "Uric acid (수탁)"]
        tp = res[0]
        assert tp.external_value == Decimal("7.25") and tp.internal_value == Decimal("7.7") and tp.unit == "g/dL"
        assert tp.reference_low == Decimal("6.60") and tp.reference_high == Decimal("8.30") and tp.diff == Decimal("0.45")
        assert tp.diff_pct == Decimal("6.21") and tp.external_in_range and tp.internal_in_range
        ua = res[3]
        assert ua.hl_flag == "L" and ua.external_in_range is False and ua.instrument.startswith("생화학장비")   # 병합 셀 이어 쓰기
        tsh = db.scalar(select(ComparisonResult).where(ComparisonResult.study_id == studies[1].study_id))
        assert tsh.external_raw == "<0.01" and tsh.external_value is None and tsh.diff is None      # 숫자 아님 → 원문만
        # 개인정보: 구조화 테이블 어디에도 환자 이름 없음
        blob = " ".join(str(v) for s in studies for v in (s.sample_label, s.title, s.instrument, s.external_lab))
        blob += " ".join(str(x.analyte) + str(x.instrument) for x in res)
        assert FAKE_PATIENT not in blob
    r2 = admin.put(f"/api/integration/mappings/{mid}", json=body)                    # 재적용 → 이전 묶음 보존(VOID)
    assert r2.status_code == 200
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(ComparisonStudy).where(ComparisonStudy.document_id == doc, ComparisonStudy.status == "ACTIVE")) == 2
        assert db.scalar(select(func.count()).select_from(ComparisonStudy).where(ComparisonStudy.document_id == doc, ComparisonStudy.status == "VOID")) >= 2   # 업로드 시 자동 적용분 포함 이전 묶음 모두 보존
        sid = str(db.scalar(select(ComparisonStudy.study_id).where(ComparisonStudy.document_id == doc, ComparisonStudy.status == "ACTIVE",
                                                                   ComparisonStudy.sample_no == 1)))
    staff = client_for("staff.a@demo.local")
    lst = staff.get("/api/comparisons", params={"q": "Albumin"}).json()["items"]
    assert any(x["study_id"] == sid for x in lst)                                     # 직원 조회 가능
    det = staff.get(f"/api/comparisons/{sid}").json()
    assert det["results"][0]["diff"] == "0.45" and det["can_manage"] is False
    assert staff.put(f"/api/comparisons/{sid}", json={"external_lab": "x"}).status_code == 403
    ok = admin.put(f"/api/comparisons/{sid}", json={"external_lab": "합성 수탁기관", "study_date": "2026-11-30"})
    assert ok.status_code == 200 and ok.json()["external_lab"] == "합성 수탁기관"
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "comparison.link", AuditLog.target_id == sid)) == 1


def test_ai_tool_search_comparisons():
    from app.harness import tools
    from app.models import User
    from app.security import allowed_customer_ids
    admin = client_for("admin@demo.local")
    doc, mid = _upload(admin)
    with SessionLocal() as db:
        m = db.get(ImportMapping, mid)
        body = {"record_type": "COMPARISON", "header_row": m.header_row, "mapping": m.mapping}
    assert admin.put(f"/api/integration/mappings/{mid}", json=body).status_code == 200
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        ctx = tools.ToolContext(db=db, user=u, allowed=allowed_customer_ids(db, u), trace_id="t", calendar_run_id=uuid.uuid4())
        r = tools.execute(ctx, "search_comparisons", {"query": "Albumin"})
        assert r["status"] == "OK" and all(all("Albumin" in x["analyte"] for x in s["results"]) for s in r["records"])
