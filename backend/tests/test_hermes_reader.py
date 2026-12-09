"""Owner 2026-12-09: 업로드 자료(양식 제각각·손글씨) Hermes 판독 → 후보 새 버전(원본 확인 전) → Owner 확인 후 승인 가능. 합성 데이터만, Hermes 는 모의."""
import io
import json
import time
import uuid

import httpx
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select

from app import hermes_bridge as hb
from app import hermes_reader as hr
from app import jobs
from app.config import get_settings
from app.db import SessionLocal
from app.models import ExtractedField, RecordCandidate, WorkJob
from tests.conftest import client_for


def _scan():
    im = Image.new("RGB", (1200, 700), "white")
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 34)
    except OSError:
        font = ImageFont.load_default()
    tok = uuid.uuid4().hex[:6].upper()
    ImageDraw.Draw(im).text((40, 60), f"SERVICE REPORT {tok}\nDATE 2026-11-20\nMODEL DPH-20\nACTION reagent line flush", fill="black", font=font)
    b = io.BytesIO(); im.save(b, "PNG")
    return b.getvalue()


def test_hermes_reads_upload_and_owner_confirms(monkeypatch):
    s = get_settings()
    for k, v in {"hermes_enabled": True, "hermes_base_url": "http://hermes.test:8642", "hermes_api_key": "k" * 20,
                 "hermes_agent_email": "admin@demo.local", "hermes_owner_email": "admin@demo.local", "hermes_vision_enabled": True, "hermes_read_enabled": True}.items():
        monkeypatch.setattr(s, k, v)
    monkeypatch.setattr(s, "hermes_auto_read", False)   # 자동 등록은 끄고 직접 대기열에
    hb.BREAKER.ok()
    admin = client_for("admin@demo.local")
    admin.post("/api/admin/hermes/kill", json={"on": False})
    r = admin.post("/api/imports", data={"data_type": "SERVICE_REPORT", "attested": "true"},
                   files={"files": (f"hand-{uuid.uuid4().hex[:6]}.png", _scan(), "image/png")})
    doc = uuid.UUID(r.json()["results"][0]["document_id"])
    for _ in range(240):
        with SessionLocal() as db:
            c = db.scalar(select(RecordCandidate).where(RecordCandidate.document_id == doc, RecordCandidate.status != "SUPERSEDED"))
            if c and c.status not in ("DRAFT", "VALIDATING"):
                break
        time.sleep(0.25)
    sent = {}

    def fake_post(url, json=None, headers=None, timeout=None):   # noqa: A002
        sent["body"] = json
        ans = {"image_seen": True, "note": "병원명 손글씨",
               "fields": {"hospital": {"value": "합성손글씨의원", "evidence": "상단 손글씨", "confidence": 0.6},
                          "visit_date": {"value": "2026-11-20", "confidence": 0.9}, "bogus_field": {"value": "x"}}}
        return httpx.Response(200, json={"choices": [{"message": {"content": "판독:\n" + __import__("json").dumps(ans, ensure_ascii=False)}}]},
                              request=httpx.Request("POST", url))
    monkeypatch.setattr(hr.httpx, "post", fake_post)
    with SessionLocal() as db:
        c = db.scalar(select(RecordCandidate).where(RecordCandidate.document_id == doc, RecordCandidate.status != "SUPERSEDED"))
        assert c.status in hr.PENDING, c.status
        assert hr.enqueue(db, c)
        db.commit()
        j = db.scalar(select(WorkJob).where(WorkJob.kind == "HERMES_READ", WorkJob.ref_id == c.candidate_id))
        hr.execute(db, j)
        j = db.get(WorkJob, j.job_id)
        assert j.checkpoint["outcome"].startswith("REVISED") and j.checkpoint["image_seen"] is True and "hospital" in j.checkpoint["fields_changed"]
        new = db.get(RecordCandidate, uuid.UUID(j.checkpoint["new_candidate_id"]))
        f = {x.field_name: x for x in db.scalars(select(ExtractedField).where(ExtractedField.candidate_id == new.candidate_id))}
        assert f["hospital"].normalized_value == "합성손글씨의원" and f["hospital"].origin == "MANUAL" and not f["hospital"].manual_verified
        assert "bogus_field" not in f                                                           # 없는 항목은 버림
    content = sent["body"]["messages"][0]["content"]
    assert isinstance(content, list) and any(p["type"] == "image_url" for p in content)          # 쪽 이미지 함께 전송
    codes = [i["code"] for i in admin.get(f"/api/candidates/{new.candidate_id}").json()["latest_case"]["items"]]
    assert "SRC-01" in codes                                                                     # 손글씨 판독값은 원본 확인 전
    with SessionLocal() as db:
        from app.models import User
        owner = db.scalar(select(User).where(User.email == "admin@demo.local"))
        out = hr.confirm(db, owner, [str(new.candidate_id)])
    assert out["confirmed"] and "hospital" in out["confirmed"][0]["fields"]
    with SessionLocal() as db:
        nid = uuid.UUID(out["confirmed"][0]["candidate_id"])
        f2 = db.scalar(select(ExtractedField).where(ExtractedField.candidate_id == nid, ExtractedField.field_name == "hospital"))
        assert f2.manual_verified
    codes2 = [i["code"] for i in admin.get(f"/api/candidates/{nid}").json()["latest_case"]["items"]]
    assert not any(c == "SRC-01" and "hospital" in str(c) for c in codes2)
    hb.BREAKER.ok()


def test_reading_is_held_by_default(monkeypatch):
    """K3 보류: 기본값이면 자동·요청 판독 모두 대기열에 들어가지 않는다."""
    import pytest
    s = get_settings()
    monkeypatch.setattr(s, "hermes_read_enabled", False)
    with SessionLocal() as db:
        c = db.scalar(select(RecordCandidate).where(RecordCandidate.document_id.is_not(None)).limit(1))
        with pytest.raises(hr.Held):
            hr.enqueue(db, c)
        from app.models import Document
        assert hr.auto_after_extract(db, db.get(Document, c.document_id)) == 0
