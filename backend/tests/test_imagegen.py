"""지시서 §19 (2026-12-16): 이미지 생성 — 운영 미활성 기본(BLOCKED, 호출 없음), 켜면 실제 이미지 파일·본인만·비용 상한 정산,
이미지가 오지 않으면 실패(가짜 이미지 없음). MockTransport 만."""
import base64
import json

import httpx
from sqlalchemy import select

from app import imagegen
from app.config import get_settings
from app.db import SessionLocal
from app.harness import tools
from app.models import ContextUsage, User
from app.security import allowed_customer_ids
from tests.conftest import client_for

PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64).decode()


def _ctx(db):
    u = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
    return tools.ToolContext(db=db, user=u, allowed=allowed_customer_ids(db, u), trace_id="img-test"), u


def test_blocked_by_default_no_external_call(monkeypatch):
    calls = []
    monkeypatch.setattr(imagegen, "TRANSPORT", httpx.MockTransport(lambda req: (calls.append(1), httpx.Response(500))[1]))
    assert imagegen.status()["enabled"] is False
    with SessionLocal() as db:
        ctx, _u = _ctx(db)
        r = tools.execute(ctx, "generate_image", {"prompt": "합성 장비 관리 안내 포스터"})
        assert r["status"] == "BLOCKED" and "Owner 승인" in r["error"] and calls == []
        monkeypatch.setattr(get_settings(), "image_gen_enabled", True)                 # 켜도 모델·단가 없으면 여전히 BLOCKED
        assert tools.execute(ctx, "generate_image", {"prompt": "합성 포스터"})["status"] == "BLOCKED" and calls == []


def test_enabled_with_mock_creates_real_file_and_records_cost(monkeypatch):
    s = get_settings()
    for k, v in {"image_gen_enabled": True, "image_gen_model": "synthetic-image-model", "image_gen_price_usd": 0.04,
                 "test_ai_enabled": True, "test_ai_gemini_api_key": "synthetic-key", "gemini_daily_budget_usd": 10}.items():
        monkeypatch.setattr(s, k, v)
    seen = []

    def ok(req):
        seen.append(json.loads(req.content))
        assert req.url.path.endswith("/models/synthetic-image-model:generateContent")
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "합성 설명"}, {"inlineData": {"mimeType": "image/png", "data": PNG}}]}}]})
    monkeypatch.setattr(imagegen, "TRANSPORT", httpx.MockTransport(ok))
    with SessionLocal() as db:
        ctx, u = _ctx(db)
        r = tools.execute(ctx, "generate_image", {"prompt": "합성 장비 관리 안내 인포그래픽"})
        assert r["status"] == "OK", r
        f = r["records"][0]
        assert f["format"] == "IMAGE" and f["db_registered"] is False and f["model"] == "synthetic-image-model" and f["caption"] == "합성 설명"
        assert seen[0]["generationConfig"]["responseModalities"] == ["TEXT", "IMAGE"]
        paid = [x for x in db.scalars(select(ContextUsage)) if (x.breakdown or {}).get("purpose") == "image" and (x.breakdown or {}).get("mode") == "PAID"]
        assert paid                                                                          # 하루 상한 경로로 정산 기록
        # 재편집: 방금 만든 본인 이미지를 함께 보냄
        r2 = tools.execute(ctx, "generate_image", {"prompt": "배경을 흰색으로", "edit_file_id": f["file_id"]})
        assert r2["status"] == "OK" and any("inline_data" in p for p in seen[-1]["contents"][0]["parts"])
        db.commit()
    a = client_for("staff.a@demo.local")
    got = a.get(f["url"])
    assert got.status_code == 200 and got.headers["content-type"].startswith("image/png")
    assert client_for("staff.b@demo.local").get(f["url"]).status_code == 404                # 본인만
    monkeypatch.setattr(imagegen, "TRANSPORT", httpx.MockTransport(lambda req: httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "그릴 수 없음"}]}}]})))
    with SessionLocal() as db:
        ctx, _u = _ctx(db)
        r3 = tools.execute(ctx, "generate_image", {"prompt": "합성 이미지"})
        assert r3["status"] == "ERROR" and "가짜 이미지" in r3["error"]                      # 이미지 없으면 성공 표시 없음
