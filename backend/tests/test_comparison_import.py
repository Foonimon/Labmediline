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
        studies = db.scalars(select(ComparisonStudy).where(ComparisonStudy.document_id == doc, ComparisonStudy.status == "PROPOSED")
                             .order_by(ComparisonStudy.sample_no)).all()
        assert all(s.reader == "MAPPING" for s in studies)                             # 판독 결과는 승인 대기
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
        assert db.scalar(select(func.count()).select_from(ComparisonStudy).where(ComparisonStudy.document_id == doc, ComparisonStudy.status == "PROPOSED")) == 2
        assert db.scalar(select(func.count()).select_from(ComparisonStudy).where(ComparisonStudy.document_id == doc, ComparisonStudy.status == "VOID")) >= 2   # 이전 판독 보존
        sid = str(db.scalar(select(ComparisonStudy.study_id).where(ComparisonStudy.document_id == doc, ComparisonStudy.status == "PROPOSED",
                                                                   ComparisonStudy.sample_no == 1)))
    staff = client_for("staff.a@demo.local")
    assert staff.get(f"/api/comparisons/{sid}").status_code == 404                     # 승인 전에는 직원에게 안 보임
    assert staff.post(f"/api/comparisons/{sid}/approve", json={}).status_code == 403    # 승인은 관리자만
    assert admin.post(f"/api/comparisons/{sid}/approve", json={"note": "확인"}).status_code == 200
    assert admin.post(f"/api/comparisons/{sid}/approve", json={}).status_code == 409    # 중복 승인 없음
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
        for st in db.scalars(select(ComparisonStudy).where(ComparisonStudy.document_id == doc, ComparisonStudy.status == "PROPOSED")):
            assert admin.post(f"/api/comparisons/{st.study_id}/approve", json={}).status_code == 200
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        ctx = tools.ToolContext(db=db, user=u, allowed=allowed_customer_ids(db, u), trace_id="t", calendar_run_id=uuid.uuid4())
        r = tools.execute(ctx, "search_comparisons", {"query": "Albumin"})
        assert r["status"] == "OK" and all(all("Albumin" in x["analyte"] for x in s["results"]) for s in r["records"])



def test_hermes_reads_varying_format_then_admin_approves(monkeypatch):
    """양식이 매번 달라 Hermes 가 판독(JSON) → 서버 검증·계산 → PROPOSED → 관리자 승인. Hermes 에 환자 이름이 가지 않는다."""
    from app import comparison_hermes, hermes_bridge
    from app.models import WorkJob
    admin = client_for("admin@demo.local")
    doc, _ = _upload(admin)
    sent = []
    answer = """판독했습니다.
{"title": "합성 비교", "external_lab": "합성수탁", "samples": [
  {"instrument": "합성장비", "results": [
    {"source_row": 7, "analyte": "T.protein", "external": "7.25", "internal": "7.7", "unit": "g/dL", "reference": "6.60 ~ 8.30", "diff": "999"},
    {"source_row": 99999, "analyte": "가짜행", "external": "1", "internal": "2"},
    {"source_row": 8, "analyte": "", "external": "1", "internal": "2"}]},
  {"instrument": null, "results": [{"source_row": 13, "analyte": "TSH", "external": "<0.01", "internal": "0.02", "unit": "uIU/mL"}]}],
 "note": "두 번째 검체 장비 불명확"}"""
    monkeypatch.setattr(hermes_bridge, "_call", lambda db, org, uid, prompt, *a, **k: (sent.append(prompt), (answer, {}))[1])
    with SessionLocal() as db:
        d = db.get(Document, doc)
        comparison_hermes.enqueue(db, d, "비교", None)
        comparison_hermes.enqueue(db, d, "비교", None)                               # 대기 중이면 중복 작업 없음
        jobs_ = db.scalars(select(WorkJob).where(WorkJob.kind == "HERMES_COMPARISON", WorkJob.ref_id == doc)).all()
        assert len(jobs_) == 1
        comparison_hermes.execute(db, jobs_[0])
    assert FAKE_PATIENT not in sent[0] and "[검체 구분]" in sent[0] and "R7:" in sent[0]   # 개인정보 가림·행 번호 전달
    with SessionLocal() as db:
        st = db.scalars(select(ComparisonStudy).where(ComparisonStudy.document_id == doc, ComparisonStudy.reader == "HERMES",
                                                      ComparisonStudy.status == "PROPOSED").order_by(ComparisonStudy.sample_no)).all()
        assert [s.sample_label for s in st] == ["검체 1", "검체 2"] and st[0].external_lab == "합성수탁" and "불명확" in st[0].reader_note
        rs = db.scalars(select(ComparisonResult).where(ComparisonResult.study_id == st[0].study_id)).all()
        assert [r.analyte for r in rs] == ["T.protein"]                                  # 없는 행·빈 검사명 버림
        assert rs[0].diff == Decimal("0.45")                                              # Hermes 가 준 계산값(999) 무시, 서버 계산
        sid = str(st[0].study_id)
    assert admin.post(f"/api/comparisons/{sid}/approve", json={}).status_code == 200
    with SessionLocal() as db:
        assert db.get(ComparisonStudy, uuid.UUID(sid)).status == "ACTIVE"
    rej = str(st[1].study_id)
    assert admin.post(f"/api/comparisons/{rej}/reject", json={"note": "장비 확인 필요"}).status_code == 200
    r = admin.post(f"/api/comparisons/documents/{doc}/reread")
    assert r.status_code == 200 and r.json()["queued_sheets"] >= 1


def test_hermes_unparseable_answer_stores_nothing(monkeypatch):
    from app import comparison_hermes, hermes_bridge
    from app.models import WorkJob
    admin = client_for("admin@demo.local")
    doc, _ = _upload(admin)
    monkeypatch.setattr(hermes_bridge, "_call", lambda *a, **k: ("표를 읽을 수 없습니다", {}))
    with SessionLocal() as db:
        comparison_hermes.enqueue(db, db.get(Document, doc), "비교", None)
        j = db.scalar(select(WorkJob).where(WorkJob.kind == "HERMES_COMPARISON", WorkJob.ref_id == doc))
        comparison_hermes.execute(db, j)
        assert db.get(WorkJob, j.job_id).checkpoint["outcome"] == "UNPARSEABLE"
        assert not db.scalar(select(func.count()).select_from(ComparisonStudy).where(ComparisonStudy.document_id == doc, ComparisonStudy.reader == "HERMES"))


def test_convert_misfiled_excel_to_comparison_hermes_chunks(monkeypatch):
    """다른 유형(QC 및 Calibration)으로 올라간 긴 비교검사 엑셀 → 관리자 전환 → 원본·추출 행 보존, 미승인 후보 대체,
    Hermes 조각별(검체 경계) 판독 → 검체 번호 이어 붙임 → 승인 대기."""
    import json as _json
    import re as _re
    from app import comparison_hermes, hermes_bridge
    from app.config import get_settings
    from app.models import RecordCandidate, SourceRow, WorkJob
    w = Workbook(); q = w.active; q.title = "비교"
    q.append(["합성 원내-수탁 비교 정리본"])
    for i in range(40):                                                   # 40 검체 × 6행 = 240행 → 여러 조각
        q.append([f"{FAKE_PATIENT}{i}(3{i % 10})님"])
        q.append(["검사장비", "검사명", "HL", "DP", "수탁결과", "원내결과", "UNIT", "참고치"])
        for a in ("Albumin", "AST", "ALT", "TSH"):
            q.append(["합성장비", a, None, None, 3.5 + i / 100, 3.6, "g/dL", "3.50 ~ 5.20"])
    buf = io.BytesIO(); w.save(buf)
    admin = client_for("admin@demo.local")
    r = admin.post("/api/imports", data={"data_type": "QC_CAL", "attested": "true"},
                   files={"files": (f"합성 비교 정리본-{uuid.uuid4().hex[:6]}.xlsx", buf.getvalue(),
                                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert r.status_code == 200, r.text
    doc = uuid.UUID(r.json()["results"][0]["document_id"])
    for _ in range(240):
        with SessionLocal() as db:
            if db.get(Document, doc).status not in ("QUEUED", "PROCESSING"):
                break
        time.sleep(0.25)
    staff = client_for("staff.a@demo.local")
    assert staff.post(f"/api/comparisons/documents/{doc}/convert").status_code == 403
    conv = admin.get("/api/comparisons/convertible").json()["items"]
    assert any(x["document_id"] == str(doc) and x["suggested"] for x in conv)
    with SessionLocal() as db:
        nrows = db.scalar(select(func.count()).select_from(SourceRow).where(SourceRow.document_id == doc))
    monkeypatch.setattr(get_settings(), "hermes_enabled", True)
    sent = []

    def fake(db, org, uid, prompt, *a, **k):                              # 조각의 행만 결과로 돌려주는 가짜 Hermes
        sent.append(prompt)
        samples, cur = [], None
        for ln in prompt.splitlines():
            m = _re.match(r"R(\d+): (.*)", ln)
            if not m:
                continue
            cells = m.group(2).split(" | ")
            if cells[0] == "[검체 구분]":
                cur = {"instrument": "합성장비", "results": []}; samples.append(cur)
            elif cur is not None and len(cells) >= 6 and cells[1] != "검사명":
                cur["results"].append({"source_row": int(m.group(1)), "analyte": cells[1], "external": cells[4], "internal": cells[5]})
        return "결과\n" + _json.dumps({"title": "합성", "external_lab": "수탁", "samples": samples, "note": None}), {}
    monkeypatch.setattr(hermes_bridge, "_call", fake)
    res = admin.post(f"/api/comparisons/documents/{doc}/convert")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["from"] == "QC_CAL" and body["reader"] == "HERMES" and body["hermes_jobs"] >= 2
    assert admin.post(f"/api/comparisons/documents/{doc}/convert").status_code == 409      # 중복 전환 없음
    with SessionLocal() as db:
        assert db.get(Document, doc).data_type == "COMPARISON"
        assert db.scalar(select(func.count()).select_from(SourceRow).where(SourceRow.document_id == doc)) == nrows   # 추출 행 보존
        assert not db.scalar(select(func.count()).select_from(RecordCandidate).where(
            RecordCandidate.document_id == doc, RecordCandidate.status.not_in(("SUPERSEDED", "REJECTED"))))
        js = db.scalars(select(WorkJob).where(WorkJob.kind == "HERMES_COMPARISON", WorkJob.ref_id == doc).order_by(WorkJob.created_at)).all()
        js = sorted(js, key=lambda j: j.checkpoint["part"])
        for j in js:
            comparison_hermes.execute(db, j)
    assert all(FAKE_PATIENT not in p for p in sent)
    assert all(len(_re.findall(r"^R\d+:", p, _re.M)) <= comparison_hermes.CHUNK for p in sent)
    assert all("(참고 머리글)" in p for p in sent[1:])                                   # 중간 조각에도 머리글 참고 제공
    with SessionLocal() as db:
        st = db.scalars(select(ComparisonStudy).where(ComparisonStudy.document_id == doc, ComparisonStudy.reader == "HERMES",
                                                      ComparisonStudy.status == "PROPOSED").order_by(ComparisonStudy.sample_no)).all()
        assert [s.sample_no for s in st] == list(range(1, 41))                           # 검체가 조각 경계에서 잘리지 않음
        assert all(db.scalar(select(func.count()).select_from(ComparisonResult).where(ComparisonResult.study_id == s.study_id)) == 4 for s in st)


def test_hospital_grouped_review_and_instrument_in_result_column(monkeypatch):
    """Owner 2026-12-08: 병원(원본) 단위로 검체 전체 확인·일괄 승인, 병원 지정 필수, 원내 칸에 장비명이 들어오면 서버가 비우고 메모."""
    from app import comparison_hermes, hermes_bridge
    from app.models import Customer, WorkJob
    admin = client_for("admin@demo.local")
    doc, _ = _upload(admin)
    answer = """{"title": "합성", "hospital": "존재하지않는합성병원", "external_lab": "합성수탁", "samples": [
      {"instrument": "BS-240E", "results": [
        {"source_row": 7, "analyte": "T.protein", "external": "7.25", "internal": "BS-240E", "unit": "g/dL"},
        {"source_row": 8, "analyte": "Albumin", "external": "3.98", "internal": "4.3", "unit": "g/dL"}]},
      {"instrument": "면역장비", "results": [{"source_row": 13, "analyte": "TSH", "external": "<0.01", "internal": "XN-1000"}]}]}"""
    monkeypatch.setattr(hermes_bridge, "_call", lambda *a, **k: (answer, {}))
    with SessionLocal() as db:
        comparison_hermes.enqueue(db, db.get(Document, doc), "비교", None)
        for j in db.scalars(select(WorkJob).where(WorkJob.kind == "HERMES_COMPARISON", WorkJob.ref_id == doc, WorkJob.status == "QUEUED")).all():
            comparison_hermes.execute(db, j)
    lst = admin.get("/api/comparisons/documents", params={"status": "PROPOSED"}).json()
    g = next(x for x in lst["items"] if x["document_id"] == str(doc))
    assert g["studies"] == 2 and g["results"] == 3 and g["customer"] is None and g["flagged_studies"] == 2   # 병원 모름 → 미지정
    det = admin.get(f"/api/comparisons/documents/{doc}").json()
    tp = det["studies"][0]["results"][0]
    assert tp["analyte"] == "T.protein" and tp["internal"] is None and tp["external"] == "7.25"            # 장비명 → 비움
    assert "[서버 검증]" in det["studies"][0]["reader_note"] and "BS-240E" in det["studies"][0]["reader_note"]
    assert det["studies"][1]["results"][0]["internal"] is None
    assert admin.post(f"/api/comparisons/documents/{doc}/approve", json={}).status_code == 422             # 병원 지정 전 승인 불가
    staff = client_for("staff.a@demo.local")
    assert staff.put(f"/api/comparisons/documents/{doc}", json={"external_lab": "x"}).status_code == 403
    with SessionLocal() as db:
        cid = str(db.scalar(select(Customer.customer_id).where(Customer.canonical_name == "다온의원")))
    r = admin.put(f"/api/comparisons/documents/{doc}", json={"customer_id": cid, "study_date": "2026-12-01"})
    assert r.status_code == 200 and r.json()["updated"] == 2
    assert admin.get(f"/api/comparisons/documents/{doc}").json()["customer"] == "다온의원"
    ok = admin.post(f"/api/comparisons/documents/{doc}/approve", json={})
    assert ok.status_code == 200 and ok.json()["approved"] == 2
    assert admin.post(f"/api/comparisons/documents/{doc}/approve", json={}).status_code == 409
    sl = staff.get("/api/comparisons/documents", params={"status": "PROPOSED"}).json()                     # 직원은 승인분만
    assert sl["status"] == "ACTIVE" and any(x["document_id"] == str(doc) and x["customer"] == "다온의원" for x in sl["items"])
    # 다시 판독해도 병원 연결 이어 받기, Hermes 가 읽은 병원 이름이 거래처와 같으면 자동 연결
    with SessionLocal() as db:
        c = db.get(Customer, uuid.UUID(cid))
        assert comparison_hermes.match_customer(db, c.org_id, "다온의원") == c.customer_id
        assert comparison_hermes.match_customer(db, c.org_id, "없는병원") is None


def test_check_value_rules():
    assert cmp.check_value("7.25") is None and cmp.check_value("<0.01") is None and cmp.check_value("음성") is None
    assert cmp.check_value("2+") is None and cmp.check_value("Negative") is None
    assert cmp.check_value("BS-240E") == "INSTRUMENT" and cmp.check_value("XN-1000") == "INSTRUMENT"
    assert cmp.check_value("생화학장비", ["생화학장비"]) == "INSTRUMENT" and cmp.check_value("Yellow") == "NOT_RESULT"
