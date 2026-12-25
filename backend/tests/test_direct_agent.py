"""직접 대화형 에이전트(Owner 2026-11-30): 일반 AI 채팅 + 회사 DB 도구. 외부 호출은 MockTransport 만 사용."""
import json
import uuid

import httpx
import httpx2
import pytest

from app.config import get_settings
from app.harness import direct_agent
from app.providers import test_ai
from app.providers.base import ModelResponse
from tests.conftest import run_chat


def _last_assistant(c, sid):
    return [m for m in c.get(f"/api/sessions/{sid}/messages").json()["items"] if m["role"] == "assistant"][-1]


@pytest.fixture
def gemini_on(monkeypatch):
    s = get_settings()
    for k, v in {"chat_agent_mode": "direct", "test_ai_enabled": True, "test_ai_gemini_api_key": "synthetic-key",
                 "test_ai_users": "staff.a@demo.local,staff.b@demo.local"}.items():
        monkeypatch.setattr(s, k, v)
    yield
    direct_agent.GEMINI_TRANSPORT = None


def _gemini_script(steps):
    """steps: list of callables(messages)->assistant message dict. Records request bodies."""
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        msg = steps[min(len(seen) - 1, len(steps) - 1)](body["messages"])
        return httpx.Response(200, json={"choices": [{"message": msg}], "usage": {"prompt_tokens": 100, "completion_tokens": 20}})
    return handler, seen


def _call(name, args, cid="c1"):
    return {"role": "assistant", "content": None,
            "tool_calls": [{"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}}]}


def _last_tool(messages):
    return json.loads([m for m in messages if m["role"] == "tool"][-1]["content"])


def test_gemini_direct_uses_db_tools_and_general_knowledge(staff_a, gemini_on):
    def s1(m):
        return _call("resolve_customer", {"query": "다온"})

    def s2(m):
        cid = _last_tool(m)["records"][0]["customer_id"]
        return _call("list_devices", {"customer_id": cid}, "c2")

    def s3(m):
        models = [r["model"] for r in _last_tool(m)["records"]]
        return {"role": "assistant", "content": f"다온의원 설치 장비는 {', '.join(models)} 입니다. A1c는 당화혈색소를 뜻합니다."}
    handler, seen = _gemini_script([s1, s2, s3])
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(handler)
    sid, run = run_chat(staff_a, "다온 a1c 장비 뭐야?", provider="test_gemini")
    assert run["status"] == "COMPLETED", run
    a = _last_assistant(staff_a, sid)
    b = a["content_blocks"]
    assert b["execution_route"] == "DIRECT_AGENT" and b["provider"] == "test_gemini"
    assert [t["tool"] for t in b["evidence"]["direct_tools"]] == ["resolve_customer", "list_devices"]
    assert all(t["status"] == "OK" for t in b["evidence"]["direct_tools"])
    assert "LX-7180" in a["content"] and "당화혈색소" in a["content"] and "[제한 모드" not in a["content"]
    # 지시서 §6: 답을 고쳐 쓰지 않고 회사 DB 주장만 대조 — 기록 번호·건수 주장이 없으면 NO_DB_CLAIMS, 출처 유형 구분
    v = b["verification"]
    assert v["mode"] == "DIRECT_AGENT_FACTCHECK" and v["status"] == "NO_DB_CLAIMS" and not a["content"].startswith("[검증 차단")
    assert "COMPANY_DB" in v["source_types"] and "GENERAL" in v["source_types"] and "WEB" not in v["source_types"]
    # 모델에는 짧은 시스템 지침 + 대화 + 도구 정의만 — 회사 DB 원문을 미리 밀어 넣지 않는다
    first = seen[0]
    assert first["model"] == "gemini-3.5-flash-lite"  # Owner: Sonnet 전환 전까지 flash-lite 고정
    assert [c["status"] for c in b["agent_usage"]["calls"]] == [200, 200, 200]
    assert first["messages"][0]["role"] == "system" and len(first["messages"]) == 2
    assert {t["function"]["name"] for t in first["tools"]} >= {"resolve_customer", "search_failure_cases", "prepare_visit"}


def test_scope_is_enforced_on_tool_calls(staff_b, gemini_on):
    from app.db import SessionLocal
    from app.models import Customer
    from sqlalchemy import select
    with SessionLocal() as db:
        mir = str(db.scalar(select(Customer.customer_id).where(Customer.canonical_name == "미르병원")))

    def s1(m):
        return _call("list_devices", {"customer_id": mir})

    def s2(m):
        return {"role": "assistant", "content": "해당 거래처는 조회 권한이 없습니다."}
    handler, _ = _gemini_script([s1, s2])
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(handler)
    sid, run = run_chat(staff_b, "미르병원 장비 알려줘", provider="test_gemini")
    t = _last_assistant(staff_b, sid)["content_blocks"]["evidence"]["direct_tools"][0]
    assert t["tool"] == "list_devices" and t["status"] == "DENIED" and not t["result"]["records"]


def test_model_failure_is_reported_without_rule_engine_answer(staff_a, gemini_on, monkeypatch):
    """Owner 2026-11-30: 직접 경로 실패 시 규칙 엔진이 정상 답변처럼 대신 응답하지 않는다."""
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(lambda req: httpx.Response(503, json={}))
    monkeypatch.setattr(direct_agent, "BUSY_WAITS", (0, 0, 0))
    called = []
    monkeypatch.setattr(test_ai.TestAIProvider, "generate", lambda self, req: called.append(1) or ModelResponse(status="ERROR", provider="test_gemini"))
    sid, run = run_chat(staff_a, "다온의원 장비 알려줘", provider="test_gemini")
    assert run["status"] == "FAILED" and run["error_code"] == "DIRECT_GEMINI_HTTP_503"
    a = _last_assistant(staff_a, sid)
    assert a["content"].startswith("[AI 응답 실패]") and a["content_blocks"]["execution_route"] == "DIRECT_AGENT_FAILED"
    assert "evidence" not in a["content_blocks"] and not called  # 규칙 조회·기존 대화 경로 미실행
    assert "LX-7180" not in a["content"]


def test_timeout_budget_stops_before_external_call(staff_a, gemini_on, monkeypatch):
    calls = []
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(lambda req: calls.append(1) or httpx.Response(200, json={}))
    monkeypatch.setattr(get_settings(), "chat_agent_deadline_seconds", 2)
    sid, run = run_chat(staff_a, "다온의원 장비 알려줘", provider="test_gemini")
    assert run["status"] == "FAILED" and run["error_code"] == "DIRECT_AGENT_TIMEOUT" and not calls
    assert "시간이 초과" in _last_assistant(staff_a, sid)["content"]


def test_call_timeout_moves_to_next_model(staff_a, gemini_on):
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append(body["model"])
        if body["model"] == "gemini-3.5-flash-lite":
            raise httpx.ReadTimeout("slow", request=req)
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "안녕하세요."}}]})
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(handler)
    sid, run = run_chat(staff_a, "안녕", provider="test_gemini")
    assert run["status"] == "COMPLETED", run
    b = _last_assistant(staff_a, sid)["content_blocks"]
    assert seen == ["gemini-3.5-flash-lite", "gemini-flash-lite-latest"]
    assert [c["status"] for c in b["agent_usage"]["calls"]] == ["TIMEOUT", 200]


def test_streaming_tool_calls_and_live_text(staff_a, gemini_on, monkeypatch):
    """스트리밍(SSE): 도구 호출 조각을 합치고 thought signature 를 돌려주며, 답변 조각은 실시간 텍스트로 흘린다."""
    from app.harness import live
    seen, partial = [], []
    monkeypatch.setattr(live, "set_text", lambda rid, t: partial.append(t))

    def sse(chunks):
        body = "".join(f"data: {json.dumps(c, ensure_ascii=False)}\n\n" for c in chunks) + "data: [DONE]\n\n"
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=body.encode())

    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        assert body["stream"] is True
        if len(seen) == 1:
            return sse([{"choices": [{"delta": {"role": "assistant", "tool_calls": [
                {"index": 0, "id": "c1", "type": "function", "function": {"name": "resolve_customer", "arguments": '{"query":'},
                 "extra_content": {"google": {"thought_signature": "sig1"}}}]}}]},
                {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": ' "다온"}'}}]}}]}])
        name = json.loads(body["messages"][-1]["content"])["records"][0]["name"]
        return sse([{"choices": [{"delta": {"content": f"{name}을 "}}]}, {"choices": [{"delta": {"content": "찾았습니다."}}]},
                    {"choices": [], "usage": {"prompt_tokens": 10, "completion_tokens": 5}}])
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(handler)
    sid, run = run_chat(staff_a, "다온 찾아줘", provider="test_gemini")
    assert run["status"] == "COMPLETED", run
    assert _last_assistant(staff_a, sid)["content"] == "다온의원을 찾았습니다."
    tc = seen[1]["messages"][-2]["tool_calls"][0]
    assert tc["extra_content"]["google"]["thought_signature"] == "sig1" and json.loads(tc["function"]["arguments"]) == {"query": "다온"}
    assert partial == ["다온의원을 ", "다온의원을 찾았습니다."]
    # 모델에 돌려준 도구 결과에는 내부 추적 필드가 없다
    assert "trace_id" not in seen[1]["messages"][-1]["content"]


def test_attachment_in_history_and_ocr_text_readable(staff_a, gemini_on):
    """Owner 2026-12-01: 'S/N 캡처 보낼게' → 사진 첨부 → AI 가 대화 흐름에서 첨부를 알고 OCR 원문을 읽는다."""
    import io
    import time as _t
    from PIL import Image, ImageDraw, ImageFont
    import random
    # 고정 S/N(무작위 문자열은 OCR 이 가끔 글자를 끼워 넣어 흔들림 — 예: SNR6NRT9 → SNR6ONRT9). 파일은 구석 작은 점으로 매번 다르게(중복 처리 방지).
    sn = "SNKXPA47"
    im = Image.new("RGB", (1000, 260), "white")
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 56)
    except OSError:
        font = ImageFont.load_default()
    d = ImageDraw.Draw(im)
    d.text((30, 90), f"SERIAL {sn}", fill="black", font=font)
    x = random.randint(900, 990)
    d.rectangle((x, 245, x + 2, 247), fill=(random.randint(200, 250),) * 3)
    buf = io.BytesIO(); im.save(buf, "PNG")
    sid = staff_a.post("/api/sessions", json={}).json()["session_id"]
    up = staff_a.post(f"/api/sessions/{sid}/attachments", data={"data_type": "AUTO"},
                      files=[("files", (f"clipboard-{uuid.uuid4().hex[:6]}.png", buf.getvalue(), "image/png"))])
    assert up.status_code == 200, up.text
    doc = up.json()["items"][0]["document_id"]
    for _ in range(90):
        if staff_a.get(f"/api/sessions/{sid}/attachments/{doc}").json()["status"] not in ("QUEUED", "PROCESSING"):
            break
        _t.sleep(1)
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        if len(seen) == 1:
            return httpx.Response(200, json={"choices": [{"message": _call("get_session_attachments", {})}]})
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "S/N 을 확인했습니다."}}]})
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(handler)
    r = staff_a.post("/api/v1/agent/runs", json={"session_id": sid, "text": "첨부한 파일 확인해줘", "request_id": uuid.uuid4().hex, "provider": "test_gemini"})
    run = staff_a.get(f"/api/v1/agent/runs/{r.json()['run_id']}").json()
    assert run["status"] == "COMPLETED", run
    user_turn = seen[0]["messages"][-1]["content"]
    assert seen[0]["messages"][-2]["content"].startswith("[파일 첨부:") and doc in seen[0]["messages"][-2]["content"]
    assert user_turn == "첨부한 파일 확인해줘"
    tool_res = json.loads(seen[1]["messages"][-1]["content"])
    fold = lambda t: t.upper().replace(" ", "").translate(str.maketrans("OQDILZBSG|", "0001125561"))  # noqa: E731  AF-17: OCR 혼동 문자 접어서 비교
    assert fold(sn) in fold(tool_res["records"][0]["ocr_text"])
    st = staff_a.get(f"/api/sessions/{sid}/attachments/{doc}").json()
    assert st["data_type"] == "CHAT_FILE" and st["status"] == "OCR_DONE" and st["total"] == 0  # 자동 등록 후보 없음(AI 판단)
    pv = staff_a.get(f"/api/sessions/{sid}/attachments/{doc}/preview")
    assert pv.status_code == 200 and pv.headers["content-type"] == "image/png" and pv.content[:4] == b"\x89PNG"
    from tests.conftest import client_for
    assert client_for("staff.b@demo.local").get(f"/api/sessions/{sid}/attachments/{doc}/preview").status_code == 404


def test_master_change_draft_card_attached(staff_a, gemini_on):
    from sqlalchemy import select
    from app.db import SessionLocal
    from app.models import Customer
    with SessionLocal() as db:
        cid = str(db.scalar(select(Customer.customer_id).where(Customer.canonical_name == "다온의원")))

    def s1(m):
        return _call("draft_master_change", {"operation": "CREATE_DEVICE", "customer_id": cid, "new_model": "LX-7180",
                                             "new_serial_no": "SN-SYN-" + uuid.uuid4().hex[:6], "reason": "신규 설치"})

    def s2(m):
        return {"role": "assistant", "content": "등록 초안을 만들었습니다. 카드에서 확정해 주세요."}
    handler, _ = _gemini_script([s1, s2])
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(handler)
    sid, run = run_chat(staff_a, "다온의원에 LX-7180 새로 설치했어", provider="test_gemini")
    b = _last_assistant(staff_a, sid)["content_blocks"]
    assert b["evidence"]["direct_tools"][0]["status"] == "OK", b["evidence"]["direct_tools"]
    assert b["master_change_ids"]


def test_all_staff_ai_and_no_rule_engine(staff_a, monkeypatch):
    """Owner 2026-12-01: 전 직원 AI. fixture/미지정 요청도 AI 로 실행하고, AI 가 없으면 규칙 엔진 대신 실패 안내."""
    s = get_settings()
    for k, v in {"chat_agent_mode": "direct", "chat_ai_all_staff": True, "test_ai_enabled": True,
                 "test_ai_gemini_api_key": "synthetic-key", "test_ai_users": ""}.items():
        monkeypatch.setattr(s, k, v)
    me = staff_a.get("/api/auth/me").json()
    assert [(m["family"], m["available"]) for m in me["ai_models"]] == [("Gemini", True), ("Claude", False)]
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(lambda req: httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "안녕하세요."}}]}))
    try:
        sid, run = run_chat(staff_a, "안녕", provider="fixture")
        assert run["status"] == "COMPLETED" and _last_assistant(staff_a, sid)["content_blocks"]["execution_route"] == "DIRECT_AGENT"
        monkeypatch.setattr(s, "test_ai_gemini_api_key", "")
        sid, run = run_chat(staff_a, "안녕", provider="fixture")
        a = _last_assistant(staff_a, sid)
        assert run["status"] == "FAILED" and run["error_code"] == "DIRECT_AI_NOT_CONNECTED"
        assert a["content"].startswith("[AI 응답 실패]") and "evidence" not in a["content_blocks"]
    finally:
        direct_agent.GEMINI_TRANSPORT = None


def test_unbacked_registration_claim_is_sent_back_to_model(staff_a, gemini_on):
    """Owner 2026-12-01: 실제 등록 도구 결과 없이 '등록 완료'라고 하면 서버가 모델에 한 번 되돌려 보낸다(답을 대신 쓰지 않음)."""
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        text = "내일 일정 등록을 완료했습니다." if len(seen) == 1 else "죄송합니다. 아직 등록하지 못했습니다."
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": text}}]})
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(handler)
    sid, run = run_chat(staff_a, "내일 다온의원 방문 일정 잡아줘", provider="test_gemini")
    assert len(seen) == 2 and seen[1]["messages"][-1]["content"] == direct_agent.CLAIM_CHECK
    assert _last_assistant(staff_a, sid)["content"] == "죄송합니다. 아직 등록하지 못했습니다."
    assert any(t["function"]["name"] == "apply_schedule" for t in seen[0]["tools"])  # direct 모드는 일정 쓰기 도구 제공
    assert not direct_agent.unbacked_write_claim("다온의원 장비는 3대입니다.", [])


def test_fact_check_unbacked_record_id_sent_back_then_recorded(staff_a, gemini_on):
    """지시서 §6: 조회하지 않은 기록 번호(SR-9xxx)를 답하면 서버가 한 번 되돌려 확인시키고, 고쳐진 답은 PASS/NO_DB_CLAIMS.
    끝까지 근거 없는 번호가 남으면 verification FAIL(답은 그대로 두고 화면 경고). 일반 설명은 대조하지 않는다."""
    from app.harness import fact_check
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        text = "다온의원은 SR-9871 에서 같은 증상을 조치했습니다." if len(seen) == 1 else "조회된 서비스리포트가 없어 이력은 확인 필요입니다. 일반적으로 전원부 점검이 먼저입니다."
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": text}}]})
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(handler)
    sid, run = run_chat(staff_a, "다온의원 전원 안 켜짐 예전 사례 있어?", provider="test_gemini")
    assert len(seen) == 2 and seen[1]["messages"][-1]["content"] == fact_check.FACT_CHECK.format(ids="SR-9871")
    a = _last_assistant(staff_a, sid)
    assert "SR-9871" not in a["content"] and a["content_blocks"]["verification"]["status"] == "NO_DB_CLAIMS"
    # 끝까지 지어낸 번호 → FAIL 기록(한 번만 되돌림)
    seen.clear()

    def stubborn(req):
        seen.append(json.loads(req.content))
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "SR-9871 과 DOC-0999 를 보세요. 장비는 12대입니다."}}]})
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(stubborn)
    sid2, _ = run_chat(staff_a, "다온의원 예전 사례 알려줘", provider="test_gemini")
    v = _last_assistant(staff_a, sid2)["content_blocks"]["verification"]
    assert len(seen) == 2 and v["status"] == "FAIL" and v["unbacked_ids"] == ["DOC-0999", "SR-9871"]
    # 직원이 먼저 말한 번호·실제 도구 결과에 있는 번호는 근거로 본다
    trace = [{"tool": "search_service_history", "result": {"status": "OK", "records": [{"code": "SR-0007"}, {"code": "SR-0008"}], "total": 2}}]
    assert fact_check.unbacked_ids("SR-0007 과 SR-0123 참고", trace, "직원: SR-0123 다시 봐줘") == []
    ok = fact_check.check("SR-0007 등 2건이 있습니다.", trace)
    assert ok["status"] == "PASS" and ok["unbacked_counts"] == []
    warn = fact_check.check("관련 기록은 모두 5건입니다.", trace)
    assert warn["status"] == "WARN" and warn["unbacked_counts"] == [5]
    assert fact_check.check("A1c 는 당화혈색소입니다. 아마 센서 문제일 가능성이 있습니다.", [])["status"] == "NO_DB_CLAIMS"
    assert "INFERENCE" in fact_check.check("센서 문제일 가능성이 있습니다.", [])["source_types"]


def test_ai_registers_new_device_when_user_asks(staff_a, gemini_on):
    """Owner 2026-12-01: '등록해줘' → AI 가 초안 후 submit_master_change 로 실제 등록(카드 '등록하기'와 같은 처리)."""
    from sqlalchemy import select
    from app.db import SessionLocal
    from app.models import Customer, Device
    sn = "SN-SYN-" + uuid.uuid4().hex[:8].upper()
    with SessionLocal() as db:
        cid = str(db.scalar(select(Customer.customer_id).where(Customer.canonical_name == "다온의원")))

    def s1(m):
        return _call("draft_master_change", {"operation": "CREATE_DEVICE", "customer_id": cid, "new_model": "LX-7180",
                                             "new_serial_no": sn, "reason": "신규 설치"})

    def s2(m):
        return _call("submit_master_change", {"request_id": _last_tool(m)["records"][0]["request_id"]}, "c2")

    def s3(m):
        return {"role": "assistant", "content": "장비 등록을 완료했습니다." if _last_tool(m)["status"] == "OK" else "등록하지 못했습니다."}
    handler, seen = _gemini_script([s1, s2, s3])
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(handler)
    sid, run = run_chat(staff_a, "다온의원에 LX-7180 새로 설치했어 등록해줘", provider="test_gemini")
    assert run["status"] == "COMPLETED", run
    assert _last_assistant(staff_a, sid)["content"] == "장비 등록을 완료했습니다." and len(seen) == 3  # 근거 있는 완료 주장 → 되돌림 없음
    with SessionLocal() as db:
        assert db.scalar(select(Device).where(Device.serial_no == sn)) is not None


def test_quota_429_waits_and_retries_once(staff_a, gemini_on, monkeypatch):
    calls = []
    monkeypatch.setattr(direct_agent.time, "sleep", lambda s: calls.append(("sleep", s)))

    def handler(req):
        calls.append(json.loads(req.content)["model"])
        if len([c for c in calls if isinstance(c, str)]) <= 2:
            return httpx.Response(429, json={"error": {"details": [{"retryDelay": "3s"}]}})
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "안녕하세요."}}]})
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(handler)
    sid, run = run_chat(staff_a, "안녕", provider="test_gemini")
    assert run["status"] == "COMPLETED", run
    assert calls == ["gemini-3.5-flash-lite", "gemini-flash-lite-latest", ("sleep", 3.0), "gemini-3.5-flash-lite"]


@pytest.fixture
def claude_on(monkeypatch):
    s = get_settings()
    for k, v in {"chat_agent_mode": "direct", "anthropic_chat_enabled": True, "allow_paid_api": True,
                 "anthropic_api_key": "synthetic-key", "anthropic_chat_users": "staff.a@demo.local", "web_search_provider": "anthropic"}.items():
        monkeypatch.setattr(s, k, v)
    yield
    direct_agent.CLAUDE_TRANSPORT = None


def test_claude_hidden_unless_enabled(staff_a):
    assert all(x["provider"] != "claude" for x in staff_a.get("/api/auth/me").json().get("test_ai") or [])


def _anthropic_sse(n, stop_reason, blocks):
    """Anthropic Messages 스트림 이벤트(SSE) 합성 — 외부 호출 없음."""
    ev = [("message_start", {"type": "message_start", "message": {"id": f"msg_{n}", "type": "message", "role": "assistant",
            "model": "claude-sonnet-5-5", "content": [], "stop_reason": None, "usage": {"input_tokens": 120, "output_tokens": 1}}})]
    for i, b in enumerate(blocks):
        if b["type"] == "text":
            ev.append(("content_block_start", {"type": "content_block_start", "index": i, "content_block": {"type": "text", "text": ""}}))
            for part in (b["text"][:5], b["text"][5:]):
                ev.append(("content_block_delta", {"type": "content_block_delta", "index": i, "delta": {"type": "text_delta", "text": part}}))
        else:
            ev.append(("content_block_start", {"type": "content_block_start", "index": i,
                       "content_block": {"type": "tool_use", "id": b["id"], "name": b["name"], "input": {}}}))
            ev.append(("content_block_delta", {"type": "content_block_delta", "index": i,
                       "delta": {"type": "input_json_delta", "partial_json": json.dumps(b["input"], ensure_ascii=False)}}))
        ev.append(("content_block_stop", {"type": "content_block_stop", "index": i}))
    ev += [("message_delta", {"type": "message_delta", "delta": {"stop_reason": stop_reason}, "usage": {"output_tokens": 30}}),
           ("message_stop", {"type": "message_stop"})]
    body = "".join(f"event: {e}\ndata: {json.dumps(d, ensure_ascii=False)}\n\n" for e, d in ev)
    return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=body.encode())


def test_claude_direct_tool_loop_and_web_search(staff_a, claude_on, monkeypatch):
    from app.harness import live
    partial = []
    monkeypatch.setattr(live, "set_text", lambda rid, t: partial.append(t))
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        if len(seen) == 1:
            return _anthropic_sse(1, "tool_use", [{"type": "tool_use", "id": "toolu_1", "name": "resolve_customer", "input": {"query": "다온"}}])
        res = json.loads(body["messages"][-1]["content"][0]["content"])
        name = res["records"][0]["name"]
        return _anthropic_sse(2, "end_turn", [{"type": "text", "text": f"{name}을 찾았습니다. HbA1c 는 당화혈색소입니다."}])
    direct_agent.CLAUDE_TRANSPORT = httpx2.MockTransport(handler)
    me = staff_a.get("/api/auth/me").json()
    assert me["test_ai"][0]["provider"] == "claude"  # 활성화되면 첫 선택(직원 기본 모델)
    sid, run = run_chat(staff_a, "다온 hba1c 장비 있어?", provider="claude")
    assert run["status"] == "COMPLETED", run
    a = _last_assistant(staff_a, sid)
    assert a["content_blocks"]["execution_route"] == "DIRECT_AGENT" and a["content_blocks"]["provider"] == "claude"
    assert "다온의원" in a["content"]
    first = seen[0]
    assert first["model"] == "claude-sonnet-5-5" and first["output_config"]["effort"] == "low" and first["stream"] is True
    assert first["fallbacks"] == "default" and partial and partial[-1].endswith("당화혈색소입니다.")  # 실시간 표시
    assert any(t.get("type") == "web_search_20260209" for t in first["tools"])
    # tool_result 는 같은 tool_use_id 로, 한 user 메시지에 모두 담겨 돌아간다
    second = seen[1]["messages"]
    assert second[-2]["role"] == "assistant" and second[-1]["content"][0]["tool_use_id"] == "toolu_1"


def test_resolve_customer_partial_and_abbreviation(staff_a):
    from sqlalchemy import select
    from app.db import SessionLocal
    from app.harness import tools
    from app.models import User
    from app.security import allowed_customer_ids
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "staff.a@demo.local"))
        ctx = tools.ToolContext(db=db, user=u, allowed=allowed_customer_ids(db, u), trace_id="t")
        r = tools.execute(ctx, "resolve_customer", {"query": "다온"})
        assert r["status"] == "OK" and r["records"][0]["name"] == "다온의원" and r["records"][0]["match"] == "PARTIAL"
        # 중간 단어를 뺀 줄임말(예: '윤건호내과' → '윤건호엔도내과의원')과 같은 형태: '가람의원' → '가람내과의원'
        r2 = tools.execute(ctx, "resolve_customer", {"query": "가람의원"})
        assert r2["records"] and r2["records"][0]["name"] == "가람내과의원"
        fz = tools.fuzzy_customers(db, u.org_id, "가람과의원", ctx.allowed)  # 정확 식별 실패 시 쓰는 줄임말 후보
        assert fz[0]["name"] == "가람내과의원" and fz[0]["match"] == "ABBREVIATION"
        assert tools.execute(ctx, "resolve_customer", {"query": "없는합성병원"})["records"] == []
