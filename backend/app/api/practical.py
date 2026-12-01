"""Personal work API. Team authority is deliberately not inferred from ADMIN or job title."""
import uuid
from datetime import date
from typing import Literal
from fastapi import APIRouter,Depends
from pydantic import BaseModel,ConfigDict,Field,field_validator
from sqlalchemy.orm import Session
from ..db import get_db
from ..security import current_user
from ..models import User,PracticalTaskRevision
from ..harness import practical
from ..audit import audit
from .common import err,parse_uuid
from sqlalchemy import select

router=APIRouter(tags=["practical_work"])
class CreateTask(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    request_key:str=Field(min_length=1,max_length=100)
    title:str=Field(min_length=1,max_length=200)
    description:str=Field(default="",max_length=4000)
    kind:Literal["VISIT","CONTACT","SERVICE","QC_CAL","FOLLOW_UP","OTHER"]="OTHER"
    priority:Literal["LOW","NORMAL","HIGH","URGENT"]="NORMAL"
    customer_id:uuid.UUID|None=None
    device_id:uuid.UUID|None=None
    planned_date:date|None=None
    due_date:date|None=None
    parent_task_id:uuid.UUID|None=None

class PatchTask(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    expected_revision:int=Field(ge=1)
    title:str|None=Field(default=None,min_length=1,max_length=200)
    description:str|None=Field(default=None,max_length=4000)
    priority:Literal["LOW","NORMAL","HIGH","URGENT"]|None=None
    status:Literal["OPEN","ASSIGNED","IN_PROGRESS","WAITING","FOLLOW_UP","COMPLETED","CANCELLED"]|None=None
    planned_date:date|None=None
    due_date:date|None=None
    result:str|None=Field(default=None,max_length=4000)
    follow_up:str|None=Field(default=None,max_length=4000)

class LinkTask(BaseModel):
    model_config=ConfigDict(extra="forbid")
    expected_revision:int=Field(ge=1)
    kind:Literal["event_id","report_id","consult_id","work_record_id"]
    ref_id:uuid.UUID

def fail(e):
    code=str(e)
    return err(403 if code.endswith("DENIED") else 409 if code in ("REVISION_CONFLICT","REQUEST_KEY_CONFLICT","REFERENCE_ALREADY_LINKED","TERMINAL_TASK") else 400,
               code,"업무 조건 또는 권한을 확인해 주세요 ("+code+")")

@router.get("/api/practical/tasks")
def list_tasks(user:User=Depends(current_user),db:Session=Depends(get_db)):
    return {"items":[practical.serialize(db,user,t) for t in practical.own_tasks(db,user)],
            "summary":practical.summary(db,user),"scope":"SELF_ONLY"}

@router.post("/api/practical/tasks")
def create_task(body:CreateTask,user:User=Depends(current_user),db:Session=Depends(get_db)):
    try:t,new=practical.create(db,user,body)
    except ValueError as e:raise fail(e)
    if new:audit(db,org_id=user.org_id,actor_id=user.user_id,action="practical.create",target_type="practical_task",target_id=t.task_id)
    db.commit()
    return practical.serialize(db,user,t)

def get_task(db,user,task_id,lock=False):
    t=practical.own_task(db,user,parse_uuid(task_id),lock)
    if not t:raise err(404,"NOT_FOUND","업무를 찾을 수 없습니다")
    return t

@router.patch("/api/practical/tasks/{task_id}")
def patch_task(task_id:str,body:PatchTask,user:User=Depends(current_user),db:Session=Depends(get_db)):
    t=get_task(db,user,task_id,True)
    try:practical.update(db,user,t,body)
    except ValueError as e:raise fail(e)
    audit(db,org_id=user.org_id,actor_id=user.user_id,action="practical.update",target_type="practical_task",target_id=t.task_id)
    db.commit()
    return practical.serialize(db,user,t)

@router.post("/api/practical/tasks/{task_id}/links")
def link_task(task_id:str,body:LinkTask,user:User=Depends(current_user),db:Session=Depends(get_db)):
    t=get_task(db,user,task_id,True)
    try:practical.add_link(db,user,t,body.kind,body.ref_id,body.expected_revision)
    except ValueError as e:raise fail(e)
    audit(db,org_id=user.org_id,actor_id=user.user_id,action="practical.link",target_type="practical_task",target_id=t.task_id)
    db.commit()
    return practical.serialize(db,user,t)

@router.get("/api/practical/tasks/{task_id}/history")
def history(task_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    t=get_task(db,user,task_id)
    rows=db.scalars(select(PracticalTaskRevision).where(PracticalTaskRevision.task_id==t.task_id).order_by(PracticalTaskRevision.revision))
    return {"items":[{"revision":r.revision,"actor_id":str(r.actor_id),"snapshot":r.snapshot,"created_at":r.created_at.isoformat()} for r in rows]}

def _todo_item(db,user,t):
    # 업무 현황 할 일 목록용 표시 정보: 본인 업무는 이미 거래처 권한 범위로 걸러져 있다.
    from ..models import Customer
    d=practical.serialize(db,user,t)
    c=db.get(Customer,t.customer_id) if t.customer_id else None
    d["customer_name"]=c.canonical_name if c else None
    a=db.get(User,t.created_by) if t.created_by and t.created_by!=user.user_id else None
    d["assigned_by"]=a.name if a else None
    return d

@router.get("/api/practical/team")
def team_preview(user:User=Depends(current_user),db:Session=Depends(get_db)):
    # Owner has not approved actual team management scopes. Do not expose
    # other people's work, memories or chat history, including to ADMIN.
    out={"scope":"SELF_ONLY","team_management":"OWNER_DECISION_REQUIRED",
         "summary":practical.summary(db,user),
         "items":[_todo_item(db,user,t) for t in practical.own_tasks(db,user)]}
    # C15 (A33-TEAM, 0018): 실무 팀장은 담당 부서 팀원의 실무 업무 '상태'만 본다(메모·대화 제외, 권한 밖 거래처명 숨김).
    from .. import practice as _pr
    role=_pr.team_lead_role(db,user)
    if role:
        out["scope"]="TEAM_LEAD"
        out["team_management"]={"department_scope":role.department_scope or "전 부서"}
        out["team"]=practical.team_status(db,user,role.department_scope)
    return out
