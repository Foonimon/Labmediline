"""콜 접수·처리(지시서 §25) — app/calls.py. 거래처 권한 범위 안, 수정은 접수자·담당자·관리자·팀장."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import calls as cl
from ..db import get_db
from ..models import User
from ..security import allowed_customer_ids, current_user
from .common import err

router = APIRouter(tags=["calls"])


class CallIn(BaseModel):
    customer_id: str
    device_id: str | None = None
    title: str = Field(min_length=2, max_length=200)
    detail: str = Field(default="", max_length=4000)
    channel: str = "PHONE"
    category: str = "FAILURE"
    caller: str = Field(default="", max_length=100)
    priority: str = "NORMAL"
    due_date: str | None = None
    request_key: str | None = Field(default=None, max_length=80)


class CallPatch(BaseModel):
    expected_revision: int
    status: str | None = None
    assignee_id: str | None = None
    resolution: str | None = None
    result: str | None = Field(default=None, max_length=4000)
    follow_up: str | None = Field(default=None, max_length=2000)
    report_id: str | None = None
    note: str = Field(default="", max_length=300)


@router.get("/api/calls")
def list_calls(status: str | None = None, mine: bool = False, days: int = 90, user: User = Depends(current_user), db: Session = Depends(get_db)):
    allowed = allowed_customer_ids(db, user)
    return {"items": [cl.as_dict(db, t, user) for t in cl.listing(db, user, allowed, status, mine, max(1, min(days, 365)))],
            "stats": cl.stats(db, user, allowed, 30), "statuses": cl.STATUS, "resolutions": cl.RESOLUTIONS, "channels": cl.CHANNELS, "categories": cl.CATEGORIES}


@router.post("/api/calls", status_code=201)
def create_call(body: CallIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    try:
        t = cl.create(db, user, allowed_customer_ids(db, user), **body.model_dump())
    except (cl.CallError, ValueError) as e:
        db.rollback()
        raise err(422, "CALL", str(e))
    db.commit()
    return cl.as_dict(db, t, user)


@router.patch("/api/calls/{call_id}")
def patch_call(call_id: str, body: CallPatch, user: User = Depends(current_user), db: Session = Depends(get_db)):
    try:
        t = cl.get(db, user, call_id)
        cl.update(db, user, t, **body.model_dump())
    except cl.CallError as e:
        db.rollback()
        raise err(409 if "REVISION" in str(e) else 422, "CALL", str(e))
    db.commit()
    return cl.as_dict(db, t, user)
