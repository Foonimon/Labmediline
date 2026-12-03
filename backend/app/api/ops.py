"""운영 자료 일괄 적재(관리자) — Railway 등 원격 배포에서 브라우저로 Master·매출명세 Excel 을 올려 운영 DB 를 채운다."""
from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel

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
async def load(master: UploadFile = File(...), sales: UploadFile | None = File(None), force_all: bool = Form(False), user: User = Depends(require_admin), db=Depends(get_db)):
    m = await _read(master, "Master")
    s = await _read(sales, "매출명세")
    if not ops_bootstrap.start_background(user.user_id, master.filename, m, sales.filename if sales else None, s, force_all=force_all):
        raise err(409, "RUNNING", "이미 적재가 진행 중입니다")
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="ops.load.start", detail={"master": master.filename, "sales": sales.filename if sales else None, "force_all": force_all})
    db.commit()
    return ops_bootstrap.STATE


@router.get("/load")
def status(user: User = Depends(require_admin)):
    st = dict(ops_bootstrap.STATE)
    st.pop("trace", None)
    return st


class RejectIn(BaseModel):
    document_id: str | None = None
    reason: str = ""
    confirm: str = ""


@router.post("/reject-pending")
def reject_pending(body: RejectIn, user: User = Depends(require_admin), db=Depends(get_db)):
    """미승인 후보(검증 통과·보완 필요·실패) 일괄 반려. 승인된 정본과 원본 파일은 그대로. 전체 반려는 확인 문구 필요."""
    if not body.document_id and body.confirm != "전체 반려":
        raise err(422, "CONFIRM", "전체 반려는 확인 문구 '전체 반려' 가 필요합니다")
    if ops_bootstrap.STATE.get("status") == "RUNNING":
        raise err(409, "RUNNING", "적재가 진행 중입니다")
    res = ops_bootstrap.reject_pending(db, user, body.document_id, body.reason)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="ops.reject_pending", detail={"document_id": body.document_id, **res})
    db.commit()
    return res


class BackupRunIn(BaseModel):
    restore: bool = True


@router.get("/backup/status")
def backup_status(admin: User = Depends(require_admin)):
    """최근 논리 백업·복원 시험 구조화 요약(덤프 내용 없음)."""
    from .. import backup
    from ..db import SessionLocal
    with SessionLocal() as db:
        return {"available": backup.available(), "summary": backup.summary(db)}


@router.post("/backup/run", status_code=202)
def backup_run(body: BackupRunIn, admin: User = Depends(require_admin)):
    """관리자 수동 실행(중요 변경 전 전체 복원 시험). 백그라운드로 돌고 결과는 /backup/status."""
    import threading

    from .. import backup
    if not backup.available():
        raise err(409, "UNAVAILABLE", "PostgreSQL 18 백업 도구가 없는 환경입니다")
    threading.Thread(target=backup.run, kwargs={"restore": body.restore, "actor_id": admin.user_id, "reason": "manual"}, daemon=True).start()
    return {"started": True, "restore": body.restore}
