"""Prepare scoped evidence and interpretation hints for the approved Gemini route."""
import re

from .. import schedule_chat
from ..config import get_settings
from ..identify import find_customer_mentions
from . import agent_calendar, final_response, planner, schedule_runtime, tools

INVENTORY_COUNT = re.compile(r"몇|개수|갯수|몇\s*대|얼마나|대수|수량|보유\s*수|설치\s*수")
INVENTORY_SCOPE = re.compile(r"거래처|병원|보유|설치|장비|회사|내부|\bdb\b", re.I)
MODEL_TOPIC_CHANGE = re.compile(r"모델|기종|(?:웹|인터넷)\s*검색", re.I)
MODEL_TOKEN = re.compile(r"[A-Za-z]{2,}|\d{3,}")
NUMERIC_MODEL_CONTEXT = re.compile(
    r"(?:모델(?:명|이름)?|기종)(?:\s*(?:은|는|이|가|:))?\s*(?P<after>[0-9]{4,})(?![A-Za-z0-9])"
    r"|(?<![\d.\w])(?P<before>[0-9]{4,})\s*(?:모델|장비|기종)"
)
EXPLICIT_WEB = re.compile(r"(?:웹|인터넷|온라인|web)\s*(?:에서\s*)?(?:검색|조사|찾)|(?:외부|공개)\s*(?:자료|출처)", re.I)
GREETING = re.compile(r"(?:안녕(?:하세요|하십니까)?|반가워(?:요)?|감사(?:합니다|해요)?|고마워(?:요)?|(?:제미나이|gemini)\s*대답해\s*봐)\s*[!.?]*", re.I)
CALENDAR_FOLLOWUP = re.compile(r"(?:그|앞서|아까|방금|위에|첫\s*번째|두\s*번째).{0,25}(?:일정|방문|담당|스케[줄쥴])")
CALENDAR_WRITE = re.compile(r"옮겨|옮기|미뤄|변경|바꿔|취소|삭제|등록|잡아|추가")
DATE_WORD = re.compile(r"오늘|내일|모레|\d{4}-\d{2}-\d{2}|(?:다음\s*주|이번\s*주)?\s*[월화수목금토일]요일")
CALENDAR_TOOLS = {"get_schedule", "get_schedule_event", "get_team_members",
                  "get_schedule_recommendation", "get_practical_tasks", "resolve_customer"}
WRITE_TOOLS = {"apply_schedule", "propose_schedule", "draft_master_change", "propose_record_registration"}
MOCK_NOTICE = "MOCK — 실제 웹 검색 아님"


def remember_models(ctx, sess, text):
    topic = MODEL_TOPIC_CHANGE.search(text)
    matches = tools.find_inventory_models(ctx, text) if topic or MODEL_TOKEN.search(text) else []
    if not matches:
        matches = list(dict.fromkeys(m["after"] or m["before"] for m in NUMERIC_MODEL_CONTEXT.finditer(text)))
    if matches or topic:
        sess.context = {**(sess.context or {}), "inventory_model_mentions": matches}
    remembered = (sess.context or {}).get("inventory_model_mentions") or []
    if matches or not remembered or not INVENTORY_SCOPE.search(text):
        return remembered
    # A prior label is a conversational hint; resolve it again before using it
    # as a database selector after scope or master records have changed.
    return tools.find_inventory_models(ctx, " ".join(remembered)) or [
        model for model in remembered if model.isascii() and model.isdigit()
    ]


def inventory_query(ctx, text, model_mentions):
    if (len(model_mentions) != 1 or not INVENTORY_COUNT.search(text) or not INVENTORY_SCOPE.search(text)
            or EXPLICIT_WEB.search(text) or CALENDAR_WRITE.search(text)
            or re.search(r"(?:이|그|해당)\s*(?:병원|거래처)|여기", text)):
        return None
    if any(item["customers"] for item in find_customer_mentions(ctx.db, ctx.user.org_id, text)):
        return None
    return {"models": model_mentions, "limit": 1}


def calendar_work(text):
    return bool(schedule_runtime.SCHEDULE.search(text) or schedule_chat.detect(text)
                or (CALENDAR_WRITE.search(text) and (CALENDAR_FOLLOWUP.search(text) or "방문" in text)))


def calendar_hints(ctx, text, previous):
    writing = bool(CALENDAR_WRITE.search(text))
    reads = []
    hints = {}
    if CALENDAR_FOLLOWUP.search(text) and previous.get("query"):
        reads.append({"tool": "get_schedule", "args": previous["query"]})
    if not writing:
        return hints, reads
    hints["schedule_write"] = True
    people = [m for m in agent_calendar.roster(ctx.db, ctx.user, "TEAM")
              if m["name"] and m["name"] in text]
    if people:
        hints["member_candidates"] = people
    hints["customer_candidates"] = [
        {"customer_id": str(c.customer_id), "name": c.canonical_name, "region": c.region}
        for item in find_customer_mentions(ctx.db, ctx.user.org_id, text)
        for c in item["customers"] if c.customer_id in ctx.allowed
    ]
    dates = [schedule_chat.parse_date(m.group()) for m in DATE_WORD.finditer(text)]
    if dates:
        hints["date_candidates_kst"] = [d.isoformat() for d in dates if d is not None]
    moving = bool(schedule_runtime.MUTATE.search(text))
    if moving and len(people) == 1 and dates and dates[0] and not reads:
        day = dates[0].isoformat()
        reads.append({"tool": "get_schedule", "args": {"period": "EXPLICIT", "start": day, "end": day,
                                                       "scope": "TEAM", "member_id": people[0]["member_id"]}})
    return hints, reads


def prepare(ctx, sess, run, text, model_mentions, source_policy):
    """Select starting evidence only; Gemini chooses the action and authors the answer."""
    if GREETING.fullmatch(text.strip()):
        return {"general_only": True, "model_mentions": model_mentions, "tools": set(), "retrievals": []}
    web_notice = bool(EXPLICIT_WEB.search(text) and get_settings().web_search_provider == "mock" and source_policy == "AUTO")
    if web_notice and not re.search(r"거래처|회사|내부|정본|\bdb\b", text, re.I):
        return {"general_only": True, "model_mentions": model_mentions, "tools": set(),
                "retrievals": [], "mock_web": True}
    if calendar_work(text) and final_response.tool_allowed(source_policy, "get_schedule"):
        previous = agent_calendar.state(ctx.db, ctx.user, sess, run)
        hints, reads = calendar_hints(ctx, text, previous)
        return {"hints": hints, "calendar_state": previous, "retrievals": reads, "model_mentions": model_mentions,
                "tools": CALENDAR_TOOLS | ({"apply_schedule"} if hints.get("schedule_write") else set()),
                "mock_web": web_notice}
    inventory = inventory_query(ctx, text, model_mentions)
    if inventory and final_response.tool_allowed(source_policy, "search_devices_org"):
        return {"hints": {"inventory_aggregate": True}, "model_mentions": model_mentions,
                "tools": {"search_devices_org"}, "retrievals": [{"tool": "search_devices_org", "args": inventory}]}
    direct_qc = re.search(r"(?:\bQC\b|정도\s*관리|큐씨)", text, re.I)
    direct_cal = re.search(r"(?:\bCal\b|캘리브레이션|캘리브)", text, re.I)
    direct_history = re.search(r"서비스\s*리포트|서비스\s*이력|수리\s*이력|조치\s*이력", text)
    if not planner.wants_draft(text) and (direct_qc or direct_cal or direct_history):
        specific = set()
        if direct_qc:
            specific.add("get_qc_history")
        if direct_cal:
            specific.add("get_cal_history")
        if direct_history:
            specific.add("search_service_history")
        plan = planner.plan(ctx.db, ctx.user.org_id, ctx.allowed, text, sess.context)
        reads = [r for r in plan["retrievals"] if r["tool"] in specific and final_response.tool_allowed(source_policy, r["tool"])]
        hints = {k: plan[k] for k in ("status", "customer", "devices", "options", "device_options") if plan.get(k)}
        return {"hints": hints, "model_mentions": model_mentions, "retrievals": reads[:4], "mock_web": web_notice,
                "tools": specific | {"resolve_customer", "list_devices", "get_session_attachments", "search_manuals"}}
    return {"model_mentions": model_mentions, "retrievals": [], "mock_web": web_notice,
            "tools": (set(tools.REGISTRY) - CALENDAR_TOOLS - {"propose_schedule"}) | {"resolve_customer", "get_practical_tasks"}}
