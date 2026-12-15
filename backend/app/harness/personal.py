"""Server-side daily briefing using the shared work state, never inferred chat tasks."""
from datetime import date,datetime,time,timedelta,timezone
import uuid
from sqlalchemy import select,or_,func
from sqlalchemy.dialects.postgresql import insert
from .. import practice as _practice
from ..models import (FailureCase,Agent,User,PersonalAgentSetting,PersonalBriefing,WorkJob,TeamEvent,
    PracticalTask,Customer,Device,ServiceReport,QcResult,CalEvent,CustomerNote,RecordCandidate,MasterChangeRequest,
    AgentMemory,ChatSession,SessionWorkRecord)
from ..security import allowed_customer_ids
from ..config import get_settings
from .. import jobs
from ..api.common import jsonable
from . import practical

def briefing_on(s)->bool:
    """회사 정책(모든 직원) 또는 개인 설정으로 브리핑이 켜져 있는지."""
    return bool(get_settings().personal_briefing_all_staff or (s and s.briefing_enabled))

def setting(db,agent_id,lock=False):
    q=select(PersonalAgentSetting).where(PersonalAgentSetting.agent_id==agent_id)
    if lock:q=q.with_for_update()
    return db.scalar(q)

def ensure_setting(db,agent_id):
    db.execute(insert(PersonalAgentSetting).values(agent_id=agent_id,briefing_enabled=False,
        briefing_time="08:00",reminder_enabled=False,suggestion_enabled=False)
        .on_conflict_do_nothing(index_elements=["agent_id"]))
    return setting(db,agent_id,True)

def slot(day,hhmm):
    h,m=map(int,hhmm.split(":"))
    return datetime.combine(day,time(h,m),tzinfo=practical.KST)

def enqueue_due(db,now=None):
    if not get_settings().personal_agent_scheduler_enabled:return 0
    now=(now or datetime.now(timezone.utc)).astimezone(practical.KST)
    count=0
    st=get_settings()
    if st.personal_briefing_weekdays_only and now.weekday()>=5:return 0   # 토·일 제외
    q=(select(Agent,PersonalAgentSetting).outerjoin(PersonalAgentSetting,PersonalAgentSetting.agent_id==Agent.agent_id)
        .join(User,User.user_id==Agent.user_id).where(User.active.is_(True),User.org_id==Agent.org_id))
    if not st.personal_briefing_all_staff:   # 회사 정책이 꺼져 있으면 개인이 켠 사람만
        q=q.where(PersonalAgentSetting.briefing_enabled.is_(True))
    pairs=db.execute(q).all()
    for agent,s in pairs:
        scheduled=slot(now.date(),s.briefing_time if s else "08:00")
        if now<scheduled:continue
        key=f"personal-briefing:{agent.agent_id}:{now.date().isoformat()}"
        # One job per agent/day. Store date and schedule in immutable key/metadata.
        # Existing jobs (even failed) do not get replaced or reset by the scheduler.
        if db.scalar(select(WorkJob.job_id).where(WorkJob.idempotency_key==key)):continue
        jid=uuid.uuid4()
        inserted=db.execute(insert(WorkJob).values(job_id=jid,org_id=agent.org_id,kind="PERSONAL_BRIEFING",
            ref_id=agent.agent_id,user_id=agent.user_id,idempotency_key=key,status="QUEUED",attempts=0,
            max_attempts=3,timeout_seconds=30,needs_admin=False,history=[],
            checkpoint={"briefing_date":now.date().isoformat(),"scheduled_at":scheduled.isoformat()})
            .on_conflict_do_nothing(index_elements=["idempotency_key"]).returning(WorkJob.job_id)).scalar()
        count+=bool(inserted)
    db.commit()
    return count

def approval_refs(db,user):
    scope=allowed_customer_ids(db,user)
    out=[]
    for c in db.scalars(select(RecordCandidate).where(RecordCandidate.org_id==user.org_id,
        RecordCandidate.created_by==user.user_id,RecordCandidate.status.in_(("DRAFT","VALIDATING","VERIFIED","NEEDS_INPUT","FAILED")),
        or_(RecordCandidate.customer_id.is_(None),RecordCandidate.customer_id.in_(scope)))):
        out.append({"kind":"CANDIDATE","ref_id":str(c.candidate_id),"customer_id":str(c.customer_id) if c.customer_id else None,
                    "status":c.status})
    for c in db.scalars(select(MasterChangeRequest).where(MasterChangeRequest.org_id==user.org_id,
        MasterChangeRequest.requested_by==user.user_id,MasterChangeRequest.status.in_(("DRAFT","PROPOSED")))):
        if c.target_type=="CUSTOMER":cid=c.target_id
        else:
            dev=db.get(Device,c.target_id) if c.target_id else None
            cid=dev.customer_id if dev and dev.org_id==user.org_id else None
        if cid is None:
            raw=(c.changes or {}).get("customer_id")
            raw=raw.get("new") if isinstance(raw,dict) else None
            if raw:
                try:cid=uuid.UUID(raw)
                except (ValueError,TypeError):continue
        if cid and cid not in scope:continue
        out.append({"kind":"MASTER_CHANGE","ref_id":str(c.request_id),"customer_id":str(cid) if cid else None,
                    "status":c.status})
    return out

from ..direct_records import trusted

def build(db,user,day,s):
    tasks=practical.own_tasks(db,user)
    events=practical.own_events(db,user,day,day)
    open_tasks=[t for t in tasks if t.status not in practical.TERMINAL]
    scope=allowed_customer_ids(db,user)
    visits=[]
    for e in events:
        if e.kind!="VISIT" or not e.customer_id or e.customer_id not in scope:continue
        devices=list(db.scalars(select(Device).where(Device.org_id==user.org_id,Device.customer_id==e.customer_id,
                                                    Device.status=="ACTIVE").order_by(Device.device_id)))
        reports=list(db.scalars(select(ServiceReport).where(trusted(ServiceReport), ServiceReport.org_id==user.org_id,
            ServiceReport.customer_id==e.customer_id,ServiceReport.occurred_at<=day).order_by(ServiceReport.occurred_at.desc(),ServiceReport.report_id).limit(3)))
        qc=[];cal=[]
        for d in devices:
            qc.extend(str(q.qc_id) for q in db.scalars(select(QcResult).where(trusted(QcResult), QcResult.org_id==user.org_id,
                      QcResult.device_id==d.device_id,QcResult.measured_at<=day)
                      .order_by(QcResult.measured_at.desc(),QcResult.qc_id).limit(3)))
            cal.extend(str(q.cal_id) for q in db.scalars(select(CalEvent).where(trusted(CalEvent), CalEvent.org_id==user.org_id,
                       CalEvent.device_id==d.device_id,CalEvent.performed_at<=day)
                       .order_by(CalEvent.performed_at.desc(),CalEvent.cal_id).limit(3)))
        notes=[str(n.note_id) for n in db.scalars(select(CustomerNote).where(CustomerNote.org_id==user.org_id,
               CustomerNote.customer_id==e.customer_id,_practice.visible_notes_clause(user))
               .order_by(CustomerNote.created_at.desc(),CustomerNote.note_id).limit(3))]
        # C16(A33 §6.2): 같은 방문 준비 함수로 미해결 장애·타 거래처 동일 모델 사례·본인 미완료 업무·체크리스트
        from . import tools as _tools, visit_prep
        prep=visit_prep.prepare(_tools.ToolContext(db=db,user=user,allowed=scope,trace_id="briefing"),e.customer_id,day)
        visits.append({"event_id":str(e.event_id),"customer_id":str(e.customer_id),
            "device_ids":[str(d.device_id) for d in devices],"service_report_ids":[str(r.report_id) for r in reports],
            "qc_ids":qc,"cal_ids":cal,"staff_note_ids":notes,"note_provenance":"STAFF_REPORTED_NOT_APPROVED",
            "similar_case_ids":[x["failure_case_id"] for x in prep.get("similar_cases",[])],
            "similar_report_ids":[x["report_id"] for x in prep.get("similar_cases",[]) if x.get("report_id")],
            "open_task_ids":[x["task_id"] for x in prep.get("open_tasks",[])],
            "checklist":prep.get("checklist",[]),"prep_sections":prep.get("sections",{})})
    collisions=[]
    for i,e in enumerate(events):
        for other in events[i+1:]:
            # Same known start time only; no invented event duration.
            if e.start_time and e.start_time==other.start_time and e.start_date==other.start_date:
                collisions.append([str(e.event_id),str(other.event_id)])
    tasks_data=[{"task_id":str(t.task_id),"customer_id":str(t.customer_id) if t.customer_id else None,
        "status":t.status,"priority":t.priority,"due_date":t.due_date.isoformat() if t.due_date else None,
        "overdue":bool(t.due_date and t.due_date<day)} for t in open_tasks]
    order={"URGENT":0,"HIGH":1,"NORMAL":2,"LOW":3}
    tasks_data.sort(key=lambda t:(not t["overdue"],order[t["priority"]],t["due_date"] or "9999",t["task_id"]))
    from . import schedule_optimize as opt
    schedule_issues=opt.issues(db,user,day) if s.suggestion_enabled else []
    from . import proactive   # Owner 2026-12-15: 선제 안내('오늘 먼저 챙길 것')를 아침 브리핑에도 — 서버 사실 정리(모델 호출 없음, 탭에서는 Gemini 문장)
    guide_items=proactive._rule(proactive.facts(db,user,day))
    return {"mode":"DETERMINISTIC_DB","is_demo":True,"date":day.isoformat(),"schedule_issues":schedule_issues,"guide_items":guide_items,
        "events":[{"event_id":str(e.event_id),"customer_id":str(e.customer_id) if e.customer_id else None,
                   "status":e.status,"start_time":e.start_time,"kind":e.kind} for e in events],
        "tasks":tasks_data,"approval":approval_refs(db,user),"visits":visits,"same_start_conflicts":collisions,
        "suggestions":[{"task_id":t["task_id"],"reason":"기한 초과 업무 확인" if t["overdue"] else "후속 조치 확인"}
                       for t in tasks_data if (t["overdue"] and s.reminder_enabled) or (t["status"]=="FOLLOW_UP" and s.suggestion_enabled)]}

def execute(db,j):
    # One local transaction, row fence and unique daily result. No model call.
    from sqlalchemy import text
    locked=jobs.fenced_job(db)
    if not locked or locked.job_id!=j.job_id:
        raise jobs.PlannerLeaseLost()
    db.execute(text("SELECT set_config('statement_timeout','25000',true)"))
    a=db.get(Agent,locked.ref_id,populate_existing=True)
    u=db.scalar(select(User).where(User.user_id==locked.user_id).with_for_update().execution_options(populate_existing=True))
    s=(setting(db,a.agent_id,True) or ensure_setting(db,a.agent_id)) if a else None
    cp=locked.checkpoint or {}
    day=date.fromisoformat(cp["briefing_date"])
    scheduled=datetime.fromisoformat(cp["scheduled_at"])
    if (not a or not u or not u.active or a.user_id!=u.user_id or a.org_id!=locked.org_id or u.org_id!=locked.org_id
        or not s or not briefing_on(s) or not get_settings().personal_agent_scheduler_enabled):
        locked.checkpoint={**cp,"briefing_outcome":"SKIPPED_DISABLED_OR_REVOKED"}
        jobs.complete_in_tx(db)
        db.commit()
        return
    if scheduled!=slot(day,s.briefing_time):
        locked.checkpoint={**cp,"briefing_outcome":"SKIPPED_SCHEDULE_CHANGED"}
        jobs.complete_in_tx(db);db.commit();return
    # A previous-day job that was never completed cannot recreate a historical
    # snapshot from current mutable tasks. Record the missed slot rather than inventing history.
    if day<practical.today():
        locked.checkpoint={**cp,"briefing_outcome":"SKIPPED_STALE_DAY"}
        jobs.complete_in_tx(db);db.commit();return
    before_scope=allowed_customer_ids(db,u)
    payload=build(db,u,day,s)
    db.refresh(u)
    if not u.active or before_scope!=allowed_customer_ids(db,u):
        locked.checkpoint={**cp,"briefing_outcome":"SKIPPED_SCOPE_CHANGED"}
        jobs.complete_in_tx(db);db.commit();return
    jobs.fenced_job(db)
    db.execute(insert(PersonalBriefing).values(briefing_id=uuid.uuid4(),agent_id=a.agent_id,org_id=a.org_id,
        user_id=u.user_id,briefing_date=day,scheduled_at=scheduled,payload=payload)
        .on_conflict_do_nothing(constraint="uq_personal_briefing_day"))
    locked.checkpoint={**cp,"briefing_outcome":"COMPLETED"}
    jobs.fault("before_final_commit")
    jobs.complete_in_tx(db)
    db.commit()

def visible_briefing(db,user,b):
    # Historical snapshot only exposes references still visible today. Titles are
    # reread from current rows, never cached private strings. Mark removals.
    from copy import deepcopy
    p=deepcopy(b.payload)
    tasks={str(t.task_id):t for t in practical.own_tasks(db,user)}
    events={str(e.event_id):e for e in practical.own_events(db,user)}
    scope={str(i) for i in allowed_customer_ids(db,user)}
    p["tasks"]=[{**t,"title":tasks[t["task_id"]].title} for t in p["tasks"] if t["task_id"] in tasks and t["customer_id"]==(str(tasks[t["task_id"]].customer_id) if tasks[t["task_id"]].customer_id else None)]
    p["events"]=[{**e,"title":events[e["event_id"]].title} for e in p["events"] if e["event_id"] in events and e["customer_id"]==(str(events[e["event_id"]].customer_id) if events[e["event_id"]].customer_id else None)]
    valid={e["event_id"] for e in p["events"]}
    def current_refs(v):
        cid=uuid.UUID(v["customer_id"])
        e=events.get(v["event_id"])
        if not e or e.customer_id!=cid or v["customer_id"] not in scope:return None
        devices={str(d.device_id) for d in db.scalars(select(Device).where(Device.org_id==user.org_id,Device.customer_id==cid))}
        v["device_ids"]=[i for i in v["device_ids"] if i in devices]
        def valid_ref(model,id,device=False,note=False):
            x=db.get(model,uuid.UUID(id))
            return bool(x and x.org_id==user.org_id and (str(x.device_id) in devices if device else x.customer_id==cid)
                        and (not note or x.active))
        # 타 거래처 사례는 현재 권한 범위 거래처의 승인 사례·리포트만 다시 노출
        def other_ok(model,id):
            x=db.get(model,uuid.UUID(id))
            return bool(x and x.org_id==user.org_id and str(x.customer_id) in scope)
        v["similar_case_ids"]=[i for i in v.get("similar_case_ids",[]) if other_ok(FailureCase,i)]
        v["similar_report_ids"]=[i for i in v.get("similar_report_ids",[]) if other_ok(ServiceReport,i)]
        v["open_task_ids"]=[i for i in v.get("open_task_ids",[]) if i in tasks]
        for key,model,device,note in (("service_report_ids",ServiceReport,False,False),
            ("qc_ids",QcResult,True,False),("cal_ids",CalEvent,True,False),("staff_note_ids",CustomerNote,False,True)):
            v[key]=[i for i in v.get(key,[]) if valid_ref(model,i,device,note)]
        return v
    p["visits"]=[x for v in p["visits"] if v["event_id"] in valid and (x:=current_refs(v))]
    p["same_start_conflicts"]=[c for c in p["same_start_conflicts"] if set(c)<=valid]
    approvals={(a["kind"],a["ref_id"]):a for a in approval_refs(db,user)}
    p["approval"]=[a for a in p["approval"] if (a["kind"],a["ref_id"]) in approvals and
                   a["customer_id"]==approvals[(a["kind"],a["ref_id"])]["customer_id"]]
    p["suggestions"]=[t for t in p["suggestions"] if t["task_id"] in tasks]
    if p.get("schedule_issues"):
        from . import schedule_optimize as opt
        fresh={x["issue_id"]:x for x in opt.issues(db,user,practical.today())}
        p["schedule_issues"]=[fresh[x["issue_id"]] for x in p["schedule_issues"] if x["issue_id"] in fresh]
    return jsonable({"briefing_id":b.briefing_id,"briefing_date":b.briefing_date,"scheduled_at":b.scheduled_at,
        "generated_at":b.generated_at,"read_at":b.read_at,"delayed":bool(b.generated_at>b.scheduled_at+timedelta(minutes=2)),
        "payload":p,"historical_scope_rechecked":True})
