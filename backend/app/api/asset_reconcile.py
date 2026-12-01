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
