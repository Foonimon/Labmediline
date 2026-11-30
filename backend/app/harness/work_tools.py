"""AI 업무 쓰기 도구(A33 §3.1·§12, Owner 2026-11-29): AI 는 '초안/제안'만 만들고 실제 반영은 사람이 확인한다.

- draft_master_change: 장비·거래처 정보 정정, 장비 교체(기존 상태 변경 + 신규 장비 추가 2건), 신규 장비 추가를
  기존 '정보 정정 요청'(MasterChangeRequest) DRAFT 로 만든다. 정본(Master)은 바뀌지 않는다.
  채팅 카드에서 직원이 확인·제출하고 관리자 승인(또는 관리자 '바로 반영') 시에만 반영된다(이전 값 보존).
- propose_record_registration: 세션 첨부에서 추출된 QC·Cal·서비스리포트 후보의 직접 등록 가능 여부를 확인한다.
  실제 DB 저장은 채팅의 'DB 직접 등록' 버튼(A32 /api/direct-records, 서버 재검증)에서만 일어난다.
"""
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from .. import master_changes as mc
from ..models import Customer, Device, MasterChangeRequest, RecordCandidate

PARSER = "ai-planner-draft-1.0"


class DraftMasterChangeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["UPDATE_DEVICE", "UPDATE_CUSTOMER", "REPLACE_DEVICE", "CREATE_DEVICE"]
    device_id: uuid.UUID | None = None
    customer_id: uuid.UUID | None = None
    changes: dict[str, str | None] = {}
    new_model: str | None = None
    new_serial_no: str | None = None
    reason: str

    @model_validator(mode="after")
    def contract(self):
        # 길이 제한은 스키마가 아니라 여기서 검사(모델에 보내는 도구 정의 크기 절감)
        if len(self.changes) > 12 or not (2 <= len(self.reason.strip()) <= 1000):
            raise ValueError("ARGS_TOO_LONG_OR_EMPTY")
        if any(len(x or "") > 100 for x in (self.new_model, self.new_serial_no)):
            raise ValueError("VALUE_TOO_LONG")
        op = self.operation
        if op in ("UPDATE_DEVICE", "REPLACE_DEVICE") and not self.device_id:
            raise ValueError("DEVICE_ID_REQUIRED")
        if op == "UPDATE_CUSTOMER" and (not self.customer_id or self.device_id):
            raise ValueError("CUSTOMER_ID_REQUIRED")
        if op == "CREATE_DEVICE" and (not self.customer_id or self.device_id):
            raise ValueError("CUSTOMER_ID_REQUIRED")
        if op in ("UPDATE_DEVICE", "UPDATE_CUSTOMER") and not self.changes:
            raise ValueError("CHANGES_REQUIRED")
        if op == "REPLACE_DEVICE" and (not self.new_model or self.changes):
            raise ValueError("NEW_MODEL_REQUIRED")
        if op == "CREATE_DEVICE" and not self.new_model:
            raise ValueError("NEW_MODEL_REQUIRED")
        return self


def _code(r):
    return f"MC-{r.request_code:06d}"


def _summary(db, r):
    return {"request_id": str(r.request_id), "code": _code(r), "kind": r.kind, "target_type": r.target_type,
            "target_id": str(r.target_id) if r.target_id else None, "target_label": mc._label(db, r.target_type, mc.target_obj(db, r)),
            "changes": {k: (v or {}).get("new") for k, v in (r.changes or {}).items()}, "status": r.status,
            "applied": False, "needs": ("직원이 카드에서 '등록하기'를 누르면 중복 검사 후 바로 등록(A33 §12)" if r.kind == "CREATE"
                                     else "직원 확인·제출 후 관리자 승인(관리자는 바로 반영)")}


def draft_master_change(ctx, a: DraftMasterChangeIn):
    from .tools import _out
    db, user = ctx.db, ctx.user
    dev = cust = None
    if a.device_id:
        dev = db.get(Device, a.device_id)
        if not dev or dev.org_id != user.org_id or dev.customer_id not in ctx.allowed:
            return _out("DENIED", ctx, error="DEVICE_SCOPE_DENIED")
        if a.customer_id and a.customer_id != dev.customer_id:
            return _out("ERROR", ctx, error="DEVICE_CUSTOMER_MISMATCH")
    if a.customer_id:
        cust = db.get(Customer, a.customer_id)
        if not cust or cust.org_id != user.org_id or cust.customer_id not in ctx.allowed:
            return _out("DENIED", ctx, error="CUSTOMER_SCOPE_DENIED")
    target_type = "CUSTOMER" if a.operation == "UPDATE_CUSTOMER" else "DEVICE"
    allowed_fields = mc.FIELDS[target_type]
    changes = {}
    for f, v in a.changes.items():
        if f not in allowed_fields:
            return _out("ERROR", ctx, error="FIELD_NOT_EDITABLE", detail=f)
        if f == "status" and v not in mc.DEVICE_STATUS:
            return _out("ERROR", ctx, error="INVALID_STATUS", detail=str(v))
        if f == "customer_id":
            try:
                nc = db.get(Customer, uuid.UUID(str(v)))
            except ValueError:
                nc = None
            if not nc or nc.org_id != user.org_id or nc.customer_id not in ctx.allowed:
                return _out("DENIED", ctx, error="NEW_CUSTOMER_SCOPE_DENIED")
            changes[f] = {"new": str(nc.customer_id), "new_label": nc.canonical_name}
            continue
        changes[f] = {"new": None if v is None else str(v).strip()[:200]}

    def make(kind, ttype, tid, ch, notes):
        r = MasterChangeRequest(org_id=user.org_id, kind=kind, target_type=ttype, target_id=tid, changes=ch, reason=a.reason,
                                source="CHAT", session_id=None, message_id=None, parser=PARSER, parse_notes=notes,
                                requested_by=user.user_id, status="DRAFT")
        db.add(r)
        mc.refresh_old(db, r)
        db.flush()
        return r

    made = []
    if a.operation in ("UPDATE_DEVICE", "UPDATE_CUSTOMER"):
        made.append(make("UPDATE", target_type, dev.device_id if dev else cust.customer_id, changes, ["AI 초안 — 직원 확인 필요"]))
    elif a.operation == "REPLACE_DEVICE":
        old = make("UPDATE", "DEVICE", dev.device_id, {"status": {"new": "DISPOSED"}},
                   ["장비 교체 — 기존 장비 상태 '폐기'(회수·타처 이전이면 카드에서 '미사용'으로 변경)"])
        new = make("CREATE", "DEVICE", None,
                   {"customer_id": {"new": str(dev.customer_id), "new_label": db.get(Customer, dev.customer_id).canonical_name},
                    "model": {"new": a.new_model.strip()}, "serial_no": {"new": (a.new_serial_no or "").strip() or None}},
                   [f"장비 교체 — {_code(old)} 와 짝"] + ([] if a.new_serial_no else ["새 장비 S/N 비어 있음 — 카드에서 입력"]))
        old.parse_notes = (old.parse_notes or []) + [{"pair_request_id": str(new.request_id)}]
        made += [old, new]
    else:  # CREATE_DEVICE
        made.append(make("CREATE", "DEVICE", None,
                         {"customer_id": {"new": str(cust.customer_id), "new_label": cust.canonical_name},
                          "model": {"new": a.new_model.strip()}, "serial_no": {"new": (a.new_serial_no or "").strip() or None}},
                         [] if a.new_serial_no else ["새 장비 S/N 비어 있음 — 카드에서 입력"]))
    db.flush()
    from ..audit import audit
    for r in made:
        audit(db, org_id=user.org_id, actor_id=user.user_id, action="master_change.ai_draft", target_type="master_change",
              target_id=r.request_id, trace_id=ctx.trace_id, detail={"operation": a.operation})
    recs = [_summary(db, r) for r in made]
    return _out("OK", ctx, records=recs, total=len(recs), source_ids=[x["request_id"] for x in recs],
                scope={"draft_only": True, "applied": False, "operation": a.operation})


class ProposeRegistrationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    candidate_id: uuid.UUID


def propose_record_registration(ctx, a: ProposeRegistrationIn):
    from .tools import _out
    from .. import direct_records as svc
    db, user = ctx.db, ctx.user
    c = db.get(RecordCandidate, a.candidate_id)
    if not c or c.org_id != user.org_id or c.record_type not in svc.TYPES or not svc.source_allowed(db, user, c, None):
        return _out("DENIED", ctx, error="CANDIDATE_NOT_ACCESSIBLE")
    if c.customer_id and c.customer_id not in ctx.allowed:
        return _out("DENIED", ctx, error="CUSTOMER_SCOPE_DENIED")
    fields = {f.field_name: f.normalized_value for f in svc.svc.fields_of(db, c.candidate_id) if f.normalized_value}
    reason = None
    if c.status == "REGISTERED":
        reason = "ALREADY_REGISTERED"
    elif c.status != "VERIFIED":
        reason = "BASIC_VALIDATION_REQUIRED"
    elif c.record_type in ("QC", "CAL") and not c.device_id:
        reason = "DEVICE_CONFIRMATION_REQUIRED"
    rec = {"candidate_id": str(c.candidate_id), "version": c.version, "record_type": c.record_type, "status": c.status,
           "document_id": str(c.document_id) if c.document_id else None,
           "customer_id": str(c.customer_id) if c.customer_id else None, "device_id": str(c.device_id) if c.device_id else None,
           "fields": fields, "eligible": reason is None, "reason": reason, "registered": c.status == "REGISTERED",
           "needs": "채팅 카드의 'DB 직접 등록' 버튼으로 직원이 확정(서버 재검증 후 실제 업무 테이블 저장)"}
    return _out("OK", ctx, records=[rec], total=1, source_ids=[rec["candidate_id"]], scope={"proposal_only": True, "registered": False})
