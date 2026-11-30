"""Shared calendar query and explicit two-turn mutation contract.

Structured reads are available to the Planner; the narrow natural language
fallback is for DEMO/offline execution. No model can confirm a mutation.
"""
from datetime import datetime,date,timedelta,time,timezone
from typing import Literal
import hashlib,json,re,uuid
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import select,or_,func
from ..models import TeamEvent,TeamMember,Customer,Message,User,ChatSession
from ..security import allowed_customer_ids
from ..api.common import jsonable
from ..audit import audit
from .. import schedule_chat as legacy,jobs
from . import practical,schedule_contract as contract

class ScheduleQueryIn(BaseModel):
    model_config=ConfigDict(extra="forbid")
    period:Literal["TODAY","TOMORROW","THIS_WEEK","NEXT_WEEK","EXPLICIT"]="TODAY"
    start:date|None=None
    end:date|None=None
    daypart:Literal["ALL","MORNING","AFTERNOON"]="ALL"
    scope:Literal["SELF","TEAM"]="SELF"
    member_id:uuid.UUID|None=None
    customer_id:uuid.UUID|None=None
    departments:list[str]=Field(default_factory=list,max_length=10)

def fingerprint(e):
    fields={k:getattr(e,k) for k in ("event_id","org_id","title","note","kind","start_date","end_date",
        "start_time","assignee_ids","customer_id","status","active","updated_at","created_by")}
    if fields["updated_at"]:
        fields["updated_at"]=fields["updated_at"].astimezone(timezone.utc)
    return hashlib.sha256(json.dumps(jsonable(fields),ensure_ascii=False,sort_keys=True,
                                     separators=(",",":")).encode()).hexdigest()


def own_scope(user,db):
    return allowed_customer_ids(db,user)

def query(db,user,a,now=None):
    now=now or datetime.now(timezone.utc)
    rng=contract.period_range(a.period,now=now,start=a.start,end=a.end,daypart=a.daypart)
    scope=own_scope(user,db)
    if a.customer_id and a.customer_id not in scope:raise ValueError("CUSTOMER_DENIED")
    from .agent_calendar import roster, normalized_department
    people=roster(db,user,a.scope)
    if a.departments:
        wanted={normalized_department(x) for x in a.departments}
        if "" in wanted or not wanted<={normalized_department(x["department"]) for x in people if x["department"]}:
            raise ValueError("DEPARTMENT_NOT_REGISTERED")
        people=[x for x in people if normalized_department(x["department"]) in wanted]
    if a.member_id:
        m=db.get(TeamMember,a.member_id)
        if not m or m.org_id!=user.org_id or not m.active or (a.scope=="SELF" and m.user_id!=user.user_id):
            raise ValueError("MEMBER_DENIED")
    if a.member_id and str(a.member_id) not in {p["member_id"] for p in people}:raise ValueError("MEMBER_DEPARTMENT_MISMATCH" if a.departments else "MEMBER_DENIED")
    q=select(TeamEvent).where(TeamEvent.org_id==user.org_id,TeamEvent.active.is_(True),
        TeamEvent.start_date<=rng.end,func.coalesce(TeamEvent.end_date,TeamEvent.start_date)>=rng.start,
        or_(TeamEvent.customer_id.is_(None),TeamEvent.customer_id.in_(scope)))
    if a.customer_id:q=q.where(TeamEvent.customer_id==a.customer_id)
    rows=list(db.scalars(q.order_by(TeamEvent.start_date,TeamEvent.start_time,TeamEvent.event_id)))
    members=practical.own_member_ids(db,user)
    if a.scope=="SELF":
        rows=[e for e in rows if members.intersection(e.assignee_ids or []) or
              (not e.assignee_ids and e.created_by==user.user_id)]
    if a.member_id:rows=[e for e in rows if str(a.member_id) in (e.assignee_ids or [])]
    if a.departments:
        selected={x["member_id"] for x in people}
        rows=[e for e in rows if selected.intersection(e.assignee_ids or [])]
    def fits(e):
        if not rng.time_from and not rng.time_to:return True
        try:t=time.fromisoformat(e.start_time)
        except (ValueError,TypeError):return False
        return (not rng.time_from or t>=rng.time_from) and (not rng.time_to or t<rng.time_to)
    rows=[e for e in rows if fits(e)]
    people_by_id={x["member_id"]:x for x in roster(db,user,"TEAM")}
    return [practical.event_dict(db,e,user)|{"fingerprint":fingerprint(e),"assignee_ids":e.assignee_ids or [],
             "assignees":[people_by_id[i] for i in e.assignee_ids or [] if i in people_by_id],
             "customer_name":db.get(Customer,e.customer_id).canonical_name if e.customer_id and db.get(Customer,e.customer_id) else None}
            for e in rows],rng

def result(ctx,a):
    from .tools import _out
    try:rows,rng=query(ctx.db,ctx.user,a)
    except ValueError as e:return _out("DENIED" if "DENIED" in str(e) else "ERROR",ctx,error=str(e))
    from .agent_calendar import roster, normalized_department
    people=roster(ctx.db,ctx.user,a.scope)
    if a.departments:
        wanted={normalized_department(x) for x in a.departments}
        people=[x for x in people if normalized_department(x["department"]) in wanted]
    if a.member_id:people=[x for x in people if x["member_id"]==str(a.member_id)]
    for p in people:
        n=sum(p["member_id"] in r["assignee_ids"] for r in rows)
        p["visible_event_count"]=n
        p["visibility"]="VISIBLE_EVENTS" if n else "NO_VISIBLE_EVENTS_NOT_AVAILABILITY"
    return _out("OK" if rows else "EMPTY",ctx,records=rows,source_ids=[r["event_id"] for r in rows],
        total=len(rows),scope={"start":rng.start.isoformat(),"end":rng.end.isoformat(),"scope":a.scope,"daypart":a.daypart,
                               "departments":a.departments,"member_id":str(a.member_id) if a.member_id else None,
                               "customer_id":str(a.customer_id) if a.customer_id else None,"members":people,
                               "visibility_note":"Only currently accessible shared events; no visible event does not establish availability."})

SCHEDULE=re.compile(r"일정|스케[줄쥴]|캘린더|달력")
READ=re.compile(r"알려|보여|조회|확인|뭐|어떻|있[어나니]|목록")
MUTATE=re.compile(r"옮겨|옮기|미뤄|변경|바꿔|취소|삭제")
CONFIRM=re.compile(r"^(?:일정\s*)?(?:변경|취소)?\s*(?:확정|승인|실행)(?:해\s*줘|해줘|합니다)?[.!]?$")
NEGATE=re.compile(r"하지\s*마|하지\s*말|않[아게]|말아|안\s*(?:잡|등록|변경|취소|삭제)|취소하지|변경하지|등록하지")
ORDINAL={"첫":1,"두":2,"세":3,"네":4,"다섯":5}
def last_assistant(db,sess,umsg):
    return db.scalar(select(Message).where(Message.session_id==sess.session_id,Message.role=="assistant",
        Message.seq<umsg.seq).order_by(Message.seq.desc()).limit(1))

def previous_refs(b):
    if b.get("kind")=="schedule_list":return b.get("schedule_refs",[])
    if b.get("kind")=="team_event" and b.get("schedule_ref"):return [b["schedule_ref"]]
    return []

def ref(e):return {"event_id":str(e.event_id),"fingerprint":fingerprint(e)}

def finish(kind,status,message,**blocks):
    return {"status":status,"message":message,"blocks":{"kind":kind,"provider":"system","is_demo":False,**blocks}}

def proposal_result(db,user,sess,umsg,text,b):
    prev=previous_refs(b)
    if not prev:return finish("schedule_action","NEEDS_INPUT","먼저 변경할 일정을 조회하거나 등록한 뒤 대상 일정을 선택해 주세요.")
    m=re.search(r"(\d+)\s*번째|("+"|".join(ORDINAL)+r")\s*번째",text)
    ordinal=(int(m[1]) if m[1] else ORDINAL[m[2]]) if m else 1 if len(prev)==1 else None
    if ordinal is None:return finish("schedule_action","NEEDS_INPUT","변경할 일정의 번호를 지정해 주세요.")
    current=[]
    for p in prev:
        e=db.get(TeamEvent,uuid.UUID(p["event_id"]),populate_existing=True)
        if practical.event_visible(db,user,e):current.append(contract.EventRef(**ref(e)))
    try:selected=contract.resolve_event([contract.EventRef(**p) for p in prev],current,ordinal=ordinal)
    except ValueError as e:return finish("schedule_action","NEEDS_INPUT","일정이 변경되었거나 권한이 없습니다. 다시 조회해 주세요.",reason=str(e))
    e=db.get(TeamEvent,uuid.UUID(selected.event_id))
    cancel=bool(re.search(r"취소|삭제",text))
    if cancel and re.search(r"옮겨|옮기(?:고|면서)|변경(?:해|하고|하면서)|바꿔|미뤄",text):
        return finish("schedule_action","NEEDS_INPUT","일정 변경과 취소 중 하나를 지정해 주세요.")
    if cancel:changes={"active":False}
    else:
        d=legacy.parse_date(text)
        t=legacy.parse_time(text)
        if legacy.invalid_explicit_time(text) or (not d and not t):return finish("schedule_action","NEEDS_INPUT","옮길 날짜나 시간을 명확히 지정해 주세요.")
        changes={}
        if d:
            changes["start_date"]=d.isoformat()
            changes["end_date"]=(e.end_date+(d-e.start_date)).isoformat() if e.end_date and e.start_date else None
        if t:changes["start_time"]=t
    action={"proposal_id":str(umsg.message_id),"event_id":selected.event_id,"fingerprint":selected.fingerprint,
            "operation":"CANCEL" if cancel else "UPDATE","changes":changes,"customer_id":str(e.customer_id) if e.customer_id else None}
    label="취소" if cancel else "변경"
    return finish("schedule_proposal","NEEDS_INPUT",
        f"{e.title} ({e.start_date or '날짜 미정'} {e.start_time}) 일정 {label} 요청입니다. "
        +(f"변경 내용: {changes.get('start_date','기존 날짜')} {changes.get('start_time','기존 시간')}. " if not cancel else "")
        +"확정하기 전에는 변경되지 않습니다. '일정 "+label+" 확정'이라고 입력하세요.",
        schedule_proposal=action)

def event_snapshot(e):
    return jsonable({k:getattr(e,k) for k in ("event_id","title","note","kind","start_date","end_date",
                         "start_time","assignee_ids","customer_id","status","active","created_by")})

def calendar_lock(db,org_id):
    # Serialize the shared calendar write paths within one org, including
    # empty-day insertions. This is not a new calendar database.
    from sqlalchemy import text
    db.execute(text("select pg_advisory_xact_lock(hashtextextended(:k,0))"),{"k":"team-calendar:"+str(org_id)})

def event_owners(db,e):
    ids=set(e.assignee_ids or [])
    if not ids:return {("user",str(e.created_by))}
    members=list(db.scalars(select(TeamMember).where(TeamMember.org_id==e.org_id,
                  TeamMember.member_id.in_([uuid.UUID(i) for i in ids]))))
    out={("member",i) for i in ids}
    out.update(("user",str(m.user_id)) for m in members if m.user_id)
    return out

def same_owners(db,a,b):
    return bool(event_owners(db,a)&event_owners(db,b))

def destination_conflict(db,e,start,end,hhmm):
    if not start:return False
    rows=db.scalars(select(TeamEvent).where(TeamEvent.org_id==e.org_id,TeamEvent.active.is_(True),
        TeamEvent.event_id!=e.event_id,TeamEvent.status!="DONE",TeamEvent.start_date<=(end or start),
        func.coalesce(TeamEvent.end_date,TeamEvent.start_date)>=start).execution_options(populate_existing=True))
    # No duration recorded for legacy events: cannot prove disjoint intervals.
    # Conservative same-owner same-day block; never disclose hidden event contents.
    return any(same_owners(db,e,x) for x in rows)

# The explicit offline adapter separates source and target before parsing dates.
# It does not claim to understand arbitrary natural language. Unknown patterns
# return a clarification, not an inferred write.
DIRECT_SOURCE=re.compile(r"^(?:지금\s*)?(?P<source>.+?)\s*일정에\s*(?P<label>.+?)\s*(?:있는데|있잖아|있는)\s*(?:그거\s*|그\s*일정을\s*)?(?P<target>.+)$")
DATE_ATOM=re.compile(r"(?:(?:\d{4})\s*[년./-]\s*)?\d{1,2}\s*(?:월|/|\.|-)\s*\d{1,2}\s*일?|오늘|내일|모레")
def normalized_label(s):return re.sub(r"\s+","",s).rstrip(".!?")

def direct_request(db,user,sess,umsg,text):
    m=DIRECT_SOURCE.fullmatch(text)
    if not m:return None
    source=m["source"].strip()
    if not DATE_ATOM.fullmatch(source):return None
    day=legacy.parse_date(source)
    label=normalized_label(m["label"])
    tail=m["target"].strip()
    cancel=bool(re.fullmatch(r"(?:일정\s*)?(?:취소|삭제)(?:해\s*줘|해줘|해|해주세요)[.!]?",tail))
    if not cancel:
        target=re.fullmatch(r"(?P<date>"+DATE_ATOM.pattern+r")\s*(?:로|으로)\s*(?:변경|이동|옮겨|바꿔)(?:해\s*줘|해줘|줘|주세요|해|해주세요)?[.!]?",tail)
        if not target:return finish("schedule_action","NEEDS_INPUT","기존 날짜와 변경할 날짜를 명확히 지정해 주세요.",reason="DIRECT_REQUEST_UNSUPPORTED")
        dest=legacy.parse_date(target["date"])
        if not dest:return finish("schedule_action","NEEDS_INPUT","유효한 변경 날짜를 지정해 주세요.",reason="INVALID_DATE")
    if not day or not label:return finish("schedule_action","NEEDS_INPUT","기존 날짜와 일정명을 확인해 주세요.")
    calendar_lock(db,user.org_id)
    # Restrict autonomous direct writes to existing self-edit authority.
    # A contact's name in the title is not proof of an assignee ID.
    matches=[e for e in practical.own_events(db,user,day,day) if
             e.start_date==day and (normalized_label(e.title)==label or
             normalized_label(re.sub(r"\s*\[msg:[^\]]+\]","",e.note or ""))==label)]
    if len(matches)!=1:
        return finish("schedule_action","NEEDS_INPUT","해당 날짜의 변경 가능한 일정을 하나로 특정하지 못했습니다. 일정을 확인해 주세요.",reason="EVENT_NOT_UNIQUE_OR_DENIED")
    e=matches[0]
    if e.status=="DONE":return finish("schedule_action","NEEDS_INPUT","완료된 일정은 자동으로 변경하지 않습니다.",reason="EVENT_COMPLETED")
    # Do not change other assignees' appointments without separate approval.
    if set(e.assignee_ids or [])-practical.own_member_ids(db,user):
        return finish("schedule_action","NEEDS_INPUT","공동 담당 일정은 별도 확인이 필요합니다.",reason="OTHER_ASSIGNEE")
    changes={"active":False} if cancel else {"start_date":dest.isoformat(),
        "end_date":(e.end_date+(dest-e.start_date)).isoformat() if e.end_date else None}
    action={"proposal_id":str(umsg.message_id),"event_id":str(e.event_id),"fingerprint":fingerprint(e),
            "operation":"CANCEL" if cancel else "UPDATE","changes":changes,"customer_id":str(e.customer_id) if e.customer_id else None,
            "direct_user_request":True}
    return confirm(db,user,sess,action)


def confirm(db,user,sess,proposal):
    # Current queue claim and permission must both hold before touching calendar.
    jobs.fenced_job(db)
    db.refresh(user);db.refresh(sess)
    if not user.active or sess.archived or sess.user_id!=user.user_id or sess.org_id!=user.org_id:
        return finish("schedule_action","FAILED","권한이 변경되어 실행하지 않았습니다.")
    calendar_lock(db,user.org_id)
    e=db.scalar(select(TeamEvent).where(TeamEvent.event_id==uuid.UUID(proposal["event_id"])).with_for_update().execution_options(populate_existing=True))
    if not practical.event_visible(db,user,e) or fingerprint(e)!=proposal["fingerprint"]:
        return finish("schedule_action","NEEDS_INPUT","일정이 변경되었거나 권한이 없습니다. 다시 조회해 주세요.")
    changes=proposal["changes"]
    if e.status=="DONE" or set(e.assignee_ids or [])-practical.own_member_ids(db,user):
        return finish("schedule_action","NEEDS_INPUT","완료 또는 공동 담당 일정은 별도 확인이 필요합니다.",reason="EVENT_PROTECTED")
    before=event_snapshot(e)
    from . import schedule_optimize as opt
    constraints=[]
    from ..models import EventPlanning
    meta=db.get(EventPlanning,e.event_id,populate_existing=True)
    if meta and (meta.confirmed_appointment or not meta.movable):
        return finish("schedule_action","NEEDS_INPUT","확정 약속 또는 변경 불가 일정은 별도 검토가 필요합니다.",reason="EVENT_PROTECTED")
    if proposal["operation"]=="UPDATE":
        start=date.fromisoformat(changes["start_date"]) if changes.get("start_date") else e.start_date
        end=date.fromisoformat(changes["end_date"]) if changes.get("end_date") else None if "end_date" in changes else e.end_date
        constraints,reason=opt.move_guard(db,user,e,start,changes.get("start_time",e.start_time))
        if reason:return finish("schedule_action","NEEDS_INPUT","방문 조건, 확정 약속 또는 업무 기한을 확인해 주세요. 일정을 변경하지 않았습니다.",reason=reason)
        if destination_conflict(db,e,start,end,changes.get("start_time",e.start_time)):
            return finish("schedule_action","NEEDS_INPUT","변경할 날짜에 다른 일정이 있어 소요시간과 이동 가능 여부를 확인해야 합니다. 기존 일정은 유지했습니다.",reason="DESTINATION_CONFLICT")
    if proposal["operation"]=="CANCEL" and changes=={"active":False}:e.active=False
    elif proposal["operation"]=="UPDATE" and changes and set(changes)<={"start_date","end_date","start_time"}:
        for k,v in changes.items():setattr(e,k,date.fromisoformat(v) if k.endswith("_date") and v else v)
    else:return finish("schedule_action","FAILED","잘못된 일정 변경 계약입니다.")
    e.updated_at=datetime.now(timezone.utc)
    db.flush()
    db.refresh(e)
    jobs.checkpoint(db,"schedule_mutation",{"proposal_id":proposal["proposal_id"],"event_id":str(e.event_id),"operation":proposal["operation"]})
    after=event_snapshot(e)
    from ..models import PracticalTaskLink
    link=db.scalar(select(PracticalTaskLink).where(PracticalTaskLink.event_id==e.event_id))
    task_id=str(link.task_id) if link and practical.own_task(db,user,link.task_id) else None
    detail={"proposal_id":proposal["proposal_id"],"before":before,"after":after,
            "requested_by":str(user.user_id),"approved_by":str(user.user_id),
            "reason":"EXPLICIT_USER_REQUEST","task_id":task_id,"constraint_refs":constraints,
            "ai_recommended":bool(proposal.get("ai_recommended")),"executed_at":e.updated_at.isoformat()}
    audit(db,org_id=user.org_id,actor_id=user.user_id,action="team_event.chat_"+proposal["operation"].lower(),
          target_type="team_event",target_id=e.event_id,detail=detail)
    return finish("team_event","COMPLETED",f"{e.title} 일정을 {'취소' if not e.active else '변경'}했습니다. "
          f"{before['start_date']} {before['start_time']} → {after['start_date']} {after['start_time']}",
          event_id=str(e.event_id),schedule_ref=ref(e) if e.active else None,
          change_receipt={"before":before,"after":after,"task_id":task_id})

def handle(db,user,sess,umsg,text,choice=None):
    t=text.strip();last=last_assistant(db,sess,umsg)
    b=(last.content_blocks or {}) if last else {}
    if NEGATE.search(t) and (SCHEDULE.search(t) or legacy.detect(t) or MUTATE.search(t) and b.get("kind") in ("schedule_list","schedule_proposal","team_event")):
        return finish("schedule_action","COMPLETED","요청에 따라 일정을 변경하지 않았습니다.")
    if (CONFIRM.fullmatch(t) and (b.get("kind")=="schedule_proposal" or SCHEDULE.search(t))) or (choice or {}).get("schedule_confirm_id"):
        p=b.get("schedule_proposal")
        if not p or (choice or {}).get("schedule_confirm_id") not in (None,p["proposal_id"]):
            return finish("schedule_action","NEEDS_INPUT","현재 확정할 일정 변경 요청이 없습니다.")
        if ("취소" in t and p["operation"]!="CANCEL") or ("변경" in t and p["operation"]!="UPDATE"):
            return finish("schedule_action","NEEDS_INPUT","확정할 작업 유형이 일치하지 않습니다.")
        return confirm(db,user,sess,p)
    if MUTATE.search(t) and (SCHEDULE.search(t) or previous_refs(b) and re.search(r"그중|그\s*중|아까|첫\s*번째|\d+\s*번째",t)):
        # Questions/negation never enter a mutation path. A proposal is not a mutation.
        if "?" in t or re.search(r"가능|방법|어떻게",t):return finish("schedule_action","NEEDS_INPUT","일정 변경을 원하면 대상과 변경 내용을 요청해 주세요.")
        direct=direct_request(db,user,sess,umsg,t)
        if direct:return direct
        return proposal_result(db,user,sess,umsg,t,b)
    if legacy.detect(t) and legacy.parse_kind(t)=="VISIT":
        from . import schedule_optimize as opt,planner
        plan=planner.plan(db,user.org_id,own_scope(user,db),t,sess.context,choice)
        if plan.get("customer") and plan["status"] not in ("DENIED","AMBIGUOUS"):
            cid=uuid.UUID(plan["customer"]["customer_id"])
            rs,uncertain=opt.rules(db,user,cid)
            if rs or uncertain:
                day=legacy.parse_date(t);hhmm=legacy.parse_time(t)
                if not day or not hhmm:
                    rec=opt.recommendation(db,user,cid,day or practical.today(),urgent=bool(re.search(r"긴급|급해|급한",t)))
                    a,b=rec["plan_a"],rec["plan_b"]
                    part=lambda x:"오후" if x=="AFTERNOON" else "오전"
                    lines=["승인된 방문 조건과 기존 일정을 조회했습니다. 다음은 확정 일정이 아닌 후보입니다."]
                    lines.append("A 기존 일정 유지: "+(a["date"]+" "+part(a["daypart"]) if a else "확인 가능한 후보 없음"))
                    lines.append("B 조기 방문: "+(b["date"]+" "+part(b["daypart"])+" (기존 연락 업무 이동 검토 필요)" if b else "적격 교체 일정 없음"))
                    lines.append("방문 소요시간과 도로 이동시간은 미확인입니다. 기존 일정은 변경하지 않았습니다.")
                    return finish("schedule_recommendation","NEEDS_INPUT","\n".join(lines),recommendation=rec)
                _,reason=opt.check_visit(db,user,cid,day,hhmm)
                if reason:return finish("schedule_action","NEEDS_INPUT","거래처 방문 조건을 확인해야 합니다. 일정을 등록하지 않았습니다.",reason=reason)
    if not SCHEDULE.search(t) or not READ.search(t) or legacy.detect(t):return None
    period="TODAY"
    if re.search(r"다음\s*주|담주",t):period="NEXT_WEEK"
    elif re.search(r"이번\s*주",t):period="THIS_WEEK"
    elif "내일" in t:period="TOMORROW"
    elif "오늘" not in t:
        d=legacy.parse_date(t)
        if d:period="EXPLICIT"
        else:d=None
    daypart="AFTERNOON" if "오후" in t else "MORNING" if "오전" in t else "ALL"
    team=bool(re.search(r"팀|전체|직원",t))
    members=[m for m in db.scalars(select(TeamMember).where(TeamMember.org_id==user.org_id,TeamMember.active.is_(True))) if m.name and m.name in t]
    if len(members)>1:return finish("schedule_list","NEEDS_INPUT","팀원 이름을 한 명으로 특정해 주세요.")
    if members:team=True
    cid=None
    if re.search(r"병원|거래처|의원",t):
        from . import planner
        plan=planner.plan(db,user.org_id,own_scope(user,db),t,sess.context,choice)
        if plan["status"] in ("DENIED","AMBIGUOUS") or not plan.get("customer"):
            return finish("schedule_list","NEEDS_INPUT","조회할 거래처를 명확히 확인해 주세요.")
        cid=uuid.UUID(plan["customer"]["customer_id"])
    a=ScheduleQueryIn(period=period,start=d if period=="EXPLICIT" else None,end=d if period=="EXPLICIT" else None,
                      daypart=daypart,scope="TEAM" if team else "SELF",
                      member_id=members[0].member_id if members else None,customer_id=cid)
    try:rows,rng=query(db,user,a)
    except ValueError as e:return finish("schedule_list","NEEDS_INPUT","일정 조회 조건을 확인해 주세요.",reason=str(e))
    lines=[f"{rng.start} ~ {rng.end} · {'팀 공유' if team else '내'} 일정 {len(rows)}건"]
    lines.extend(f"{i}. {r['start_date']} {r['start_time'] or '시간 미정'} · {r['title']} · 담당 "
                 f"{', '.join(p.get('name') or '?' for p in r.get('assignees') or []) or '미지정'} · {r['status']}" for i,r in enumerate(rows,1))
    return finish("schedule_list","COMPLETED","\n".join(lines),schedule_refs=[{k:r[k] for k in ("event_id","fingerprint")} for r in rows],schedule_rows=rows,
                  source="POSTGRESQL_TEAM_EVENTS")

_CUSTOMER_KEYS = ("customer_id", "customer_ids", "customer_options")
_REQUEST_ONLY_KEYS = ("args", "arguments", "rejected_calls")


def referenced_customer_ids(value, out=None) -> set[str]:
    """Collect every customer reference stored in an answer block (any route).

    A33 §4.5: stored evidence must not be re-shown once the customer scope is
    revoked. Rule/restricted-mode answers embed customer rows at arbitrary depth
    (profile.records, context, task, options), so the check walks the whole
    block instead of trusting a route-specific shape.
    """
    out = set() if out is None else out
    if isinstance(value, dict):
        for k, v in value.items():
            if k in _CUSTOMER_KEYS:
                for item in (v if isinstance(v, list) else [v]):
                    if isinstance(item, str) and item:
                        out.add(item)
            if k in _REQUEST_ONLY_KEYS:
                continue  # model-requested arguments (possibly denied) are not returned data
            if isinstance(v, (dict, list)):
                referenced_customer_ids(v, out)
    elif isinstance(value, list):
        for v in value:
            referenced_customer_ids(v, out)
    return out


def historical_visible(db,user,b,scope=None):
    from .agent_calendar import change_history_visible, history_visible
    from .context import digest
    refs = referenced_customer_ids(b)
    if refs:
        scope = scope if scope is not None else allowed_customer_ids(db, user)
        names = {str(i) for i in scope}
        if not refs <= names:
            return False
    outcome = (b.get("evidence") or {}).get("llm_plan") or {}
    expected_scope = outcome.get("customer_scope_sha256")
    if expected_scope and expected_scope != digest(sorted(str(i) for i in allowed_customer_ids(db, user))):
        return False
    if not outcome and b.get("calendar_changes") and not change_history_visible(db, user, b["calendar_changes"]):
        return False
    if not history_visible(db,user,outcome):return False
    if b.get("kind")=="schedule_recommendation":
        rec=b.get("recommendation") or {}
        if not rec.get("customer_id") or uuid.UUID(rec["customer_id"]) not in allowed_customer_ids(db,user):return False
        swap=(rec.get("plan_b") or {}).get("swap")
        return not swap or practical.event_visible(db,user,db.get(TeamEvent,uuid.UUID(swap["event_id"])))
    if b.get("kind") not in ("schedule_list","schedule_proposal","team_event"):return True
    ids={x["event_id"] for x in b.get("schedule_refs",[])}
    for key in ("schedule_ref","schedule_proposal"):
        if b.get(key):ids.add(b[key]["event_id"])
    if b.get("event_id"):ids.add(b["event_id"])
    scope=allowed_customer_ids(db,user)
    for id in ids:
        e=db.get(TeamEvent,uuid.UUID(id),populate_existing=True)
        if not e or e.org_id!=user.org_id or (e.customer_id and e.customer_id not in scope):
            return False
    receipt=b.get("change_receipt") or {}
    for snapshot in (receipt.get("before"),receipt.get("after"),b.get("schedule_proposal")):
        if snapshot and snapshot.get("customer_id") and uuid.UUID(snapshot["customer_id"]) not in scope:return False
    # New list results also carry original customer binding. Never show an old
    # customer's title if the event was moved to a different customer.
    for item in b.get("schedule_rows",[]):
        e=db.get(TeamEvent,uuid.UUID(item["event_id"]))
        if item.get("customer_id")!=(str(e.customer_id) if e.customer_id else None):return False
    return True
