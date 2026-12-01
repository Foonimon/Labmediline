"""운영 변경 요청(조회 토큰) — 개발 세션이 거래처·장비 정정/추가를 '승인 대기' 요청으로만 올린다.

- 인증: 읽기 전용 조회와 같은 X-Ops-Token. 요청자는 OPS_AGENT_EMAIL 사용자(활성 계정)로 기록, source='OPS'.
- 실행 없음: 만들어진 요청은 PROPOSED 상태로 멈춘다. 반영은 관리자가 기존 '정보 변경 요청' 화면에서 승인해야만 일어난다
  (기존 검증·최신값 충돌(stale) 보호·감사 그대로). CREATE 도 직접 등록하지 않고 승인 대기.
- 대상 찾기: 이름/S/N 으로 최소 정보(id·이름·지역 / id·S/N·모델·설치처)만 조회.
"""
import uuid

from fastapi import APIRouter, Header
from pydantic import BaseModel
from sqlalchemy import or_, select

from .. import master_changes as mc
from ..audit import audit
from ..config import get_settings
from ..db import SessionLocal
from ..models import Customer, Device, MasterChangeRequest, User
from ..security import allowed_customer_ids
from .common import err, parse_uuid
from .ops_readonly import _auth

router = APIRouter(prefix="/api/ops/changes", tags=["ops-changes"])


class OpsChangeIn(BaseModel):
    kind: str = "UPDATE"
    target_type: str
    target_id: str | None = None
    changes: dict[str, str | None]
    reason: str


def _agent(db) -> User:
    email = (get_settings().ops_agent_email or "").strip().lower()
    u = db.scalar(select(User).where(User.email == email)) if email else None
    if not u or not u.active:
        raise err(503, "OPS_AGENT_NOT_SET", "OPS_AGENT_EMAIL 에 활성 계정이 지정되지 않았습니다")
    return u


@router.get("/lookup")
def lookup(type: str, q: str, x_ops_token: str | None = Header(None)):
    _auth(x_ops_token)
    q = q.strip()
    if len(q) < 2:
        raise err(422, "QUERY_TOO_SHORT", "2자 이상")
    with SessionLocal() as db:
        org = _agent(db).org_id
        if type == "customer":
            rows = db.scalars(select(Customer).where(Customer.org_id == org, Customer.canonical_name.ilike(f"%{q}%")).limit(20))
            return {"items": [{"customer_id": str(c.customer_id), "name": c.canonical_name, "region": c.region, "active": c.active} for c in rows]}
        if type == "device":
            rows = db.execute(select(Device, Customer).join(Customer, Customer.customer_id == Device.customer_id, isouter=True)
                              .where(Device.org_id == org, or_(Device.serial_no.ilike(f"%{q}%"), Device.model.ilike(f"%{q}%"))).limit(20))
            return {"items": [{"device_id": str(d.device_id), "serial_no": d.serial_no, "model": d.model, "status": d.status,
                               "customer": c.canonical_name if c else None} for d, c in rows]}
    raise err(422, "INVALID", "type 은 customer·device")


@router.post("")
def propose(body: OpsChangeIn, x_ops_token: str | None = Header(None)):
    _auth(x_ops_token)
    if body.kind not in ("UPDATE", "CREATE") or body.target_type not in mc.FIELDS:
        raise err(422, "INVALID", "kind=UPDATE|CREATE, target_type=CUSTOMER|DEVICE")
    if not body.reason.strip():
        raise err(422, "REASON_REQUIRED", "변경 사유 필수")
    with SessionLocal() as db:
        agent = _agent(db)
        ch = {}
        for f, nv in body.changes.items():
            if f not in mc.FIELDS[body.target_type]:
                raise err(422, "INVALID", f"허용되지 않은 항목: {f}")
            ch[f] = {"new": (nv.strip() if isinstance(nv, str) else nv) or None}
        req = MasterChangeRequest(org_id=agent.org_id, kind=body.kind, target_type=body.target_type,
                                  target_id=parse_uuid(body.target_id) if body.kind == "UPDATE" and body.target_id else None,
                                  changes=ch, reason=body.reason[:1000], source="OPS", parser="ops-token", requested_by=agent.user_id,
                                  status="DRAFT")
        db.add(req)
        mc.refresh_old(db, req)
        errs = mc.validate(db, req, allowed_customer_ids(db, agent))
        if errs:
            db.rollback()
            raise err(422, "INVALID", " · ".join(errs))
        req.status = "PROPOSED"          # 승인 대기에서 멈춤 — 반영은 관리자 승인 시에만
        db.flush()
        sus = mc.duplicate_suspects(db, req) if body.kind == "CREATE" else []
        audit(db, org_id=agent.org_id, actor_id=agent.user_id, action="master_change.ops_propose", target_type="master_change",
              target_id=req.request_id, detail={"code": req.request_code, "changes": req.changes, "source": "OPS"})
        db.commit()
        return mc.to_dict(db, req) | {"duplicate_suspects": sus, "next": "관리자 화면 '정보 변경 요청'에서 승인해야 반영됩니다"}


@router.get("/{rid}")
def status(rid: str, x_ops_token: str | None = Header(None)):
    _auth(x_ops_token)
    with SessionLocal() as db:
        agent = _agent(db)
        req = db.get(MasterChangeRequest, parse_uuid(rid))
        if not req or req.org_id != agent.org_id or req.source != "OPS":
            raise err(404, "NOT_FOUND", "요청 없음")
        return mc.to_dict(db, req)
