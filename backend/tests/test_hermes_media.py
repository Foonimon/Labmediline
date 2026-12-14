"""Owner 2026-12-14: Hermes 중앙 채팅 사진 주고받기 — Owner 사진 업로드·Hermes 비전 전달, Hermes 원본 쪽 보기(view_page)·Owner 에게 첨부(show_to_owner). 합성."""
import io
import json
import time

import httpx
from PIL import Image

from app import hermes_bridge as hb
from tests.conftest import client_for
from tests.test_hermes_bridge import cfg, rpc  # noqa: F401
from tests.test_hermes_owner_actions import _call, _running_instruct
from tests.test_sr_force_approve import _import, _pick
from tests.test_sr_transcript import slide


def _png():
    b = io.BytesIO(); Image.new("RGB", (3000, 1200), (200, 30, 30)).save(b, "PNG"); return b.getvalue()


def test_owner_photo_upload_and_sent_to_hermes(cfg, monkeypatch):
    c = cfg
    staff = client_for("staff.a@demo.local")
    assert staff.post("/api/admin/hermes/upload", files={"file": ("a.png", _png(), "image/png")}).status_code == 403
    assert c.post("/api/admin/hermes/upload", files={"file": ("x.txt", b"not image", "text/plain")}).status_code == 422
    r = c.post("/api/admin/hermes/upload", files={"file": ("a.png", _png(), "image/png")})
    assert r.status_code == 200, r.text
    iid = r.json()["image_id"]
    img = c.get(f"/api/admin/hermes/image/{iid}")
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
    assert max(Image.open(io.BytesIO(img.content)).size) == 2000                     # 긴 변 2000px 로 줄여 보관
    assert staff.get(f"/api/admin/hermes/image/{iid}").status_code == 403
    sent = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        sent.update(json=json)
        return httpx.Response(200, json={"choices": [{"message": {"content": "사진 확인"}}], "usage": {}}, request=httpx.Request("POST", url))
    monkeypatch.setattr(hb.httpx, "post", fake_post)
    assert c.post("/api/admin/hermes/instruct", json={"text": "이 사진 봐줘", "images": ["0" * 32]}).status_code == 422
    j = c.post("/api/admin/hermes/instruct", json={"text": "이 사진 봐줘", "images": [iid]}).json()
    for _ in range(100):
        res = c.get(f"/api/admin/hermes/instruct/{j['job_id']}").json()
        if res["status"] in ("SUCCEEDED", "FAILED", "QUARANTINED"):
            break
        time.sleep(0.1)
    assert res["status"] == "SUCCEEDED" and res["images"] == [iid]
    last = sent["json"]["messages"][-1]["content"]
    assert isinstance(last, list) and last[0]["type"] == "text" and last[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_hermes_view_page_and_show_to_owner(cfg):
    admin = client_for("admin@demo.local")
    d, c, _ = _pick()
    res = _import(admin, [slide({"hospital": "[판독불명]", "repair": "합성 조치", "date": "2026년 1월 11일"})])
    cid = res["candidates"][0]
    err, msg = _call(cfg, "show_to_owner", {"items": [{"candidate_id": cid}]})
    assert err                                                                          # Owner 지시 처리 중이 아니면 거부
    jid = _running_instruct()
    try:
        r = rpc(cfg, "tools/call", {"name": "owner_action", "arguments": {"name": "view_page", "arguments": {"candidate_id": cid}}}).json()["result"]
        assert not r["isError"] and [x["type"] for x in r["content"]] == ["text", "image"] and r["content"][1]["mimeType"] == "image/jpeg"
        assert "_images" not in json.loads(r["content"][0]["text"])
        err, out = _call(cfg, "show_to_owner", {"items": [{"candidate_id": cid, "caption": "병원명 확인 부탁"}, {"document_id": res["document_id"], "page": 99}]})
        assert not err and out["shown"] == 1 and len(out["skipped"]) == 1, out
        from app.db import SessionLocal
        from app.models import WorkJob
        with SessionLocal() as db:
            att = (db.get(WorkJob, jid).checkpoint or {})["attachments"]
            assert att[0]["candidate_id"] == cid and att[0]["caption"] == "병원명 확인 부탁" and att[0]["url"].endswith("/pages/1/image")
            assert all("_images" not in json.dumps(v) for v in ((db.get(WorkJob, jid).checkpoint or {}).get("owner_actions") or {}).values())
        assert admin.get(att[0]["url"]).status_code == 200                               # Owner 화면에서 그 이미지 열람
    finally:
        from app.db import SessionLocal
        from app.models import WorkJob
        with SessionLocal() as db:
            db.get(WorkJob, jid).status = "SUCCEEDED"; db.commit()


def test_long_history_is_trimmed_not_rejected(cfg, monkeypatch):
    """Owner 2026-12-14 '목록은 40개 이하여야 함(42개)' 오류: 긴 대화도 거부하지 않고 서버가 최근 20개만 사용."""
    sent = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        sent.update(json=json)
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}], "usage": {}}, request=httpx.Request("POST", url))
    monkeypatch.setattr(hb.httpx, "post", fake_post)
    hist = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"합성 {i}"} for i in range(42)]
    r = cfg.post("/api/admin/hermes/instruct", json={"text": "이어서", "history": hist})
    assert r.status_code == 200, r.text
    for _ in range(100):
        res = cfg.get(f"/api/admin/hermes/instruct/{r.json()['job_id']}").json()
        if res["status"] in ("SUCCEEDED", "FAILED", "QUARANTINED"):
            break
        time.sleep(0.1)
    assert res["status"] == "SUCCEEDED" and len(sent["json"]["messages"]) == 1 + 20 + 1   # system + 최근 20 + 이번 지시
