"""Personal agent uses the existing Agent and the shared practical task service."""
from datetime import datetime,timedelta,timezone
from fastapi import APIRouter,Depends
from sqlalchemy import select,func
from sqlalchemy.orm import Session
from pydantic import BaseModel,ConfigDict,Field
from ..config import get_settings
from ..db import get_db
from ..models import User,Agent,PersonalBriefing,PersonalAgentSetting,WorkJob,AgentMemory,ChatSession
from ..security import current_user
from ..providers import test_ai
from ..harness import dot, personal,practical,schedule_mutations
from ..audit import audit
from ..harness.direct_agent import INTERNAL_PURPOSE
from .common import err,parse_uuid,jsonable
router=APIRouter(tags=["personal_agent"])

def agent_for(db,user):
    a=db.scalar(select(Agent).where(Agent.user_id==user.user_id,Agent.org_id==user.org_id))
    if not a:raise err(404,"AGENT_NOT_FOUND","개인 에이전트를 찾을 수 없습니다")
    return a

def setting_dict(s):
    return {"briefing_enabled":personal.briefing_on(s),"briefing_policy":"ALL_STAFF" if get_settings().personal_briefing_all_staff else "PERSONAL",
            "weekdays_only":get_settings().personal_briefing_weekdays_only,"briefing_time":s.briefing_time if s else "08:00",
            "reminder_enabled":s.reminder_enabled if s else False,"suggestion_enabled":s.suggestion_enabled if s else False}

@router.get("/api/personal-agent")
def overview(user:User=Depends(current_user),db:Session=Depends(get_db)):
    a=agent_for(db,user)
    s=personal.setting(db,a.agent_id)
    d=setting_dict(s)
    now=datetime.now(practical.KST)
    slot=personal.slot(now.date(),d["briefing_time"])
    enabled=get_settings().personal_agent_scheduler_enabled and d["briefing_enabled"]
    b=db.scalar(select(PersonalBriefing).where(PersonalBriefing.agent_id==a.agent_id,
            PersonalBriefing.user_id==user.user_id,PersonalBriefing.org_id==user.org_id)
            .order_by(PersonalBriefing.briefing_date.desc()).limit(1))
    # After the scheduled time a pending current-day slot is shown as due, not tomorrow.
    if b and b.briefing_date==now.date():slot+=timedelta(days=1)
    recent_jobs=list(db.scalars(select(WorkJob).where(WorkJob.org_id==user.org_id,WorkJob.user_id==user.user_id,
        WorkJob.kind=="PERSONAL_BRIEFING",WorkJob.ref_id==a.agent_id).order_by(WorkJob.job_no.desc()).limit(10)))
    if recent_jobs and recent_jobs[0].idempotency_key.endswith(now.date().isoformat()) and recent_jobs[0].status in ("SUCCEEDED","FAILED","QUARANTINED"):
        slot=personal.slot(now.date()+timedelta(days=1),d["briefing_time"])
    chat=db.get(ChatSession,s.chat_session_id) if s and s.chat_session_id else None
    chat_id=str(chat.session_id) if chat and chat.user_id==user.user_id and chat.org_id==user.org_id and chat.agent_id==a.agent_id and not chat.archived else None
    from ..harness import schedule_optimize as opt
    return {"schedule_issues":opt.issues(db,user,now.date()) if d["suggestion_enabled"] else [],
        "agent_id":str(a.agent_id),"active":user.active,"scheduler_enabled":get_settings().personal_agent_scheduler_enabled,
        "settings":d,"models":test_ai.available_for(user),
        "next_scheduled_at":slot.isoformat() if enabled else None,"last_briefing":personal.visible_briefing(db,user,b) if b else None,
        "jobs":[jsonable({"job_id":j.job_id,"status":j.status,"date":(j.checkpoint or {}).get("briefing_date"),
                         "outcome":(j.checkpoint or {}).get("briefing_outcome")}) for j in recent_jobs],
        "today_events":[practical.event_dict(db,e,user) for e in practical.own_events(db,user,now.date(),now.date())],
        "undated_events":[practical.event_dict(db,e,user) for e in practical.own_events(db,user) if not e.start_date],
        "tasks":[practical.serialize(db,user,t) for t in practical.own_tasks(db,user)],
        "summary":practical.summary(db,user),"approval":personal.approval_refs(db,user),
        "schedule_notifications":schedule_mutations.notifications(db,user,a.agent_id),
        "memory_count":db.scalar(select(func.count()).select_from(AgentMemory).where(AgentMemory.agent_id==a.agent_id,AgentMemory.active.is_(True))),
        "chat_session_id":chat_id,"dot":dot.build(db,user,a.agent_id),"workspace":dot.workspace(db,user)}

class SettingsPatch(BaseModel):
    model_config=ConfigDict(extra="forbid")
    briefing_enabled:bool|None=None
    briefing_time:str|None=Field(default=None,pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    reminder_enabled:bool|None=None
    suggestion_enabled:bool|None=None

@router.patch("/api/personal-agent/settings")
def patch_settings(body:SettingsPatch,user:User=Depends(current_user),db:Session=Depends(get_db)):
    a=agent_for(db,user);s=personal.ensure_setting(db,a.agent_id)
    for k,v in body.model_dump(exclude_none=True).items():setattr(s,k,v)
    audit(db,org_id=user.org_id,actor_id=user.user_id,action="personal.settings",target_type="agent",target_id=a.agent_id)
    db.commit()
    return setting_dict(s)

@router.post("/api/personal-agent/chat")
def personal_chat(user:User=Depends(current_user),db:Session=Depends(get_db)):
    a=agent_for(db,user);s=personal.ensure_setting(db,a.agent_id)
    c=db.get(ChatSession,s.chat_session_id) if s.chat_session_id else None
    if not c or c.user_id!=user.user_id or c.org_id!=user.org_id or c.agent_id!=a.agent_id or c.archived:
        c=ChatSession(org_id=user.org_id,user_id=user.user_id,agent_id=a.agent_id,
                      title="에이전트 · 내부 업무 대화",settings={"search_mode":"INTERNAL_ONLY","web_enabled":False,"purpose":INTERNAL_PURPOSE})
        db.add(c);db.flush();s.chat_session_id=c.session_id
    elif (c.settings or {}).get("purpose")!=INTERNAL_PURPOSE:
        # C16: 기존 세션도 내부 업무 대화로 표시(기존 JSON 필드, migration 없음)
        c.settings={**(c.settings or {}),"purpose":INTERNAL_PURPOSE}
    db.commit()
    return {"session_id":str(c.session_id)}

@router.get("/api/personal-agent/guide")
def proactive_guide(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """선제 안내(v2.4 C23): 에이전트 탭을 열면 오늘 먼저 챙길 일을 Gemini 가 먼저 알려 줌(키·상한 불가 시 규칙 정리). 읽기 전용."""
    from ..harness import proactive
    return proactive.guide(db, user)


@router.get("/api/personal-agent/briefings")
def briefings(user:User=Depends(current_user),db:Session=Depends(get_db)):
    a=agent_for(db,user)
    rows=db.scalars(select(PersonalBriefing).where(PersonalBriefing.agent_id==a.agent_id,
        PersonalBriefing.user_id==user.user_id,PersonalBriefing.org_id==user.org_id)
        .order_by(PersonalBriefing.briefing_date.desc()).limit(30))
    return {"items":[personal.visible_briefing(db,user,b) for b in rows]}

@router.post("/api/personal-agent/briefings/{briefing_id}/read")
def mark_read(briefing_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    a=agent_for(db,user)
    b=db.scalar(select(PersonalBriefing).where(PersonalBriefing.briefing_id==parse_uuid(briefing_id),
        PersonalBriefing.agent_id==a.agent_id,PersonalBriefing.user_id==user.user_id,PersonalBriefing.org_id==user.org_id).with_for_update())
    if not b:raise err(404,"NOT_FOUND","브리핑을 찾을 수 없습니다")
    if not b.read_at:b.read_at=datetime.now(timezone.utc)
    db.commit()
    return {"read_at":b.read_at.isoformat()}


@router.post("/api/personal-agent/schedule-notifications/{notification_id}/acknowledge")
def acknowledge_schedule_notification(notification_id: str, user: User = Depends(current_user),
                                      db: Session = Depends(get_db)):
    agent = agent_for(db, user)
    try:
        at = schedule_mutations.acknowledge(db, user, agent.agent_id, parse_uuid(notification_id))
    except ValueError as exc:
        raise err(404, str(exc), "일정 알림을 찾을 수 없습니다.") from exc
    db.commit()
    return {"acknowledged_at": at}



@router.get("/api/me/badges")
def badges(user:User=Depends(current_user),db:Session=Depends(get_db)):
    """에이전트 탭 빨간 점(Owner 2026-12-14): 답해야 할 질문 + 읽지 않은 브리핑 + 미처리 업무(지시) 건수. 본인 것만."""
    from sqlalchemy import and_,func,or_
    from .. import service_requests as sr
    from .. import staff_questions as sq
    from ..models import PracticalTask,ServiceRequest
    from ..security import allowed_customer_ids
    questions=len(sq.mine(db,user))
    unread=db.scalar(select(func.count()).select_from(PersonalBriefing).where(PersonalBriefing.user_id==user.user_id,
        PersonalBriefing.org_id==user.org_id,PersonalBriefing.read_at.is_(None),
        PersonalBriefing.briefing_date>=datetime.now(practical.KST).date()-timedelta(days=7))) or 0
    tasks=sum(1 for t in practical.own_tasks(db,user) if t.kind!=sq.KIND and t.status not in practical.TERMINAL)
    return {"questions":questions,"briefings_unread":unread,"tasks_open":tasks,"total":questions+unread+tasks,
        "repair_in":sr.repair_brief(db,user,allowed_customer_ids(db,user)),
        "requests_new":db.scalar(select(func.count()).select_from(ServiceRequest).where(ServiceRequest.org_id==user.org_id,
            or_(ServiceRequest.status=="NEW",and_(ServiceRequest.status=="CLAIMED",or_(ServiceRequest.handled_by==user.user_id,ServiceRequest.co_handlers.contains([str(user.user_id)])))))) or 0}
