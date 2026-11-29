"""Atomic, explicit user-approved batch rescheduling of existing CONTACT events.

A preview is server-signed, user/org bound and short-lived. The signature does
not authorize any write without an explicit confirmation and fresh DB checks.
This initial slice deliberately excludes visits (route feasibility unverified),
assignment changes, and new event creation.
"""
import base64,hashlib,hmac,json,uuid
from datetime import date,datetime,time,timedelta,timezone
from sqlalchemy import select
from ..models import TeamEvent,EventPlanning,PracticalTask,PracticalTaskLink,User
from ..security import allowed_customer_ids
from ..config import get_settings
from ..audit import audit
from ..api.common import jsonable
from . import practical,schedule_runtime as cal,schedule_optimize as opt

TTL_SECONDS=600 # PROPOSED
MAX_MOVES=10 # PROPOSED

def canonical(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()
def digest(x):return hashlib.sha256(canonical(x)).hexdigest()
def now():return datetime.now(timezone.utc)

def signature(raw):
    key=get_settings().secret_key
    if not key:raise ValueError("PREVIEW_SIGNING_UNAVAILABLE")
    return hmac.new(key.encode(),b"A27-calendar-batch-v1\0"+raw,hashlib.sha256).hexdigest()

def seal(payload):
    raw=canonical(payload)
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")+"."+signature(raw)

def open_token(token,user):
    try:
        b,sig=token.split(".")
        raw=base64.urlsafe_b64decode(b+"="*(-len(b)%4))
        if not hmac.compare_digest(sig,signature(raw)):raise ValueError()
        x=json.loads(raw)
        if (x["version"]!=1 or x["user_id"]!=str(user.user_id) or x["org_id"]!=str(user.org_id)
             or x["expires_at"]<=int(now().timestamp())):raise ValueError()
        return x
    except (TypeError,ValueError,KeyError,UnicodeError):raise ValueError("PREVIEW_INVALID_OR_EXPIRED") from None

def interval(day,hhmm,minutes):
    t=time.fromisoformat(hhmm)
    a=datetime.combine(day,t);b=a+timedelta(minutes=minutes)
    if b>datetime.combine(day+timedelta(days=1),time(0)):raise ValueError("DURATION_CROSSES_DAY")
    return a,b

def overlaps(a,b):return a[0]<b[1] and b[0]<a[1]

def task_for(db,user,e):
    l=db.scalar(select(PracticalTaskLink).where(PracticalTaskLink.event_id==e.event_id))
    if not l:raise ValueError("TASK_REQUIRED")
    t=db.scalar(select(PracticalTask).where(PracticalTask.task_id==l.task_id).with_for_update()
                .execution_options(populate_existing=True))
    if (not t or t.org_id!=user.org_id or t.assignee_id!=user.user_id or t.customer_id!=e.customer_id
        or (t.customer_id and t.customer_id not in allowed_customer_ids(db,user))
        or t.status in practical.TERMINAL or not t.due_date):raise ValueError("TASK_REQUIRED")
    return t

def validate(db,user,moves):
    cal.calendar_lock(db,user.org_id)
    db.refresh(user)
    if not user.active:raise ValueError("ACCOUNT_DISABLED")
    scope=allowed_customer_ids(db,user)
    own=practical.own_member_ids(db,user)
    if not 2<=len(moves)<=MAX_MOVES or len({m["event_id"] for m in moves})!=len(moves):
        raise ValueError("INVALID_MOVE_SET")
    moving={};snap=[];targets={}
    for m in sorted(moves,key=lambda m:m["event_id"]):
        e=db.scalar(select(TeamEvent).where(TeamEvent.event_id==uuid.UUID(m["event_id"])).with_for_update()
                    .execution_options(populate_existing=True))
        if not practical.event_visible(db,user,e) or set(e.assignee_ids or [])-own:
            raise ValueError("EVENT_DENIED")
        if e.kind!="CONTACT" or e.status=="DONE" or not e.start_date or (e.end_date and e.end_date!=e.start_date):
            raise ValueError("EVENT_NOT_ELIGIBLE")
        meta=db.get(EventPlanning,e.event_id,populate_existing=True)
        if not meta or not meta.movable or meta.confirmed_appointment:raise ValueError("EVENT_PROTECTED")
        t=task_for(db,user,e)
        day=date.fromisoformat(m["start_date"])
        if day>t.due_date:raise ValueError("TASK_DEADLINE")
        if day<practical.today():raise ValueError("DESTINATION_PAST")
        targets[e.event_id]=interval(day,m["start_time"],meta.duration_minutes)
        moving[e.event_id]=(e,meta,t,m)
        snap.append({"event_id":str(e.event_id),"fingerprint":cal.fingerprint(e),
                     "owners":sorted(cal.event_owners(db,e)),"task_id":str(t.task_id),"task_revision":t.revision,
                     "deadline":t.due_date.isoformat(),"planning":jsonable({"duration":meta.duration_minutes,
                         "movable":meta.movable,"confirmed":meta.confirmed_appointment,"updated_at":meta.updated_at})})
    ids=list(moving)
    for i,a in enumerate(ids):
        for b in ids[i+1:]:
            if cal.same_owners(db,moving[a][0],moving[b][0]) and overlaps(targets[a],targets[b]):
                raise ValueError("DESTINATION_CONFLICT")
    days=sorted({date.fromisoformat(m["start_date"]) for m in moves})
    others=opt.all_owned_events(db,user,days[0],days[-1])
    for e in others:
        if e.event_id in moving:continue
        relevant=[d for d in days if e.start_date<=d<=(e.end_date or e.start_date)]
        if not relevant:continue
        meta=db.get(EventPlanning,e.event_id,populate_existing=True)
        # Unknown duration/ multi-day/ unknown time can't establish feasibility.
        actual=None
        if meta and e.start_time and (not e.end_date or e.end_date==e.start_date):
            try:actual=interval(e.start_date,e.start_time,meta.duration_minutes)
            except ValueError:pass
        snap.append({"busy_fingerprint":cal.fingerprint(e),
                     "owners":sorted(cal.event_owners(db,e)),
                     "duration":meta.duration_minutes if meta else None})
        for id,(a,_,_,m) in moving.items():
            if date.fromisoformat(m["start_date"]) not in relevant:continue
            if cal.same_owners(db,a,e) and (actual is None or overlaps(targets[id],actual)):
                raise ValueError("DESTINATION_CONFLICT")
    proof=digest({"moves":moves,"scope":sorted(str(x) for x in scope),"own_members":sorted(own),
                  "state":sorted(snap,key=lambda x:canonical(x))})
    return moving,proof

def preview(db,user,moves):
    moving,proof=validate(db,user,moves)
    p={"version":1,"proposal_id":str(uuid.uuid4()),"org_id":str(user.org_id),"user_id":str(user.user_id),
       "moves":moves,"state_hash":proof,"expires_at":int(now().timestamp())+TTL_SECONDS}
    return {"proposal_id":p["proposal_id"],"token":seal(p),"expires_at":p["expires_at"],
            "status":"REVIEW_REQUIRED","auto_applied":False,
            "items":[{"event_id":str(e.event_id),"before":cal.event_snapshot(e),
                      "after":{"start_date":m["start_date"],"start_time":m["start_time"]},
                      "task_id":str(t.task_id),"duration_minutes":meta.duration_minutes}
                     for e,meta,t,m in moving.values()]}

def apply(db,user,token):
    p=open_token(token,user)
    moving,proof=validate(db,user,p["moves"])
    if proof!=p["state_hash"]:raise ValueError("PREVIEW_STALE")
    results=[];stamp=now()
    for e,meta,t,m in moving.values():
        before=cal.event_snapshot(e)
        e.start_date=date.fromisoformat(m["start_date"])
        e.end_date=e.start_date if e.end_date else None
        e.start_time=m["start_time"]
        e.updated_at=stamp
        db.flush();db.refresh(e)
        after=cal.event_snapshot(e)
        detail={"proposal_id":p["proposal_id"],"before":before,"after":after,"task_id":str(t.task_id),
                "requested_by":str(user.user_id),"approved_by":str(user.user_id),
                "reason":"EXPLICIT_BATCH_CONFIRMATION","constraint_refs":[],"ai_recommended":False,
                "executed_at":stamp.isoformat()}
        audit(db,org_id=user.org_id,actor_id=user.user_id,action="team_event.batch_update",
              target_type="team_event",target_id=e.event_id,detail=detail)
        results.append(detail)
    # No commits within the loop. API owns the single final transaction.
    return {"status":"COMPLETED","proposal_id":p["proposal_id"],"items":results}
