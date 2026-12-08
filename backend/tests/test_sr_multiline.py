"""Owner 2026-12-08: 서비스리포트 증상·조치 등은 OCR 원문 줄 나눔대로, 직원 작성도 맥락별 줄 나눔으로 DB 에 저장."""
import uuid

from sqlalchemy import select

from app import cbr
from app.db import SessionLocal
from app.ingest import extract as ex
from app.integration import normalize
from app.models import ServiceReport
from tests.test_sr_dup_repro import _values, approve, extract as make_candidate, make_doc, org  # noqa: F401

PAGE = """서비스 리포트 SERVICE REPORT
방문일: 2026-03-04
병원명: 합성병원
장비 모델: SX-100
증상: 전원 투입 후 E-12 오류
   측정부 온도 상승
조치: 필터 교체
시약 라인 세척
QC 재측정 정상
결과: 정상 작동 확인
고객 서명: ________
"""


def test_ocr_extraction_keeps_continuation_lines_until_next_label():
    r = ex.extract([(1, PAGE, None)])
    assert r.fields["symptom"]["normalized"] == "전원 투입 후 E-12 오류\n측정부 온도 상승"
    assert r.fields["action"]["normalized"] == "필터 교체\n시약 라인 세척\nQC 재측정 정상"
    assert r.fields["outcome"]["normalized"] == "정상 작동 확인"          # 서명란은 붙이지 않음
    assert "\n" in r.fields["action"]["source_text"] and r.fields["visit_date"]["normalized"] == "2026-03-04"


def test_normalize_keeps_line_breaks_but_tidies_spaces():
    assert ex.norm_text("  필터   교체 \r\n\n 세척  ") == "필터 교체\n세척"
    assert ex.norm_text("한 줄") == "한 줄" and ex.norm_text("") is None


def test_cbr_splits_actions_by_line():
    acts = [seg for _, seg in cbr.split_actions("필터 교체\n시약 라인 세척")]
    assert acts == ["필터 교체", "시약 라인 세척"]


def test_multiline_survives_approval_into_service_report(org):
    o, admin = org, org["login"]()
    v = _values(org, symptom="전원 오류\n온도 상승", action="필터 교체\n세척")
    doc = make_doc(o, v)
    cid, _, status = make_candidate(o, doc, v)
    assert status == "VERIFIED", status
    rid = approve(admin, cid).json()["report_id"]
    with SessionLocal() as db:
        r = db.get(ServiceReport, uuid.UUID(rid))
        assert r.symptom == "전원 오류\n온도 상승" and r.action == "필터 교체\n세척"
    d = admin.get(f"/api/reports/{rid}").json()
    assert d["action"] == "필터 교체\n세척"


def test_admin_edit_keeps_line_breaks(org):
    o, admin = org, org["login"]()
    v = _values(org)
    doc = make_doc(o, v)
    cid, _, _ = make_candidate(o, doc, v)
    rid = approve(admin, cid).json()["report_id"]
    cur = admin.get(f"/api/reports/{rid}").json()
    r = admin.put(f"/api/reports/{rid}", json={"expected_revision": cur["revision"], "action": "부품 교체  \n\n 재보정 ", "reason": "줄 나눔 정리"})
    assert r.status_code == 200 and r.json()["action"] == "부품 교체\n재보정"
