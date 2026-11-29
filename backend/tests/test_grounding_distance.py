import json
import httpx
import pytest
from app.providers.gemini_grounding import GeminiGrounding,GroundingError
from app.harness import distance,websearch
from app.config import get_settings
from app.db import SessionLocal
from app.models import User
from sqlalchemy import select
from tests.test_h01_s014 import scenario,send,block

def response(tool="google_search"):
    text="Synthetic grounded statement."
    a={"type":"url_citation" if tool=="google_search" else "place_citation",
       "url":"https://example.org/manual","title":"Synthetic source","name":"Synthetic place",
       "start_index":0,"end_index":len(text)}
    return {"status":"completed","model":"gemini-3.6-flash","steps":[
        {"type":tool+"_call","arguments":{"queries":["public synthetic query"]}},
        {"type":tool+"_result","result":[{"search_suggestions":"<div>synthetic suggestions</div>"}]},
        {"type":"model_output","content":[{"type":"text","text":text,"annotations":[a]}]}]}

@pytest.mark.parametrize("tool",["google_search","google_maps"])
def test_grounding_exact_wire(tool):
    seen=[]
    def handler(r):
        seen.append(json.loads(r.content))
        assert r.url.path=="/v1beta/interactions"
        assert r.headers["x-goog-api-key"]=="synthetic-grounding-key"
        return httpx.Response(200,json=response(tool))
    out=GeminiGrounding(transport=httpx.MockTransport(handler)).lookup("public synthetic query",tool)
    assert seen==[{"model":"gemini-3.6-flash","input":"public synthetic query","tools":[{"type":tool}],"store":False}]
    assert out.is_mock and not out.receipt["external_called"]
    assert out.sources[0]["text"]=="Synthetic grounded statement."
    assert out.sources[0]["source_kind"]=="GROUNDED_GENERATED_TEXT"
    assert out.suggestions==["<div>synthetic suggestions</div>"]

@pytest.mark.parametrize("kind,code",[
    ("no_call","GROUNDING_NOT_EXECUTED"),("no_sources","GROUNDING_NO_SOURCES"),
    ("bad_url","GROUNDING_INVALID_CITATION"),("bad_span","GROUNDING_INVALID_CITATION"),
    ("partial","GROUNDING_INCOMPLETE"),("wrong_model","GROUNDING_MODEL_MISMATCH")])
def test_grounding_reject(kind,code):
    doc=response()
    if kind=="no_call":doc["steps"]=doc["steps"][1:]
    if kind=="no_sources":doc["steps"][-1]["content"][0]["annotations"]=[]
    if kind=="bad_url":doc["steps"][-1]["content"][0]["annotations"][0]["url"]="javascript:alert(1)"
    if kind=="bad_span":doc["steps"][-1]["content"][0]["annotations"][0]["end_index"]=999
    if kind=="partial":doc["status"]="in_progress"
    if kind=="wrong_model":doc["model"]="other"
    with pytest.raises(GroundingError,match=code):
        GeminiGrounding(transport=httpx.MockTransport(lambda r:httpx.Response(200,json=doc))).lookup("public synthetic query")

def test_live_disabled_even_with_settings(monkeypatch):
    monkeypatch.setattr(get_settings(),"web_search_provider","gemini")
    monkeypatch.setattr(httpx,"AsyncClient",lambda **k:pytest.fail("network forbidden"))
    p=websearch.get_provider()
    assert p.name=="gemini_google_search" and not p.is_mock
    with pytest.raises(GroundingError,match="DISABLED"):p.search("DPH20 QC",[],5)

def test_search_status_and_isolation(scenario,monkeypatch):
    d,staff,_=scenario
    seen=[]
    def handler(r):
        seen.append(json.loads(r.content))
        return httpx.Response(200,json=response())
    monkeypatch.setattr(websearch,"get_provider",lambda:websearch.GeminiWebSearchProvider(httpx.MockTransport(handler)))
    sid=staff.post("/api/sessions",json={}).json()["session_id"]
    out=send(staff,sid,"DPH20 QC 공식 웹 검색해줘")
    ev=block(out)["evidence"]
    assert ev["web"]["status"]=="OK" and ev["web"]["is_mock"]
    assert ev["search_mode"]["web_execution"]=="MOCK"
    assert len(seen)==1 and set(seen[0])=={"model","input","tools","store"}
    assert ev["web"]["results"][0]["model_id"]=="gemini-3.6-flash"

def locs():
    rows={i:distance.Location(i,0,x,"synthetic:"+i,True) for i,x in [("A",0),("B",2),("C",1),("D",3)]}
    class P:
        def locate(self,i):return rows.get(i)
    return P()
def rank(p,provider,kind="STRAIGHT_LINE",**kw):
    args=dict(origin_id="A",candidates=[{"customer_id":x} for x in "BCD"],total_count=3,
              allowed_ids=set("ABCD"),locations=p,provider=provider,kind=kind,limit=2)
    return distance.rank_candidates(**(args|kw))
def test_all_candidates_before_sort():
    out=rank(locs(),distance.StraightLineProvider())
    assert out["status"]=="OK" and out["total_count"]==3
    assert [x["candidate"]["customer_id"] for x in out["records"]]==["C","B"]
    assert out["records"][0]["distance"]["meters"]==pytest.approx(111195,rel=.001)
    assert out["records"][0]["distance"]["seconds"] is None
    assert rank(locs(),distance.StraightLineProvider(),total_count=4)["status"]=="INCOMPLETE"
    assert rank(locs(),distance.StraightLineProvider(),allowed_ids=set("ABC"))["status"]=="DENIED"
    assert rank(locs(),distance.StraightLineProvider(),kind="DRIVE")["status"]=="UNAVAILABLE"
def test_route_matrix_indices_and_missing():
    seen=[]
    def handler(r):
        seen.append(json.loads(r.content))
        assert "distanceMeters" in r.headers["X-Goog-FieldMask"]
        return httpx.Response(200,json=[{"originIndex":0,"destinationIndex":i,
                   "condition":"ROUTE_EXISTS","distanceMeters":m,"duration":"60s"} for i,m in [(2,100),(0,200),(1,300)]])
    p=distance.RoutesMatrixProvider(httpx.MockTransport(handler))
    out=rank(locs(),p,"DRIVE")
    assert [x["candidate"]["customer_id"] for x in out["records"]]==["D","B"]
    assert len(seen[0]["destinations"])==3
    assert out["records"][0]["distance"]["kind"]=="DRIVE"
    missing=distance.RoutesMatrixProvider(httpx.MockTransport(lambda r:httpx.Response(200,json=[])))
    assert rank(locs(),missing,"DRIVE")["status"]=="UNAVAILABLE"
    assert rank(locs(),distance.RoutesMatrixProvider(),"DRIVE")["status"]=="UNAVAILABLE"
