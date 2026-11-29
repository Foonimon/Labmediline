"""A27 scoped structured visit-rule and scheduling recommendation APIs."""
import uuid
from datetime import date,datetime,timezone
from typing import Literal
from fastapi import APIRouter,Depends
from pydantic import BaseModel,ConfigDict,Field,model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import get_db
from ..security import current_user,require_admin,allowed_customer_ids
from ..models import User,Customer,CustomerNote,VisitConstraint,MemoryVersion,TeamEvent,EventPlanning
from ..audit import audit
from .common import err,parse_uuid,jsonable
from ..harness import schedule_optimize as opt,practical,schedule_runtime

router=APIRouter(tags=["schedule_optimization"])
class RuleIn(BaseModel):
    model_config=ConfigDict(extra="forbid")
    source_note_id:uuid.UUID
    kind:Literal["FORBID","PREFER","ALLOW_ONLY"]
    daypart:Literal["MORNING","AFTERNOON","ALL"]
    weekdays:list[int]=Field(default_factory=list,max_length=7)
    valid_from:date|None=None
    valid_until:date|None=None
    supersedes_id:uuid.UUID|None=None
    @model_validator(mode="after")
    def valid(self):
        if any(x not in range(7) for x in self.weekdays) or len(set(self.weekdays))!=len(self.weekdays):
            raise ValueError("invalid weekdays")
        if self.valid_from and self.valid_until and self.valid_from>self.valid_until:raise ValueError("invalid dates")
        return self

def note_for(db,user,id):
    n=db.get(CustomerNote,id,populate_existing=True)
    if not n or not n.active or n.org_id!=user.org_id or n.customer_id not in allowed_customer_ids(db,user):
        raise err(404,"NOTE_NOT_FOUND","접근 가능한 거래처 메모를 찾을 수 없습니다")
    return n

@router.post("/api/schedule/visit-rules")
def draft(body:RuleIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    schedule_runtime.calendar_lock(db,user.org_id)
    n=note_for(db,user,body.source_note_id)
    old=db.get(VisitConstraint,body.supersedes_id) if body.supersedes_id else None
    if body.supersedes_id and (not old or old.org_id!=user.org_id or old.customer_id!=n.customer_id or old.status!="APPROVED"):
        raise err(400,"RULE_REPLACEMENT_INVALID","동일 거래처 승인 규칙만 교체할 수 있습니다")
    r=VisitConstraint(org_id=user.org_id,customer_id=n.customer_id,source_hash=opt.source_hash(n.content),
        source_text=n.content,created_by=user.user_id,status="DRAFT",**body.model_dump())
    db.add(r);db.flush()
    audit(db,org_id=user.org_id,actor_id=user.user_id,action="visit_rule.draft",target_type="visit_rule",target_id=r.rule_id)
    db.commit()
    return opt.rule_dict(r)

@router.post("/api/schedule/visit-rules/{rule_id}/approve")
def approve(rule_id:str,user:User=Depends(require_admin),db:Session=Depends(get_db)):
    schedule_runtime.calendar_lock(db,user.org_id)
    r=db.scalar(select(VisitConstraint).where(VisitConstraint.rule_id==parse_uuid(rule_id),VisitConstraint.org_id==user.org_id)
                .with_for_update().execution_options(populate_existing=True))
    if not r or r.customer_id not in allowed_customer_ids(db,user):raise err(404,"NOT_FOUND","방문 규칙 없음")
    if r.status!="DRAFT":raise err(409,"RULE_NOT_DRAFT","승인 대기 규칙만 승인할 수 있습니다")
    n=note_for(db,user,r.source_note_id)
    if n.customer_id!=r.customer_id or opt.source_hash(n.content)!=r.source_hash or n.content!=r.source_text:
        raise err(409,"SOURCE_CHANGED","원본 메모 변경: 다시 검토해 주세요")
    if r.supersedes_id:
        old=db.scalar(select(VisitConstraint).where(VisitConstraint.rule_id==r.supersedes_id).with_for_update().execution_options(populate_existing=True))
        if not old or old.status!="APPROVED" or old.org_id!=r.org_id or old.customer_id!=r.customer_id:
            raise err(409,"RULE_CHANGED","교체할 규칙이 변경되었습니다")
        old.status="RETIRED";old.updated_at=datetime.now(timezone.utc)
    m=MemoryVersion(org_id=r.org_id,subject_type="VISIT_CONSTRAINT",subject_id=r.rule_id,
                    version=1,summary=r.source_text,approved_by=user.user_id)
    db.add(m);db.flush()
    r.status="APPROVED";r.approved_by=user.user_id;r.memory_version_id=m.memory_version_id;r.updated_at=datetime.now(timezone.utc)
    audit(db,org_id=user.org_id,actor_id=user.user_id,action="visit_rule.approve",target_type="visit_rule",target_id=r.rule_id)
    db.commit()
    return opt.rule_dict(r)

@router.get("/api/schedule/visit-rules/{customer_id}")
def list_rules(customer_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    try:rs,uncertain=opt.rules(db,user,parse_uuid(customer_id))
    except ValueError:raise err(404,"NOT_FOUND","거래처 없음")
    return {"approved":[opt.rule_dict(r) for r in rs],"review_required":[opt.rule_dict(r) for r in uncertain]}

class PlanningIn(BaseModel):
    model_config=ConfigDict(extra="forbid")
    duration_minutes:int=Field(ge=1,le=1440)
    movable:bool=False
    confirmed_appointment:bool=True
    expected_updated_at:datetime|None=None

def planning_allowed(db,user,e):
    return bool(practical.event_visible(db,user,e) and not (set(e.assignee_ids or [])-practical.own_member_ids(db,user)))

def planning_view(db,user,e):
    if not planning_allowed(db,user,e):raise err(404,"NOT_FOUND","변경 가능한 본인 일정 없음")
    m=db.get(EventPlanning,e.event_id,populate_existing=True)
    t=opt.linked_task(db,user,e)
    from ..models import Device
    device=db.get(Device,t.device_id) if t and t.device_id else None
    if device and (device.org_id!=user.org_id or device.customer_id!=e.customer_id):device=None
    return jsonable({"event_id":e.event_id,"kind":e.kind,"customer_id":e.customer_id,
        "planning":{k:getattr(m,k) for k in ("duration_minutes","movable","confirmed_appointment","updated_at")} if m else None,
        "task":{k:getattr(t,k) for k in ("task_id","priority","due_date","status","device_id","revision")} if t else None,
        "device_model":device.model if device else None})

def save_planning(db,user,e,body):
    # All callers hold the same organization calendar lock; no commit here.
    if not planning_allowed(db,user,e):raise err(404,"NOT_FOUND","변경 가능한 본인 일정 없음")
    m=db.get(EventPlanning,e.event_id,populate_existing=True)
    if "expected_updated_at" in body.model_fields_set and (m.updated_at if m else None)!=body.expected_updated_at:
        raise err(409,"PLANNING_STALE","일정 계획이 변경되었습니다. 다시 조회해 주세요")
    data=body.model_dump(exclude={"expected_updated_at"})
    if not m:
        m=EventPlanning(event_id=e.event_id,updated_by=user.user_id,**data);db.add(m)
    else:
        for k,v in data.items():setattr(m,k,v)
        m.updated_by=user.user_id;m.updated_at=datetime.now(timezone.utc)
    db.flush()
    audit(db,org_id=user.org_id,actor_id=user.user_id,action="team_event.planning",target_type="team_event",target_id=e.event_id,
          detail=data)
    return m

@router.get("/api/schedule/events/{event_id}/planning")
def get_planning(event_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    return planning_view(db,user,db.get(TeamEvent,parse_uuid(event_id),populate_existing=True))

@router.put("/api/schedule/events/{event_id}/planning")
def planning(event_id:str,body:PlanningIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    schedule_runtime.calendar_lock(db,user.org_id)
    e=db.get(TeamEvent,parse_uuid(event_id),populate_existing=True)
    m=save_planning(db,user,e,body)
    db.commit()
    return jsonable({"event_id":e.event_id,"duration_minutes":m.duration_minutes,"movable":m.movable,
                     "confirmed_appointment":m.confirmed_appointment,"updated_at":m.updated_at})

@router.get("/api/schedule/recommend/{customer_id}")
def recommend(customer_id:str,start:date,days:int=14,urgent:bool=False,user:User=Depends(current_user),db:Session=Depends(get_db)):
    try:return opt.recommendation(db,user,parse_uuid(customer_id),start,days=days,urgent=urgent)
    except ValueError as e:raise err(403 if str(e)=="CUSTOMER_DENIED" else 400,str(e),"추천 조건을 확인해 주세요")

@router.get("/api/schedule/issues")
def issues(user:User=Depends(current_user),db:Session=Depends(get_db)):
    return {"items":opt.issues(db,user,practical.today()),"scope":"SELF_ONLY","auto_applied":False}


class BatchMove(BaseModel):
    model_config=ConfigDict(extra="forbid")
    event_id:uuid.UUID
    start_date:date
    start_time:str=Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")

class BatchPreview(BaseModel):
    model_config=ConfigDict(extra="forbid")
    moves:list[BatchMove]=Field(min_length=2,max_length=10)

class BatchApply(BaseModel):
    model_config=ConfigDict(extra="forbid")
    token:str=Field(min_length=1,max_length=16000)
    confirm:Literal[True]

@router.post("/api/schedule/batch/preview")
def batch_preview(body:BatchPreview,user:User=Depends(current_user),db:Session=Depends(get_db)):
    from ..harness import schedule_batch
    try:return schedule_batch.preview(db,user,[m.model_dump(mode="json") for m in body.moves])
    except ValueError as e:raise err(409,str(e),"일정 재배치 조건을 확인해 주세요")

@router.post("/api/schedule/batch/apply")
def batch_apply(body:BatchApply,user:User=Depends(current_user),db:Session=Depends(get_db)):
    from ..harness import schedule_batch
    try:
        result=schedule_batch.apply(db,user,body.token)
        db.commit()
    except ValueError as e:
        db.rollback()
        raise err(409,str(e),"기존 제안을 실행할 수 없습니다. 다시 조회해 주세요")
    except Exception:
        db.rollback()
        raise
    return result


@router.get("/api/schedule/route-review")
def route_review(start:date,end:date,user:User=Depends(current_user),db:Session=Depends(get_db)):
    from ..harness import schedule_route
    try:return schedule_route.review(db,user,start,end)
    except ValueError as e:raise err(400,str(e),"조회 기간을 확인해 주세요")
