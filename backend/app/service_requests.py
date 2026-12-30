"""거래처 온라인 점검 신청(Owner 2026-12-23): 공개 신청(설치 요청·AS 요청) → 직원이 맡음(먼저 누른 1명, 공동 담당 추가 가능) → 콜 + 방문 일정.

- 공개 쪽은 '쓰기 1개'만 있다: 신청 내용을 다시 읽거나 거래처·장비를 찾아보는 공개 기능은 없다(회사 자료 비노출).
- 신청만으로 거래처·장비를 만들지 않는다. 기관명·모델로 후보를 보여 주고 직원이 고른다.
- 연락처·사진은 보유 기간(public_request_retention_days)이 지나면 지운다. 증상·장비 내용은 업무 이력으로 남는다.
"""
from __future__ import annotations

import io
import re
import threading
import time
import uuid
from collections import deque
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import func, or_, select

from . import calls, request_precheck
from .audit import audit
from .config import get_settings
from .harness.practical import KST
from .harness.websearch import SENSITIVE_RES
from .identify import norm_key, resolve_customer
from .mailer import valid_email
from .models import Customer, Device, Org, PracticalTask, ServiceRequest, TeamMember, User

TYPES = {"INSTALL": "설치 요청", "AS": "AS 요청"}   # Owner 2026-12-30: 신청서의 '신청 구분' 한 칸으로만 정해진다(직원이 고르거나 AI 가 추정하지 않음)
CATEGORIES = {"NEW": "신규 설치", "MOVE": "이전·재설치", "FAILURE": "고장·이상", "PM": "정기 점검", "QC": "QC·Cal 이상", "OTHER": "기타"}
STATES = {"STOPPED": "검사 불가(긴급)", "PARTIAL": "일부 검사만 불가", "USABLE": "사용 가능"}
PRE_VISIT = {"YES": "필요", "NO": "필요 없음"}
PARTS = {"AM": "오전", "PM": "오후"}
STATUS = {"NEW": "처리 대기", "CLAIMED": "직원이 맡음", "ACCEPTED": "접수 완료", "REJECTED": "반려"}
_CALL_CATEGORY = {"FAILURE": "FAILURE", "QC": "QC", "NEW": "INSTALL", "MOVE": "INSTALL"}
_PRIORITY = {"STOPPED": "URGENT", "PARTIAL": "HIGH", "USABLE": "NORMAL"}
MAX_TEAM = 10
MAX_PHOTOS = 3
MAX_PHOTO_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 60_000_000   # 압축 폭탄 방지(휴대폰 5천만 화소까지 허용)


def type_of(category: str) -> str:
    return "INSTALL" if category in ("NEW", "MOVE") else "AS"


def types() -> dict:
    """신청 화면·엑셀의 신청 구분(요청 종류별로 묶음)."""
    return {t: {"label": v, "categories": {k: n for k, n in CATEGORIES.items() if type_of(k) == t}} for t, v in TYPES.items()}


class RequestError(ValueError):
    def __init__(self, code: str, message: str, status: int = 422):
        super().__init__(message)
        self.code, self.status = code, status


class RequestIn(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)
    client_key: str = Field(min_length=16, max_length=64, pattern=r"^[A-Za-z0-9-]+$")
    hospital: str = Field(min_length=2, max_length=200)
    department: str = Field(default="", max_length=100)
    requester: str = Field(min_length=2, max_length=100)
    phone: str = Field(pattern=r"^\+?[0-9][0-9 ()-]{7,19}$")
    email: str = Field(default="", max_length=254)
    address: str = Field(min_length=4, max_length=300)
    model: str = Field(min_length=1, max_length=100)
    location: str = Field(default="", max_length=100)
    error_code: str = Field(default="", max_length=100)
    category: str
    device_state: str = ""   # AS 요청만(아래에서 필수 확인)
    occurred: str = Field(default="", max_length=100)
    symptom: str = Field(min_length=5, max_length=2000)
    tried: str = Field(default="", max_length=1000)
    pre_visit: str
    visit1_date: date
    visit1_part: str
    visit2_date: date | None = None
    visit2_part: str | None = None
    visit_note: str = Field(default="", max_length=300)
    want_guide: bool = False   # AI 사전 안내는 고른 사람에게만
    consent: bool

    @field_validator("*", mode="before")
    @classmethod
    def _clean(cls, v):
        return re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", v.replace("\r\n", "\n")) if isinstance(v, str) else v

    @field_validator("visit2_date", "visit2_part", mode="after")
    @classmethod
    def _none(cls, v):
        return v or None

    @field_validator("visit2_date", mode="before")
    @classmethod
    def _blank(cls, v):
        return v or None

    @model_validator(mode="after")
    def _check(self):
        if self.category not in CATEGORIES or self.visit1_part not in PARTS:
            raise ValueError("신청 구분·방문 희망 시간을 골라 주세요")
        if type_of(self.category) == "INSTALL":
            self.device_state = ""
        elif self.device_state not in STATES:
            raise ValueError("AS 요청은 장비 상태를 골라 주세요")
        if self.pre_visit not in PRE_VISIT:
            raise ValueError("사전 방문이 필요한지 골라 주세요")
        if self.visit2_date and self.visit2_part not in PARTS:
            raise ValueError("방문 희망 2순위의 오전·오후를 골라 주세요")
        if not self.visit2_date:
            self.visit2_part = None
        today = datetime.now(KST).date()
        for d in (self.visit1_date, self.visit2_date):
            if d and not today <= d <= today + timedelta(days=180):
                raise ValueError("방문 희망일은 오늘부터 6개월 안으로 골라 주세요")
        if self.email and not valid_email(self.email):
            raise ValueError("이메일 형식을 확인해 주세요")
        if not self.consent:
            raise ValueError("개인정보 수집·이용에 동의해야 신청할 수 있습니다")
        if any(isinstance(v, str) and SENSITIVE_RES["rrn"].search(v) for v in self.model_dump(exclude={"client_key"}).values()):
            raise ValueError("주민등록번호로 보이는 숫자가 있습니다. 환자 정보는 지우고 다시 보내 주세요")
        return self


FIELD_LABEL = {"hospital": "기관명", "department": "부서", "requester": "신청인", "phone": "연락처", "email": "이메일", "address": "방문 주소",
               "model": "장비 모델명", "location": "설치 위치", "error_code": "에러 코드", "category": "신청 구분",
               "device_state": "장비 상태", "occurred": "발생 일시", "symptom": "증상·요청 내용", "tried": "직접 해 본 조치", "pre_visit": "사전 방문", "visit1_date": "방문 희망 1순위",
               "visit1_part": "방문 희망 시간", "visit2_date": "방문 희망 2순위", "visit_note": "방문 시 참고", "want_guide": "AI 사전 안내", "consent": "동의"}


# ---------------------------------------------------------------- 스팸 방지(접속지별: 프로세스 메모리, 하루 전체: DB)
_hits: dict[str, deque] = {}
_lock = threading.Lock()


def hit(ip: str) -> bool:
    """이번 시도를 세고, 한도를 넘으면 False."""
    now, limit = time.monotonic(), get_settings().public_request_per_ip_hour
    with _lock:
        if len(_hits) > 5000:
            for k in [k for k, q in _hits.items() if not q or now - q[-1] > 3600]:
                del _hits[k]
        q = _hits.setdefault(ip, deque())
        while q and now - q[0] > 3600:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True


# ---------------------------------------------------------------- 사진
def _dir() -> Path:
    d = Path(get_settings().storage_dir) / "service_requests"
    d.mkdir(parents=True, exist_ok=True)
    return d


def photo_path(r: ServiceRequest, n: int) -> Path:
    try:
        p = _dir() / f"{r.photos[n]}.jpg" if n >= 0 else None
    except IndexError:
        p = None
    if p is None or not p.exists():
        raise RequestError("NOT_FOUND", "사진이 없습니다", 404)
    return p


def _encode(data: bytes) -> bytes:
    """다시 그려서 저장(위치 정보 EXIF 제거, 이미지가 아닌 파일 거부)."""
    from PIL import Image, ImageOps
    if not data or len(data) > MAX_PHOTO_BYTES:
        raise RequestError("PHOTO", "사진은 1장에 10MB 이하만 올릴 수 있습니다")
    try:
        im = Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP"))
        if im.width * im.height > MAX_PIXELS:
            raise RequestError("PHOTO", "사진 크기가 너무 큽니다")
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((2000, 2000))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=85)
        return out.getvalue()
    except RequestError:
        raise
    except Exception:
        raise RequestError("PHOTO", "사진 파일을 열 수 없습니다(JPG·PNG·WEBP 만 가능)")


# ---------------------------------------------------------------- 신청
def org_for_public(db) -> uuid.UUID:
    """공개 신청이 들어갈 회사 = 가장 먼저 만든 조직(운영은 1곳)."""
    return db.scalar(select(Org.org_id).order_by(Org.created_at, Org.org_id).limit(1))


def submit(db, body: RequestIn, photos: list[bytes]) -> ServiceRequest:
    org_id = org_for_public(db)
    same = db.scalar(select(ServiceRequest).where(ServiceRequest.org_id == org_id, ServiceRequest.client_key == body.client_key))
    if same:
        return same   # 같은 화면에서 다시 보냄 = 1건
    if len(photos) > MAX_PHOTOS:
        raise RequestError("PHOTO", f"사진은 {MAX_PHOTOS}장까지 올릴 수 있습니다")
    since = datetime.now(timezone.utc) - timedelta(days=1)
    n = db.scalar(select(func.count()).select_from(ServiceRequest).where(ServiceRequest.org_id == org_id, ServiceRequest.created_at >= since))
    if n >= get_settings().public_request_per_day:
        raise RequestError("BUSY", "지금은 온라인 신청이 많아 받을 수 없습니다. 전화로 연락해 주세요", 429)
    encoded = [_encode(p) for p in photos]
    ids = []
    try:
        for data in encoded:
            i = uuid.uuid4().hex
            ids.append(i)
            (_dir() / f"{i}.jpg").write_bytes(data)
        r = ServiceRequest(org_id=org_id, serial_no="", photos=ids, consent_at=datetime.now(timezone.utc), **body.model_dump(exclude={"consent"}))
        db.add(r)
        db.flush()
        request_precheck.enqueue(db, r)
        db.commit()
    except Exception:
        for i in ids:
            (_dir() / f"{i}.jpg").unlink(missing_ok=True)
        raise
    return r


def purge(db, org_id) -> int:
    """보유 기간이 지난 신청의 연락처·주소·사진을 비운다. 직원 화면을 열 때마다 확인한다."""
    now = datetime.now(timezone.utc)
    rows = list(db.scalars(select(ServiceRequest).where(ServiceRequest.org_id == org_id, ServiceRequest.purged_at.is_(None),
                                                        ServiceRequest.created_at < now - timedelta(days=get_settings().public_request_retention_days))))
    for r in rows:
        for i in r.photos or []:
            (_dir() / f"{i}.jpg").unlink(missing_ok=True)
        r.requester = r.phone = r.address = "(보유 기간 지남)"
        r.email, r.photos, r.purged_at = "", [], now
    if rows:
        db.commit()
    return len(rows)


# ---------------------------------------------------------------- 직원 화면
def get(db, user: User, allowed, request_id: str, lock: bool = False) -> ServiceRequest:
    try:
        rid = uuid.UUID(str(request_id))
    except ValueError:
        rid = None
    q = select(ServiceRequest).where(ServiceRequest.request_id == rid, ServiceRequest.org_id == user.org_id)
    r = db.scalar(q.with_for_update() if lock else q) if rid else None
    if r is None or not _visible(db, user, allowed, r):
        raise RequestError("NOT_FOUND", "신청을 찾을 수 없습니다", 404)
    return r


def _visible(db, user, allowed, r) -> bool:
    """접수 전에는 전 직원이 본다(누군가 접수해야 하므로). 접수 뒤에는 콜과 같은 거래처 권한 범위."""
    if not r.call_id:
        return True
    t = calls.get(db, user, r.call_id)
    return t.customer_id in allowed or user.user_id in (t.assignee_id, t.created_by) or str(user.user_id) in r.co_handlers


def team_ids(db, r: ServiceRequest) -> list[uuid.UUID]:
    """담당 직원(첫 번째 = 주담당). 접수 뒤의 주담당은 콜 담당자."""
    if r.status not in ("CLAIMED", "ACCEPTED"):
        return []
    lead = db.get(PracticalTask, r.call_id).assignee_id if r.call_id else r.handled_by
    return list(dict.fromkeys(([lead] if lead else []) + [uuid.UUID(x) for x in r.co_handlers or []]))


def team(db, r: ServiceRequest) -> list[dict]:
    return [{"user_id": str(i), "name": db.get(User, i).name} for i in team_ids(db, r)]


def suggest(db, user, allowed, r: ServiceRequest) -> dict:
    """등록된 거래처·장비 중 후보(권한 범위 안). 거래처는 기관명으로, 장비는 그 거래처에 같은 모델이 1대뿐일 때만."""
    def cust(c):
        return {"customer_id": str(c.customer_id), "label": c.canonical_name + (f" ({c.region})" if c.region else "")}
    found = resolve_customer(db, r.org_id, r.hospital, None, allowed)
    custs = [cust(db.get(Customer, uuid.UUID(c["customer_id"]))) for c in found["candidates"][:3]]
    device = None
    if len(custs) == 1:
        devs = [d for d in db.scalars(select(Device).where(Device.org_id == r.org_id, Device.customer_id == uuid.UUID(custs[0]["customer_id"]), Device.status == "ACTIVE"))
                if norm_key(d.model or "") == norm_key(r.model)]
        if len(devs) == 1:
            device = {"device_id": str(devs[0].device_id), "customer_id": custs[0]["customer_id"], "label": f"{devs[0].model or ''} · S/N {devs[0].serial_no}"}
    return {"by": "기관명 일치" if (found.get("method") or "").startswith("EXACT") else "기관명 비슷함", "customers": custs, "device": device}


def as_dict(db, user, r: ServiceRequest) -> dict:
    who = db.get(User, r.handled_by) if r.handled_by else None
    people = team(db, r)

    def visit(d, p):
        return {"date": d.isoformat(), "part": PARTS.get(p, "")} if d else None
    return {"request_id": str(r.request_id), "no": r.request_no, "status": r.status, "status_label": STATUS[r.status], "created_at": r.created_at.isoformat(),
            "pre_visit": PRE_VISIT.get(r.pre_visit),
            **{k: getattr(r, k) for k in ("hospital", "department", "requester", "phone", "email", "address", "model", "serial_no", "location",
                                          "error_code", "occurred", "symptom", "tried", "visit_note", "device_state", "reject_reason")},
            "want_guide": r.want_guide, "note": {**(r.ai_note or {}), "status": request_precheck.status(r)}, "category": r.category, "category_label": CATEGORIES[r.category], "type": type_of(r.category), "type_label": TYPES[type_of(r.category)], "device_state_label": STATES.get(r.device_state), "visit1": visit(r.visit1_date, r.visit1_part),
            "visit2": visit(r.visit2_date, r.visit2_part), "photos": len(r.photos or []), "call_id": str(r.call_id) if r.call_id else None,
            "handled_by": who.name if who else None, "team": people, "mine": r.handled_by == user.user_id or str(user.user_id) in {p["user_id"] for p in people}, "can_handle": r.status != "ACCEPTED" and _can_handle(user, r), "can_prep": can_prep(db, user, r), "repair_in": repair_view(db, r), "handled_at": r.handled_at.isoformat() if r.handled_at else None}


def listing(db, user, allowed, status: str = "OPEN", limit: int = 100) -> list[ServiceRequest]:
    q = select(ServiceRequest).where(ServiceRequest.org_id == user.org_id)
    if status == "OPEN":
        q = q.where(ServiceRequest.status.in_(("NEW", "CLAIMED")))
    elif status != "ALL":
        q = q.where(ServiceRequest.status == status)
    return [r for r in db.scalars(q.order_by(ServiceRequest.created_at.desc()).limit(limit)) if _visible(db, user, allowed, r)]


def _can_handle(user, r: ServiceRequest) -> bool:
    """맡은 직원이 있으면 그 직원들(공동 담당 포함)과 관리자만."""
    return r.status != "CLAIMED" or r.handled_by == user.user_id or str(user.user_id) in r.co_handlers or user.role == "ADMIN"


def can_prep(db, user, r: ServiceRequest) -> bool:
    """선제 조치 메모를 쓸 수 있는 사람. 접수 뒤에는 콜이 끝날 때까지 담당자(공동 담당 포함)·접수자·관리자."""
    if r.status != "ACCEPTED":
        return _can_handle(user, r)
    t = db.get(PracticalTask, r.call_id)
    return t.status not in ("COMPLETED", "CANCELLED") and (user.role == "ADMIN" or user.user_id in (t.assignee_id, t.created_by) or str(user.user_id) in r.co_handlers)


def repair_view(db, r: ServiceRequest) -> dict | None:
    if not r.repair_in_at:
        return None
    who = db.get(User, r.repair_in_by) if r.repair_in_by else None
    return {"at": r.repair_in_at.isoformat(), "by": who.name if who else None}


def set_repair(db, user, r: ServiceRequest, on: bool) -> None:
    """장비를 회사로 들여와 고칠 건으로 표시(취소 가능). 신청자 상태 화면·직원 화면·캘린더·콜에 함께 보인다."""
    if r.status == "REJECTED":
        raise RequestError("ALREADY", "이미 반려한 신청입니다", 409)
    if not can_prep(db, user, r):
        raise RequestError("CLAIMED", "맡은 직원과 관리자만 바꿀 수 있습니다", 409)
    if on == bool(r.repair_in_at):
        return
    r.repair_in_at, r.repair_in_by = (datetime.now(timezone.utc), user.user_id) if on else (None, None)
    audit(db, org_id=r.org_id, actor_id=user.user_id, action="service_request.repair_in", target_type="service_request", target_id=r.request_id, detail={"no": r.request_no, "on": on})


def repair_list(db, user, allowed) -> list[ServiceRequest]:
    """아직 끝나지 않은 입고수리 건(전 직원에게 보임. 접수 뒤에는 콜과 같은 거래처 권한 범위)."""
    q = (select(ServiceRequest).outerjoin(PracticalTask, PracticalTask.task_id == ServiceRequest.call_id)
         .where(ServiceRequest.org_id == user.org_id, ServiceRequest.repair_in_at.is_not(None), ServiceRequest.status != "REJECTED",
                or_(ServiceRequest.call_id.is_(None), PracticalTask.status.not_in(("COMPLETED", "CANCELLED"))))
         .order_by(ServiceRequest.repair_in_at.desc()).limit(100))
    return [r for r in db.scalars(q) if _visible(db, user, allowed, r)]


def repair_brief(db, user, allowed) -> list[dict]:
    out = []
    for r in repair_list(db, user, allowed):
        t = db.get(PracticalTask, r.call_id) if r.call_id else None
        out.append({"request_id": str(r.request_id), "no": r.request_no, "hospital": r.hospital, "model": r.model, "handler": ", ".join(p["name"] for p in team(db, r)) or None,
                    "state": calls.STATUS[t.status] if t else STATUS[r.status], "marked_by_me": r.repair_in_by == user.user_id} | (repair_view(db, r) or {}))
    return out


def _guard(db, user, r: ServiceRequest) -> None:
    if r.status == "ACCEPTED":
        raise RequestError("ALREADY", "이미 접수된 신청입니다", 409)
    if not _can_handle(user, r):
        raise RequestError("CLAIMED", f"{db.get(User, r.handled_by).name}님이 먼저 맡은 신청입니다", 409)


def claim(db, user, r: ServiceRequest) -> None:
    """'내가 처리': 행을 잠근 상태에서 부른다 — 동시에 눌러도 1명만 맡는다. 관리자도 남이 맡은 것을 가져오려면 먼저 내려놓게 한다."""
    if r.status == "CLAIMED" and user.user_id in team_ids(db, r):
        return
    if r.status == "CLAIMED":
        raise RequestError("CLAIMED", f"{db.get(User, r.handled_by).name}님이 먼저 맡은 신청입니다", 409)
    if r.status != "NEW":
        raise RequestError("ALREADY", "이미 처리된 신청입니다", 409)
    r.status, r.handled_by, r.handled_at, r.co_handlers = "CLAIMED", user.user_id, datetime.now(timezone.utc), []
    audit(db, org_id=r.org_id, actor_id=user.user_id, action="service_request.claim", target_type="service_request", target_id=r.request_id, detail={"no": r.request_no})


def staff(db, org_id) -> list[dict]:
    """배정할 수 있는 직원(활성 직원·관리자. AI 서비스 계정·고객사 관리자 제외)."""
    bot = (get_settings().hermes_agent_email or "").strip().lower()
    return [{"user_id": str(u.user_id), "name": u.name, "department": u.department or ""}
            for u in db.scalars(select(User).where(User.org_id == org_id, User.active.is_(True), User.role.in_(("STAFF", "ADMIN"))).order_by(User.name, User.email))
            if u.email.lower() != bot]


def _pick(db, r: ServiceRequest, user_ids: list[str]) -> list[str]:
    ids = list(dict.fromkeys(str(x) for x in user_ids))
    if not ids:
        raise RequestError("STAFF", "담당 직원을 1명 이상 골라 주세요")
    if len(ids) > MAX_TEAM:
        raise RequestError("STAFF", f"담당 직원은 {MAX_TEAM}명까지 고를 수 있습니다")
    if not set(ids) <= {s["user_id"] for s in staff(db, r.org_id)} | {str(x) for x in team_ids(db, r)}:
        raise RequestError("STAFF", "배정할 수 없는 직원입니다")
    return ids


def assign(db, user, r: ServiceRequest, user_ids: list[str]) -> None:
    """담당 직원을 1명 이상 정한다(첫 번째 = 주담당). 맡은 직원이 있으면 그 직원들과 관리자만 바꿀 수 있다. 접수 뒤에는 콜 담당자와 방문 일정도 함께 바뀐다."""
    if r.status == "REJECTED":
        raise RequestError("ALREADY", "이미 반려한 신청입니다", 409)
    if r.status == "ACCEPTED":
        if not can_prep(db, user, r):
            raise RequestError("CLAIMED", "끝난 건이거나 담당 직원이 아니어서 바꿀 수 없습니다", 409)
    else:
        _guard(db, user, r)
    before, ids = team_ids(db, r), _pick(db, r, user_ids)
    if r.status == "ACCEPTED":
        t = db.get(PracticalTask, r.call_id)
        if ids[0] != str(t.assignee_id):
            calls.update(db, user, t, t.revision, assignee_id=ids[0])
        r.co_handlers = ids[1:]
        _sync_visit(db, user, r, before, ids)
    else:
        r.status, r.handled_by, r.handled_at, r.co_handlers = "CLAIMED", uuid.UUID(ids[0]), datetime.now(timezone.utc), ids[1:]
    audit(db, org_id=r.org_id, actor_id=user.user_id, action="service_request.assign", target_type="service_request", target_id=r.request_id,
          detail={"no": r.request_no, "from": [str(x) for x in before], "to": ids})


def _sync_visit(db, user, r: ServiceRequest, before: list[uuid.UUID], ids: list[str]) -> None:
    """끝나지 않은 방문 일정의 담당자를 맞춘다. 캘린더에서 따로 넣은 다른 팀원은 그대로 둔다."""
    from .harness.schedule_runtime import calendar_lock
    from .request_plan import visit_event
    calendar_lock(db, r.org_id)
    e = visit_event(db, r)
    if e is None or e.status == "DONE":
        return
    old, new = members(db, r.org_id, before)[0], members(db, r.org_id, ids)[0]
    e.assignee_ids = list(dict.fromkeys(new + [x for x in e.assignee_ids or [] if x not in old]))
    e.updated_at = datetime.now(timezone.utc)
    audit(db, org_id=r.org_id, actor_id=user.user_id, action="team_event.update", target_type="team_event", target_id=e.event_id, detail={"request_no": r.request_no})


def release(db, user, r: ServiceRequest) -> None:
    """맡은 것을 내려놓거나, 반려한 신청을 되살린다. 여러 명이 맡은 건은 나만 빠지고 나머지 직원이 이어서 맡는다."""
    _guard(db, user, r)
    before, people = r.status, team_ids(db, r)
    rest = [str(x) for x in people if x != user.user_id] if user.user_id in people else []
    if rest:
        r.handled_by, r.co_handlers = uuid.UUID(rest[0]), rest[1:]
    else:
        r.status, r.handled_by, r.handled_at, r.reject_reason, r.co_handlers = "NEW", None, None, None, []
    audit(db, org_id=r.org_id, actor_id=user.user_id, action="service_request.release", target_type="service_request", target_id=r.request_id,
          detail={"no": r.request_no, "from": before, "rest": rest})


def member_for(db, user_id, org_id):
    """일정 담당자로 넣을 팀원: 계정이 연결된 팀원, 없으면 이름이 같은 미연결 팀원이 딱 1명일 때 그 사람(명단은 바꾸지 않음)."""
    q = select(TeamMember).where(TeamMember.org_id == org_id, TeamMember.active.is_(True))
    m = db.scalar(q.where(TeamMember.user_id == user_id).limit(1))
    if m is None:
        same = list(db.scalars(q.where(TeamMember.user_id.is_(None), TeamMember.name == db.get(User, user_id).name)))
        m = same[0] if len(same) == 1 else None
    return m


def members(db, org_id, user_ids) -> tuple[list[str], list[str]]:
    """(일정에 넣을 팀원 ID, 팀원 명단에 연결되지 않은 직원 이름)."""
    out, missing = [], []
    for i in user_ids:
        i = uuid.UUID(str(i))
        m = member_for(db, i, org_id)
        out.append(str(m.member_id)) if m else missing.append(db.get(User, i).name)
    return out, missing


def _detail(r: ServiceRequest) -> str:
    """콜 내용. 신청인 이름·연락처는 넣지 않는다(신청 기록에서만 보임)."""
    v = [f"{r.visit1_date} {PARTS[r.visit1_part]}"] + ([f"{r.visit2_date} {PARTS[r.visit2_part]}"] if r.visit2_date else [])
    rows = [("요청 종류", f"{TYPES[type_of(r.category)]} - {CATEGORIES[r.category]}"), ("처리 방식", "입고수리(장비를 회사로 들여와 수리)" if r.repair_in_at else None), ("신청 장비", r.model + (f" · S/N {r.serial_no}" if r.serial_no else "")), ("사전 방문", PRE_VISIT.get(r.pre_visit)), ("장비 상태", STATES.get(r.device_state)), ("에러 코드", r.error_code), ("발생", r.occurred),
            ("설치 위치", r.location), ("해 본 조치", r.tried), ("방문 전 처리함", " / ".join(a["text"] for a in (r.ai_note or {}).get("actions") or [] if a.get("done_by"))), ("방문 희망", " / ".join(v)), ("방문 시 참고", r.visit_note)]
    return "\n".join([r.symptom, *[f"{k}: {x}" for k, x in rows if x]])


def accept(db, user, allowed, r: ServiceRequest, *, customer_id, device_id=None, assignee_ids: list[str] | None = None):
    """신청 → 콜 1건. 커밋은 부르는 쪽(방문 일정과 한 묶음)."""
    _guard(db, user, r)
    ids = _pick(db, r, assignee_ids) if assignee_ids else []
    first = r.symptom.splitlines()[0]
    t = calls.create(db, user, allowed, customer_id=customer_id, device_id=device_id, title=f"[{TYPES[type_of(r.category)]}·{CATEGORIES[r.category]}] {r.model} {first}"[:200],
                     detail=_detail(r), channel="ONLINE", category=_CALL_CATEGORY.get(r.category, "OTHER"), caller=r.department,
                     priority=_PRIORITY.get(r.device_state, "NORMAL"), request_key=f"request:{r.request_id}")
    if ids:
        t = calls.update(db, user, t, t.revision, assignee_id=ids[0])
        r.co_handlers = ids[1:]
    r.status, r.call_id, r.reject_reason = "ACCEPTED", t.task_id, None
    r.handled_by, r.handled_at = user.user_id, datetime.now(timezone.utc)
    audit(db, org_id=r.org_id, actor_id=user.user_id, action="service_request.accept", target_type="service_request", target_id=r.request_id,
          detail={"no": r.request_no, "call_id": str(t.task_id)})
    db.flush()
    return t


def reject(db, user, r: ServiceRequest, reason: str) -> None:
    _guard(db, user, r)
    if r.status == "REJECTED":
        raise RequestError("ALREADY", "이미 반려한 신청입니다", 409)
    r.status, r.reject_reason, r.handled_by, r.handled_at = "REJECTED", reason[:300], user.user_id, datetime.now(timezone.utc)
    audit(db, org_id=r.org_id, actor_id=user.user_id, action="service_request.reject", target_type="service_request", target_id=r.request_id,
          detail={"no": r.request_no})


def qr_svg(url: str) -> str:
    from reportlab.graphics.barcode.qrencoder import QRCode, QRErrorCorrectLevel
    q = QRCode(None, QRErrorCorrectLevel.M)
    q.addData(url)
    q.make()
    n = q.getModuleCount()
    path = "".join(f"M{c + 4} {i + 4}h1v1h-1z" for i in range(n) for c in range(n) if q.isDark(i, c))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n + 8} {n + 8}" width="600" height="600" shape-rendering="crispEdges">'
            f'<rect width="100%" height="100%" fill="#fff"/><path d="{path}" fill="#000"/></svg>')
