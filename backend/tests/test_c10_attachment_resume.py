"""C10 (A33 §2.2 / A33-ATT-02): Cal 첨부 → 동명 거래처 선택 → 최초 첨부 분석 업무로 복귀."""
import io
import time
import uuid

from PIL import Image, ImageDraw

from app.db import SessionLocal
from app.models import ChatSession
from tests.test_h01_s014 import scenario, send  # noqa: F401


def _png():
    im = Image.new("RGB", (900, 300), "white")
    ImageDraw.Draw(im).text((20, 20), f"CALIBRATION {uuid.uuid4().hex[:8]} GLU OK", fill="black")
    buf = io.BytesIO(); im.save(buf, "PNG")
    return buf.getvalue()


def test_cal_attachment_choice_returns_to_original_analysis(scenario):  # noqa: F811
    data, staff, _ = scenario
    sid = staff.post("/api/sessions", json={}).json()["session_id"]
    up = staff.post(f"/api/sessions/{sid}/attachments", data={"data_type": "AUTO", "hint": "Cal 결과"},
                    files=[("files", (f"cal-{uuid.uuid4().hex[:6]}.png", _png(), "image/png"))])
    assert up.status_code == 200, up.text
    doc = up.json()["items"][0]["document_id"]
    for _ in range(90):
        st = staff.get(f"/api/sessions/{sid}/attachments/{doc}").json()
        if st["status"] not in ("QUEUED", "PROCESSING"):
            break
        time.sleep(1)
    original = f"{data['common']} Cal 결과 올렸어 확인해줘"
    first = send(staff, sid, original)
    assert first["status"] == "NEEDS_INPUT", first
    blocks = first["assistant_message"]["content_blocks"] if "assistant_message" in first else \
        [m for m in staff.get(f"/api/sessions/{sid}/messages").json()["items"] if m["role"] == "assistant"][-1]["content_blocks"]
    opts = {o["customer_id"] for o in blocks["options"]}
    assert {data["ref"], data["other"]} <= opts  # 동명 거래처는 되묻기
    task_id = blocks["task"]["task_id"]

    second = send(staff, sid, "합성새봄 선택", choice={"customer_id": data["ref"], "task_id": task_id})
    assert second["status"] in ("COMPLETED", "NEEDS_INPUT"), second
    answer = [m for m in staff.get(f"/api/sessions/{sid}/messages").json()["items"] if m["role"] == "assistant"][-1]
    b = answer["content_blocks"]
    assert b["task"]["task_id"] == task_id and b["task"]["original_request"] == original  # 같은 업무 재개
    assert b["task"]["selection"]["customer_id"] == data["ref"]
    atts = (b.get("evidence") or {}).get("attachments") or []
    assert any(a["document_id"] == doc for a in atts), "최초 첨부 분석으로 복귀해야 함"
    # 회귀(A33 §19): 장비 목록만 답하지 않고 첨부 분석을 먼저 다루며, 모델 번호 줄을 수치로 오인해 차단하지 않음
    body = answer["content"]
    assert "첨부 자료 확인" in body
    if "등록 장비" in body:
        assert body.index("첨부 자료 확인") < body.index("등록 장비")
    assert "[검증 차단" not in body, body
    with SessionLocal() as db:
        ctx = db.get(ChatSession, uuid.UUID(sid)).context
    assert ctx["customer_id"] == data["ref"] and not ctx.get("pending_task")
