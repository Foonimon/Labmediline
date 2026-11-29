"""A31 model-selected calendar contracts; proposals never authorize writes.

The shared calendar remains the source of truth. A pending proposal is a server
record in the existing AgentRun, bound to a single user/session and expiry.
Only a subsequent explicit user confirmation may apply it.
"""
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from .. import jobs
from ..audit import audit
from ..models import AgentRun, Customer, EventPlanning, TeamEvent, TeamMember, User
from ..security import allowed_customer_ids
from . import practical, schedule_runtime as cal, schedule_optimize as opt

TTL_SECONDS = 600  # PROPOSED, not an operating-policy decision

def normalized_department(value):
    return "".join((value or "").split()).casefold()

def roster(db,user,scope):
    rows=db.execute(select(TeamMember,User).outerjoin(User,TeamMember.user_id==User.user_id)
        .where(TeamMember.org_id==user.org_id,TeamMember.active.is_(True))
        .order_by(TeamMember.sort_order,TeamMember.member_id)).all()
    return [{"member_id":str(m.member_id),"name":m.name,"title":m.title,
             "department":u.department if u and u.org_id==user.org_id else "",
             "account_linked":bool(u and u.org_id==user.org_id)}
            for m,u in rows if (not u or (u.active and u.org_id==user.org_id))
            and (scope=="TEAM" or m.user_id==user.user_id)]

class RosterIn(BaseModel):
    model_config=ConfigDict(extra="forbid")
    scope:Literal["SELF","TEAM"]="TEAM"
    name:str|None=Field(default=None,max_length=100)
    departments:list[str]=Field(default_factory=list,max_length=10)

def get_members(ctx,a):
    from .tools import _out
    people=roster(ctx.db,ctx.user,a.scope)
    if a.departments:
        wanted={normalized_department(x) for x in a.departments}
        if "" in wanted or not wanted<={normalized_department(x["department"]) for x in people if x["department"]}:
            return _out("ERROR",ctx,error="DEPARTMENT_NOT_REGISTERED")
        people=[p for p in people if normalized_department(p["department"]) in wanted]
    if a.name:
        q=normalized_department(a.name)
        people=[p for p in people if q in (normalized_department(p["name"]),normalized_department(p["name"]+p["title"]))]
    return _out("OK" if people else "EMPTY",ctx,records=people,total=len(people),
                source_ids=[p["member_id"] for p in people],scope={"scope":a.scope})

class EventIn(BaseModel):
    model_config=ConfigDict(extra="forbid")
    event_id:uuid.UUID

def shared_event(db,user,event_id):
    e=db.get(TeamEvent,event_id,populate_existing=True)
    if not e or e.org_id!=user.org_id or not e.active or (e.customer_id and e.customer_id not in allowed_customer_ids(db,user)):
        raise ValueError("EVENT_DENIED")
    return e

def get_event(ctx,a):
    from .tools import _out
    try:e=shared_event(ctx.db,ctx.user,a.event_id)
    except ValueError:return _out("DENIED",ctx,error="EVENT_DENIED")
    p=ctx.db.get(EventPlanning,e.event_id,populate_existing=True)
    row=practical.event_dict(ctx.db,e,ctx.user)|{"fingerprint":cal.fingerprint(e),
        "assignee_ids":e.assignee_ids or [],"planning":None,
        "can_propose_write":bool(practical.event_visible(ctx.db,ctx.user,e) and not (set(e.assignee_ids or [])-practical.own_member_ids(ctx.db,ctx.user)))}
    # Planning metadata and private task link remain self-only, even with shared calendar access.
    if row["can_propose_write"] and p:
        row["planning"]={"duration_minutes":p.duration_minutes,"movable":p.movable,"confirmed_appointment":p.confirmed_appointment}
    return _out("OK",ctx,records=[row],total=1,source_ids=[str(e.event_id)])

class RecommendIn(BaseModel):
    model_config=ConfigDict(extra="forbid")
    customer_id:uuid.UUID
    start:date
    days:int=Field(default=14,ge=1,le=31)
    urgent:bool=False

def get_recommendation(ctx,a):
    from .tools import _out
    try:r=opt.recommendation(ctx.db,ctx.user,a.customer_id,a.start,days=a.days,urgent=a.urgent)
    except ValueError as e:return _out("DENIED" if "DENIED" in str(e) else "ERROR",ctx,error=str(e))
    return _out("OK",ctx,records=[r],total=1,source_ids=[str(a.customer_id)],scope={"customer_id":str(a.customer_id)})

class ProposalIn(BaseModel):
    model_config=ConfigDict(extra="forbid")
    operation:Literal["CREATE","UPDATE","CANCEL"]
    event_id:uuid.UUID|None=None
    expected_fingerprint:str|None=Field(default=None,pattern=r"^[0-9a-f]{64}$")
    customer_id:uuid.UUID|None=None
    member_id:uuid.UUID|None=None
    title:str|None=Field(default=None,max_length=200)
    note:str|None=Field(default=None,max_length=1000)
    kind:Literal["VISIT","CONTACT","ETC","TASK","MEETING","LEAVE"]|None=None
    start_date:date|None=None
    start_time:str|None=Field(default=None,pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")

    @model_validator(mode="after")
    def contract(self):
        if self.operation=="CREATE":
            if self.event_id or self.expected_fingerprint or not self.kind or not (self.customer_id or (self.title or "").strip()):
                raise ValueError("CREATE_CONTRACT")
            if self.kind=="VISIT" and not self.customer_id:
                raise ValueError("VISIT_CUSTOMER_REQUIRED")
        else:
            if not self.event_id or not self.expected_fingerprint or any(x is not None for x in
                (self.customer_id,self.member_id,self.title,self.note,self.kind)):
                raise ValueError("EXISTING_EVENT_CONTRACT")
            if self.operation=="UPDATE" and not (self.start_date or self.start_time):
                raise ValueError("DESTINATION_REQUIRED")
            if self.operation=="CANCEL" and (self.start_date or self.start_time):
                raise ValueError("CANCEL_CONTRACT")
        return self

def create_candidate(db,user,a):
    own=practical.own_member_ids(db,user)
    if a.member_id and str(a.member_id) not in own:raise ValueError("OTHER_ASSIGNEE_APPROVAL_REQUIRED")
    c=db.get(Customer,a.customer_id,populate_existing=True) if a.customer_id else None
    if a.customer_id and (not c or not c.active or c.org_id!=user.org_id or c.customer_id not in allowed_customer_ids(db,user)):
        raise ValueError("CUSTOMER_DENIED")
    if a.start_date and a.start_date<practical.today():raise ValueError("DESTINATION_PAST")
    e=TeamEvent(event_id=uuid.uuid4(),org_id=user.org_id,created_by=user.user_id,
        title=c.canonical_name if c else a.title.strip(),note=a.note or "",kind=a.kind,
        start_date=a.start_date,start_time=a.start_time or "",end_date=None,
        assignee_ids=[str(a.member_id)] if a.member_id else [],customer_id=a.customer_id,
        active=True,status="TODO")
    if a.kind=="VISIT":
        _,reason=opt.check_visit(db,user,a.customer_id,a.start_date,a.start_time)
        if reason:raise ValueError(reason)
    if cal.destination_conflict(db,e,e.start_date,e.end_date,e.start_time):raise ValueError("DESTINATION_CONFLICT")
    return e

def existing_candidate(db,user,a):
    e=shared_event(db,user,a.event_id)
    if not practical.event_visible(db,user,e) or set(e.assignee_ids or [])-practical.own_member_ids(db,user):
        raise ValueError("OTHER_ASSIGNEE_APPROVAL_REQUIRED")
    if cal.fingerprint(e)!=a.expected_fingerprint:raise ValueError("EVENT_CHANGED_REQUERY_REQUIRED")
    p=db.get(EventPlanning,e.event_id,populate_existing=True)
    if e.status=="DONE" or (p and (p.confirmed_appointment or not p.movable)):raise ValueError("EVENT_PROTECTED")
    changes={"active":False} if a.operation=="CANCEL" else {}
    if a.operation=="UPDATE":
        if a.start_date:
            if a.start_date<practical.today():raise ValueError("DESTINATION_PAST")
            changes["start_date"]=a.start_date.isoformat()
            changes["end_date"]=(e.end_date+(a.start_date-e.start_date)).isoformat() if e.end_date and e.start_date else None
        if a.start_time:changes["start_time"]=a.start_time
        day=a.start_date or e.start_date
        end=date.fromisoformat(changes["end_date"]) if changes.get("end_date") else None if "end_date" in changes else e.end_date
        _,reason=opt.move_guard(db,user,e,day,a.start_time or e.start_time)
        if reason:raise ValueError(reason)
        if cal.destination_conflict(db,e,day,end,a.start_time or e.start_time):raise ValueError("DESTINATION_CONFLICT")
    return e,changes

def propose(ctx,a):
    from .tools import _out
    try:
        if a.operation=="CREATE":
            e=create_candidate(ctx.db,ctx.user,a)
            before=None
            after=cal.event_snapshot(e)
            after.pop("event_id",None)  # never represent an unsaved ID as an existing event
        else:
            e,changes=existing_candidate(ctx.db,ctx.user,a)
            before=cal.event_snapshot(e)
            after={**before,**changes}
    except ValueError as exc:
        return _out("ERROR",ctx,error=str(exc))
    p={"proposal_id":str(uuid.uuid4()),"operation":a.operation,"args":a.model_dump(mode="json"),
       "before":before,"after":after,"expires_at":(datetime.now(timezone.utc)+timedelta(seconds=TTL_SECONDS)).isoformat(),
       "approval_status":"PENDING_USER","auto_applied":False}
    return _out("OK",ctx,records=[p],total=1,source_ids=[str(a.event_id)] if a.event_id else [],
                scope={"proposal_only":True})

def proposal_message(p):
    if "operations" in p:
        from .schedule_mutations import preview_message
        return preview_message(p)
    before=p["before"] or {}
    after=p["after"]
    label={"CREATE":"등록","UPDATE":"변경","CANCEL":"취소"}[p["operation"]]
    return (f"일정 {label} 제안 (아직 적용하지 않았습니다).\n"
            f"대상: {after['title']} / 유형: {after['kind']}\n"
            f"기존: {before.get('start_date') or '해당 없음'} {before.get('start_time') or ''}\n"
            f"변경안: {after.get('start_date') or '날짜 미정'} {after.get('start_time') or '시간 미정'}"
            f" / 담당 ID: {', '.join(after.get('assignee_ids') or []) or '본인 미지정'}\n"
            f"메모: {after.get('note') or '없음'}\n"
            "동의하면 '일정 제안 확정'이라고 입력하세요. 실제 실행 직전에 다시 검증합니다.")

def plan_rows(out):
    return [r for r in (out or {}).get("results",[]) if r.get("tool") in ("get_schedule","get_schedule_event","propose_schedule","get_schedule_recommendation")]

def change_history_visible(db,user,receipts):
    scope=allowed_customer_ids(db,user)
    for receipt in receipts:
        operations = receipt["operations"] if receipt["status"] == "AWAITING_CONFIRMATION" else [receipt]
        for op in operations:
            for snapshot in (op["before"], op["after"]):
                if snapshot and snapshot["customer_id"] and uuid.UUID(snapshot["customer_id"]) not in scope:
                    return False
            if op["before"] or receipt["status"] == "APPLIED":
                event = db.get(TeamEvent, uuid.UUID(op["after"]["event_id"]), populate_existing=True)
                customer_id = str(event.customer_id) if event and event.customer_id else None
                if not event or event.org_id != user.org_id or customer_id != op["after"]["customer_id"]:
                    return False
    return True


def history_visible(db,user,out):
    # Never disclose a historical result after the source customer/event binding changes.
    receipts = [x for r in (out or {}).get("results", []) if r.get("tool") == "apply_schedule"
                for x in r["result"].get("records", [])]
    if receipts and not change_history_visible(db,user,receipts):
        return False
    scope=allowed_customer_ids(db,user)
    for r in plan_rows(out):
        result=r.get("result") or {}
        for x in result.get("records",[]):
            items=[x] if r["tool"]!="propose_schedule" else [i for i in (x.get("before"),x.get("after")) if i]
            if r["tool"]=="get_schedule_recommendation":
                swap=(x.get("plan_b") or {}).get("swap")
                if swap and swap.get("event_id"):
                    e=db.get(TeamEvent,uuid.UUID(swap["event_id"]),populate_existing=True)
                    if not practical.event_visible(db,user,e):return False
            for item in items:
                cid=item.get("customer_id")
                if cid and uuid.UUID(cid) not in scope:return False
                if item.get("event_id"):
                    e=db.get(TeamEvent,uuid.UUID(item["event_id"]),populate_existing=True)
                    if not e or e.org_id!=user.org_id or (e.customer_id and e.customer_id not in scope) or cid!=(str(e.customer_id) if e.customer_id else None):return False
    return True

def state(db,user,sess,run):
    # Recover exact prior query context from persisted runs, not the last assistant message.
    rows=db.scalars(select(AgentRun).where(AgentRun.org_id==user.org_id,
        AgentRun.user_id==user.user_id,AgentRun.session_id==sess.session_id,AgentRun.run_id!=run.run_id,
        AgentRun.status.in_(("COMPLETED","NEEDS_INPUT"))).order_by(AgentRun.finished_at.desc()))
    pending=(sess.context or {}).get("pending_calendar")
    pending_ref={}
    if pending:
        source=db.get(AgentRun,uuid.UUID(pending["run_id"]),populate_existing=True)
        if source and source.user_id==user.user_id and source.org_id==user.org_id and source.session_id==sess.session_id and source.status=="NEEDS_INPUT":
            out=(source.retrieval or {}).get("llm_plan") or {}
            if out.get("reason")=="AWAITING_USER_APPROVAL" and history_visible(db,user,out):
                pending_ref={"pending_proposal_id":pending["proposal_id"],"pending_proposal_run_id":pending["run_id"],
                             "approval_status":"PENDING_USER"}
    for old in rows:
        out=(old.retrieval or {}).get("llm_plan") or {}
        queries=[r for r in plan_rows(out) if r["tool"]=="get_schedule"]
        if not queries:continue
        if not history_visible(db,user,out):return {"status":"SCOPE_CHANGED_REQUERY_REQUIRED"}
        q=queries[-1];res=q["result"];scope=res.get("scope") or {}
        if res.get("status") not in ("OK","EMPTY"):continue
        fresh=[]
        for row in res.get("records",[]):
            try:e=shared_event(db,user,uuid.UUID(row["event_id"]))
            except ValueError:continue
            fresh.append({"event_id":row["event_id"],"fingerprint":row["fingerprint"],
                          "freshness":"CURRENT" if cal.fingerprint(e)==row["fingerprint"] else "CHANGED_REQUERY_REQUIRED"})
        query={**q["args"],"period":"EXPLICIT","start":scope.get("start"),"end":scope.get("end")}
        current_people=roster(db,user,query["scope"])
        if query.get("member_id") and query["member_id"] not in {p["member_id"] for p in current_people}:
            return {"status":"SCOPE_CHANGED_REQUERY_REQUIRED",**pending_ref}
        if query.get("departments") and not {normalized_department(x) for x in query["departments"]}<={normalized_department(x["department"]) for x in current_people if x["department"]}:
            return {"status":"SCOPE_CHANGED_REQUERY_REQUIRED",**pending_ref}
        return {"status":"HISTORICAL_QUERY_REQUERY_BEFORE_WRITE","source_run_id":str(old.run_id),
            "source_result_ref":q["ref"],"query":query,"event_refs":fresh,**pending_ref}
    return pending_ref

def decorate_outcome(db,sess,run,out,blocks):
    writes = [
        x
        for result in out.get("results", [])
        if result.get("tool") == "apply_schedule"
        for x in result["result"].get("records", [])
    ]
    if writes:
        preview = next((x for x in writes if x["status"] == "AWAITING_CONFIRMATION"), None)
        if preview and out.get("reason") == "AWAITING_SCHEDULE_MUTATION_CONFIRMATION":
            blocks["calendar_proposal"] = preview
        applied = [x for x in writes if x["status"] == "APPLIED"]
        if applied:
            blocks["calendar_changes"] = applied
    if out.get("reason")!="AWAITING_USER_APPROVAL":return
    row=next((x for x in out["results"] if x["ref"]==out.get("result_ref") and x["tool"]=="propose_schedule"),None)
    if not row:return
    p=row["result"]["records"][0]
    blocks["calendar_proposal"]=p
    sess.context={**(sess.context or {}),"pending_calendar":{"run_id":str(run.run_id),"proposal_id":p["proposal_id"]}}

def confirm_pending(db,user,sess,run,umsg,text,choice):
    pending=(sess.context or {}).get("pending_calendar")
    explicit=text.strip().rstrip(".!")=="일정 제안 확정"
    choice_id=(choice or {}).get("schedule_confirm_id")
    from . import schedule_mutations
    pending_direct = (sess.context or {}).get(schedule_mutations.PENDING)
    if pending_direct and (choice_id == pending_direct["proposal_id"] or (explicit and not choice_id)):
        return schedule_mutations.confirm(db, user, sess, run, pending_direct)
    if not explicit and not (choice_id and pending):return None
    if not pending or (choice_id and choice_id!=pending.get("proposal_id")):
        return cal.finish("schedule_action","NEEDS_INPUT","확정할 현재 일정 제안이 없습니다.")
    jobs.fenced_job(db)
    db.refresh(user);db.refresh(sess)
    if not user.active or sess.archived or sess.user_id!=user.user_id or sess.org_id!=user.org_id or (sess.context or {}).get("pending_calendar")!=pending:
        return cal.finish("schedule_action","FAILED","권한 또는 제안 상태가 변경되었습니다.")
    source=db.get(AgentRun,uuid.UUID(pending["run_id"]),populate_existing=True)
    if not source or source.user_id!=user.user_id or source.org_id!=user.org_id or source.session_id!=sess.session_id or source.status!="NEEDS_INPUT":
        return cal.finish("schedule_action","NEEDS_INPUT","확정할 제안을 검증할 수 없습니다.")
    out=(source.retrieval or {}).get("llm_plan") or {}
    if out.get("reason")!="AWAITING_USER_APPROVAL" or not history_visible(db,user,out):
        return cal.finish("schedule_action","NEEDS_INPUT","권한 또는 제안 상태가 변경되었습니다.")
    row=next((r for r in out.get("results",[]) if r.get("ref")==out.get("result_ref") and r.get("tool")=="propose_schedule"),None)
    p=(row or {}).get("result",{}).get("records",[])
    if len(p)!=1 or p[0]["proposal_id"]!=pending["proposal_id"] or datetime.fromisoformat(p[0]["expires_at"])<=datetime.now(timezone.utc):
        return cal.finish("schedule_action","NEEDS_INPUT","제안이 만료되었거나 변경되었습니다. 새로 조회해 주세요.")
    p=p[0];a=ProposalIn.model_validate(p["args"])
    cal.calendar_lock(db,user.org_id)
    try:
        if a.operation=="CREATE":
            e=create_candidate(db,user,a)
            # Revalidate the actual proposed values, not merely the model args.
            after=cal.event_snapshot(e);after.pop("event_id",None)
            if after!=p["after"]:raise ValueError("PROPOSAL_STALE")
            db.add(e);db.flush();db.refresh(e)
            receipt=cal.event_snapshot(e)
            audit(db,org_id=user.org_id,actor_id=user.user_id,action="team_event.chat_create",
                  target_type="team_event",target_id=e.event_id,detail={"proposal_id":p["proposal_id"],"after":receipt,
                  "reason":"EXPLICIT_USER_CONFIRMATION","ai_recommended":True,"requested_by":str(user.user_id),"approved_by":str(user.user_id)})
            jobs.checkpoint(db,"schedule_mutation",{"proposal_id":p["proposal_id"],"event_id":str(e.event_id),"operation":"CREATE"})
            result=cal.finish("team_event","COMPLETED",f"{e.title} 일정이 실제 등록되었습니다. {e.start_date or '날짜 미정'} {e.start_time or '시간 미정'}",
                              event_id=str(e.event_id),schedule_ref=cal.ref(e),change_receipt={"after":receipt})
        else:
            e,changes=existing_candidate(db,user,a)
            if cal.event_snapshot(e)!=p["before"] or {**p["before"],**changes}!=p["after"]:raise ValueError("PROPOSAL_STALE")
            result=cal.confirm(db,user,sess,{"proposal_id":p["proposal_id"],"event_id":str(e.event_id),
                "operation":a.operation,"fingerprint":a.expected_fingerprint,"changes":changes,"ai_recommended":True})
    except ValueError as exc:
        result=cal.finish("schedule_action","NEEDS_INPUT","일정 조건 또는 권한이 변경되어 실행하지 않았습니다.",reason=str(exc))
    # One explicit confirmation consumes the proposal, even if stale. The record stays in history.
    ctx=dict(sess.context or {});ctx.pop("pending_calendar",None);sess.context=ctx
    return result
