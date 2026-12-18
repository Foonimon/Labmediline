"""고객사 관리자(SUPERVISOR)·관리자 전용 조회: 직원별 AI 활용·DB 저장량·작성 기록 요약 (읽기 전용)."""
from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import oversight as ov
from ..audit import audit
from ..db import get_db
from ..models import User
from ..security import require_oversight
from .common import err, parse_uuid

router = APIRouter(tags=["oversight"])


def _period(period: str) -> str:
    if period not in ov.PERIODS:
        raise err(422, "BAD_PERIOD", "기간은 day·week·month 중 하나입니다")
    return period


@router.get("/api/oversight/summary")
def summary(period: str = "week", anchor: date | None = None, user: User = Depends(require_oversight), db: Session = Depends(get_db)):
    return ov.summary(db, user.org_id, period=_period(period), anchor=anchor)


@router.get("/api/oversight/staff/{user_id}")
def staff(user_id: str, period: str = "week", anchor: date | None = None, user: User = Depends(require_oversight), db: Session = Depends(get_db)):
    uid = parse_uuid(user_id)
    out = ov.staff_detail(db, user.org_id, uid, period=_period(period), anchor=anchor)
    if out is None:
        raise err(404, "NOT_FOUND", "직원을 찾을 수 없습니다")
    # 누가 어느 직원의 기록 요약을 봤는지 남긴다(내용은 남기지 않음)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="oversight.staff_view", target_type="USER", target_id=str(uid),
          detail={"period": out["period"], "start": out["start"], "end": out["end"]})
    db.commit()
    return out
