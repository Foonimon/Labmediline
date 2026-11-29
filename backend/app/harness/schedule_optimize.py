"""A27 deterministic visit recommendations. No implicit writes or external calls.

Half-day candidates are NOT confirmed appointments. Unknown duration/travel is
explicit. Only explicitly movable, unconfirmed, low-priority linked CONTACT
work with a known deadline and duration can be considered for an early swap.
"""
from datetime import date,datetime,timedelta,time,timezone
import hashlib,uuid
from sqlalchemy import select,func
from ..models import (VisitConstraint,EventPlanning,CustomerNote,MemoryVersion,Customer,
                      TeamEvent,PracticalTaskLink,PracticalTask,AgentMemory,Agent)
from ..security import allowed_customer_ids
from ..api.common import jsonable
from . import practical

PARTS=("MORNING","AFTERNOON")
HORIZON_DAYS=14 # PROPOSED search horizon; not a work-hours assumption.

def source_hash(s):return hashlib.sha256(s.encode()).hexdigest()

def rule_dict(r):
    return jsonable({k:getattr(r,k) for k in ("rule_id","customer_id","source_note_id","source_hash",
        "kind","daypart","weekdays","valid_from","valid_until","status","approved_by",
        "memory_version_id","updated_at","supersedes_id")})|{"scope":"CUSTOMER_VISITS"}

def rules(db,user,cid):
    c=db.get(Customer,cid,populate_existing=True)
    if not c or not c.active or c.org_id!=user.org_id or cid not in allowed_customer_ids(db,user):
        raise ValueError("CUSTOMER_DENIED")
    rows=list(db.scalars(select(VisitConstraint).where(VisitConstraint.org_id==user.org_id,
        VisitConstraint.customer_id==cid,VisitConstraint.status.in_(("APPROVED","DRAFT")))
        .order_by(VisitConstraint.rule_id).execution_options(populate_existing=True)))
    approved=[];uncertain=[]
    for r in rows:
        n=db.get(CustomerNote,r.source_note_id,populate_existing=True)
        m=db.get(MemoryVersion,r.memory_version_id,populate_existing=True) if r.memory_version_id else None
        ok=(r.status=="APPROVED" and n and n.active and n.org_id==user.org_id and n.customer_id==cid
            and source_hash(n.content)==r.source_hash and source_hash(r.source_text)==r.source_hash
            and m and m.org_id==r.org_id and m.subject_type=="VISIT_CONSTRAINT" and m.subject_id==r.rule_id
            and m.approved_by==r.approved_by and m.summary==r.source_text)
        (approved if ok else uncertain).append(r)
    return approved,uncertain

def applicable(r,day):
    return (not r.valid_from or day>=r.valid_from) and (not r.valid_until or day<=r.valid_until)

def forbidden(rs,day,part):
    out=[]
    for r in rs:
        if not applicable(r,day):continue
        matches=(not r.weekdays or day.weekday() in r.weekdays) and r.daypart in ("ALL",part)
        if (r.kind=="FORBID" and matches) or (r.kind=="ALLOW_ONLY" and not matches):out.append(r)
    return out

def unresolved(rs,day):
    return [r for r in rs if applicable(r,day)]

def occupied_parts(db,e,day):
    if not e.start_date or not e.start_date<=day<=(e.end_date or e.start_date):return set()
    if e.status=="DONE":return set()
    if e.start_date!=day or (e.end_date and e.end_date>day) or not e.start_time:return set(PARTS)
    try:t=time.fromisoformat(e.start_time)
    except (TypeError,ValueError):return set(PARTS)
    m=db.get(EventPlanning,e.event_id,populate_existing=True)
    minute=t.hour*60+t.minute
    # Legacy start time proves the occupied half-day, not the duration.
    # For a morning start with unknown duration, noon crossover is unknown.
    if not m:return set(PARTS) if minute<720 else {"AFTERNOON"}
    stop=minute+m.duration_minutes
    return {p for p,lo,hi in (("MORNING",0,720),("AFTERNOON",720,1440)) if minute<hi and stop>lo}

def all_owned_events(db,user,start,end):
    # Include inaccessible events in occupancy, but never expose their data.
    # Resolve member/user identities, not names. A hidden event still consumes time.
    from .schedule_runtime import event_owners
    q=select(TeamEvent).where(TeamEvent.org_id==user.org_id,TeamEvent.active.is_(True),
       TeamEvent.status!="DONE",TeamEvent.start_date<=end,func.coalesce(TeamEvent.end_date,TeamEvent.start_date)>=start)
    return [e for e in db.scalars(q.execution_options(populate_existing=True))
            if ("user",str(user.user_id)) in event_owners(db,e)]

def linked_task(db,user,e):
    link=db.scalar(select(PracticalTaskLink).where(PracticalTaskLink.event_id==e.event_id))
    if not link:return None
    t=practical.own_task(db,user,link.task_id)
    if not t or t.org_id!=e.org_id or t.customer_id!=e.customer_id:return None
    return t

def eligible_swap(db,user,e):
    if not practical.event_visible(db,user,e) or e.kind!="CONTACT" or e.status=="DONE":return None
    if set(e.assignee_ids or [])-practical.own_member_ids(db,user):return None
    m=db.get(EventPlanning,e.event_id,populate_existing=True)
    t=linked_task(db,user,e)
    if not m or not m.movable or m.confirmed_appointment or not t or t.priority!="LOW" or not t.due_date or t.status in practical.TERMINAL:
        return None
    if not e.start_time or (e.end_date and e.end_date!=e.start_date):return None
    return t,m

def recommendation(db,user,cid,start,*,days=HORIZON_DAYS,urgent=False):
    if type(days) is not int or not 1<=days<=31:raise ValueError("HORIZON_INVALID")
    rs,uncertain=rules(db,user,cid)
    end=start+timedelta(days=days-1)
    events=all_owned_events(db,user,start,end)
    slots=[(start+timedelta(days=i),part) for i in range(days) for part in PARTS]
    def blockers(day,part,exclude=None):
        return [e for e in events if e.event_id!=exclude and part in occupied_parts(db,e,day)]
    def visit_ok(day,part):
        return not forbidden(rs,day,part) and not unresolved(uncertain,day)
    def candidate(day,part):
        return {"date":day.isoformat(),"daypart":part,"constraint_refs":[rule_dict(r) for r in rs if applicable(r,day)],
                "status":"REVIEW_REQUIRED","travel_status":"UNAVAILABLE","duration_status":"UNKNOWN",
                "reason":"HALF_DAY_CANDIDATE_NOT_CONFIRMED"}
    a=next((candidate(day,part) for day,part in slots if visit_ok(day,part) and not blockers(day,part)),None)
    b=None
    if a:
        cutoff=(date.fromisoformat(a["date"]),PARTS.index(a["daypart"]))
        for day,part in slots:
            if (day,PARTS.index(part))>=cutoff:break
            if not visit_ok(day,part):continue
            busy=blockers(day,part)
            if len(busy)!=1:continue
            e=busy[0];em=eligible_swap(db,user,e)
            if not em:continue
            t,m=em
            # Move remote contact to a later empty half-day, not the candidate
            # visit day. Existing task due date and duration must fit.
            replacements=[]
            for d,p in slots:
                if d<=day or d>t.due_date or blockers(d,p,exclude=e.event_id) or m.duration_minutes>720:continue
                replacements.append((d,p))
            if not replacements:continue
            d,p=replacements[0]
            from .schedule_runtime import fingerprint
            b=candidate(day,part)|{"swap":{"event_id":str(e.event_id),"event_fingerprint":fingerprint(e),
                  "task_id":str(t.task_id),"task_revision":t.revision,"from_date":e.start_date.isoformat(),
                  "from_time":e.start_time,"replacement_date":d.isoformat(),"replacement_daypart":p,
                  "duration_minutes":m.duration_minutes,"due_date":t.due_date.isoformat(),
                  "priority":t.priority,"requires_approval":True}}
            break
    return {"customer_id":str(cid),"plan_a":a,"plan_b":b,
            "preferred":"B" if urgent and b else "A" if a else None,
            "uncertain_rule_ids":[str(r.rule_id) for r in uncertain],
            "status":"REVIEW_REQUIRED" if a or b else "NO_CANDIDATE",
            "source":"POSTGRESQL_CALENDAR_TASKS_APPROVED_VISIT_RULES","auto_applied":False,
            "policy_status":"PROPOSED","horizon_days":days}

def check_visit(db,user,cid,day,hhmm,duration=None):
    rs,uncertain=rules(db,user,cid)
    if not day:return [],"VISIT_DATE_UNKNOWN" if rs or uncertain else None
    if unresolved(uncertain,day):return [],"VISIT_RULE_UNVERIFIED"
    if not rs:return [],None
    active=[r for r in rs if applicable(r,day)]
    if not active:return [],None
    if not hhmm:return [],"VISIT_TIME_UNKNOWN"
    t=time.fromisoformat(hhmm);minute=t.hour*60+t.minute
    parts={"MORNING" if minute<720 else "AFTERNOON"}
    if duration and minute+duration>720 and minute<720:parts.add("AFTERNOON")
    if duration and minute+duration>1440:return [],"VISIT_DURATION_CROSSES_DAY"
    hits=[r for p in parts for r in forbidden(rs,day,p)]
    # Unknown duration cannot certify a visit ending before a forbidden period.
    if not duration and minute<720 and forbidden(rs,day,"AFTERNOON"):return [],"VISIT_DURATION_UNKNOWN"
    return [rule_dict(r) for r in active],"VISIT_RULE_CONFLICT" if hits else None

def move_guard(db,user,e,start,hhmm):
    m=db.get(EventPlanning,e.event_id,populate_existing=True)
    t=linked_task(db,user,e)
    if m and (not m.movable or m.confirmed_appointment):return [],"EVENT_PROTECTED"
    if t and t.due_date and start and start>t.due_date:return [],"TASK_DEADLINE"
    if e.kind=="VISIT" and e.customer_id:return check_visit(db,user,e.customer_id,start,hhmm,m.duration_minutes if m else None)
    return [],None

def issues(db,user,start,days=HORIZON_DAYS):
    out=[]
    for e in practical.own_events(db,user,start,start+timedelta(days=days-1)):
        if e.kind!="VISIT" or not e.customer_id or e.status=="DONE":continue
        m=db.get(EventPlanning,e.event_id,populate_existing=True)
        refs,reason=check_visit(db,user,e.customer_id,e.start_date,e.start_time,m.duration_minutes if m else None)
        if not reason:continue
        from .schedule_runtime import fingerprint
        key=source_hash(str(e.event_id)+fingerprint(e)+reason+str(refs))
        out.append({"issue_id":key,"event_id":str(e.event_id),"customer_id":str(e.customer_id),
                    "reason":reason,"constraint_refs":refs,
                    "recommendation":recommendation(db,user,e.customer_id,max(start,e.start_date)),
                    "auto_applied":False})
    return out
