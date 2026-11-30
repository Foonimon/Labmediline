"""Gemini generateContent function-call wire contract (T01, mock transport only).
No execution here. Server Registry and Planner remain the sole executor.
"""
from copy import deepcopy
import re
from .payload import encode

JSON_PROTOCOL="JSON_PLANNER"
NATIVE_PROTOCOL="GEMINI_NATIVE"
# Deliberate allowlist: newly registered mutation tools are NOT exposed automatically.
ALLOWED=frozenset({
 "get_session_attachments","get_team_members","get_schedule_event","get_schedule_recommendation",
 "propose_schedule","get_schedule","get_practical_tasks","search_devices_org","get_org_summary",
 "get_customer_profile","search_consultations","search_manuals","resolve_customer","list_devices",
 "get_qc_history","get_cal_history","search_service_history",
 # A33 업무 쓰기 도구: 초안/제안만 생성(정본·업무 테이블 무변경), 사람 확인 후 반영
 "draft_master_change","propose_record_registration",
 # A33 §4 CBR 사례 검색(읽기 전용)
 "search_failure_cases","get_service_report","prepare_visit"
})
class NativeError(ValueError):
    pass

def declarations(schemas):
    from ..harness.tools import tool_schemas
    # Exact server-owned schemas, never a model declaration or an arbitrary client schema.
    expected=tool_schemas()
    if encode(schemas)!=encode(expected) or {s["name"] for s in schemas}!=ALLOWED:
        raise NativeError("NATIVE_REGISTRY_MISMATCH")
    return [{"name":s["name"],"description":s["description"],
             "parametersJsonSchema":deepcopy(s["input_schema"])} for s in schemas]

def calls(content):
    if not isinstance(content,dict) or set(content)!={"role","parts"} or content["role"]!="model":
        raise NativeError("NATIVE_CONTENT_INVALID")
    parts=content["parts"]
    if not isinstance(parts,list) or not parts:raise NativeError("NATIVE_CONTENT_INVALID")
    found=[]
    for index,p in enumerate(parts):
        if not isinstance(p,dict) or set(p)-{"text","functionCall","thought","thoughtSignature"}:
            raise NativeError("NATIVE_PART_INVALID")
        if "thought" in p and type(p["thought"]) is not bool:raise NativeError("NATIVE_PART_INVALID")
        if "thoughtSignature" in p and (not isinstance(p["thoughtSignature"],str) or not p["thoughtSignature"]):
            raise NativeError("NATIVE_SIGNATURE_INVALID")
        if "functionCall" not in p:
            if not isinstance(p.get("text"),str):raise NativeError("NATIVE_PART_INVALID")
            continue
        f=p["functionCall"]
        if "text" in p or p.get("thought") or not isinstance(f,dict) or set(f)-{"name","args","id"}:
            raise NativeError("NATIVE_CALL_INVALID")
        if not isinstance(f.get("name"),str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,59}",f["name"]) or not isinstance(f.get("args"),dict):
            raise NativeError("NATIVE_CALL_INVALID")
        if "id" in f and (not isinstance(f["id"],str) or not f["id"] or len(f["id"])>256):
            raise NativeError("NATIVE_CALL_ID_INVALID")
        found.append({"name":f["name"],"args":deepcopy(f["args"]),"provider_id":f.get("id"),"part_index":index})
    ids=[f["provider_id"] for f in found if f["provider_id"] is not None]
    if len(ids)!=len(set(ids)):raise NativeError("NATIVE_DUPLICATE_ID")
    if len(found)>2:raise NativeError("NATIVE_CALL_BUDGET")
    # Gemini 3 thinking models require the first function call signature.
    if found and not parts[found[0]["part_index"]].get("thoughtSignature"):
        raise NativeError("NATIVE_SIGNATURE_MISSING")
    encode(content)
    return found

def response_part(call,row):
    f={"name":call["name"],"response":{"ref":row["ref"],"result":deepcopy(row["result"])}}
    if call["provider_id"] is not None:f["id"]=call["provider_id"]
    return {"functionResponse":f}

def validate_turns(turns):
    if not isinstance(turns,list) or len(turns)%2 or len(turns)>8:
        raise NativeError("NATIVE_HISTORY_INVALID")
    ids=set()
    for i in range(0,len(turns),2):
        cs=calls(turns[i]);res=turns[i+1]
        if not cs or not isinstance(res,dict) or set(res)!={"role","parts"} or res["role"]!="user" or not isinstance(res["parts"],list) or len(res["parts"])!=len(cs):
            raise NativeError("NATIVE_HISTORY_INVALID")
        for c,p in zip(cs,res["parts"]):
            if c["name"] not in ALLOWED:raise NativeError("UNKNOWN_TOOL")
            ident=c["provider_id"]
            if ident is not None:
                if ident in ids:raise NativeError("NATIVE_DUPLICATE_ID")
                ids.add(ident)
            if not isinstance(p,dict) or set(p)!={"functionResponse"}:raise NativeError("NATIVE_HISTORY_INVALID")
            f=p["functionResponse"]
            keys={"name","response"}|({"id"} if ident is not None else set())
            if not isinstance(f,dict) or set(f)!=keys or f["name"]!=c["name"] or f.get("id")!=ident:
                raise NativeError("NATIVE_RESPONSE_MISMATCH")
            r=f["response"]
            if not isinstance(r,dict) or set(r)!={"ref","result"} or not isinstance(r["ref"],str) or not isinstance(r["result"],dict):
                raise NativeError("NATIVE_RESPONSE_MISMATCH")
    encode(turns)
