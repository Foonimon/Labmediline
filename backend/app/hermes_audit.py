"""Hermes 변경 목록·되돌리기(Owner 2026-12-15 D4 "변경 목록 화면 + 되돌리기").

- Hermes 가 owner_action·site_api 로 실행하는 동안 남는 감사 기록에는 detail.via='hermes' 가 붙는다(audit.HERMES_VIA).
  이 화면은 그 기록을 한 곳에 모은다(누가=Hermes, 언제, 무엇을, 어느 지시·자동 점검에서).
- 되돌리기: 이전 값이 기록에 남는 것만 지원 — 서비스리포트 수정(report.edit: 필드별 before/after). 그 뒤 다른 사람이 또 고쳤으면
  (개정 번호가 다르면) 덮어쓰지 않고 거부한다. 되돌리기 자체도 새 개정·감사 기록으로 남는다(이력 삭제 없음).
- 그 밖의 변경(승인·강제 승인·분리·거래처 등록 등)은 목록에 '되돌리기 미지원 — 화면에서 직접 또는 Hermes 에게 지시'로 표시.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from .audit import audit
from .models import AuditLog, ServiceReport, User

UNDOABLE = {"report.edit"}
LABEL = {"report.edit": "서비스리포트 수정", "candidate.approve": "후보 승인", "candidate.force_approve": "강제 승인", "candidate.revise": "후보 값 정정",
         "master_change.apply": "거래처·장비 정보 변경", "report.split": "리포트 분리", "hermes.post_review": "사후 검수"}


class UndoError(ValueError):
    pass


def _undone_ids(db, org_id) -> set:
    return {str(x) for x in db.scalars(select(AuditLog.target_id).where(AuditLog.org_id == org_id, AuditLog.action == "hermes.change_undo"))}


def changes(db, org_id, days: int = 14, limit: int = 200) -> list[dict]:
    since = datetime.now(timezone.utc) - timedelta(days=max(1, min(days, 90)))
    rows = list(db.scalars(select(AuditLog).where(AuditLog.org_id == org_id, AuditLog.created_at >= since,
                                                  AuditLog.detail["via"].astext == "hermes", AuditLog.action != "hermes.owner_action")
                           .order_by(AuditLog.audit_id.desc()).limit(limit)))
    undone = _undone_ids(db, org_id)
    out = []
    for a in rows:
        d = a.detail or {}
        item = {"audit_id": a.audit_id, "at": a.created_at.isoformat(), "action": a.action, "label": LABEL.get(a.action, a.action),
                "target_type": a.target_type, "target_id": a.target_id, "status": a.status, "through": d.get("through"),
                "hermes_job": d.get("hermes_job"), "undone": str(a.audit_id) in undone}
        if a.action == "report.edit":
            item["changed"] = d.get("changed") or {}
            item["reason"] = d.get("reason")
            r = db.get(ServiceReport, __import__("uuid").UUID(a.target_id)) if a.target_id else None
            item["report_code"] = f"SR-{r.report_no:04d}" if r else None
            ok = bool(r and r.revision == d.get("revision") and not item["undone"])
            item["undo"] = {"available": ok, "reason": None if ok else ("이미 되돌림" if item["undone"] else
                                                                        "그 뒤 다른 수정이 있어 자동으로 되돌리지 않음(리포트 화면에서 직접)" if r else "리포트 없음")}
        else:
            item["undo"] = {"available": False, "reason": "되돌리기 미지원 — 화면에서 직접 또는 Hermes 에게 지시"}
        out.append(item)
    return out


def undo(db, admin: User, audit_id: int) -> dict:
    a = db.get(AuditLog, audit_id)
    if not a or a.org_id != admin.org_id or (a.detail or {}).get("via") != "hermes":
        raise UndoError("Hermes 변경 기록을 찾을 수 없습니다")
    if a.action not in UNDOABLE:
        raise UndoError("이 변경은 자동 되돌리기를 지원하지 않습니다")
    if str(a.audit_id) in _undone_ids(db, admin.org_id):
        raise UndoError("이미 되돌렸습니다")
    d = a.detail or {}
    import uuid as _uuid
    from .api.report_edit import ReportEditIn, edit_report
    r = db.get(ServiceReport, _uuid.UUID(a.target_id))
    if not r or r.revision != d.get("revision"):
        raise UndoError("그 뒤 다른 수정이 있어 자동으로 되돌리지 않습니다(리포트 화면에서 직접 고쳐 주세요)")
    before = {f: v.get("before") for f, v in (d.get("changed") or {}).items()}
    if "device_id" in before and before["device_id"] is None:
        before["device_id"] = ""
    body = ReportEditIn(expected_revision=r.revision, reason=f"Hermes 변경 되돌리기(감사 #{a.audit_id})"[:500],
                        **{k: v for k, v in before.items() if k in ReportEditIn.model_fields})
    edit_report(str(r.report_id), body, admin, db)   # 같은 화면 경로: 권한·검증·개정·감사 그대로(안에서 commit)
    audit(db, org_id=admin.org_id, actor_id=admin.user_id, action="hermes.change_undo", target_type="audit_log", target_id=a.audit_id,
          detail={"original_action": a.action, "report_id": a.target_id, "restored": sorted(before)})
    db.commit()
    return {"undone": True, "audit_id": a.audit_id, "restored_fields": sorted(before)}
