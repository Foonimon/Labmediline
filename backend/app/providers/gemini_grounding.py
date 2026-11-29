"""Gemini Interactions grounding contract. Network activation intentionally blocked.

Only MockTransport can execute in this revision. Live activation requires a
separate approved billing/data/display/retention design, not just a setting.
No conversation, database rows, memory or private credentials enter this API.
"""
import asyncio
import hashlib
import json
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

BASE="https://generativelanguage.googleapis.com/v1beta/interactions"
SUPPORTED={"gemini-3.6-flash","gemini-3.5-flash","gemini-3.5-flash-lite"}
MAX_RESPONSE=512*1024

class GroundingError(Exception):
    pass

def public_url(value):
    if not isinstance(value,str) or len(value)>1000 or any(c.isspace() for c in value):
        return False
    try:
        u=urlsplit(value)
        return u.scheme=="https" and bool(u.hostname) and not u.username and not u.password and u.port in (None,443)
    except ValueError:
        return False

@dataclass(frozen=True)
class GroundingResult:
    status: str
    model: str
    tool: str
    sources: list
    blocks: list
    suggestions: list
    receipt: dict
    is_mock: bool=True

def parse_response(doc, model, tool, receipt):
    if not isinstance(doc,dict) or doc.get("status")!="completed":
        raise GroundingError("GROUNDING_INCOMPLETE")
    if doc.get("model") not in (None,model):
        raise GroundingError("GROUNDING_MODEL_MISMATCH")
    steps=doc.get("steps")
    if not isinstance(steps,list) or any(not isinstance(s,dict) for s in steps):
        raise GroundingError("GROUNDING_INVALID_RESPONSE")
    calls=[s for s in steps if s.get("type")==tool+"_call"]
    result_steps=[s for s in steps if s.get("type")==tool+"_result"]
    if not calls or not result_steps:
        raise GroundingError("GROUNDING_NOT_EXECUTED")
    if tool=="google_search" and not any(isinstance(s.get("arguments"),dict) and
           isinstance(s["arguments"].get("queries"),list) and
           any(isinstance(q,str) and q.strip() for q in s["arguments"]["queries"]) for s in calls):
        raise GroundingError("GROUNDING_NOT_EXECUTED")
    suggestions=[]
    for step in result_steps:
        for item in step.get("result") or []:
            if isinstance(item,dict) and isinstance(item.get("search_suggestions"),str):
                suggestions.append(item["search_suggestions"])
    blocks=[];sources=[]
    expected_type="url_citation" if tool=="google_search" else "place_citation"
    for step in steps:
        if step.get("type")!="model_output":
            continue
        for part in step.get("content") or []:
            if part.get("type")!="text":
                continue
            text=part.get("text")
            if not isinstance(text,str) or not text:
                continue
            anns=[]
            for a in part.get("annotations") or []:
                if a.get("type")!=expected_type:
                    continue
                title=a.get("title") if tool=="google_search" else a.get("name")
                start,end=a.get("start_index"),a.get("end_index")
                if (not public_url(a.get("url")) or not isinstance(title,str) or not title.strip()
                    or len(title)>500 or type(start) is not int or type(end) is not int
                    or not 0<=start<end<=len(text)):
                    raise GroundingError("GROUNDING_INVALID_CITATION")
                anns.append(dict(a))
                sources.append({"url":a["url"],"title":title,"text":text[start:end],
                   "published_at":None,"source_kind":"GROUNDED_GENERATED_TEXT",
                   "model_id":model,"tool":tool,"is_mock":True})
            blocks.append({"text":text,"annotations":anns})
    if not sources:
        raise GroundingError("GROUNDING_NO_SOURCES")
    return GroundingResult("OK",model,tool,sources,blocks,suggestions,receipt)

class GeminiGrounding:
    def __init__(self,model="gemini-3.6-flash",transport=None):
        self.model=model
        self.transport=transport

    @property
    def is_mock(self):
        return isinstance(self.transport,httpx.MockTransport)

    async def _request(self,query,tool):
        # Paid grounding is not authorized. No production transport fallback.
        if not self.is_mock:
            raise GroundingError("DISABLED: GROUNDING_PAID_AND_TERMS_GATE")
        if self.model not in SUPPORTED or tool not in ("google_search","google_maps"):
            raise GroundingError("GROUNDING_UNSUPPORTED_MODEL_OR_TOOL")
        if not isinstance(query,str) or not query.strip() or len(query)>500:
            raise GroundingError("GROUNDING_INVALID_QUERY")
        body={"model":self.model,"input":query,"tools":[{"type":tool}],"store":False}
        wire=json.dumps(body,ensure_ascii=False,separators=(",",":")).encode()
        if json.loads(wire)!=body:
            raise GroundingError("GROUNDING_PAYLOAD_INTEGRITY")
        receipt={"sha256":hashlib.sha256(wire).hexdigest(),"model":self.model,
                 "tool":tool,"transport":"MOCK_HTTP","external_called":False}
        async with httpx.AsyncClient(transport=self.transport,trust_env=False,follow_redirects=False,
                    timeout=10,headers={"x-goog-api-key":"synthetic-grounding-key","Content-Type":"application/json"}) as c:
            async def exchange():
                async with c.stream("POST",BASE,content=wire) as r:
                    if r.status_code!=200:
                        raise GroundingError("GROUNDING_HTTP_"+str(r.status_code))
                    raw=bytearray()
                    async for chunk in r.aiter_bytes():
                        raw.extend(chunk)
                        if len(raw)>MAX_RESPONSE:raise GroundingError("GROUNDING_RESPONSE_LIMIT")
                    return json.loads(raw)
            try:
                doc=await asyncio.wait_for(exchange(),timeout=12)
            except (asyncio.TimeoutError,httpx.TimeoutException):
                raise GroundingError("GROUNDING_TIMEOUT") from None
            except (httpx.HTTPError,ValueError):
                raise GroundingError("GROUNDING_RESPONSE_ERROR") from None
        return parse_response(doc,self.model,tool,receipt)

    def lookup(self,query,tool="google_search"):
        return asyncio.run(self._request(query,tool))
