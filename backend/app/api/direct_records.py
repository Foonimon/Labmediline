"""A32: staff-owned sources, existing record tables, no independent AI verdict."""
import uuid
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, or_
from .. import direct_records as svc
from ..candidates import CandidateError
from ..db import get_db
from ..models import RecordRegistration, RecordCandidate, Document, ChatSession, User, Customer, Device
from ..security import current_user, allowed_customer_ids
from .common import err, Paging

router=APIRouter(prefix="/api/direct-records",tags=["direct-records"])

class RegisterIn(BaseModel):
    model_config=ConfigDict(extra="forbid")
    candidate_id:uuid.UUID
    expected_version:int=Field(ge=1)
    session_id:uuid.UUID|None=None

@router.post("")
def register(body:RegisterIn,user=Depends(current_user),db=Depends(get_db)):
    try:
        r=svc.register(db,user,body.candidate_id,body.expected_version,body.session_id)
        data=svc.serialize(db,r)
        db.commit()
        return data
    except CandidateError as e:
        db.rollback()
        raise err(e.status,e.code,e.message)

@router.get("")
def records(customer_id:uuid.UUID|None=None,device_id:uuid.UUID|None=None,record_type:str|None=None,paging:Paging=Depends(),user=Depends(current_user),db=Depends(get_db)):
    from sqlalchemy import func
    scope=allowed_customer_ids(db,user)
    q=select(RecordRegistration).join(RecordCandidate,RecordCandidate.candidate_id==RecordRegistration.candidate_id).where(
        RecordRegistration.org_id==user.org_id,RecordRegistration.customer_id.in_(scope),
        RecordCandidate.org_id==user.org_id, or_(RecordRegistration.device_id.is_(None), RecordRegistration.device_id.in_(select(Device.device_id).where(Device.org_id==user.org_id,Device.customer_id.in_(scope)))))
    if customer_id:q=q.where(RecordRegistration.customer_id==customer_id)
    if device_id:q=q.where(RecordRegistration.device_id==device_id)
    if record_type:q=q.where(RecordCandidate.record_type==record_type)
    total=db.scalar(select(func.count()).select_from(q.subquery()))
    items=[]
    for r in db.scalars(q.order_by(RecordRegistration.registered_at.desc(),RecordRegistration.candidate_id).offset(paging.offset).limit(paging.page_size)):
        d=db.get(Device,r.device_id) if r.device_id else None
        # Historical customer association AND current device scope are required.
        if d and (d.org_id!=user.org_id or d.customer_id not in scope):continue
        item=svc.serialize(db,r)
        if r.registered_by!=user.user_id and user.role!="ADMIN":
            for k in ("session_id","document_id","work_record_id","basic_case_id"):item.pop(k,None)
        c=db.get(Customer,r.customer_id)
        item["customer_name"]=c.canonical_name
        item["device_model"]=d.model if d else None
        items.append(item)
    return paging.wrap(items,total)

@router.get("/eligible")
def eligible(session_id:uuid.UUID|None=None,document_id:uuid.UUID|None=None,user=Depends(current_user),db=Depends(get_db)):
    if not (session_id or document_id):raise err(422,"SOURCE_REQUIRED","세션 또는 원본을 지정하세요")
    if session_id:
        s=db.get(ChatSession,session_id)
        if not s or s.org_id!=user.org_id or s.user_id!=user.user_id or s.archived:raise err(404,"NOT_FOUND","세션 없음")
    if document_id and not svc.owned_document(db,user,db.get(Document,document_id),session_id):
        raise err(404,"NOT_FOUND","원본 없음")
    q=select(RecordCandidate).where(RecordCandidate.org_id==user.org_id,RecordCandidate.record_type.in_(svc.TYPES),
        RecordCandidate.status.in_(("VERIFIED","NEEDS_INPUT","FAILED","REGISTERED")))
    q=q.where(RecordCandidate.document_id==document_id) if document_id else q.where(RecordCandidate.session_id==session_id)
    items=[]
    scope=allowed_customer_ids(db,user)
    for c in db.scalars(q.order_by(RecordCandidate.row_no,RecordCandidate.created_at).limit(200)):
        if not svc.source_allowed(db,user,c,session_id):continue
        if c.customer_id and c.customer_id not in scope:continue
        if c.device_id:
            d=db.get(Device,c.device_id)
            if not d or d.org_id!=user.org_id or d.customer_id not in scope:continue
        items.append({"candidate_id":str(c.candidate_id),"version":c.version,"record_type":c.record_type,
            "status":c.status,"customer_id":str(c.customer_id) if c.customer_id else None,
            "device_id":str(c.device_id) if c.device_id else None,
            "fields":{f.field_name:f.normalized_value for f in svc.svc.fields_of(db,c.candidate_id) if f.normalized_value},
            "registration":svc.serialize(db,db.get(RecordRegistration,c.candidate_id)) if c.status=="REGISTERED" and db.get(RecordRegistration,c.candidate_id) else None})
    return {"items":items,"limit":200,"independent_review_enabled":False}
