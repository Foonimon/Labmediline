"""F06: fail-closed provider wire contract. No network/token-count API here."""
import hashlib
import json
from copy import deepcopy

GEMINI_EVIDENCE = "EVIDENCE(서버 SQL 조회 결과, JSON):\n"
QUESTION = "\n\n질문:\n"
ANTHROPIC_EVIDENCE = "EVIDENCE(JSON, 승인 정본):\n"
MEMORY = "직원 개인 메모(참고, 정본 아님, JSON): "
POLICY = "\n\n[서버 공통 정책]\n"
OVERHEAD = 256  # local conservative envelope allowance, NOT vendor token count


class PayloadError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)  # never put company content in exception/log


def encode(value):
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError):
        raise PayloadError("CTX-PAYLOAD-INVALID") from None


def evidence_json(req):
    return encode(req.evidence).decode("utf-8")


def history(req):
    if (not req.messages or req.messages[-1].get("role") != "user"
            or any(m.get("role") not in ("user","assistant") or not isinstance(m.get("content"),str)
                   for m in req.messages)):
        raise PayloadError("CTX-PAYLOAD-HISTORY")
    return [{"role":m["role"],"content":m["content"]} for m in req.messages]


def gemini_messages(req, conversational_system):
    conv = history(req)
    conv[-1]["content"] = GEMINI_EVIDENCE + evidence_json(req) + QUESTION + conv[-1]["content"]
    system = [{"role":"system","content":conversational_system + POLICY + req.system}]
    if req.memories:
        system.append({"role":"system","content":MEMORY + encode(req.memories).decode("utf-8")})
    return system + conv


def _read_json_prefix(text, prefix):
    if not isinstance(text,str) or not text.startswith(prefix):
        raise PayloadError("CTX-PAYLOAD-INTEGRITY")
    try:
        return json.JSONDecoder().raw_decode(text[len(prefix):])
    except (ValueError, TypeError):
        raise PayloadError("CTX-PAYLOAD-INTEGRITY") from None


def _exact_json(value, original):
    # Canonical serialization also distinguishes False/0, list ordering, null, etc.
    if encode(value) != encode(original):
        raise PayloadError("CTX-PAYLOAD-INTEGRITY")


def validate_gemini(body, req, model, conversational_system, stream):
    try:
        if not (body["model"] == model and body["stream"] is stream): raise PayloadError("CTX-PAYLOAD-INTEGRITY")
        if not (body["max_tokens"] == 4000 and body["reasoning_effort"] == "low"): raise PayloadError("CTX-PAYLOAD-INTEGRITY")
        if not (set(body) == {"model","messages","max_tokens","reasoning_effort","stream"} | (
            {"stream_options"} if stream else set())): raise PayloadError("CTX-PAYLOAD-INTEGRITY")
        if stream:
            if not (body["stream_options"] == {"include_usage":True}): raise PayloadError("CTX-PAYLOAD-INTEGRITY")
        msgs = body["messages"]
        if not (msgs[0] == {"role":"system","content":conversational_system + POLICY + req.system}): raise PayloadError("CTX-PAYLOAD-INTEGRITY")
        idx = 1
        if req.memories:
            mem = msgs[idx]
            if not (mem["role"] == "system"): raise PayloadError("CTX-PAYLOAD-INTEGRITY")
            decoded, end = _read_json_prefix(mem["content"],MEMORY)
            _exact_json(decoded,req.memories)
            if not (len(mem["content"]) == len(MEMORY) + end): raise PayloadError("CTX-PAYLOAD-INTEGRITY")
            idx += 1
        original = history(req)
        if not (len(msgs) == idx+len(original) and msgs[idx:-1] == original[:-1]): raise PayloadError("CTX-PAYLOAD-INTEGRITY")
        if not (msgs[-1]["role"] == "user"): raise PayloadError("CTX-PAYLOAD-INTEGRITY")
        final = msgs[-1]["content"]
        ev,end = _read_json_prefix(final,GEMINI_EVIDENCE)
        _exact_json(ev,req.evidence)
        if not (final[len(GEMINI_EVIDENCE)+end:] == QUESTION + original[-1]["content"]): raise PayloadError("CTX-PAYLOAD-INTEGRITY")
    except (AssertionError,KeyError,IndexError,TypeError,AttributeError):
        raise PayloadError("CTX-PAYLOAD-INTEGRITY") from None


def anthropic_body(req, model):
    msgs=history(req)
    msgs[-1]["content"]=[{"type":"text","text":ANTHROPIC_EVIDENCE + evidence_json(req)},
                        {"type":"text","text":msgs[-1]["content"]}]
    system=req.system
    if req.memories:
        system += "\n\n" + MEMORY + encode(req.memories).decode("utf-8")
    return {"model":model,"max_tokens":1500,"system":system,"messages":msgs,"tools":deepcopy(req.tools),
            "metadata":{"user_id":req.trace_id}}


def validate_anthropic(body,req,model):
    try:
        if not (body["model"] == model and body["max_tokens"] == 1500): raise PayloadError("CTX-PAYLOAD-INTEGRITY")
        if not (set(body) == {"model","max_tokens","system","messages","tools","metadata"}): raise PayloadError("CTX-PAYLOAD-INTEGRITY")
        if not (body["metadata"] == {"user_id":req.trace_id}): raise PayloadError("CTX-PAYLOAD-INTEGRITY")
        _exact_json(body["tools"],req.tools)
        system=req.system
        if req.memories:
            system += "\n\n" + MEMORY + encode(req.memories).decode("utf-8")
        if not (body["system"] == system): raise PayloadError("CTX-PAYLOAD-INTEGRITY")
        msgs=body["messages"]; original=history(req)
        if not (len(msgs)==len(original) and msgs[:-1]==original[:-1] and msgs[-1]["role"]=="user"): raise PayloadError("CTX-PAYLOAD-INTEGRITY")
        blocks=msgs[-1]["content"]
        if not (len(blocks)==2 and blocks[0]["type"]=="text" and blocks[1]=={"type":"text","text":original[-1]["content"]}): raise PayloadError("CTX-PAYLOAD-INTEGRITY")
        ev,end=_read_json_prefix(blocks[0]["text"],ANTHROPIC_EVIDENCE)
        _exact_json(ev,req.evidence)
        if not (len(blocks[0]["text"])==len(ANTHROPIC_EVIDENCE)+end): raise PayloadError("CTX-PAYLOAD-INTEGRITY")
    except (AssertionError,KeyError,IndexError,TypeError,AttributeError):
        raise PayloadError("CTX-PAYLOAD-INTEGRITY") from None


def seal(body, req, model, validate):
    """Validate the *actual encoded bytes* that the caller will send unchanged."""
    wire=encode(body)
    decoded=json.loads(wire)
    validate(decoded)
    budget=req.payload_budgets.get(model)
    if (not budget or budget.get("status") not in ("PROPOSED","VERIFIED")
            or not isinstance(budget.get("window"),int) or not isinstance(budget.get("output"),int)
            or budget["window"]<=0 or not 0<body["max_tokens"]<=budget["output"]):
        raise PayloadError("CTX-PAYLOAD-BUDGET-UNKNOWN")
    # Conservative local UTF-8 byte estimate; model-specific tokenizer/API count remains unverified.
    estimate=len(wire)+OVERHEAD+body["max_tokens"]
    if estimate>budget["window"]:
        raise PayloadError("CTX-PAYLOAD-BUDGET")
    return wire,{"model":model,"sha256":hashlib.sha256(wire).hexdigest(),"bytes":len(wire),
                 "estimated_total":estimate,"window":budget["window"],"reserved_output":body["max_tokens"],
                 "counter":"UTF8_BYTES_ESTIMATE","spec_status":budget["status"],"status":"VERIFIED_LOCAL"}
