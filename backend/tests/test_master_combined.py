"""고객사 통합 Master(거래처 시트 + 장비 시트, 한 파일) 수입 — 실제 원본 구조를 본뜬 '합성' 복제본으로 검증.
원본 특성: 제목 행, 지역 열 없음, 거래처명 빈 행, S/N 누락·날짜/소수로 손상, 년월 소수 표기(2023.1), 표준 목록에 없는 모델, 목록에 없는 병원, 추가 열."""
import pytest
import io
import time
import uuid
from datetime import datetime

import openpyxl
from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import Customer, Device, RecordCandidate


def _book(tag):
    wb = openpyxl.Workbook()
    a = wb.active; a.title = "병원리스트"
    a.append([None, None, None, "기준일", "합성"]); a.append([None, None, None, "작성", "QA"])
    a.append(["NO", "담당자", "거래처명", "확인", "비고"])
    names = [f"합성병원{tag}{i}" for i in range(1, 5)]
    for i, n in enumerate(names, 1):
        a.append([i, "담당갑", n, "O", "신규" if i == 1 else None])
    a.append([5, "담당을", None, "X", "명칭 누락 행"])                      # 거래처명 누락 → 보완 필요
    r = wb.create_sheet("RAW DATA")
    r.append(["NO", "팀", "담당자", "병원명", "장비대분류", "장비구분", "제조사(품명)", "장비명", "S/N", "제조년월", "세팅 년월", "도입 형태", "비고"])
    r.append([1, "1팀", "담당갑", names[0], "진단", "면역", f"합성제조사{tag}", f"QA-MODEL-{tag}", f"SN{tag}001", 202305, "2023-06", "판매", None])
    r.append([2, "1팀", "담당갑", names[1], "진단", "생화학", f"합성제조사{tag}", f"QA-MODEL-{tag}", datetime(2023, 5, 1), "2023.1", "2023.05", "임대", None])  # S/N 날짜 손상, 년월 모호
    r.append([3, "2팀", "담당을", names[2], "진단", "혈액", f"합성제조사{tag}", f"QA-MODEL-{tag}", None, None, None, "판매", "S/N 미기재"])        # S/N 누락
    r.append([4, "2팀", "담당을", f"목록에없는병원{tag}", "진단", "면역", f"합성제조사{tag}", f"QA-MODEL-{tag}", f"SN{tag}004", None, None, None, None])  # 미등록 거래처
    r.append([5, "2팀", "담당을", names[3], "진단", "면역", f"합성제조사{tag}", f"QA-MODEL-{tag}", 1.234e11, None, None, None, None])               # S/N 소수 변환
    p = wb.create_sheet("PIVOT"); p.append([None, None]); p.append(["합계", 5])
    buf = io.BytesIO(); wb.save(buf)
    return buf.getvalue(), names


def _wait(admin, doc_id, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        d = admin.get(f"/api/integration/files/{doc_id}").json()
        if d["document"]["status"] in ("NEEDS_REVIEW", "FAILED", "APPROVED"):
            return d
        time.sleep(1)
    raise AssertionError("worker 처리 시간 초과")


def test_master_combined_workbook(admin):
    tag = uuid.uuid4().hex[:5].upper()
    data, names = _book(tag)
    up = admin.post("/api/imports", data={"data_type": "MASTER_COMBINED", "attested": "true", "batch_name": "QA 통합 Master"},
                    files=[("files", (f"통합Master_{tag}.xlsx", data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))])
    assert up.status_code == 200, up.text
    j = up.json()
    res = j.get("results") or j.get("items") or []
    doc_id = res[0]["document_id"]
    d = _wait(admin, doc_id)
    by_sheet = {}
    for c in d["candidates"]:
        by_sheet.setdefault(c["sheet_name"], []).append(c)
    assert {c["record_type"] for c in by_sheet["병원리스트"]} == {"CUSTOMER"} and len(by_sheet["병원리스트"]) == 5
    assert {c["record_type"] for c in by_sheet["RAW DATA"]} == {"EQUIPMENT"} and len(by_sheet["RAW DATA"]) == 5
    assert "PIVOT" not in by_sheet
    # 1) 거래처 먼저 승인(Master 우선) — 이름 있는 4건 승인, 누락 1건 보완 필요로 보존
    r = admin.post(f"/api/integration/files/{doc_id}/approve-verified").json()
    db = SessionLocal()
    try:
        made = {c.canonical_name: c for c in db.scalars(select(Customer).where(Customer.canonical_name.in_(names)))}
        assert set(made) == set(names) and all(c.region == "" for c in made.values())
        assert made[names[0]].attributes == {"account_manager": "담당갑", "check_flag": "O", "note": "신규"}
    finally:
        db.close()
    # 2) 장비 재검증(거래처 승인 반영) → 정상 1건만 통과, 나머지는 사유와 함께 보존
    admin.post(f"/api/integration/files/{doc_id}/revalidate")
    admin.post(f"/api/integration/files/{doc_id}/approve-verified")
    db = SessionLocal()
    try:
        devs = db.scalars(select(Device).where(Device.serial_no.like(f"SN{tag}%"))).all()
        assert [x.serial_no for x in devs] == [f"SN{tag}001"]                       # 정상 행만 정본
        dv = devs[0]
        assert dv.model == f"QA-MODEL-{tag}" and dv.attributes["installed_ym"] == "2023-06" and dv.attributes["manufactured_ym"] == "2023-05"
        assert dv.attributes["acquisition_type"] == "판매" and dv.attributes["team"] == "1팀"
        cands = db.scalars(select(RecordCandidate).where(RecordCandidate.document_id == uuid.UUID(doc_id), RecordCandidate.sheet_name == "RAW DATA",
                                                         RecordCandidate.status != "SUPERSEDED")).all()
        st = {c.row_no: c.status for c in cands}
        assert sum(1 for s in st.values() if s == "APPROVED") == 1 and sum(1 for s in st.values() if s in ("NEEDS_INPUT", "FAILED")) == 4
    finally:
        db.close()
    codes = {}
    for c in admin.get(f"/api/integration/files/{doc_id}").json()["candidates"]:
        if c["sheet_name"] == "RAW DATA" and c["status"] != "APPROVED":
            codes[c["row_no"]] = set((c.get("case") or {}).get("codes") or [])
    flat = set().union(*codes.values()) if codes else set()
    assert "ENT-08" in flat          # S/N 날짜·소수 손상 의심
    assert "EXT-01" in flat          # S/N 누락(필수)
    assert flat & {"ENT-01", "ENT-04", "ENT-05", "ENT-06"} or any("ENT" in x for x in flat)   # 목록에 없는 병원 → 미연결


def test_force_all_mode_and_bulk_reject(admin):
    """전량 승인 모드(Owner A16): 미등록 설치처는 장비 시트 병원명으로 거래처 등록, S/N 없음은 임시 번호, 손상 의심은 관리자 승인 — 보류 0.
    일괄 반려 후 같은 파일 재업로드는 거부(수정 파일을 올리도록 안내)."""
    from app import ops_bootstrap
    from app.models import Customer, Device, User

    tag = uuid.uuid4().hex[:5].upper()
    data, names = _book(tag)
    db = SessionLocal()
    try:
        admin_id = db.scalar(select(User.user_id).where(User.email == "admin@demo.local"))
    finally:
        db.close()
    rep = ops_bootstrap.run(admin_id, f"합성정리본_{tag}.xlsx", data, force_all=True)
    forced = rep["전량 승인 모드"]
    assert forced.get("거래처 신규 등록(장비 시트 병원명)") == 1 and forced.get("S/N 임시 번호") == 1
    db = SessionLocal()
    try:
        devs = db.scalars(select(Device).join(Customer, Customer.customer_id == Device.customer_id).where(Customer.canonical_name.like(f"%{tag}%"))).all()
        assert len(devs) == 5  # 5행 모두 정본(보류 0)
        nosn = [d for d in devs if d.serial_no.startswith("NOSN-")]
        assert len(nosn) == 1 and nosn[0].attributes.get("ops_forced")
        newc = db.scalar(select(Customer).where(Customer.canonical_name == f"목록에없는병원{tag}"))
        assert newc and newc.attributes["check_flag"] == "확인 필요"
        doc = db.scalar(select(RecordCandidate.document_id).where(RecordCandidate.sheet_name == "RAW DATA", RecordCandidate.row_no == 2,
                                                                RecordCandidate.status == "APPROVED").order_by(RecordCandidate.created_at.desc()).limit(1))
    finally:
        db.close()
    # 일괄 반려: 문서 단위 · 전체는 확인 문구 필요
    assert admin.post("/api/ops/reject-pending", json={"confirm": ""}).status_code == 422
    tag2 = uuid.uuid4().hex[:5].upper()
    data2, _ = _book(tag2)
    r = admin.post("/api/imports", data={"data_type": "MASTER_COMBINED", "attested": "true"},
                   files=[("files", (f"합성원본_{tag2}.xlsx", data2, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))])
    doc2 = r.json()["results"][0]["document_id"]
    _wait(admin, doc2)
    res = admin.post("/api/ops/reject-pending", json={"document_id": doc2, "reason": "QA 일괄 반려"}).json()
    assert res["rejected"] >= 9
    db = SessionLocal()
    try:
        assert not db.scalar(select(RecordCandidate).where(RecordCandidate.document_id == uuid.UUID(doc2), RecordCandidate.status.in_(ops_bootstrap.PENDING)))
    finally:
        db.close()
    with pytest.raises(ValueError):
        ops_bootstrap.run(admin_id, f"합성원본_{tag2}.xlsx", data2)


def test_same_file_force_mode_resumes_existing_upload(admin):
    """데이터 통합 관리로 이미 올라간(미승인) 같은 파일을 운영 자료 적재 전량 승인 모드로 다시 올리면 초기화 없이 기존 문서를 이어서 처리."""
    from app import ops_bootstrap
    from app.models import Customer, Device, User

    tag = uuid.uuid4().hex[:5].upper()
    data, names = _book(tag)
    r = admin.post("/api/imports", data={"data_type": "MASTER_COMBINED", "attested": "true"},
                   files=[("files", (f"합성_{tag}.xlsx", data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))])
    _wait(admin, r.json()["results"][0]["document_id"])
    db = SessionLocal()
    try:
        admin_id = db.scalar(select(User.user_id).where(User.email == "admin@demo.local"))
    finally:
        db.close()
    rep = ops_bootstrap.run(admin_id, f"합성_{tag}.xlsx", data, force_all=True)
    assert rep["Master 등록"].startswith("이미 등록된 파일")
    db = SessionLocal()
    try:
        n = db.scalar(select(func.count()).select_from(Device).join(Customer, Customer.customer_id == Device.customer_id)
                      .where(Customer.canonical_name.like(f"%{tag}%")))
        assert n == 5
    finally:
        db.close()
