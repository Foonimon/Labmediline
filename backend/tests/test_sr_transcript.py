"""SR 전산화본(PPT)+원본 PDF 가져오기 → 지정 검토자 검수·승인 (합성 데이터, 격리 QA DB, 외부 호출 없음)."""
import io
import uuid
import zipfile

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.ingest import storage
from app.models import Customer, Device, PracticalTask, RecordCandidate, ServiceReport, User
from app.sr_transcript import clean_date, parse_pptx
from tests.conftest import client_for

E = 9525


def _sp(i, x, y, w, h, text, color):
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="{text[:20]}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x*E}" y="{y*E}"/><a:ext cx="{w*E}" cy="{h*E}"/></a:xfrm><a:prstGeom prst="rect"/></p:spPr>'
            f'<p:txBody><a:bodyPr/><a:p><a:r><a:rPr><a:solidFill><a:srgbClr val="{color}"/></a:solidFill></a:rPr><a:t>{text}</a:t></a:r></a:p></p:txBody></p:sp>')


def _line(i, x, y, w, h):
    return (f'<p:cxnSp><p:nvCxnSpPr><p:cNvPr id="{i}" name="양식 선 / 체크 표시"/><p:cNvCxnSpPr/><p:nvPr/></p:nvCxnSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x*E}" y="{y*E}"/><a:ext cx="{w*E}" cy="{h*E}"/></a:xfrm><a:prstGeom prst="line"/></p:spPr></p:cxnSp>')


NSDECL = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
          'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')


def slide(values: dict, single_date=False, check_x=233):
    V, L = "163C66", "000000"
    sh = [_sp(2, 76, 132, 53, 20, "장비명", L), _sp(3, 76, 190, 53, 20, "병원명", L), _line(4, check_x + 1, 92, 4, 4), _line(5, check_x + 5, 82, 9, 13)]
    sh.append(_sp(6, 82, 880, 41, 20, "날짜", L) if single_date else _sp(6, 76, 872, 53, 20, "의뢰일", L))
    pos = {"device_name": (158, 132), "hospital": (158, 190), "serial": (540, 163), "symptom": (52, 278), "repair": (52, 416),
           "part": (266, 682), "date": (158, 880) if single_date else (158, 904), "engineer": (561, 905)}
    for n, (k, v) in enumerate(values.items(), 10):
        x, y = pos[k]
        sh.append(_sp(n, x, y, 120, 20, v, V))
    sh.append(_sp(40, 40, 965, 109, 22, "(주)합성발행처", L))
    return f'<p:sld {NSDECL}><p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>{"".join(sh)}</p:spTree></p:cSld></p:sld>'


def make_pptx(slides: list[str]) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        ids = "".join(f'<p:sldId id="{256+i}" r:id="rId{i+1}"/>' for i in range(len(slides)))
        z.writestr("ppt/presentation.xml", f'<p:presentation {NSDECL}><p:sldIdLst>{ids}</p:sldIdLst></p:presentation>')
        rels = "".join(f'<Relationship Id="rId{i+1}" Type="slide" Target="slides/slide{i+1}.xml"/>' for i in range(len(slides)))
        z.writestr("ppt/_rels/presentation.xml.rels", f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{rels}</Relationships>')
        for i, s in enumerate(slides, 1):
            z.writestr(f"ppt/slides/slide{i}.xml", s)
    return b.getvalue()


def make_pdf(n: int) -> bytes:
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join(f"{3+i} 0 R" for i in range(n)), n)]
    objs += [f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 280] /Contents {3+n} 0 R >>" for _ in range(n)]
    objs.append("<< /Length 0 >>\nstream\n\nendstream")
    out, offs = b"%PDF-1.4\n%" + uuid.uuid4().hex.encode() + b"\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out)); out += f"{i} 0 obj\n{o}\nendobj\n".encode()
    x = len(out)
    out += f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offs)
    out += f"trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n".encode()
    return out


@pytest.fixture
def setup():
    with SessionLocal() as db:
        reviewer = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        # 데모 조직의 장비만, 고정 순서로(이전: 정렬 없는 첫 행 — 행이 갱신되면 다른 합성 조직 장비가 뽑혀 순서 의존 실패)
        d, c = db.execute(select(Device, Customer).join(Customer, Customer.customer_id == Device.customer_id)
                          .where(Device.status == "ACTIVE", Device.org_id == reviewer.org_id).order_by(Device.device_code).limit(1)).first()
        return {"device": d, "customer": c, "reviewer_id": str(reviewer.user_id)}


def test_parse_and_clean_date():
    pages = parse_pptx(make_pptx([slide({"hospital": "합성병원", "date": "2026년 1월 5일"}), slide({"date": "[2026년 추정] 1월 6일"}, single_date=True, check_x=411)]))
    assert [p["layout"] for p in pages] == ["REQ_DONE", "SINGLE_DATE"]
    assert [w["type"] for w in pages[0]["work_types"] if w["mark"] == "CHECKED"] == ["PM"]
    assert [w["type"] for w in pages[1]["work_types"] if w["mark"] == "CHECKED"] == ["REPAIR"]
    assert pages[0]["fields"]["completed_on"] == "2026년 1월 5일" and pages[1]["fields"]["written_on"].startswith("[2026년 추정]")
    assert clean_date("2026년 1월 5일") == "2026-01-05" and clean_date("[2026년 추정] 1월 6일") is None
    assert clean_date("2026년 2월 30일") is None and clean_date("2999년 1월 1일") is None   # 없는 날짜·미래 날짜는 해석 안 함


def test_xml_entity_rejected():
    bad = make_pptx([slide({})]).replace(b"", b"")
    b = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(bad)) as src, zipfile.ZipFile(b, "w") as z:
        for n in src.namelist():
            data = src.read(n)
            if n.endswith("slide1.xml"):
                data = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]>' + data
            z.writestr(n, data)
    from app.sr_transcript import TranscriptError
    with pytest.raises(TranscriptError):
        parse_pptx(b.getvalue())


def test_import_review_and_approve_by_designated_reviewer(setup):
    admin, staff_a, staff_b = client_for("admin@demo.local"), client_for("staff.a@demo.local"), client_for("staff.b@demo.local")
    s = setup
    ok_slide = slide({"device_name": s["device"].model, "hospital": s["customer"].canonical_name, "serial": s["device"].serial_no,
                      "symptom": "합성 증상", "repair": "합성 점검 조치", "part": "합성필터 x 1ea", "date": "2026년 1월 5일", "engineer": "합성기사"})
    unread_slide = slide({"device_name": "[판독불명]", "hospital": "[판독불명] 내과", "repair": "합성 조치", "date": "[2026년 추정] 1월 6일"},
                         single_date=True, check_x=411)
    pdf = make_pdf(2)
    r = admin.post("/api/admin/sr-transcript/import", data={"reviewer_id": s["reviewer_id"]},
                   files={"pdf": ("synthetic-sr.pdf", pdf, "application/pdf"), "pptx": ("synthetic.pptx", make_pptx([ok_slide, unread_slide]), "application/octet-stream")})
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["pages"] == 2 and len(res["candidates"]) == 2 and res["unmapped"] == 0
    c1, c2 = res["candidates"]
    # 쪽 이미지 렌더링 + 워커 자동 추출 없음(문서 1개 = 후보 1건이 되지 않음)
    assert (storage.derived_dir(res["document_id"]) / "view-2.png").exists()
    with SessionLocal() as db:
        assert db.scalar(select(RecordCandidate).where(RecordCandidate.document_id == uuid.UUID(res["document_id"])).limit(5)) is not None
        n = len(db.scalars(select(RecordCandidate).where(RecordCandidate.document_id == uuid.UUID(res["document_id"]))).all())
        assert n == 2
        task = db.get(PracticalTask, uuid.UUID(res["task_id"]))
        assert str(task.assignee_id) == s["reviewer_id"] and task.created_by != task.assignee_id   # 검토자 에이전트 '지시사항'
    # 판독불명 값은 원문 유지, 정규화 없음
    d2 = admin.get(f"/api/candidates/{c2}").json()
    f2 = {f["field_name"]: f for f in d2["fields"]}
    assert f2["hospital"]["raw_value"] == "[판독불명] 내과" and f2["hospital"]["normalized_value"] is None
    assert f2["visit_date"]["normalized_value"] is None and d2["status"] in ("NEEDS_INPUT", "FAILED")
    # 지정 검토자만 열람(다른 직원 403), 원본 쪽 이미지 열람 가능
    assert staff_b.get(f"/api/candidates/{c1}").status_code == 403
    assert staff_a.get(f"/api/candidates/{c1}").status_code == 200
    assert staff_a.get(f"/api/sources/documents/{res['document_id']}/pages/1/image").status_code == 200
    assert staff_b.get(f"/api/sources/documents/{res['document_id']}/pages/1/image").status_code == 403
    q = staff_a.get("/api/sr-review/mine").json()
    assert {i["candidate_id"] for i in q["items"]} >= {c1, c2}
    # 검토자가 원본과 비교해 고치면 새 버전(검토자 지정 유지)
    rv = staff_a.patch(f"/api/candidates/{c2}", json={"fields": {"action": {"value": "합성 조치 확인", "verified_against_original": True}}, "reason": "원본 대조"})
    assert rv.status_code == 200, rv.text
    assert staff_a.get(f"/api/candidates/{rv.json()['candidate_id']}").status_code == 200
    # 확정 가능한 쪽은 검토자가 승인 → 정본
    d1 = staff_a.get(f"/api/candidates/{c1}").json()
    if d1["status"] == "VERIFIED":
        ap = staff_a.post(f"/api/candidates/{c1}/approve", json={"expected_version": d1["version"]})
        assert ap.status_code == 200, ap.text
        with SessionLocal() as db:
            assert db.scalar(select(ServiceReport).where(ServiceReport.candidate_id == uuid.UUID(c1))) is not None
    else:
        assert staff_b.post(f"/api/candidates/{c1}/approve", json={}).status_code == 403
    # 다른 직원은 승인 불가, 같은 원본 재가져오기 차단
    assert staff_b.post(f"/api/candidates/{c2}/approve", json={}).status_code == 403
    again = admin.post("/api/admin/sr-transcript/import", data={"reviewer_id": s["reviewer_id"]},
                       files={"pdf": ("synthetic-sr.pdf", pdf, "application/pdf"), "pptx": ("synthetic.pptx", make_pptx([ok_slide, unread_slide]), "application/octet-stream")})
    assert again.status_code == 422


def test_import_rejects_page_mismatch_and_non_admin(setup):
    admin, staff_a = client_for("admin@demo.local"), client_for("staff.a@demo.local")
    files = {"pdf": ("x.pdf", make_pdf(3), "application/pdf"), "pptx": ("x.pptx", make_pptx([slide({})]), "application/octet-stream")}
    r = admin.post("/api/admin/sr-transcript/import", data={"reviewer_id": setup["reviewer_id"]}, files=files)
    assert r.status_code == 422 and "다릅니다" in r.text
    assert staff_a.post("/api/admin/sr-transcript/import", data={"reviewer_id": setup["reviewer_id"]}, files=files).status_code == 403
