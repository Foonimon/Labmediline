from pathlib import Path
import json,sys
from datetime import timedelta
import uvicorn
from app.config import get_settings
from app.providers import gateway
from app.providers.base import ModelResponse
from app.harness import practical
assert get_settings().db_url().endswith("@127.0.0.1:55439/labmediline_qa_ui28")
assert get_settings().model_provider=="fixture" and not get_settings().allow_paid_api and not get_settings().test_ai_enabled
assert get_settings().llm_planner_demo_enabled
original=gateway.generate
def generate(provider,req):
    if req.purpose!="PLAN":return original(provider,req)
    c=req.evidence["planner_contract"];text=c["task"]["original_request"];rs=c["results"]
    def call(tool,args):return dict(action="CALL",intent="READ",objective="A31 scripted browser QA",calls=[dict(tool=tool,args=args)])
    if text.startswith("A31-QA 조회"):
        if not rs:
            day=(practical.today()+timedelta(days=60)).isoformat()
            d=call("get_schedule",{"period":"EXPLICIT","start":day,"end":day,"scope":"TEAM"})
        else:d=dict(action="DONE",intent="READ",objective="QA",answer_refs=[r["ref"] for r in rs],result_ref=rs[-1]["ref"])
    elif text.startswith("A31-QA 후속 변경"):
        if not rs:
            assert c["calendar_state"]["query"]["scope"]=="TEAM"
            d=call("get_schedule",c["calendar_state"]["query"])
        elif len(rs)==1:
            row=next(r for r in rs[0]["result"]["records"] if r["title"].startswith("A31-QA 합성"))
            d=call("propose_schedule",{"operation":"UPDATE","event_id":row["event_id"],"expected_fingerprint":row["fingerprint"],
                "start_date":(practical.today()+timedelta(days=61)).isoformat()})
        else:d=dict(action="DONE",intent="READ",objective="QA",answer_refs=[r["ref"] for r in rs],result_ref=rs[-1]["ref"])
    else:d={"action":"CLARIFY","intent":"READ","objective":"QA only","question":"모의 시험 범위 외 요청"}
    return ModelResponse(status="COMPLETED",text=json.dumps(d,ensure_ascii=False),provider="fixture",model_id="fixture-demo",is_demo=True)
gateway.generate=generate
uvicorn.run("app.main:app",host="127.0.0.1",port=58007)
