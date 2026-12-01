"""AR-01 API: 자산 대장 ↔ DB 장비 대조(미리보기, 읽기 전용)·선택 반영(관리자 전용)."""
from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import asset_reconcile as ar
from ..audit import audit
from ..db import get_db
from ..models import User
from ..security import require_admin
from .common import err

router = APIRouter(tags=["asset-reconcile"])
MAX_BYTES = 20 * 1024 * 1024


@router.post("/api/admin/asset-reconcile/preview")
async def preview(file: UploadFile = File(...), user: User = Depends(require_admin), db: Session = Depends(get_db)):
    data = await file.read()
    if not data or len(data) > MAX_BYTES:
        raise err(422, "INVALID", "엑셀 파일(최대 20MB)을 올려 주세요")
    try:
        ledger = ar.parse_ledger(data)
    except Exception as e:
        raise err(422, "INVALID_LEDGER", f"자산 대장 형식을 읽지 못했습니다: {str(e)[:200]}")
    token = ar.save_upload(data)
    rep = ar.reconcile(db, user, ledger)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="asset_reconcile.preview", target_type="ledger", target_id=token,
          detail={"rows": rep["rows"], "summary": {k: v["count"] for k, v in rep["summary"].items()}, "db_only": rep["db_only"]["count"]})
    db.commit()
    return {"token": token, "filename": file.filename, **rep}


class ApplyIn(BaseModel):
    token: str = Field(pattern=r"^[0-9a-f]{32}$")
    keys: list[str] = Field(min_length=1, max_length=3000)


@router.post("/api/admin/asset-reconcile/apply")
def apply(body: ApplyIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    if any(not __import__("re").fullmatch(r"\d+:(move|model|acq|new)", k) for k in body.keys):
        raise err(422, "INVALID", "잘못된 조치 키")
    try:
        out = ar.apply(db, user, body.token, body.keys)
    except ValueError as e:
        raise err(422, "INVALID", str(e))
    db.commit()
    return out


class PartnerIn(BaseModel):
    name: str = Field(min_length=3, max_length=200)
    locations: list[str] = Field(default_factory=list, max_length=50)


class PartnersIn(BaseModel):
    partners: list[PartnerIn] = Field(min_length=1, max_length=300)


@router.post("/api/admin/asset-reconcile/partners")
def register_partners(body: PartnersIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    """관리자가 고른 협력업체를 '협력업체(병원명)' 거래처로 등록(병원명 비움 가능). 등록 후 다시 대조하면 해당 장비가 신규 등록 후보가 된다."""
    out = ar.register_partners(db, user, [p.model_dump() for p in body.partners])
    db.commit()
    return {"results": out, "created": sum(r["status"] == "CREATED" for r in out)}


class HoldIn(BaseModel):
    token: str = Field(pattern=r"^[0-9a-f]{32}$")


@router.post("/api/admin/asset-reconcile/hold")
def hold(body: HoldIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    """DB 에 바로 넣지 못한 대장 행을 보류함에 저장(같은 행 중복 저장 없음)."""
    try:
        out = ar.hold_rows(db, user, body.token)
    except ValueError as e:
        raise err(422, "INVALID", str(e))
    db.commit()
    return out


@router.get("/api/asset-holdings")
def list_holdings(q: str = "", status: str = "HOLD", limit: int = 100, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    from ..harness.work_tools import holding_query
    rows, total = holding_query(db, user.org_id, q, status, min(max(limit, 1), 500))
    return {"total": total, "items": rows}


@router.post("/api/admin/asset-reconcile/refresh")
def refresh(body: HoldIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    """같은 대장으로 다시 대조(협력업체·거래처 등록 후 결과 갱신용)."""
    try:
        rep = ar.reconcile(db, user, ar.parse_ledger(ar.load_upload(body.token)))
    except ValueError as e:
        raise err(422, "INVALID", str(e))
    return {"token": body.token, "filename": "(같은 대장 다시 대조)", **rep}
