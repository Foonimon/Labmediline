"""직원 질문·협조 요청 API(Owner 2026-12-14) — app/staff_questions.py 참고. 대화 원문은 다루지 않고 질문·답만."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import staff_questions as sq
from ..db import get_db
from ..models import User
from ..security import current_user
from .common import err, parse_uuid

router = APIRouter(prefix="/api/questions", tags=["questions"])


class AskIn(BaseModel):
    to: str = Field(min_length=1, max_length=200, description="답할 직원 이름 또는 이메일")
    question: str = Field(min_length=2, max_length=1000)
    context: str = Field(default="", max_length=4000)


class AnswerIn(BaseModel):
    answer: str = Field(min_length=1, max_length=4000)


@router.get("/mine")
def mine(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """나에게 온(아직 답 안 한) 질문·협조 요청."""
    return {"items": [sq.as_dict(db, t) for t in sq.mine(db, user)]}


@router.get("/asked")
def asked(open_only: bool = False, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """내가 보낸 질문과 받은 답(관리자는 전체)."""
    return {"items": [sq.as_dict(db, t) for t in sq.asked(db, user, open_only)]}


@router.post("")
def ask(body: AskIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    try:
        t = sq.ask(db, user, sq.find_staff(db, user.org_id, body.to), body.question, body.context)
    except sq.QuestionError as e:
        raise err(422, "QUESTION", str(e))
    db.commit()
    return sq.as_dict(db, t)


@router.post("/{task_id}/answer")
def answer(task_id: str, body: AnswerIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    try:
        t = sq.answer(db, user, parse_uuid(task_id), body.answer)
    except sq.QuestionError as e:
        raise err(409, "QUESTION", str(e))
    db.commit()
    return sq.as_dict(db, t)
