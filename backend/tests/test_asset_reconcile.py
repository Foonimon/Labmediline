"""AR-01 자산 대장 대조: 합성 대장(실제 대장과 같은 머리행 형식)·격리 PG. 실제 회사 자료 미사용."""
import io
import uuid

import openpyxl
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Customer, Device, DeviceEvent, MasterChangeRequest, User


def _cust(name):
    with SessionLocal() as db:
        return db.scalar(select(Customer).where(Customer.canonical_name == name))


def _ledger(rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "전체"
    ws.append([])
    ws.append([None, "자산 대장(합성)"])
    ws.append([])
    ws.append([None, "No.", "구분", "품명(제조사)", "모델명", "Serial Number", "매입처", "취득일", "공급가", "수량", "관리부서",
               "입고", None, "이동(1차)", None, "현위치", None, "비고"])
    ws.append([None] * 11 + ["일자", "장소", "일자", "장소", "일자", "장소"])
    for i, (cat, maker, model, sn, loc, note) in enumerate(rows, 1):
        ws.append([None, i, cat, maker, model, sn, None, None, None, 1, "고객지원부", None, "랩메디라인", None, None, "2025.12", loc, note])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_reconcile_preview_and_selected_apply(admin, staff_a):
    tag = uuid.uuid4().hex[:6].upper()
    daon, garam = _cust("다온의원"), _cust("가람내과의원")
    with SessionLocal() as db:
        org = daon.org_id
        stay = Device(org_id=org, customer_id=daon.customer_id, model="BC-760", serial_no=f"AR-STAY-{tag}", status="ACTIVE")
        move = Device(org_id=org, customer_id=daon.customer_id, model="BS-360S", serial_no=f"AR-MOVE-{tag}", status="ACTIVE",
                      attributes={"acquisition_type": "임대"})
        gone = Device(org_id=org, customer_id=daon.customer_id, model="X-1", serial_no=f"AR-GONE-{tag}", status="ACTIVE")
        db.add_all([stay, move, gone])
        db.commit()
        move_id = move.device_id
    data = _ledger([
        ("혈액학", "Mindray", "혈액학분석기, BC-760", f"AR-STAY-{tag}", "다온의원", "임대"),
        ("생화학", "Mindray", "생화학분석기, BS-360S", f"AR-MOVE-{tag}", "가람내과의원", "판매"),
        ("뇨화학", "합성", "뇨화학분석기, UM-1", f"AR-NEW-{tag}", "가람내과의원", "임대"),
        ("기타", "합성", "현미경, N-1", f"AR-UNK-{tag}", "없는합성병원{tag}", "임대"),
        ("기타", "합성", "현미경, N-2", "확인불능", "다온의원", "임대"),
        ("기타", "합성", "현미경, N-3", f"AR-DUP-{tag}", "다온의원", "임대"),
        ("기타", "합성", "현미경, N-3", f"AR-DUP-{tag}", "다온의원", "임대"),
        ("기타", "합성", "원심분리기, C-1", f"AR-OWN-{tag}", "랩메디라인", "임대"),
    ])
    assert staff_a.post("/api/admin/asset-reconcile/preview", files={"file": ("l.xlsx", data)}).status_code == 403  # 관리자 전용
    r = admin.post("/api/admin/asset-reconcile/preview", files={"file": ("l.xlsx", data)})
    assert r.status_code == 200, r.text
    rep = r.json()
    by_sn = {i["sn_raw"]: i for i in rep["items"]}
    assert by_sn[f"AR-STAY-{tag}"]["category_code"] == "MATCH"
    mv = by_sn[f"AR-MOVE-{tag}"]
    assert mv["category_code"] == "MOVE" and {a["key"].split(":")[1] for a in mv["actions"]} == {"move", "acq"}
    assert by_sn[f"AR-NEW-{tag}"]["category_code"] == "NEW"
    assert by_sn[f"AR-UNK-{tag}"]["category_code"] == "NEW_UNRESOLVED" and not by_sn[f"AR-UNK-{tag}"]["actions"]  # 거래처 자동 생성 없음
    assert by_sn["확인불능"]["category_code"] == "NO_SN"
    assert sum(1 for i in rep["items"] if i["sn_raw"] == f"AR-DUP-{tag}" and i["category_code"] == "DUP_SN") == 2
    assert by_sn[f"AR-OWN-{tag}"]["category_code"] == "OWN_SITE"
    assert any(d["sn"] == f"AR-GONE-{tag}" for d in rep["db_only"]["items"])  # 대장에 없는 장비는 목록만

    keys = [a["key"] for a in mv["actions"]] + [a["key"] for a in by_sn[f"AR-NEW-{tag}"]["actions"]]
    out = admin.post("/api/admin/asset-reconcile/apply", json={"token": rep["token"], "keys": keys}).json()
    assert out["applied"] == 3, out
    with SessionLocal() as db:
        d = db.get(Device, move_id)
        assert d.customer_id == garam.customer_id and d.attributes["acquisition_type"] == "판매"
        assert db.scalar(select(DeviceEvent).where(DeviceEvent.device_id == move_id, DeviceEvent.event_type == "TRANSFER"))
        new = db.scalar(select(Device).where(Device.serial_no == f"AR-NEW-{tag}"))
        assert new and new.customer_id == garam.customer_id and new.model
        assert db.scalar(select(Device).where(Device.serial_no == f"AR-GONE-{tag}")).status == "ACTIVE"  # 삭제·비활성 없음
        reqs = list(db.scalars(select(MasterChangeRequest).where(MasterChangeRequest.source == "LEDGER", MasterChangeRequest.reason.contains(tag))))
        assert len(reqs) == 3 and all(x.status == "APPLIED" for x in reqs)
    again = admin.post("/api/admin/asset-reconcile/apply", json={"token": rep["token"], "keys": keys}).json()
    assert again["applied"] == 0 and all(x["status"] == "SKIPPED" for x in again["results"])  # 이미 반영된 행은 다시 하지 않음


def test_stale_preview_is_not_applied(admin):
    """미리보기 이후 DB 가 바뀐 행은 반영하지 않는다."""
    tag = uuid.uuid4().hex[:6].upper()
    daon, garam = _cust("다온의원"), _cust("가람내과의원")
    with SessionLocal() as db:
        d = Device(org_id=daon.org_id, customer_id=daon.customer_id, model="BC-760", serial_no=f"AR-ST-{tag}", status="ACTIVE")
        db.add(d)
        db.commit()
        did = d.device_id
    rep = admin.post("/api/admin/asset-reconcile/preview",
                     files={"file": ("l.xlsx", _ledger([("혈액학", "M", "혈액학분석기, BC-760", f"AR-ST-{tag}", "가람내과의원", "")]))}).json()
    key = rep["items"][0]["actions"][0]["key"]
    with SessionLocal() as db:  # 그 사이 다른 경로로 이미 가람내과의원으로 옮겨짐
        db.get(Device, did).customer_id = garam.customer_id
        db.commit()
    out = admin.post("/api/admin/asset-reconcile/apply", json={"token": rep["token"], "keys": [key]}).json()
    assert out["applied"] == 0 and out["results"][0]["status"] == "SKIPPED"


def test_date_converted_serial_is_not_registered(admin):
    """엑셀이 S/N 을 날짜로 바꾼 칸은 신규 등록 후보가 아니라 'S/N 손상'으로 분류."""
    from datetime import datetime
    data = _ledger([("생화학", "Hitachi", "생화학분석기, 3100(ID", datetime(2295, 4, 1), "가람내과의원", "임대")])
    rep = admin.post("/api/admin/asset-reconcile/preview", files={"file": ("l.xlsx", data)}).json()
    (it,) = rep["items"]
    assert it["category_code"] == "NO_SN" and not it["actions"] and "날짜" in it["sn_issue"]
