"""Owner 2026-12-08: 서비스리포트 관리자·팀장 수정 + 직원 직접 등록 SR 사내 DB 연결(동기화).

- PUT /api/reports/{id}: 관리자 또는 실무 팀장. 기대 개정 번호(expected_revision)가 다르면 409(동시 수정 방지).
  바뀐 값의 전후를 감사에 남기고 개정 번호 +1, CBR 파생 사례 재생성, 공용 기억 새 버전(이전 버전 보존).
  원본 문서·후보·이전 감사 이력은 바꾸지 않는다. QC/Cal 값은 자동으로 바꾸지 않는다(개정 표시만).
- POST /api/reports/direct/sync: 관리자. 이미 등록된 직원 직접 등록 SR 을 CBR·공용 기억에 연결(재실행해도 중복 없음).
"""
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import get_db
from ..models import Customer, MemoryVersion, RecordRegistration, ServiceReport, User
from ..security import allowed_customer_ids, current_user, require_admin
from .common import err, parse_uuid

router = APIRouter(tags=["report-edit"])
EDITABLE = ("occurred_at", "technician", "symptom", "suspected_cause", "confirmed_cause", "action", "outcome", "follow_up")


class ReportEditIn(BaseModel):
    expected_revision: int
    occurred_at: date | None = None
    technician: str | None = Field(default=None, max_length=200)
    symptom: str | None = Field(default=None, max_length=4000)
    suspected_cause: str | None = Field(default=None, max_length=4000)
    confirmed_cause: str | None = Field(default=None, max_length=4000)
    action: str | None = Field(default=None, max_length=4000)
    outcome: str | None = Field(default=None, max_length=4000)
    follow_up: str | None = Field(default=None, max_length=4000)
    customer_id: str | None = None
    device_id: str | None = None   # "" = 장비 연결 해제
    reason: str = Field(min_length=2, max_length=500)


def _editor(db, user) -> bool:
    """Owner 2026-12-11: 모든 직원이 서비스리포트를 직접 수정(동시 수정 차단·변경 전후 감사는 그대로)."""
    return bool(user.active)


@router.put("/api/reports/{report_id}")
def edit_report(report_id: str, body: ReportEditIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not _editor(db, user):
        raise err(403, "FORBIDDEN", "비활성 계정은 수정할 수 없습니다")
    r = db.get(ServiceReport, parse_uuid(report_id), with_for_update=True, populate_existing=True)
    if not r or r.org_id != user.org_id or r.customer_id not in allowed_customer_ids(db, user):
        raise err(404, "NOT_FOUND", "리포트 없음")
    if r.revision != body.expected_revision:
        raise err(409, "STALE", f"다른 사람이 먼저 수정했습니다(현재 개정 {r.revision}). 새로 고친 뒤 다시 수정하세요.")
    sent = body.model_dump(exclude_unset=True)
    changed = {}
    for f in EDITABLE:
        if f not in sent:
            continue
        new = sent[f]
        if isinstance(new, str):
            from ..ingest.extract import norm_text
            new = norm_text(new)   # 줄 나눔 유지, 줄 안 공백만 정리(Owner 2026-12-08)
        if f == "occurred_at" and new is None:
            raise err(422, "DATE_REQUIRED", "방문일은 비울 수 없습니다")
        old = getattr(r, f)
        if (old.isoformat() if hasattr(old, "isoformat") else old) != (new.isoformat() if hasattr(new, "isoformat") else new):
            changed[f] = {"before": old.isoformat() if hasattr(old, "isoformat") else old,
                          "after": new.isoformat() if hasattr(new, "isoformat") else new}
            setattr(r, f, new)
    old_device = r.device_id
    if "customer_id" in sent or "device_id" in sent:
        from ..models import Device
        cid = parse_uuid(sent["customer_id"]) if sent.get("customer_id") else r.customer_id
        if cid not in allowed_customer_ids(db, user):
            raise err(404, "NOT_FOUND", "거래처 없음")
        did = r.device_id if "device_id" not in sent else (parse_uuid(sent["device_id"]) if sent["device_id"] else None)
        if "customer_id" in sent and "device_id" not in sent and cid != r.customer_id:
            did = None   # 거래처를 바꾸면 이전 거래처 장비 연결은 끊는다
        if did is not None:
            d = db.get(Device, did)
            if not d or d.org_id != user.org_id or d.customer_id != cid:
                raise err(422, "DEVICE_MISMATCH", "선택한 장비가 그 거래처 장비가 아닙니다")
        for f, new in (("customer_id", cid), ("device_id", did)):
            if getattr(r, f) != new:
                changed[f] = {"before": str(getattr(r, f)) if getattr(r, f) else None, "after": str(new) if new else None}
                setattr(r, f, new)
    if not changed:
        from .records import report_detail
        return report_detail(report_id, user, db)
    r.revision += 1
    from .. import post_review as _pr
    _pr.on_report_edit(db, r, user.user_id, r.revision - 1)   # 지시서 §5: 수정되면 최신 개정 재검수 대기
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="report.edit", target_type="service_report", target_id=r.report_id,
          detail={"revision": r.revision, "changed": changed, "reason": body.reason, "qc_cal_rows": "not_resynced"})
    from .. import cbr
    for dev in {r.device_id, old_device} - {None}:
        cbr.rebuild_device(db, dev)
    cust = db.get(Customer, r.customer_id)
    last = db.scalar(select(func.max(MemoryVersion.version)).where(MemoryVersion.subject_type == "SERVICE_REPORT",
                                                                   MemoryVersion.subject_id == r.report_id)) or 0
    db.add(MemoryVersion(org_id=r.org_id, subject_type="SERVICE_REPORT", subject_id=r.report_id, version=last + 1, approved_by=user.user_id,
                         summary=f"{cust.canonical_name} {r.occurred_at.isoformat()} 증상:{r.symptom or '-'} 조치:{r.action or '-'} "
                                 f"결과:{r.outcome or '-'} (수정 개정 {r.revision})"))
    db.commit()
    from .records import report_detail
    return report_detail(report_id, user, db)


@router.post("/api/reports/direct/sync")
def sync_direct_reports(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """이미 등록된 직원 직접 등록 SR 을 CBR·공용 기억에 연결(Owner 2026-12-08 '현재 검수 대기 SR 사내 DB 등록'). 멱등."""
    from ..direct_records import promote_report
    rows = db.scalars(select(ServiceReport).join(RecordRegistration, RecordRegistration.report_id == ServiceReport.report_id)
                      .where(ServiceReport.org_id == admin.org_id)).all()
    for r in rows:
        promote_report(db, r, admin)
    audit(db, org_id=admin.org_id, actor_id=admin.user_id, action="report.direct_sync", target_type="org", target_id=admin.org_id,
          detail={"reports": len(rows)})
    db.commit()
    return {"reports": len(rows), "devices": len({r.device_id for r in rows if r.device_id})}
