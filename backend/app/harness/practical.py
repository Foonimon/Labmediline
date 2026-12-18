"""Common practical work state, deliberately independent of execution and approval state."""
from datetime import datetime, date, timezone
from zoneinfo import ZoneInfo
import uuid
from sqlalchemy import select, or_
from sqlalchemy.dialects.postgresql import insert
from ..models import (PracticalTask,PracticalTaskRevision,PracticalTaskLink,Customer,Device,
                      TeamEvent,TeamMember,ServiceReport,Consultation,SessionWorkRecord)
from ..security import allowed_customer_ids
from ..api.common import jsonable

STATES=("OPEN","ASSIGNED","IN_PROGRESS","WAITING","FOLLOW_UP","COMPLETED","CANCELLED")
TERMINAL={"COMPLETED","CANCELLED"}
# Proposed transition contract; own explicit user operations only.
TRANSITIONS={
 "OPEN":{"ASSIGNED","IN_PROGRESS","WAITING","CANCELLED"},
 "ASSIGNED":{"IN_PROGRESS","WAITING","CANCELLED"},
 "IN_PROGRESS":{"WAITING","FOLLOW_UP","COMPLETED","CANCELLED"},
 "WAITING":{"IN_PROGRESS","FOLLOW_UP","CANCELLED"},
 "FOLLOW_UP":{"IN_PROGRESS","WAITING","COMPLETED","CANCELLED"},
 "COMPLETED":set(),"CANCELLED":set(),
}
KST=ZoneInfo("Asia/Seoul")

def today():return datetime.now(KST).date()

def own_tasks(db,user):
    scope=allowed_customer_ids(db,user)
    return list(db.scalars(select(PracticalTask).where(PracticalTask.org_id==user.org_id,
        PracticalTask.assignee_id==user.user_id,
        or_(PracticalTask.customer_id.is_(None),PracticalTask.customer_id.in_(scope)))
        .order_by(PracticalTask.created_at.desc(),PracticalTask.task_id)))

def own_task(db,user,task_id,lock=False):
    q=select(PracticalTask).where(PracticalTask.task_id==task_id,PracticalTask.org_id==user.org_id,
                                 PracticalTask.assignee_id==user.user_id)
    if lock:q=q.with_for_update()
    t=db.scalar(q)
    if not t or (t.customer_id and t.customer_id not in allowed_customer_ids(db,user)):return None
    return t

def validate_target(db,user,customer_id,device_id):
    if customer_id:
        c=db.get(Customer,customer_id)
        if not c or c.org_id!=user.org_id or not c.active or customer_id not in allowed_customer_ids(db,user):
            raise ValueError("CUSTOMER_DENIED")
    if device_id:
        d=db.get(Device,device_id)
        if not d or d.org_id!=user.org_id or not customer_id or d.customer_id!=customer_id:
            raise ValueError("DEVICE_CUSTOMER_MISMATCH")

def own_member_ids(db,user):
    return {str(i) for i in db.scalars(select(TeamMember.member_id).where(
        TeamMember.org_id==user.org_id,TeamMember.active.is_(True),TeamMember.user_id==user.user_id))}

def event_visible(db,user,e,member_ids=None):
    if not e or e.org_id!=user.org_id or not e.active:return False
    if e.customer_id and e.customer_id not in allowed_customer_ids(db,user):return False
    members=own_member_ids(db,user) if member_ids is None else member_ids
    # Explicit assignment or own unassigned event; no assumption that names match.
    return bool(members.intersection(e.assignee_ids or []) or (not e.assignee_ids and e.created_by==user.user_id))

def own_events(db,user,start=None,end=None,include_undated=False):
    q=select(TeamEvent).where(TeamEvent.org_id==user.org_id,TeamEvent.active.is_(True))
    if start and end:
        from sqlalchemy import and_,func
        dated=and_(TeamEvent.start_date<=end,func.coalesce(TeamEvent.end_date,TeamEvent.start_date)>=start)
        q=q.where(or_(dated,TeamEvent.start_date.is_(None)) if include_undated else dated)
    members=own_member_ids(db,user)
    scope=allowed_customer_ids(db,user)
    return [e for e in db.scalars(q.order_by(TeamEvent.start_date.nulls_last(),TeamEvent.start_time,TeamEvent.event_id))
            if (not e.customer_id or e.customer_id in scope) and
            (members.intersection(e.assignee_ids or []) or (not e.assignee_ids and e.created_by==user.user_id))]

def event_dict(db,e,user=None):
    link=db.scalar(select(PracticalTaskLink).where(PracticalTaskLink.event_id==e.event_id))
    return jsonable({"event_id":e.event_id,"title":e.title,"kind":e.kind,"start_date":e.start_date,
            "end_date":e.end_date,"start_time":e.start_time,"status":e.status,
            "customer_id":e.customer_id,"task_id":link.task_id if link and user and own_task(db,user,link.task_id) else None})

def base(t):
    return jsonable({k:getattr(t,k) for k in ("task_id","org_id","created_by","assignee_id","customer_id","device_id",
        "title","description","kind","department","status","priority","planned_date","due_date","completed_at",
        "result","follow_up","parent_task_id","request_key","revision","created_at","updated_at")})

def links(db,user,t):
    out=[]
    for l in db.scalars(select(PracticalTaskLink).where(PracticalTaskLink.task_id==t.task_id).order_by(PracticalTaskLink.created_at)):
        for key,model in (("event_id",TeamEvent),("report_id",ServiceReport),("consult_id",Consultation),("work_record_id",SessionWorkRecord)):
            ref=getattr(l,key)
            if ref:
                row=db.get(model,ref)
                if not link_allowed(db,user,t,key,row):continue
                out.append({"link_id":str(l.link_id),"kind":key,"ref_id":str(ref),
                    "verification_status":row.status if key=="work_record_id" else
                       "APPROVED_RECORD" if key in ("report_id","consult_id") else "SCHEDULE_ONLY"})
    return out

def serialize(db,user,t):
    d=base(t)
    d["overdue"]=bool(t.due_date and t.due_date<today() and t.status not in TERMINAL)
    d["result_provenance"]="STAFF_REPORTED" if t.result else None
    d["links"]=links(db,user,t)
    return d

def record_revision(db,t,user):
    db.flush()
    snapshot=base(t)
    snapshot["links"]=[jsonable({"link_id":l.link_id,"event_id":l.event_id,"report_id":l.report_id,
        "consult_id":l.consult_id,"work_record_id":l.work_record_id}) for l in db.scalars(
        select(PracticalTaskLink).where(PracticalTaskLink.task_id==t.task_id).order_by(PracticalTaskLink.link_id))]
    db.add(PracticalTaskRevision(task_id=t.task_id,actor_id=user.user_id,revision=t.revision,snapshot=snapshot))

def create(db,user,body):
    # Serialize explicit user idempotency with a database unique constraint.
    data=body.model_dump()
    key=data.pop("request_key")
    validate_target(db,user,data["customer_id"],data["device_id"])
    parent=data.get("parent_task_id")
    if parent:
        p=own_task(db,user,parent)
        if not p or p.customer_id!=data["customer_id"] or p.device_id!=data["device_id"]:
            raise ValueError("PARENT_TASK_INVALID")
    ident=uuid.uuid4()
    result=db.execute(insert(PracticalTask).values(task_id=ident,org_id=user.org_id,created_by=user.user_id,
        assignee_id=user.user_id,department=user.department,status="OPEN",result="",follow_up="",
        revision=1,request_key=key,**data).on_conflict_do_nothing(constraint="uq_practical_request").returning(PracticalTask.task_id)).scalar()
    if not result:
        existing=db.scalar(select(PracticalTask).where(PracticalTask.org_id==user.org_id,
            PracticalTask.created_by==user.user_id,PracticalTask.request_key==key))
        if not existing or not own_task(db,user,existing.task_id):raise ValueError("TASK_DENIED")
        first=db.scalar(select(PracticalTaskRevision).where(PracticalTaskRevision.task_id==existing.task_id,
                                                   PracticalTaskRevision.revision==1))
        if not first or any(first.snapshot.get(k)!=jsonable(v) for k,v in data.items()):
            raise ValueError("REQUEST_KEY_CONFLICT")
        return existing,False
    t=db.get(PracticalTask,ident)
    record_revision(db,t,user)
    return t,True

def update(db,user,t,body):
    data=body.model_dump(exclude_unset=True)
    if data.pop("expected_revision")!=t.revision:raise ValueError("REVISION_CONFLICT")
    if t.status in TERMINAL:raise ValueError("TERMINAL_TASK")
    if any(v is None for k,v in data.items() if k not in ("planned_date","due_date")):
        raise ValueError("INVALID_NULL")
    nxt=data.get("status",t.status)
    if nxt!=t.status and nxt not in TRANSITIONS[t.status]:raise ValueError("INVALID_TRANSITION")
    if nxt=="COMPLETED" and not (data.get("result",t.result) or "").strip():
        raise ValueError("COMPLETION_RESULT_REQUIRED")
    if nxt=="FOLLOW_UP" and not (data.get("follow_up",t.follow_up) or "").strip():
        raise ValueError("FOLLOW_UP_REQUIRED")
    for k,v in data.items():setattr(t,k,v)
    if nxt=="COMPLETED":t.completed_at=datetime.now(timezone.utc)
    t.revision+=1
    record_revision(db,t,user)

def link_allowed(db,user,t,kind,row):
    if not row or row.org_id!=user.org_id:return False
    if kind=="event_id":
        return event_visible(db,user,row) and row.customer_id==t.customer_id
    if kind=="work_record_id":
        d=row.data or {}
        return (row.user_id==user.user_id and d.get("customer_id")== (str(t.customer_id) if t.customer_id else None)
            and (not t.device_id or d.get("device_id")==str(t.device_id)))
    return row.customer_id==t.customer_id and (not t.device_id or row.device_id==t.device_id)

def add_link(db,user,t,kind,ref_id,expected_revision):
    if t.revision!=expected_revision:raise ValueError("REVISION_CONFLICT")
    models={"event_id":TeamEvent,"report_id":ServiceReport,"consult_id":Consultation,"work_record_id":SessionWorkRecord}
    row=db.get(models[kind],ref_id)
    if not link_allowed(db,user,t,kind,row):raise ValueError("LINK_DENIED")
    col=getattr(PracticalTaskLink,kind)
    old=db.scalar(select(PracticalTaskLink).where(col==ref_id))
    if old:
        if old.task_id==t.task_id:return old
        raise ValueError("REFERENCE_ALREADY_LINKED")
    new=uuid.uuid4()
    value=db.execute(insert(PracticalTaskLink).values(link_id=new,task_id=t.task_id,created_by=user.user_id,**{kind:ref_id})
                    .on_conflict_do_nothing(index_elements=[col]).returning(PracticalTaskLink.link_id)).scalar()
    if not value:raise ValueError("REFERENCE_ALREADY_LINKED")
    t.revision+=1
    record_revision(db,t,user)
    # Additional linked visit does not mark actual work complete.
    return db.get(PracticalTaskLink,new)

def summary(db,user,day=None):
    day=day or today()
    rows=own_tasks(db,user)
    return {"total":len(rows),"open":sum(t.status not in TERMINAL for t in rows),
        "in_progress":sum(t.status=="IN_PROGRESS" for t in rows),
        "completed":sum(t.status=="COMPLETED" for t in rows),
        "overdue":sum(bool(t.due_date and t.due_date<day and t.status not in TERMINAL) for t in rows),
        "follow_up":sum(bool(t.status=="FOLLOW_UP" or (t.follow_up and t.status=="COMPLETED")) for t in rows)}


def team_status(db,lead,department=None):
    """C15: 실무 팀장용 팀원별 업무 상태(본인 제외). 제목·상태·기한만, 거래처는 팀장 권한 범위 안의 이름만."""
    from ..models import User
    scope=allowed_customer_ids(db,lead)
    q=select(User).where(User.org_id==lead.org_id,User.active.is_(True),User.user_id!=lead.user_id,User.role!="SUPERVISOR")
    if department:
        q=q.where(User.department==department)
    members=list(db.scalars(q.order_by(User.name)))
    day=today();out=[]
    for m in members:
        rows=list(db.scalars(select(PracticalTask).where(PracticalTask.org_id==lead.org_id,PracticalTask.assignee_id==m.user_id)
                             .order_by(PracticalTask.due_date.nulls_last(),PracticalTask.created_at.desc())))
        open_rows=[t for t in rows if t.status not in TERMINAL]
        cname=lambda t:(db.get(Customer,t.customer_id).canonical_name if t.customer_id and t.customer_id in scope else ("권한 밖 거래처" if t.customer_id else None))  # noqa: E731
        out.append({"user_id":str(m.user_id),"name":m.name,"department":m.department,
            "open":len(open_rows),"in_progress":sum(t.status=="IN_PROGRESS" for t in rows),
            "overdue":sum(bool(t.due_date and t.due_date<day) for t in open_rows),
            "follow_up":sum(t.status=="FOLLOW_UP" for t in rows),
            "tasks":[{"title":t.title,"status":t.status,"due_date":t.due_date.isoformat() if t.due_date else None,
                      "overdue":bool(t.due_date and t.due_date<day),"customer":cname(t)} for t in open_rows[:10]]})
    return out
