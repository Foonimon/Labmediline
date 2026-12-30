"""거래처 온라인 점검 신청 API — app/service_requests.py. 공개 경로는 /api/public/request 아래뿐(읽기는 화면 안내값·빈 엑셀 양식뿐)."""
import uuid
from datetime import date
from functools import lru_cache
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import calls as cl
from .. import request_form, request_plan, request_precheck
from .. import service_requests as sr
from ..config import get_settings
from ..db import SessionLocal, get_db
from ..models import PracticalTaskLink, ServiceRequest, User
from ..security import allowed_customer_ids, current_user
from .auth import _client_ip, _same_origin
from .common import err

router = APIRouter(tags=["service-requests"])
MAX_BODY = sr.MAX_PHOTOS * sr.MAX_PHOTO_BYTES + 1024 * 1024


@router.get("/api/public/request")
def public_info():
    """신청 화면 안내값(회사 자료 없음)."""
    s = get_settings()
    return {"enabled": s.public_request_enabled, "contact": s.public_request_contact if s.public_request_enabled else "",
            "retention_days": s.public_request_retention_days, "types": sr.types(), "categories": sr.CATEGORIES, "states": sr.STATES, "pre_visit": sr.PRE_VISIT, "max_photos": sr.MAX_PHOTOS}


def _message(e: ValidationError) -> str:
    x = e.errors()[0]
    label = sr.FIELD_LABEL.get(str(x["loc"][0])) if x["loc"] else None
    return f"'{label}' 항목을 확인해 주세요" if label else str(x["msg"]).removeprefix("Value error, ")


def _gate(request: Request, limit: int) -> None:
    """공개 쓰기 공통: 본문을 읽기 전에 켜짐·출처·횟수·크기를 확인한다."""
    if not get_settings().public_request_enabled:
        raise err(404, "CLOSED", "온라인 신청을 받고 있지 않습니다")
    if request.headers.get("x-requested-with") != "labmediline" or not _same_origin(request):
        raise err(403, "ORIGIN", "신청 화면을 새로 고친 뒤 다시 보내 주세요")
    if not sr.hit(request.headers.get("x-real-ip") or _client_ip(request)):
        raise err(429, "TOO_MANY", "신청이 너무 잦습니다. 1시간 뒤 다시 보내거나 전화로 연락해 주세요")
    size = request.headers.get("content-length") or ""
    if not size.isdigit():
        raise err(411, "LENGTH", "전송 형식 오류")
    if int(size) > limit:
        raise err(413, "TOO_LARGE", "파일 용량이 너무 큽니다")


@lru_cache(1)
def _blank_form() -> bytes:
    return request_form.build()   # 공개 경로 — 요청마다 다시 만들지 않는다


@router.get("/api/public/request/form.xlsx")
def excel_form():
    """빈 엑셀 신청서(회사 자료 없음)."""
    if not get_settings().public_request_enabled:
        raise err(404, "CLOSED", "온라인 신청을 받고 있지 않습니다")
    return Response(_blank_form(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote("장비_설치_AS_신청서.xlsx")})


@router.post("/api/public/request/excel")
async def read_excel(request: Request):
    """작성한 엑셀 → 화면 칸에 채울 값. 저장하지 않는다(보내기는 화면에서 확인·동의 후)."""
    _gate(request, 3 * 1024 * 1024)
    async with request.form(max_files=1, max_fields=2) as form:
        f = form.get("file")
        data = await f.read() if hasattr(f, "read") else b""
    try:
        return {"fields": await run_in_threadpool(request_form.parse, data)}
    except request_form.FormError as e:
        raise err(422, "EXCEL", str(e))


@router.post("/api/public/request", status_code=201)
async def submit_request(request: Request):
    """로그인 없이 신청 1건."""
    _gate(request, MAX_BODY)
    async with request.form(max_files=sr.MAX_PHOTOS, max_fields=40) as form:
        if form.get("lm_extra"):   # 사람에게 안 보이는 칸. 성공처럼 답하지 않는다 — 브라우저 자동 채움이면 실제 신청이 조용히 사라지므로
            raise err(400, "SPAM", "자동 입력으로 보여 보내지 못했습니다. 화면을 새로 고친 뒤 다시 작성하거나 전화로 연락해 주세요")
        photos = [await f.read() for f in form.getlist("photos") if hasattr(f, "read")]
        fields = {k: v for k, v in form.items() if isinstance(v, str)}
    try:
        body = sr.RequestIn.model_validate(fields)
    except ValidationError as e:
        raise err(422, "VALIDATION", _message(e))

    def work() -> dict:
        with SessionLocal() as db:
            try:
                r = sr.submit(db, body, photos)
            except IntegrityError:   # 같은 신청이 동시에 두 번 들어온 경우 — 먼저 저장된 것을 돌려준다
                db.rollback()
                r = sr.submit(db, body, [])
            return {"request_no": r.request_no, "key": str(r.request_id)}   # key = 신청자만 받는 진행·안내 조회용 주소 값
    try:
        return await run_in_threadpool(work)
    except sr.RequestError as e:
        raise err(e.status, e.code, str(e))


@router.get("/api/public/request/status/{key}")
def request_status(key: uuid.UUID, response: Response, db: Session = Depends(get_db)):
    """신청자용: 진행 상태와 AI 사전 안내만. 신청할 때 받은 추측할 수 없는 값으로만 연다."""
    r = db.get(ServiceRequest, key)
    if r is None or r.purged_at:
        raise err(404, "NOT_FOUND", "신청을 찾을 수 없습니다")
    response.headers["Cache-Control"] = "no-store"
    return request_precheck.public_view(r)


class AcceptIn(BaseModel):
    customer_id: str
    device_id: str | None = None
    assignee_id: str | None = None
    assignee_ids: list[str] | None = None   # 첫 번째 = 주담당
    visit_date: date | None = None
    visit_time: str | None = Field(default=None, max_length=5)


class AssignIn(BaseModel):
    user_id: str | None = None
    user_ids: list[str] | None = None   # 여러 명. 첫 번째 = 주담당


class DoneIn(BaseModel):
    done: bool


class GuideIn(BaseModel):
    on: bool


class RepairIn(BaseModel):
    on: bool


class RejectIn(BaseModel):
    reason: str = Field(min_length=2, max_length=300)


@router.get("/api/service-requests")
def list_requests(status: str = "OPEN", user: User = Depends(current_user), db: Session = Depends(get_db)):
    if status not in (*sr.STATUS, "OPEN", "ALL"):
        raise err(400, "BAD_STATUS", "상태 오류")
    sr.purge(db, user.org_id)
    allowed = allowed_customer_ids(db, user)
    return {"enabled": get_settings().public_request_enabled, "staff": sr.staff(db, user.org_id), "items": [sr.as_dict(db, user, r) for r in sr.listing(db, user, allowed, status)]}


@router.get("/api/service-requests/plans")
def my_plans(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """'오늘' 화면: 내가 맡은 접수와 지금 할 일(읽기 전용)."""
    return {"items": request_plan.plans(db, user), "staff": sr.staff(db, user.org_id)}


@router.get("/api/service-requests/qr")
def qr(url: str, user: User = Depends(current_user)):
    if len(url) > 200 or not url.startswith(("https://", "http://")) or not url.endswith("/request"):
        raise err(400, "BAD_URL", "신청 화면 주소만 만들 수 있습니다")
    return Response(sr.qr_svg(url), media_type="image/svg+xml", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/api/service-requests/{request_id}/photos/{n}")
def photo(request_id: str, n: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    try:
        r = sr.get(db, user, allowed_customer_ids(db, user), request_id)
        return FileResponse(sr.photo_path(r, n), media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})
    except sr.RequestError as e:
        raise err(e.status, e.code, str(e))


@router.post("/api/service-requests/{request_id}/accept")
def accept(request_id: str, body: AcceptIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """거래처 확정 → 콜 생성(담당 배정) → 방문일을 적으면 팀 일정까지 한 묶음. 일정 조건에 걸리면 접수도 저장하지 않는다."""
    from .team import EventIn, create_event
    allowed = allowed_customer_ids(db, user)
    try:
        r = sr.get(db, user, allowed, request_id, lock=True)
        t = sr.accept(db, user, allowed, r, customer_id=body.customer_id, device_id=body.device_id,
                      assignee_ids=body.assignee_ids or ([body.assignee_id] if body.assignee_id else None))
    except sr.RequestError as e:
        db.rollback()
        raise err(e.status, e.code, str(e))
    except (cl.CallError, ValueError) as e:
        db.rollback()
        raise err(422, "CALL", str(e))
    no, event, unlinked = r.request_no, None, []
    if body.visit_date:
        ids, unlinked = sr.members(db, user.org_id, sr.team_ids(db, r))
        try:
            event = create_event(EventIn(kind="VISIT", customer_id=body.customer_id, start_date=body.visit_date, start_time=body.visit_time or "",
                                         assignee_ids=ids, note=f"온라인 신청 {no}번: {t.title}"[:4000]), user, db)
        except Exception:
            db.rollback()
            raise
        db.add(PracticalTaskLink(task_id=t.task_id, event_id=uuid.UUID(event["event_id"]), created_by=user.user_id))   # 날짜를 옮겨도 진행 안내가 따라간다
    db.commit()
    return {"call": cl.as_dict(db, t, user), "event": event, "unlinked": unlinked}


@router.get("/api/service-requests/{request_id}")
def get_request(request_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """일정 등록 칸용 1건: 등록된 거래처·장비 후보를 함께 준다(목록은 5초마다 불리므로 후보를 계산하지 않는다)."""
    allowed = allowed_customer_ids(db, user)
    try:
        r = sr.get(db, user, allowed, request_id)
    except sr.RequestError as e:
        raise err(e.status, e.code, str(e))
    return sr.as_dict(db, user, r) | {"staff": sr.staff(db, user.org_id), "suggest": sr.suggest(db, user, allowed, r) if r.status != "ACCEPTED" else None}


def _change(db: Session, user: User, request_id: str, fn) -> dict:
    try:
        r = sr.get(db, user, allowed_customer_ids(db, user), request_id, lock=True)
        fn(r)
    except sr.RequestError as e:
        db.rollback()
        raise err(e.status, e.code, str(e))
    db.commit()
    return sr.as_dict(db, user, r)


@router.post("/api/service-requests/{request_id}/claim")
def claim(request_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _change(db, user, request_id, lambda r: sr.claim(db, user, r))


@router.post("/api/service-requests/{request_id}/assign")
def assign(request_id: str, body: AssignIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _change(db, user, request_id, lambda r: sr.assign(db, user, r, body.user_ids if body.user_ids is not None else [body.user_id] if body.user_id else []))


@router.post("/api/service-requests/{request_id}/release")
def release(request_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _change(db, user, request_id, lambda r: sr.release(db, user, r))


@router.post("/api/service-requests/{request_id}/repair-in")
def repair_in(request_id: str, body: RepairIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """입고수리 표시·취소. 신청자의 신청 상태 화면에도 바로 안내된다."""
    def fn(r):
        sr.set_repair(db, user, r, body.on)
        if body.on and r.call_id:
            request_plan.link_visit(db, user, r)
    return _change(db, user, request_id, fn)


@router.post("/api/service-requests/{request_id}/reject")
def reject(request_id: str, body: RejectIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _change(db, user, request_id, lambda r: sr.reject(db, user, r, body.reason.strip()))


@router.post("/api/service-requests/{request_id}/precheck")
def precheck(request_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """AI 사전 검토 (다시) 요청."""
    def fn(r):
        if r.status == "REJECTED" or (r.status == "ACCEPTED" and not sr.can_prep(db, user, r)):
            raise sr.RequestError("ALREADY", "처리가 끝난 신청입니다", 409)
        if request_precheck.status(r) == "WAIT":
            raise sr.RequestError("WAIT", "이미 검토하고 있습니다", 409)
        if not request_precheck.enqueue(db, r, user.user_id):
            raise sr.RequestError("OFF", "지금은 AI 사전 검토를 할 수 없습니다(Hermes 꺼짐 또는 하루 한도)", 409)
    return _change(db, user, request_id, fn)


@router.post("/api/service-requests/{request_id}/precheck/guide")
def precheck_guide(request_id: str, body: GuideIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """신청자에게 보이는 AI 안내 내리기·다시 보이기."""
    return _change(db, user, request_id, lambda r: request_precheck.set_guide(db, user, r, body.on))


@router.post("/api/service-requests/{request_id}/precheck/{action_id}")
def precheck_done(request_id: str, action_id: str, body: DoneIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """선제 조치 처리함 표시(누가·언제)."""
    return _change(db, user, request_id, lambda r: request_precheck.mark(db, user, r, action_id, body.done))
