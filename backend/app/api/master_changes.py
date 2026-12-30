"""거래처·장비 정보 정정/추가 요청 API. 직원: 본인 요청 작성·제출·취소 / 관리자: 전체 조회·승인(정본 반영)·반려."""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import master_changes as mc, setup_activity
from ..audit import audit
from ..db import get_db
from ..setup_activity import SetupInfo
from ..models import ChatSession, Customer, Device, MasterChangeRequest, User
from ..security import allowed_customer_ids, current_user, require_admin
from .common import Paging, err, parse_uuid

router = APIRouter(prefix="/api/master-changes", tags=["master-changes"])


class ChangeIn(BaseModel):
    kind: str | None = None
    target_type: str | None = None
    target_id: str | None = None
    changes: dict[str, str | None] | None = None  # {field: new_value}
    reason: str | None = None
    session_id: str | None = None


class ReviewIn(BaseModel):
    note: str | None = None
    setup: SetupInfo | None = None   # 신규 거래처 세팅 업무 활동(없으면 초안에 담긴 내용)


def _record_setup(db: Session, req: MasterChangeRequest, info: SetupInfo | None, request: Request) -> None:
    """등록과 같은 트랜잭션에서 세팅 활동 초안. Hermes 가 사이트 API 로 등록할 때는 수행자를 알 수 없어 만들지 않는다(owner_action setup_customer 사용)."""
    if request.headers.get("x-hermes-owner-action"):
        return
    try:
        setup_activity.on_applied(db, req, info)
    except setup_activity.SetupError as e:
        db.rollback()
        raise err(422, "SETUP", str(e))


def _get(db: Session, user: User, rid: str) -> MasterChangeRequest:
    req = db.get(MasterChangeRequest, parse_uuid(rid, "요청"))
    if not req or req.org_id != user.org_id or (user.role != "ADMIN" and req.requested_by != user.user_id):
        raise err(404, "NOT_FOUND", "요청 없음")
    return req


def _apply_input(db: Session, req: MasterChangeRequest, body: ChangeIn, user: User):
    if body.kind:
        if body.kind not in ("UPDATE", "CREATE"):
            raise err(422, "INVALID", "kind 는 UPDATE·CREATE")
        req.kind = body.kind
    if body.target_type:
        if body.target_type not in mc.FIELDS:
            raise err(422, "INVALID", "target_type 은 CUSTOMER·DEVICE")
        if body.target_type != req.target_type:
            req.changes = {}
        req.target_type = body.target_type
    if body.target_id is not None:
        req.target_id = uuid.UUID(body.target_id) if body.target_id else None
    if req.kind == "CREATE":
        req.target_id = None
    if body.changes is not None:
        ch = {}
        for f, nv in body.changes.items():
            if f not in mc.FIELDS.get(req.target_type or "", {}):
                raise err(422, "INVALID", f"허용되지 않은 항목: {f}")
            ch[f] = {"new": (nv.strip() if isinstance(nv, str) else nv) or None}
        req.changes = ch
    if body.reason is not None:
        req.reason = body.reason[:1000]
    mc.refresh_old(db, req)


@router.post("")
def create(body: ChangeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """화면에서 직접 만드는 요청(SCREEN). 채팅 요청은 에이전트 실행이 DRAFT 로 만든다."""
    sid = None
    if body.session_id:
        s = db.get(ChatSession, parse_uuid(body.session_id))
        if s and s.user_id == user.user_id:
            sid = s.session_id
    req = MasterChangeRequest(org_id=user.org_id, kind=body.kind or "UPDATE", target_type=body.target_type or "DEVICE", requested_by=user.user_id,
                              source="SCREEN", session_id=sid, changes={}, status="DRAFT")
    db.add(req)
    _apply_input(db, req, body, user)
    db.flush()
    db.commit()
    return mc.to_dict(db, req)


@router.get("")
def list_requests(status: str | None = None, mine: bool = False, q: Paging = Depends(), user: User = Depends(current_user), db: Session = Depends(get_db)):
    base = select(MasterChangeRequest).where(MasterChangeRequest.org_id == user.org_id)
    if user.role != "ADMIN" or mine:
        base = base.where(MasterChangeRequest.requested_by == user.user_id)
    if user.role == "ADMIN" and not mine:
        base = base.where(MasterChangeRequest.status != "DRAFT")  # 관리자 목록: 제출된 요청만
    if status:
        base = base.where(MasterChangeRequest.status.in_(status.split(",")))
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    items = db.scalars(base.order_by(MasterChangeRequest.created_at.desc()).offset((q.page - 1) * q.page_size).limit(q.page_size)).all()
    counts = dict(db.execute(select(MasterChangeRequest.status, func.count()).where(MasterChangeRequest.org_id == user.org_id,
                                                                                  *([MasterChangeRequest.requested_by == user.user_id] if user.role != "ADMIN" else []))
                             .group_by(MasterChangeRequest.status)).all())
    return {"items": [mc.to_dict(db, r) for r in items], "total_count": total, "page": q.page, "pages": max(1, -(-total // q.page_size)), "counts": counts}


@router.get("/targets")
def targets(target_type: str, q: str = "", customer_id: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """카드의 대상·설치처 선택용 검색(권한 범위 안, 최대 30건)."""
    allowed = allowed_customer_ids(db, user)
    if target_type == "CUSTOMER":
        base = select(Customer).where(Customer.org_id == user.org_id, Customer.customer_id.in_(allowed))
        if q:
            base = base.where(Customer.canonical_name.ilike(f"%{q}%"))
        return {"items": [{"id": str(c.customer_id), "label": c.canonical_name + (f" ({c.region})" if c.region else "")}
                          for c in db.scalars(base.order_by(Customer.canonical_name).limit(30))]}
    base = select(Device, Customer).join(Customer, Customer.customer_id == Device.customer_id).where(Device.org_id == user.org_id, Device.customer_id.in_(allowed))
    if customer_id:
        base = base.where(Device.customer_id == parse_uuid(customer_id))
    if q:
        base = base.where((Device.serial_no.ilike(f"%{q}%")) | (Device.model.ilike(f"%{q}%")) | (Customer.canonical_name.ilike(f"%{q}%")))
    return {"items": [{"id": str(d.device_id), "label": f"{d.model} {d.serial_no} · {c.canonical_name}"}
                      for d, c in db.execute(base.order_by(Customer.canonical_name, Device.model).limit(30))]}


@router.get("/{rid}")
def get_one(rid: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return mc.to_dict(db, _get(db, user, rid))


@router.patch("/{rid}")
def edit(rid: str, body: ChangeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    req = _get(db, user, rid)
    if req.requested_by != user.user_id or req.status not in ("DRAFT", "PROPOSED"):
        raise err(409, "NOT_EDITABLE", "작성자의 미승인 요청만 수정할 수 있습니다")
    _apply_input(db, req, body, user)
    db.commit()
    return mc.to_dict(db, req)


class SubmitIn(BaseModel):
    confirm_new: bool = False  # 동명 거래처가 있어도 '다른 거래처'임을 직원이 확인
    setup: SetupInfo | None = None


@router.post("/{rid}/submit")
def submit(rid: str, request: Request, body: SubmitIn | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    body = body or SubmitIn()
    req = _get(db, user, rid)
    if req.requested_by != user.user_id or req.status != "DRAFT":
        raise err(409, "NOT_EDITABLE", "작성 중(DRAFT) 요청만 제출할 수 있습니다")
    mc.refresh_old(db, req)
    errs = mc.validate(db, req, allowed_customer_ids(db, user))
    if errs:
        raise err(422, "INVALID", " · ".join(errs))
    if req.kind == "CREATE" and not mc.replace_partner(db, req):   # 교체 짝 신규 장비는 승인 대기(REC-02)
        # A33 §12 / A33-ROLE-04: 확실히 식별된 정상 신규 거래처·장비는 관리자 사전 승인 없이 직원이 직접 등록.
        # 기존 Master 정정·병합·소속 변경·삭제(UPDATE)는 기존 승인 정책 유지.
        sus = mc.duplicate_suspects(db, req)
        if sus and not body.confirm_new:
            raise err(409, "DUPLICATE_SUSPECT", "이름이 같은 거래처가 이미 있습니다: " + ", ".join(x["label"] for x in sus)
                      + " — 같은 곳이면 등록하지 말고 기존 거래처를 사용하세요. 다른 곳이 확실하면 지역을 넣고 '다른 거래처로 등록'을 누르세요.")
        if sus and not str((req.changes.get("region") or {}).get("new") or "").strip():
            raise err(422, "REGION_REQUIRED", "같은 이름의 거래처와 구분하려면 지역을 입력하세요")
        req.status = "PROPOSED"
        try:
            mc.apply(db, req, user, "직원 직접 등록(A33 §12, 관리자 사전 승인 없음)" + (" · 동명 거래처 별도 등록 확인" if sus else ""))
        except mc.Stale as e:
            db.rollback()
            raise err(409, "DUPLICATE", str(e))
        mc.grant_creator_scope(db, req, user)
        audit(db, org_id=user.org_id, actor_id=user.user_id, action="master_change.direct_create", target_type=req.target_type.lower(),
              target_id=req.target_id, detail={"code": req.request_code, "duplicate_suspects": [x["customer_id"] for x in sus]})
        _record_setup(db, req, body.setup, request)
        db.commit()
        return mc.to_dict(db, req)
    req.status = "PROPOSED"
    if req.kind != "CREATE" and not mc.is_replace_pair(db, req):   # 장비 교체 짝은 두 요청을 함께 승인(아래 기존 흐름)
        # Owner 2026-12-14: "거래처 등록이나 장비 등록은 모든 직원이 변경할 수 있어야" — 기존 거래처·장비 정정도 직원이 바로 반영.
        # 이전 값·요청자·사유는 그대로 이력으로 남고, Hermes 가 직원 DB 변경을 Owner 에게 보고(recent_db_changes).
        audit(db, org_id=user.org_id, actor_id=user.user_id, action="master_change.submit", target_type="master_change", target_id=req.request_id,
              detail={"code": req.request_code, "changes": req.changes, "direct": True})
        try:
            mc.apply(db, req, user, "직원 직접 반영(Owner 2026-12-14, 관리자 사전 승인 없음)")
        except mc.Stale as e:
            db.rollback()
            raise err(409, "STALE", str(e))
        db.commit()
        return mc.to_dict(db, req)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="master_change.submit", target_type="master_change", target_id=req.request_id,
          detail={"code": req.request_code, "changes": req.changes})
    db.commit()
    return mc.to_dict(db, req)


@router.post("/{rid}/cancel")
def cancel(rid: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    req = _get(db, user, rid)
    if req.requested_by != user.user_id or req.status not in ("DRAFT", "PROPOSED"):
        raise err(409, "NOT_EDITABLE", "작성자의 미승인 요청만 취소할 수 있습니다")
    req.status = "CANCELLED"
    db.commit()
    return mc.to_dict(db, req)


@router.post("/{rid}/approve")
def approve(rid: str, request: Request, body: ReviewIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    req = _get(db, admin, rid)
    if req.status != "PROPOSED":
        raise err(409, "NOT_PENDING", "승인 대기(PROPOSED) 요청만 승인할 수 있습니다")
    errs = mc.validate(db, req, allowed_customer_ids(db, admin))
    if errs:
        raise err(422, "INVALID", " · ".join(errs))
    try:
        mc.apply(db, req, admin, body.note)
    except mc.Stale as e:
        db.rollback()
        raise err(409, "STALE", str(e))
    _record_setup(db, req, body.setup, request)
    db.commit()
    return mc.to_dict(db, req)


@router.post("/{rid}/reject")
def reject(rid: str, body: ReviewIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    req = _get(db, admin, rid)
    if req.status != "PROPOSED":
        raise err(409, "NOT_PENDING", "승인 대기(PROPOSED) 요청만 반려할 수 있습니다")
    req.status, req.reviewed_by, req.reviewed_at, req.review_note = "REJECTED", admin.user_id, datetime.now(timezone.utc), body.note
    audit(db, org_id=admin.org_id, actor_id=admin.user_id, action="master_change.reject", target_type="master_change", target_id=req.request_id)
    db.commit()
    return mc.to_dict(db, req)


@router.post("/{rid}/apply-now")
def apply_now(rid: str, request: Request, body: ReviewIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """관리자 직접 편집: 작성 중(DRAFT) 요청을 제출·승인 없이 바로 정본에 반영(이전 값·감사 기록은 동일하게 남음)."""
    req = _get(db, admin, rid)
    if req.status not in ("DRAFT", "PROPOSED"):
        raise err(409, "NOT_PENDING", "작성 중·승인 대기 요청만 바로 반영할 수 있습니다")
    mc.refresh_old(db, req)
    errs = mc.validate(db, req, allowed_customer_ids(db, admin))
    if errs:
        raise err(422, "INVALID", " · ".join(errs))
    req.status = "PROPOSED"
    try:
        mc.apply(db, req, admin, body.note or "관리자 직접 편집")
    except mc.Stale as e:
        db.rollback()
        raise err(409, "STALE", str(e))
    _record_setup(db, req, body.setup, request)
    db.commit()
    return mc.to_dict(db, req)
