"""Hermes 자율 데이터 정정 도구 (OD-02/04, P2) — 기본 꺼짐.

- 허용 작업은 아래 목록뿐(제한된 관리 도구). 스키마·영구 삭제·코드/배포·계정/권한/보안/과금·외부 전송은 도구 자체가 없다(OD-04 사전 승인 대상 → propose_task).
- 실행 조건(OD-09 게이트, 매 호출 확인): HERMES_AUTONOMOUS_WRITES_ENABLED 켜짐 + 비상 중지 아님 + 최근 30시간 안 논리 백업 성공 + 최근 8일 안 분리 복원 시험 성공.
- 모든 변경은 변경 ID·변경 전후 값·사유를 audit_logs(hermes.change)에 남기고, rollback_change 로 되돌린다
  (현재 값이 변경 후 값과 같을 때만 — 그 사이 사람이 바꿨으면 되돌리지 않음). 되돌림도 감사(hermes.rollback).
"""
import uuid
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select

from .audit import audit
from .config import get_settings
from .ingest.extract import norm_key
from .models import AuditLog, Customer, CustomerAlias, Document, Page, User


class GateClosed(PermissionError):
    pass


def gate(db, org) -> list[str]:
    """닫힌 이유 목록(빈 목록 = 열림)."""
    from .backup import summary
    from .hermes_bridge import killed
    why = []
    if not get_settings().hermes_autonomous_writes_enabled:
        why.append("WRITES_DISABLED")
    if killed(db, org):
        why.append("HERMES_KILLED")
    bk = summary(db)
    now = datetime.now(timezone.utc)
    if not bk or not bk.get("ok") or now - datetime.fromisoformat(bk["last_at"]) > timedelta(hours=30):
        why.append("BACKUP_NOT_VERIFIED_30H")
    lr = (bk or {}).get("last_restore")
    if not lr or not lr.get("ok") or now - datetime.fromisoformat(lr["at"]) > timedelta(days=8):
        why.append("RESTORE_NOT_VERIFIED_8D")
    return why


class RetryDocIn(BaseModel):
    doc_no: int = Field(ge=1)
    reason: str = Field(min_length=5, max_length=500)


class AliasIn(BaseModel):
    customer_id: uuid.UUID
    alias: str = Field(min_length=2, max_length=200)
    reason: str = Field(min_length=5, max_length=500)


class RollbackIn(BaseModel):
    change_id: uuid.UUID
    reason: str = Field(min_length=5, max_length=500)


def _record(db, agent, tool, target_type, target_id, before, after, reason) -> str:
    cid = uuid.uuid4()
    audit(db, org_id=agent.org_id, actor_id=agent.user_id, action="hermes.change", target_type="hermes_change", target_id=cid,
          detail={"tool": tool, "target_type": target_type, "target_id": str(target_id), "before": before, "after": after, "reason": reason})
    db.flush()   # 같은 트랜잭션의 되돌리기가 변경 기록을 찾을 수 있게(autoflush 꺼짐)
    return str(cid)


def retry_failed_document(db, agent: User, a: RetryDocIn) -> dict:
    d = db.scalar(select(Document).where(Document.org_id == agent.org_id, Document.doc_no == a.doc_no).with_for_update())
    if not d or d.status != "FAILED":
        raise ValueError("FAILED 상태 문서만 재처리 대기로 돌릴 수 있습니다")
    before = {"status": d.status, "attempts": d.attempts, "last_error": d.last_error}
    d.status, d.attempts, d.last_error, d.locked_by, d.lease_until = "QUEUED", 0, None, None, None
    for p in db.scalars(select(Page).where(Page.document_id == d.document_id, Page.status == "FAILED")):
        p.status, p.error = "PENDING", None
    return {"change_id": _record(db, agent, "retry_failed_document", "document", d.document_id, before, {"status": "QUEUED"}, a.reason), "doc_no": d.doc_no}


def add_customer_alias(db, agent: User, a: AliasIn) -> dict:
    c = db.get(Customer, a.customer_id)
    if not c or c.org_id != agent.org_id:
        raise ValueError("거래처 없음")
    n = norm_key(a.alias)
    if db.scalar(select(CustomerAlias).where(CustomerAlias.org_id == agent.org_id, CustomerAlias.normalized == n)):
        raise ValueError("같은 별칭이 이미 있습니다(다른 거래처 포함) — 사람 확인 필요")
    al = CustomerAlias(org_id=agent.org_id, customer_id=c.customer_id, alias=a.alias.strip(), normalized=n)
    db.add(al)
    db.flush()
    return {"change_id": _record(db, agent, "add_customer_alias", "customer_alias", al.alias_id, None, {"customer_id": str(c.customer_id), "alias": al.alias}, a.reason)}


def rollback_change(db, agent: User, a: RollbackIn) -> dict:
    ch = db.scalar(select(AuditLog).where(AuditLog.org_id == agent.org_id, AuditLog.action == "hermes.change", AuditLog.target_id == str(a.change_id)))
    if not ch:
        raise ValueError("변경 기록 없음")
    if db.scalar(select(AuditLog).where(AuditLog.action == "hermes.rollback", AuditLog.target_id == str(a.change_id))):
        raise ValueError("이미 되돌린 변경입니다")
    d = ch.detail
    if d["tool"] == "retry_failed_document":
        doc = db.get(Document, uuid.UUID(d["target_id"]), with_for_update=True)
        if doc.status != "QUEUED":
            raise ValueError(f"이미 처리가 진행되어 되돌릴 수 없습니다(현재 {doc.status}) — 사람 확인")
        doc.status, doc.attempts, doc.last_error = d["before"]["status"], d["before"]["attempts"], d["before"]["last_error"]
    elif d["tool"] == "add_customer_alias":
        al = db.get(CustomerAlias, uuid.UUID(d["target_id"]))
        if al is None or al.alias != d["after"]["alias"] or str(al.customer_id) != d["after"]["customer_id"]:
            raise ValueError("별칭이 그사이 바뀌었거나 없습니다 — 사람 확인")
        db.delete(al)   # Hermes 가 만든 별칭 행만 되돌림(원본·정본 데이터 아님)
    else:
        raise ValueError("되돌릴 수 없는 변경 유형")
    audit(db, org_id=agent.org_id, actor_id=agent.user_id, action="hermes.rollback", target_type="hermes_change", target_id=a.change_id,
          detail={"tool": d["tool"], "restored": d["before"], "reason": a.reason})
    return {"rolled_back": str(a.change_id)}


TOOLS = {
    "retry_failed_document": (RetryDocIn, "처리 실패(FAILED) 문서를 재처리 대기로 되돌림(원본 파일 불변)", retry_failed_document),
    "add_customer_alias": (AliasIn, "거래처 별칭 추가(중복 별칭이면 거부)", add_customer_alias),
    "rollback_change": (RollbackIn, "Hermes 변경 되돌리기(변경 후 상태 그대로일 때만)", rollback_change),
}


def describe() -> dict:
    return {"tools": [{"name": n, "description": d, "input_schema": m.model_json_schema()} for n, (m, d, _f) in TOOLS.items()],
            "gate": "HERMES_AUTONOMOUS_WRITES_ENABLED + 비상 중지 아님 + 백업 30시간·복원 시험 8일 이내 성공. 그 밖의 변경은 propose_task"}


def call(db, agent: User, name: str, arguments: dict) -> dict:
    if name not in TOOLS:
        raise ValueError(f"unknown change tool: {name}")
    closed = gate(db, agent.org_id)
    if closed and name != "rollback_change" or (closed and "HERMES_KILLED" in closed):
        raise GateClosed(",".join(closed))   # 되돌리기는 쓰기 꺼짐·백업 조건과 무관하게 허용(비상 중지 시만 차단)
    model, _d, fn = TOOLS[name]
    try:
        a = model.model_validate(arguments or {})
    except ValidationError as e:
        raise ValueError(str(e)[:300])
    return fn(db, agent, a)


def recent_changes(db, org, limit=20) -> list[dict]:
    rows = db.scalars(select(AuditLog).where(AuditLog.org_id == org, AuditLog.action.in_(("hermes.change", "hermes.rollback")))
                      .order_by(AuditLog.created_at.desc()).limit(limit))
    return [{"action": r.action, "change_id": r.target_id, "tool": (r.detail or {}).get("tool"), "target_type": (r.detail or {}).get("target_type"),
             "reason": (r.detail or {}).get("reason"), "at": r.created_at.isoformat()} for r in rows]
