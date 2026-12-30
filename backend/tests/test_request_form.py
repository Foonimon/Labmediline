"""장비 설치·AS 신청서(엑셀) 만들기·읽기. 합성 자료만 쓴다."""
import io
import zipfile
from datetime import date, datetime, timedelta

import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.workbook.defined_name import DefinedName

from app import request_form as rf
from app.config import get_settings
from app.harness.practical import KST
from app.service_requests import RequestIn

DAY = datetime.now(KST).date() + timedelta(days=3)
FILLED = {"hospital": "가상시험병원", "department": "검사실", "requester": "시험신청인", "phone": "010-0000-0000", "email": "test@example.com",
          "address": "가상시 시험로 1", "model": "TEST-100", "pre_visit": "필요", "want_guide": "받기", "location": "2층", "error_code": "007", "category": "고장·이상",
          "device_state": "검사 불가(긴급)", "occurred": "어제부터 가끔", "symptom": "- 전원이 켜지지 않음\n- 소리가 남", "tried": "전원을 다시 켬",
          "visit1_date": DAY, "visit1_part": "오전", "visit2_date": DAY + timedelta(days=1), "visit2_part": "오후", "visit_note": "점심시간 제외", "consent": "동의함"}


def _save(wb) -> bytes:
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _cell(wb, field):
    sheet, ref = next(wb.defined_names["rq_" + field].destinations)
    return wb[sheet][ref.replace("$", "")]


def _fill(values: dict) -> bytes:
    wb = load_workbook(io.BytesIO(rf.build()))
    for k, v in values.items():
        _cell(wb, k).value = v
    return _save(wb)


def _rezip(data: bytes, change) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as a, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as b:
        for n in a.namelist():
            b.writestr(n, change(n, a.read(n)))
    return out.getvalue()


def test_layout():
    wb = load_workbook(io.BytesIO(rf.build()))
    ws = wb.active
    assert wb.sheetnames == ["장비 설치·AS 신청서"] and str(ws.page_setup.paperSize) == "9" and ws.page_setup.orientation == "portrait"
    assert ws.sheet_properties.pageSetUpPr.fitToPage and ws.page_setup.fitToHeight == 1 and ws.print_area
    assert ws.protection.sheet and not ws.protection.password
    names = {n.removeprefix("rq_") for n in wb.defined_names}
    assert names == set(RequestIn.model_fields) - {"client_key"}
    inputs = {_cell(wb, n).coordinate for n in names}
    merged = {c for r in ws.merged_cells.ranges if r.start_cell.coordinate in inputs for row in ws[r.coord] for c in [x.coordinate for x in row]}
    assert {c.coordinate for row in ws.iter_rows() for c in row if not c.protection.locked} == inputs | merged
    for n in names:   # 필수 표시가 RequestIn 과 같다
        label = ws.cell(_cell(wb, n).row, _cell(wb, n).column - 1)
        if n != "consent":
            assert label.value.endswith("*") == RequestIn.model_fields[n].is_required(), n
    lists = {str(d.sqref): d.formula1 for d in ws.data_validations.dataValidation if d.type == "list"}
    assert len(lists) == 7 and lists[_cell(wb, "visit1_part").coordinate] == '"오전,오후"'
    assert _cell(wb, "phone").number_format == _cell(wb, "error_code").number_format == "@"
    text = "\n".join(str(c.value) for row in ws.iter_rows() for c in row if c.value)
    assert f"신청일부터 {get_settings().public_request_retention_days}일" in text and "환자 정보는 적지 마세요" in text and "온라인 신청 화면" in text


def test_round_trip():
    got = rf.parse(_fill(FILLED))
    assert "consent" not in got and set(got) == set(FILLED) - {"consent"}
    assert all(isinstance(v, str) for v in got.values())
    assert (got["category"], got["device_state"], got["visit1_part"], got["visit2_part"]) == ("FAILURE", "STOPPED", "AM", "PM")
    assert got["pre_visit"] == "YES" and got["want_guide"] == "true" and got["phone"] == "010-0000-0000" and got["error_code"] == "007"
    assert got["symptom"] == FILLED["symptom"]
    body = RequestIn.model_validate({**got, "client_key": "k" * 16, "consent": True})
    assert body.visit1_date == DAY and body.want_guide


def test_numbers():
    got = rf.parse(_fill({"location": 12345.0, "model": 12.5, "error_code": 7, "phone": 1000000000, "department": True}))
    assert got == {"location": "12345", "model": "12.5", "error_code": "7", "phone": "01000000000"}


@pytest.mark.parametrize("v,want", [(date(2027, 1, 5), "2027-01-05"), (datetime(2027, 1, 5, 9, 30), "2027-01-05"), ("2027-01-05", "2027-01-05"),
                                    ("2027.1.5", "2027-01-05"), ("2027/01/05", "2027-01-05"), ("2027년 1월 5일(화)", "2027-01-05"), ("20270105", "2027-01-05"),
                                    (20270105, None), ("2027-13-05", None), ("다음 주", None), ("1/5", None), (-5, None), (1e300, None)])
def test_dates(v, want):
    assert rf.parse(_fill({"visit1_date": v})).get("visit1_date") == want


def test_date_as_serial_number():
    wb = load_workbook(io.BytesIO(rf.build()))
    c = _cell(wb, "visit1_date")
    c.value, c.number_format = 46027, "General"
    assert rf.parse(_save(wb)) == {"visit1_date": "2026-01-05"}


def test_unmapped_choice_omitted():
    got = rf.parse(_fill({"category": "아무거나", "device_state": "사용  가능 ", "visit1_part": "저녁", "visit2_part": 1}))
    assert got == {"device_state": "USABLE"}


def test_blank_form():
    assert rf.parse(rf.build()) == {}


def test_long_and_control_text():
    got = rf.parse(_fill({"symptom": "가" * 5000, "hospital": " 가상\n병원\u202e\u200b ", "tried": "한 줄_x000D_\n두 줄", "department": "   "}))
    assert len(got["symptom"]) == 2000 and got["hospital"] == "가상 병원" and got["tried"] == "한 줄\n두 줄" and "department" not in got


def test_formulas_never_returned():
    assert rf.parse(_fill({"hospital": "=1+1", "symptom": '=HYPERLINK("http://example.com")', "visit1_date": "=TODAY()"})) == {}
    wb = load_workbook(io.BytesIO(rf.build()))
    c = _cell(wb, "hospital")
    c.value = "=cmd()"
    c.data_type = "s"   # 글자로 저장된 수식 모양
    e = _cell(wb, "model")
    e.value = "#N/A"
    assert rf.parse(_save(wb)) == {}


@pytest.mark.parametrize("data", [b"", b"not a zip", b"\xd0\xcf\x11\xe0" + b"0" * 600, b"PK\x03\x04broken"])
def test_not_xlsx(data):
    with pytest.raises(rf.FormError, match="열 수 없습니다"):
        rf.parse(data)


def test_foreign_files():
    wb = Workbook()
    wb.active["A1"] = "다른 파일"
    with pytest.raises(rf.FormError, match="양식이 아닙니다"):
        rf.parse(_save(wb))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("a.txt", "x")
    with pytest.raises(rf.FormError, match="열 수 없습니다"):
        rf.parse(out.getvalue())


@pytest.mark.parametrize("ref", ["'[1]장비 설치·AS 신청서'!$B$7", "'장비 설치·AS 신청서'!$A$1:$D$40", "'장비 설치·AS 신청서'!$B$1048576", "'없는 시트'!$B$7", "#REF!", "1+1"])
def test_bad_name_targets(ref):
    wb = load_workbook(io.BytesIO(rf.build()))
    wb.defined_names["rq_hospital"] = DefinedName("rq_hospital", attr_text=ref)
    with pytest.raises(rf.FormError):
        rf.parse(_save(wb))


def test_renamed_sheet_and_merged_name():
    wb = load_workbook(io.BytesIO(_fill({"hospital": "가상시험병원", "address": "가상시 시험로 1"})))
    row = _cell(wb, "address").row
    wb.active.title = "it's 작성본"
    for d in wb.defined_names.values():   # 엑셀은 시트 이름을 바꾸면 이름 정의도 고친다
        d.attr_text = d.attr_text.replace("장비 설치·AS 신청서", "it''s 작성본")
    wb.defined_names["rq_address"].attr_text = f"'it''s 작성본'!$B${row}:$D${row}"
    assert rf.parse(_save(wb)) == {"hospital": "가상시험병원", "address": "가상시 시험로 1"}


def test_too_large_and_bombs():
    with pytest.raises(rf.FormError, match="너무 큽니다"):
        rf.parse(b"0" * (rf.MAX_BYTES + 1))
    form = rf.build()
    bomb = _rezip(form, lambda n, b: b + b" " * 50_000_000 if n.endswith("sheet1.xml") else b)
    assert len(bomb) < rf.MAX_BYTES
    with pytest.raises(rf.FormError, match="너무 큽니다"):
        rf.parse(bomb)
    many = io.BytesIO(form)
    with zipfile.ZipFile(many, "a") as z:
        for i in range(rf.MAX_ENTRIES):
            z.writestr(f"x{i}", b"")
    with pytest.raises(rf.FormError, match="너무 큽니다"):
        rf.parse(many.getvalue())


def test_bomb_with_false_header_size():
    """목록에 크기를 작게 속여 적은 압축 폭탄."""
    bomb = _rezip(rf.build(), lambda n, b: b + b" " * 50_000_000 if n.endswith("sheet1.xml") else b)
    with zipfile.ZipFile(io.BytesIO(bomb)) as z:
        size = next(i.file_size for i in z.infolist() if i.filename.endswith("sheet1.xml"))
    with pytest.raises(rf.FormError):
        rf.parse(bomb.replace(size.to_bytes(4, "little"), (1000).to_bytes(4, "little")))


@pytest.mark.parametrize("enc", ["utf-8", "utf-16"])
def test_entity_declaration_rejected(enc):
    dtd = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>'.encode(enc)
    with pytest.raises(rf.FormError):
        rf.parse(_rezip(rf.build(), lambda n, b: dtd if n.endswith("workbook.xml") else b))


def test_xml_disguised_as_image():
    """시트 XML 을 그림 확장자로 바꿔도 XML 한도를 적용한다. 진짜 그림은 한도에 넣지 않는다."""
    form = rf.build()
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(form)) as a, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as b:
        for n in a.namelist():
            d = a.read(n).replace(b"sheet1.xml", b"sheet1.png")
            b.writestr(n.replace("sheet1.xml", "sheet1.png"), d + b" " * rf.MAX_XML if "sheet1.xml" in n else d)
    with pytest.raises(rf.FormError, match="너무 큽니다"):
        rf.parse(out.getvalue())
    photo = io.BytesIO(form)
    with zipfile.ZipFile(photo, "a") as z:
        z.writestr("xl/media/image1.png", b"\x89PNG\r\n" + b"0" * (rf.MAX_XML + 1))
    assert rf.parse(photo.getvalue()) == {}


def test_first_form_without_pre_visit_still_reads():
    """2026-12-23 처음 나간 양식(사전 방문 칸 없음)도 읽는다."""
    wb = load_workbook(io.BytesIO(_fill({"hospital": "가상병원"})))
    del wb.defined_names["rq_pre_visit"]
    b = io.BytesIO()
    wb.save(b)
    assert rf.parse(b.getvalue()) == {"hospital": "가상병원"}


def test_type_is_decided_by_form_alone():
    from app.service_requests import type_of
    for label, code, kind in (("설치 요청 - 신규 설치", "NEW", "INSTALL"), ("설치 요청 - 이전·재설치", "MOVE", "INSTALL"), ("AS 요청 - 고장·이상", "FAILURE", "AS"),
                              ("AS 요청 - 정기 점검", "PM", "AS"), ("이전·재설치", "MOVE", "INSTALL")):   # 마지막은 예전 양식
        got = rf.parse(_fill({"category": label}))["category"]
        assert got == code and type_of(got) == kind
    wb = load_workbook(io.BytesIO(rf.build()))
    f = next(d.formula1 for d in wb.active.data_validations.dataValidation if str(d.sqref) == _cell(wb, "category").coordinate)
    assert "설치 요청 - 신규 설치" in f and "AS 요청 - 고장·이상" in f and len(f) <= 257   # 엑셀 목록 한도 255자 + 따옴표
