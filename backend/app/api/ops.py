"""운영 자료 일괄 적재(관리자) — Railway 등 원격 배포에서 브라우저로 Master·매출명세 Excel 을 올려 운영 DB 를 채운다."""
from fastapi import APIRouter, Depends, File, UploadFile

from .. import ops_bootstrap
from ..audit import audit
from ..db import get_db
from ..models import User
from ..security import require_admin
from .common import err

router = APIRouter(prefix="/api/ops", tags=["ops"])
MAX = 50 * 1024 * 1024


async def _read(f: UploadFile | None, what: str) -> bytes | None:
    if f is None:
        return None
    data = await f.read()
    if len(data) > MAX:
        raise err(413, "TOO_LARGE", f"{what} 파일이 50MB 를 넘습니다")
    if not (f.filename or "").lower().endswith((".xlsx", ".xls")):
        raise err(422, "FORMAT", f"{what} 파일은 Excel(.xlsx) 이어야 합니다")
    return data


@router.post("/load", status_code=202)
async def load(master: UploadFile = File(...), sales: UploadFile | None = File(None), user: User = Depends(require_admin), db=Depends(get_db)):
    m = await _read(master, "Master")
    s = await _read(sales, "매출명세")
    if not ops_bootstrap.start_background(user.user_id, master.filename, m, sales.filename if sales else None, s):
        raise err(409, "RUNNING", "이미 적재가 진행 중입니다")
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="ops.load.start", detail={"master": master.filename, "sales": sales.filename if sales else None})
    db.commit()
    return ops_bootstrap.STATE


@router.get("/load")
def status(user: User = Depends(require_admin)):
    st = dict(ops_bootstrap.STATE)
    st.pop("trace", None)
    return st
