"""지시서 §17 (2026-12-16): 답변 모드(형식만 — DB 조회·검증 우회 아님), 생성 중단(부분 답변·실행 CANCELLED 유지·업무 완료 처리로 재실행 없음),
출력 한도 도달 표시(이어쓰기). 외부 호출은 MockTransport 만."""
import json

import httpx
from sqlalchemy import select, update

from app.db import SessionLocal
from app.harness import direct_agent
from app.models import AgentRun, Message, User, WorkJob
from tests.conftest import run_chat
from tests.test_direct_agent import _call, gemini_on  # noqa: F401


def _cancel_mine(email):
    with SessionLocal() as db:
        uid = db.scalar(select(User.user_id).where(User.email == email))
        db.execute(update(AgentRun).where(AgentRun.user_id == uid, AgentRun.status == "MODEL").values(status="CANCELLED"))
        db.commit()


def _ok(content, finish="stop"):
    return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": content}, "finish_reason": finish}],
                                     "usage": {"prompt_tokens": 10, "completion_tokens": 5}})


def test_answer_mode_changes_format_guidance_only(staff_a, gemini_on):
    seen = []

    def h(req):
        seen.append(json.loads(req.content))
        return _ok("## 결론\n- 합성 결론\n\n| 항목 | 값 |\n|---|---|\n| 합성 | 1 |")
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(h)
    sid = staff_a.post("/api/sessions", json={}).json()["session_id"]
    assert staff_a.patch(f"/api/sessions/{sid}", json={"answer_mode": "FREE"}).status_code == 422
    s = staff_a.patch(f"/api/sessions/{sid}", json={"answer_mode": "REPORT"}).json()
    assert s["settings"]["answer_mode"] == "REPORT"
    _sid, run = run_chat(staff_a, "합성 장비 현황 보고서로 정리해줘", session_id=sid, provider="test_gemini")
    assert run["status"] == "COMPLETED"
    system = seen[0]["messages"][0]["content"]
    assert "[보고서 모드]" in system and "도구로 조회한 것만" in system and "Markdown" in system
    assert {t["function"]["name"] for t in seen[0]["tools"]} >= {"resolve_customer", "list_devices"}   # 모드가 도구·검증을 바꾸지 않음
    staff_a.patch(f"/api/sessions/{sid}", json={"answer_mode": "QUICK"})
    run_chat(staff_a, "합성 질문", session_id=sid, provider="test_gemini")
    assert "[빠른 답변 모드]" in seen[-1]["messages"][0]["content"] and "[보고서 모드]" not in seen[-1]["messages"][0]["content"]


def test_cancel_mid_run_stops_next_round_and_completes_job(staff_a, gemini_on):
    calls = []

    def h(req):
        calls.append(json.loads(req.content))
        if len(calls) == 1:
            _cancel_mine("staff.a@demo.local")       # 직원이 생성 중단(다음 왕복 전에 멈춰야 함)
            return httpx.Response(200, json={"choices": [{"message": _call("resolve_customer", {"query": "다온"})}]})
        return _ok("이 답은 나오면 안 됨")
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(h)
    sid, run = run_chat(staff_a, "다온 장비 알려줘", provider="test_gemini")
    assert run["status"] == "CANCELLED" and len(calls) == 1                                  # 두 번째 모델 호출 없음
    with SessionLocal() as db:
        m = db.scalar(select(Message).where(Message.run_id == run["run_id"], Message.role == "assistant"))
        assert m.status == "PARTIAL" and m.content.startswith("[생성 중단]") and m.content_blocks["execution_route"] == "DIRECT_AGENT_CANCELLED"
        job = db.scalar(select(WorkJob).where(WorkJob.idempotency_key == f"run:{run['run_id']}"))
        assert job.status == "SUCCEEDED"                                                        # 다시 집어 실행하지 않음(쓰기 중복 없음)
        assert db.get(AgentRun, run["run_id"]).status == "CANCELLED"


def test_late_cancel_keeps_partial_answer_and_truncation_flag(staff_a, gemini_on):
    def h(req):
        _cancel_mine("staff.a@demo.local")           # 마지막 답을 쓰는 중에 중단
        return _ok("## 합성 부분 답변\n- 첫 항목", finish="length")
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(h)
    sid, run = run_chat(staff_a, "합성 긴 설명", provider="test_gemini")
    assert run["status"] == "CANCELLED"
    with SessionLocal() as db:
        m = db.scalar(select(Message).where(Message.run_id == run["run_id"], Message.role == "assistant"))
        assert m.status == "PARTIAL" and m.content.startswith("## 합성 부분 답변") and m.content_blocks["cancelled"] is True
        assert m.content_blocks["truncated"] is True                                            # 출력 한도 → '이어서 쓰기'
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(lambda req: _ok("짧은 답", finish="length"))
    _sid, run2 = run_chat(staff_a, "합성 두 번째", provider="test_gemini")
    with SessionLocal() as db:
        m2 = db.scalar(select(Message).where(Message.run_id == run2["run_id"], Message.role == "assistant"))
        assert run2["status"] == "COMPLETED" and m2.status == "COMPLETE" and m2.content_blocks["truncated"] is True


def _ctx(db, email, trace=None, context=""):
    from app.harness import tools
    from app.security import allowed_customer_ids
    u = db.scalar(select(User).where(User.email == email))
    return tools.ToolContext(db=db, user=u, allowed=allowed_customer_ids(db, u), trace_id="ux-test", trace=trace, context=context), u


def test_make_chart_uses_db_values_and_refuses_without_data():
    """지시서 §20: 그래프는 서버가 DB 값으로 계산(숫자 생성 아님), 조건·기간·표본 수·근거 동반, 데이터 없으면 만들지 않음."""
    import uuid as _uuid
    from datetime import date, datetime, timedelta, timezone
    from app.harness import tools
    from app.models import Device, QcResult, ServiceReport
    with SessionLocal() as db:
        ctx, u = _ctx(db, "staff.a@demo.local")
        r = tools.execute(ctx, "make_chart", {"kind": "MONTHLY_REPORTS", "date_from": "2000-01-01"})
        assert r["status"] == "OK"
        c = r["chart"]
        n_db = len([x for x in db.scalars(select(ServiceReport).where(ServiceReport.org_id == u.org_id)) if x.customer_id in ctx.allowed])
        assert c["n"] == n_db and sum(p[1] for p in c["series"][0]["points"]) == n_db and c["conditions"]["기간"].startswith("2000-01-01")
        assert tools.execute(ctx, "make_chart", {"kind": "QC_TREND"})["status"] == "ERROR"                 # 항목 없으면 거부
        empty = tools.execute(ctx, "make_chart", {"kind": "QC_TREND", "analyte": "없는항목" + _uuid.uuid4().hex[:4]})
        assert empty["status"] == "EMPTY" and "임의 생성 금지" in empty["note"] and "chart" not in empty
        dev = db.scalar(select(Device).where(Device.customer_id.in_(list(ctx.allowed)), Device.org_id == u.org_id).limit(1))
        an = "SYNQC" + _uuid.uuid4().hex[:4]
        base = datetime.now(timezone.utc) - timedelta(days=5)
        for i, v in enumerate((5.1, 5.4, 5.2)):
            db.add(QcResult(org_id=u.org_id, device_id=dev.device_id, measured_at=base + timedelta(days=i), analyte=an, level="L1", value=v,
                            value_raw=str(v), unit="%", reference_low=4.8, reference_high=5.6, source_row=i + 1))
        db.flush()
        q = tools.execute(ctx, "make_chart", {"kind": "QC_TREND", "analyte": an, "serial": dev.serial_no})
        assert q["status"] == "OK" and [p[1] for p in q["chart"]["series"][0]["points"]] == [5.1, 5.4, 5.2]
        assert q["chart"]["band"] == {"low": 4.8, "high": 5.6} and q["chart"]["unit"] == "%" and q["chart"]["n"] == 3
        db.rollback()


def test_make_document_formats_fact_check_and_owner_only_download(staff_a, staff_b):
    """지시서 §21: XLSX·DOCX·PPTX·PDF·MD 실제 파일, 조회하지 않은 기록 번호 포함 시 거부, 만든 본인만 내려받기, DB 등록 아님."""
    import io
    from app.harness import tools
    trace = [{"tool": "get_service_report", "result": {"status": "OK", "records": [{"code": "SR-0001"}]}}]
    secs = [{"heading": "요약", "paragraphs": ["SR-0001 기준 합성 정리"], "bullets": ["합성 항목"]},
            {"heading": "표", "table": {"columns": ["항목", "값"], "rows": [["합성", 1], ["합성2", 2]]}}]
    got = {}
    with SessionLocal() as db:
        ctx, _u = _ctx(db, "staff.a@demo.local", trace=trace)
        for fmt in ("XLSX", "DOCX", "PPTX", "PDF", "MD"):
            r = tools.execute(ctx, "make_document", {"format": fmt, "title": f"합성 보고 {fmt}", "sections": secs, "source_note": "SR-0001"})
            assert r["status"] == "OK", r
            rec = r["records"][0]
            assert rec["db_registered"] is False and rec["download"] == "AVAILABLE" and rec["url"].startswith("/api/files/generated/")
            got[fmt] = rec
        bad = tools.execute(ctx, "make_document", {"format": "MD", "title": "합성", "sections": [{"heading": "x", "paragraphs": ["SR-9999 사례"]}]})
        assert bad["status"] == "ERROR" and "SR-9999" in bad["error"]                                   # 조회하지 않은 번호
        db.commit()
    for fmt, rec in got.items():
        resp = staff_a.get(rec["url"])
        assert resp.status_code == 200 and "attachment" in resp.headers["content-disposition"], fmt
        body = resp.content
        if fmt == "XLSX":
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(body))
            assert [c.value for c in wb[wb.sheetnames[1]][2]] == ["합성", "1"]   # 칸은 글자로(스키마 호환)
        elif fmt == "DOCX":
            import docx
            assert any("SR-0001" in p.text for p in docx.Document(io.BytesIO(body)).paragraphs)
        elif fmt == "PPTX":
            import pptx
            assert len(pptx.Presentation(io.BytesIO(body)).slides) == 3
        elif fmt == "PDF":
            assert body[:5] == b"%PDF-"
        else:
            assert "| 합성 | 1 |" in body.decode()
    assert staff_b.get(got["MD"]["url"]).status_code == 404                                              # 남의 생성 파일은 못 받음
    assert staff_a.get("/api/files/generated/../../etc").status_code == 404


def test_chart_tool_through_agent_saves_chart_and_sends_model_summary(staff_a, gemini_on):
    seen = []

    def h(req):
        body = json.loads(req.content)
        seen.append(body)
        if len(seen) == 1:
            return httpx.Response(200, json={"choices": [{"message": _call("make_chart", {"kind": "MONTHLY_REPORTS", "date_from": "2000-01-01"})}]})
        return _ok("## 월별 서비스리포트\n표본과 기간은 그래프 아래와 같습니다.")
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(h)
    sid, run = run_chat(staff_a, "월별 서비스리포트 그래프 보여줘", provider="test_gemini")
    assert run["status"] == "COMPLETED"
    tool_msg = json.loads([m for m in seen[1]["messages"] if m["role"] == "tool"][-1]["content"])
    assert isinstance(tool_msg["chart"]["series"][0]["points"], int)                                       # 모델에는 요약만
    with SessionLocal() as db:
        m = db.scalar(select(Message).where(Message.run_id == run["run_id"], Message.role == "assistant"))
        ch = m.content_blocks["charts"][0]
        assert ch["type"] == "bar" and isinstance(ch["series"][0]["points"], list) and ch["n"] > 0
        assert all("chart" not in (t.get("result") or {}) for t in m.content_blocks["evidence"]["direct_tools"])   # 한 번만 저장


def test_gemini_400_on_new_tools_retries_without_them(staff_a, gemini_on, caplog):
    """2026-12-16 운영 사고 재발 방지: 새 도구 스키마를 Gemini 가 거부(400)해도 그 도구들을 빼고 1회 재시도해 채팅은 계속된다(원인 문구는 로그)."""
    import logging
    seen = []

    def h(req):
        body = json.loads(req.content)
        seen.append({t["function"]["name"] for t in body["tools"]})
        if "make_chart" in seen[-1]:
            return httpx.Response(400, json={"error": {"message": "Invalid schema (synthetic)"}})
        return _ok("합성 정상 답변")
    direct_agent.GEMINI_TRANSPORT = httpx.MockTransport(h)
    with caplog.at_level(logging.WARNING, logger="labmediline.direct_agent"):
        _sid, run = run_chat(staff_a, "합성 질문", provider="test_gemini")
    assert run["status"] == "COMPLETED" and len(seen) == 2 and not (seen[1] & direct_agent.NEW_TOOLS)
    assert any("gemini_400" in r.message and "Invalid schema" in r.message for r in caplog.records)
    assert all("$ref" not in json.dumps(s["schema"]) for s in direct_agent.tool_specs(direct_agent.READ_TOOLS))   # 참조 펼침
