import uuid

from sqlalchemy.orm import Session

from .models import AuditLog


def new_trace() -> str:
    return uuid.uuid4().hex


def audit(db: Session, *, org_id, actor_id, action: str, target_type: str | None = None, target_id=None, status: str = "OK",
          trace_id: str | None = None, detail: dict | None = None) -> None:
    db.add(AuditLog(org_id=org_id, actor_id=actor_id, action=action, target_type=target_type,
                    target_id=str(target_id) if target_id else None, status=status, trace_id=trace_id, detail=detail))
