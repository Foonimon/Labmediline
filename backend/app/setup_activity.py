"""Owner 2026-12-30: "신규거래처 세팅에 대한 업무활동 기록을 거래처등록과 동시에 입력되게" — 거래처 신규 등록과 같은 트랜잭션에서
'신규 거래처 세팅'(SETUP) 업무 활동 초안을 1건 만든다. 거래처당 1건(request_key), 직원 확인 후 확정(A34)은 그대로.
서버가 아는 사실(무엇을 등록했는지)만 자동으로 적고, 세팅 내용·시간은 사람이 말하거나 적은 것만 넣는다.
자산 대장 대조·SR 병원명 일괄 등록처럼 기존 거래처를 뒤늦게 넣는 경로에서는 부르지 않는다."""
import uuid
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from .audit import audit
from .models import Customer, Device, User, WorkActivity, WorkActivityLink, WorkActivityRevision

KST = ZoneInfo("Asia/Seoul")
TIME = r"^(?:[01]\d|2[0-3]):[0-5]\d$"
TEXTS = ("detail", "result", "follow_up")


class SetupInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    record: bool = True   # false = 예전부터 거래하던 곳을 뒤늦게 등록(세팅 활동 아님)
    occurred_on: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    start_time: str | None = Field(default=None, pattern=TIME)
    end_time: str | None = Field(default=None, pattern=TIME)
    detail: str | None = Field(default=None, max_length=2000)
    result: str | None = Field(default=None, max_length=1000)
    follow_up: str | None = Field(default=None, max_length=1000)


class SetupError(ValueError):
    pass


def key(customer_id) -> str:
    return f"setup:{customer_id}"


def find(db, customer_id) -> WorkActivity | None:
    return db.scalar(select(WorkActivity).where(WorkActivity.request_key == key(customer_id)))


def draft_of(db, customer_id, user_id) -> WorkActivity | None:
    """이 직원이 아직 확정하지 않은 세팅 활동 — 내용을 보충할 수 있다."""
    a = find(db, customer_id) if customer_id else None
    return a if a and a.performer_user_id == user_id and a.confirmation_status == "DRAFT" else None


def _day(info: SetupInfo) -> date | None:
    try:
        return date.fromisoformat(info.occurred_on) if info.occurred_on else None
    except ValueError:
        raise SetupError("세팅 날짜가 올바르지 않습니다")


def _times(a: WorkActivity, info: SetupInfo):
    at = lambda t, old: datetime.combine(a.occurred_on, datetime.strptime(t, "%H:%M").time(), tzinfo=KST) if t else (   # noqa: E731
        datetime.combine(a.occurred_on, old.astimezone(KST).time(), tzinfo=KST) if old else None)
    s, e = at(info.start_time, a.start_at), at(info.end_time, a.end_at)
    if s and e and e < s:
        raise SetupError("세팅 종료 시간이 시작 시간보다 빠릅니다")
    a.start_at, a.end_at = s, e
    a.duration_min = int((e - s).total_seconds() // 60) if s and e else None


def _join(old: str | None, new: str | None, limit: int = 2000) -> str | None:
    new = (new or "").strip()
    if not new or new in (old or ""):
        return old
    return f"{old}\n{new}"[:limit] if old else new[:limit]


def _revise(db, a: WorkActivity, actor: User, before: dict | None, note: str):
    from .api.practice import activity_dict
    db.flush()
    db.add(WorkActivityRevision(activity_id=a.activity_id, version=a.version, actor_id=actor.user_id, before=before, after=activity_dict(db, a), note=note))
    audit(db, org_id=a.org_id, actor_id=actor.user_id, action="work_activity.draft", target_type="work_activity", target_id=a.activity_id,
          detail={"setup": True, "version": a.version, "note": note})
    db.flush()


def create(db, c: Customer, performer: User, actor: User, info: SetupInfo, *, fact: str | None = None, session_id=None, message_ids=()) -> WorkActivity:
    """세팅 활동 초안 1건. 이미 있으면 그 활동을 돌려준다(중복 생성 없음)."""
    a = find(db, c.customer_id)
    if a:
        return a
    a = WorkActivity(org_id=c.org_id, request_key=key(c.customer_id), performer_user_id=performer.user_id, performer_department=performer.department,
                     occurred_on=_day(info) or datetime.now(KST).date(), customer_id=c.customer_id, activity_type="SETUP", purpose="신규 거래처 세팅",
                     action=fact, source_session_id=session_id, source_message_ids=[str(x) for x in message_ids],
                     **{f: (getattr(info, f) or "").strip() or None for f in TEXTS})
    _times(a, info)
    db.add(a)
    _revise(db, a, actor, None, "거래처 등록과 함께 만든 초안")
    return a


def fill(db, a: WorkActivity, actor: User, info: SetupInfo, *, message_ids=()) -> WorkActivity:
    """확정 전 초안 보충: 날짜·시간은 새 값으로, 글은 이어 붙인다. 이전 값은 개정 이력에 남는다."""
    from .api.practice import activity_dict
    before = activity_dict(db, a)
    a.occurred_on = _day(info) or a.occurred_on
    _times(a, info)
    for f in TEXTS:
        setattr(a, f, _join(getattr(a, f), getattr(info, f)))
    a.source_message_ids = list(dict.fromkeys([*(a.source_message_ids or []), *(str(x) for x in message_ids)]))
    a.version += 1
    a.updated_at = datetime.now(timezone.utc)
    _revise(db, a, actor, before, "세팅 내용 보충")
    return a


def stored_info(req) -> SetupInfo:
    """채팅에서 말한 세팅 내용은 등록 초안(parse_notes)에 담겨 카드로 온다."""
    d = next((n["setup"] for n in req.parse_notes or [] if isinstance(n, dict) and n.get("setup")), None)
    return SetupInfo(**(d or {}))


def on_applied(db, req, info: SetupInfo | None = None, *, message_ids=()) -> WorkActivity | None:
    """거래처·장비 신규 등록이 반영된 직후(같은 트랜잭션). 수행자 = 등록을 요청한 직원."""
    if req.kind != "CREATE" or req.status != "APPLIED" or not req.target_id:
        return None
    user = db.get(User, req.requested_by)
    if req.target_type == "CUSTOMER":
        info = info or stored_info(req)
        if not info.record:
            return None
        c = db.get(Customer, req.target_id)
        return create(db, c, user, user, info, fact=f"거래처 등록: {c.canonical_name}" + (f" ({c.region})" if c.region else ""),
                      session_id=req.session_id, message_ids=message_ids)
    d = db.get(Device, uuid.UUID(str(req.target_id)))
    a = draft_of(db, d.customer_id, user.user_id)   # 거래처를 등록한 직원이 이어서 장비를 등록하면 같은 세팅 활동에 적는다
    if not a:
        return None
    from .api.practice import activity_dict
    before = activity_dict(db, a)
    a.action = _join(a.action, f"장비 등록: {d.model} (S/N {d.serial_no})")
    a.version += 1
    a.updated_at = datetime.now(timezone.utc)
    db.add(WorkActivityLink(activity_id=a.activity_id, target_type="DEVICE", target_id=d.device_id))
    _revise(db, a, user, before, "등록한 장비 추가")
    return a
