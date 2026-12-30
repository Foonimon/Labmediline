"""AI 업무 쓰기 도구(A33 §3.1·§12, Owner 2026-11-29): AI 는 '초안/제안'만 만들고 실제 반영은 사람이 확인한다.

- draft_master_change: 장비·거래처 정보 정정, 장비 교체(기존 상태 변경 + 신규 장비 추가 2건), 신규 장비 추가를
  기존 '정보 정정 요청'(MasterChangeRequest) DRAFT 로 만든다. 정본(Master)은 바뀌지 않는다.
  채팅 카드에서 직원이 확인·제출하고 관리자 승인(또는 관리자 '바로 반영') 시에만 반영된다(이전 값 보존).
- propose_record_registration: 세션 첨부에서 추출된 QC·Cal·서비스리포트 후보의 직접 등록 가능 여부를 확인한다.
  실제 DB 저장은 채팅의 'DB 직접 등록' 버튼(A32 /api/direct-records, 서버 재검증)에서만 일어난다.
"""
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import func, or_, select

from .. import master_changes as mc
from ..models import Customer, Device, MasterChangeRequest, RecordCandidate

PARSER = "ai-planner-draft-1.0"


class DraftMasterChangeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["UPDATE_DEVICE", "UPDATE_CUSTOMER", "REPLACE_DEVICE", "CREATE_DEVICE", "CREATE_CUSTOMER"]
    device_id: uuid.UUID | None = None
    customer_id: uuid.UUID | None = None
    changes: dict[str, str | None] = {}
    new_model: str | None = None
    new_serial_no: str | None = None
    reason: str
    # Owner 2026-12-30: 신규 거래처 등록과 함께 남길 세팅 업무 활동(CREATE_CUSTOMER 만). 말한 것만
    setup_detail: str | None = None
    setup_result: str | None = None
    setup_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    setup_start: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    setup_end: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    record_setup: bool = True  # false = 예전부터 거래하던 곳을 뒤늦게 등록하는 경우만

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
        if op == "CREATE_CUSTOMER" and (self.device_id or self.customer_id or not (self.changes.get("canonical_name") or "").strip()):
            raise ValueError("CUSTOMER_NAME_REQUIRED")  # 거래처 단독 신규: changes.canonical_name(필수)·region·attr:* 만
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
    target_type = "CUSTOMER" if a.operation in ("UPDATE_CUSTOMER", "CREATE_CUSTOMER") else "DEVICE"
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
    elif a.operation == "CREATE_CUSTOMER":  # Owner 2026-12-01: 장비 없이 거래처만 신규 등록
        from ..setup_activity import SetupInfo
        try:
            setup = SetupInfo(record=a.record_setup, occurred_on=a.setup_date, start_time=a.setup_start, end_time=a.setup_end, detail=a.setup_detail, result=a.setup_result)
        except ValueError:
            return _out("ERROR", ctx, error="SETUP_TOO_LONG")
        made.append(make("CREATE", "CUSTOMER", None, changes, ["거래처 단독 신규 — 같은 이름이 있으면 지역으로 구분", {"setup": setup.model_dump(exclude_none=True)}]))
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


class SubmitMasterChangeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: uuid.UUID


def submit_master_change(ctx, a: SubmitMasterChangeIn):
    """Owner 2026-12-01: 사용자가 '등록해줘'라고 하면 AI 가 카드의 '등록하기'와 같은 처리를 실행한다.
    신규(CREATE)는 중복 검사 후 바로 등록, 기존 정보 정정(UPDATE)은 관리자 승인 요청으로 제출. 본인 초안(DRAFT)만."""
    from .tools import _out
    from ..audit import audit
    db, user = ctx.db, ctx.user
    req = db.get(MasterChangeRequest, a.request_id, populate_existing=True)
    if not req or req.org_id != user.org_id or req.requested_by != user.user_id:
        return _out("DENIED", ctx, error="DRAFT_NOT_FOUND")
    if req.status != "DRAFT":
        return _out("ERROR", ctx, error="NOT_DRAFT", detail=req.status)
    mc.refresh_old(db, req)
    errs = mc.validate(db, req, ctx.allowed)
    if errs:
        return _out("NEEDS_INPUT", ctx, error="INVALID", detail=" · ".join(errs))
    if req.kind != "CREATE" and not mc.is_replace_pair(db, req):   # Owner 2026-12-14: 기존 정보 정정도 직원 요청이면 바로 반영(이전 값 이력 보존) — 장비 교체 짝은 함께 승인
        req.status = "PROPOSED"
        try:
            mc.apply(db, req, user, "AI 채팅 — 직원 요청 바로 반영(Owner 2026-12-14)")
        except mc.Stale as e:
            return _out("ERROR", ctx, error="STALE", detail=str(e))
        audit(db, org_id=user.org_id, actor_id=user.user_id, action="master_change.submit", target_type="master_change",
              target_id=req.request_id, trace_id=ctx.trace_id, detail={"code": req.request_code, "by": "AI", "direct": True})
        db.flush()
        return _out("OK", ctx, records=[_summary(db, req) | {"result": "바로 반영됨(이전 값 이력 보존)"}], total=1)
    if mc.is_replace_pair(db, req):   # 장비 교체 짝(기존 장비 처리·신규 장비)은 관리자 승인 대기(REC-02) — 두 요청을 함께 반영
        req.status = "PROPOSED"
        audit(db, org_id=user.org_id, actor_id=user.user_id, action="master_change.submit", target_type="master_change",
              target_id=req.request_id, trace_id=ctx.trace_id, detail={"code": req.request_code, "by": "AI"})
        db.flush()
        return _out("OK", ctx, records=[_summary(db, req) | {"result": "관리자 승인 대기로 제출됨(아직 반영 아님)"}], total=1)
    sus = mc.duplicate_suspects(db, req)
    if sus:
        return _out("NEEDS_INPUT", ctx, error="DUPLICATE_SUSPECT",
                    detail="같은 이름의 거래처가 이미 있습니다: " + ", ".join(x["label"] for x in sus) + " — 사용자에게 같은 곳인지 확인 필요")
    req.status = "PROPOSED"
    try:
        with db.begin_nested():
            mc.apply(db, req, user, "직원 직접 등록(A33 §12) · AI 대화에서 사용자 요청으로 실행")
    except mc.Stale as e:
        req.status = "DRAFT"
        return _out("ERROR", ctx, error="DUPLICATE", detail=str(e)[:200])
    mc.grant_creator_scope(db, req, user)
    if req.target_type == "CUSTOMER" and ctx.allowed is not None:
        ctx.allowed.add(uuid.UUID(str(req.target_id)))   # 방금 등록한 거래처도 이 답변 안에서 바로 쓸 수 있게(Owner 2026-12-30: 이어진 활동 저장이 거절됨)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="master_change.direct_create", target_type=req.target_type.lower(),
          target_id=req.target_id, trace_id=ctx.trace_id, detail={"code": req.request_code, "by": "AI"})
    from .. import setup_activity
    run, sess = _run_and_session(ctx)
    req.session_id = req.session_id or (sess.session_id if sess else None)
    try:
        with db.begin_nested():
            act = setup_activity.on_applied(db, req, message_ids=[run.user_message_id] if run else [])
        note = {"setup_activity_id": str(act.activity_id), "setup_activity": "신규 거래처 세팅 업무 활동 초안도 함께 저장됨 — 다시 기록하지 말 것. 직원이 '업무 활동'에서 확인"} if act else {}
    except setup_activity.SetupError as e:   # 거래처 등록은 그대로 두고 활동만 다시 묻는다
        note = {"setup_activity": f"세팅 업무 활동은 저장하지 못함: {e}"}
    db.flush()
    return _out("OK", ctx, records=[_summary(db, req) | {"result": "실제 등록 완료"} | note], total=1, source_ids=[str(req.target_id)])


class ClassifyAttachmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: uuid.UUID
    data_type: Literal["SERVICE_REPORT", "QC_CAL", "CONSULTATION", "MANUAL"]


def classify_attachment(ctx, a: ClassifyAttachmentIn):
    """AI 판단으로 채팅 첨부를 업무 자료 유형으로 처리(추출·등록 후보 생성). 사용자가 그 자료를 등록하려 할 때만.
    처리 후 get_session_attachments 로 추출값을 확인하고 propose_record_registration 으로 등록 제안."""
    from fastapi import HTTPException
    from .tools import _out
    from ..api.attachments import _retype
    from ..direct_records import owned_document
    from ..models import AgentRun, ChatSession, Document
    db, user = ctx.db, ctx.user
    run = db.scalar(select(AgentRun).where(AgentRun.trace_id == ctx.trace_id, AgentRun.user_id == user.user_id))
    sess = db.get(ChatSession, run.session_id) if run else None
    doc = db.get(Document, a.document_id)
    if not sess or not doc or not owned_document(db, user, doc, sess.session_id):
        return _out("DENIED", ctx, error="ATTACHMENT_NOT_IN_SESSION")
    try:
        st = _retype(db, user, sess, doc, a.data_type)
    except HTTPException as e:
        return _out("ERROR", ctx, error=str(e.detail)[:200])
    return _out("OK", ctx, records=[st | {"next": "처리 중 — get_session_attachments 로 추출 결과 확인"}], total=1)


def _run_and_session(ctx):
    from ..models import AgentRun, ChatSession
    run = ctx.db.scalar(select(AgentRun).where(AgentRun.trace_id == ctx.trace_id, AgentRun.user_id == ctx.user.user_id))
    sess = ctx.db.get(ChatSession, run.session_id) if run else None
    if not sess or sess.archived or sess.user_id != ctx.user.user_id:
        return None, None
    return run, sess


class SaveCustomerNoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: uuid.UUID
    content: str = Field(min_length=2, max_length=1000)


def save_customer_note(ctx, a: SaveCustomerNoteIn):
    """'기억해: ○○병원은 …' → 거래처 공용 특이사항. 권한 범위 거래처만, 같은 메시지 재시도는 중복 저장 안 함."""
    from .memory_tools import WEB_BYPASS, web_context
    if web_context(ctx, include_prev=True):   # 지시서 §2: 웹 자료 우회 저장 차단
        from .tools import _out as _o
        return _o("DENIED", ctx, error="WEB_CONTENT", message=WEB_BYPASS)
    from .tools import _out
    from ..audit import audit
    from ..models import CustomerNote
    db, user = ctx.db, ctx.user
    cust = db.get(Customer, a.customer_id)
    if not cust or cust.org_id != user.org_id or cust.customer_id not in ctx.allowed:
        return _out("DENIED", ctx, error="CUSTOMER_SCOPE_DENIED")
    run, sess = _run_and_session(ctx)
    if not run:
        return _out("DENIED", ctx, error="SESSION_NOT_BOUND")
    note = db.scalar(select(CustomerNote).where(CustomerNote.source_message_id == run.user_message_id,
                                                CustomerNote.customer_id == cust.customer_id))
    if note is None:
        note = CustomerNote(org_id=user.org_id, customer_id=cust.customer_id, content=a.content.strip(), created_by=user.user_id,
                            source_message_id=run.user_message_id)
        db.add(note)
        db.flush()
        audit(db, org_id=user.org_id, actor_id=user.user_id, action="customer_note.create", target_type="customer",
              target_id=cust.customer_id, trace_id=ctx.trace_id, detail={"by": "AI"})
    return _out("OK", ctx, records=[{"note_id": str(note.note_id), "customer": cust.canonical_name, "content": note.content,
                                     "status": note.status,
                                     "visibility": "팀장 승인 후 모든 직원에게 공유(승인 전에는 작성자 본인만 보임)"}], total=1)


class UpdateWorkRecordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    record_type: Literal["SERVICE_EVENT", "QC_ISSUE", "CONSULTATION", "OTHER"] | None = None
    customer_id: uuid.UUID | None = None
    device_id: uuid.UUID | None = None
    fields: dict[str, str] = Field(default_factory=dict, description="customer, device_model, serial_no, symptom, suspected_cause, confirmed_cause, action, outcome, follow_up, staff, occurred_at")


def update_work_record(ctx, a: UpdateWorkRecordIn):
    """대화에서 업무 보고(증상·원인·조치·결과 등)를 들으면 이 세션의 업무 기록(Staging)을 갱신. 직원이 직접 고친 칸은 덮어쓰지 않는다.
    제출·승인은 기존 화면 절차(직원 제출 → 검증)."""
    from .memory_tools import WEB_BYPASS, web_context
    if web_context(ctx, include_prev=False):   # 지시서 §2: 웹 자료 우회 저장 차단
        from .tools import _out as _o
        return _o("DENIED", ctx, error="WEB_CONTENT", message=WEB_BYPASS)
    from .tools import _out
    from . import work_records as wr
    from ..models import Device, SessionWorkRecordRevision
    db, user = ctx.db, ctx.user
    bad = [k for k in a.fields if k not in wr.FIELD_LABELS]
    if bad:
        return _out("ERROR", ctx, error="UNKNOWN_FIELDS", detail=", ".join(bad))
    if a.customer_id:
        c = db.get(Customer, a.customer_id)
        if not c or c.org_id != user.org_id or c.customer_id not in ctx.allowed:
            return _out("DENIED", ctx, error="CUSTOMER_SCOPE_DENIED")
    if a.device_id:
        d = db.get(Device, a.device_id)
        if not d or d.org_id != user.org_id or d.customer_id not in ctx.allowed:
            return _out("DENIED", ctx, error="DEVICE_SCOPE_DENIED")
    run, sess = _run_and_session(ctx)
    if not run:
        return _out("DENIED", ctx, error="SESSION_NOT_BOUND")
    rec = wr._open_record(db, sess)
    data = wr.WorkRecordData.model_validate(rec.data).model_dump()
    changed = []
    for k, v in a.fields.items():
        if (data.get(k) or {}).get("status") == "STAFF_EDITED":
            continue
        new = wr.FieldValue(value=v.strip()[:1000] or None, status="CONFIRMED" if v.strip() else "UNCONFIRMED",
                            source_message_ids=[str(run.user_message_id)] if v.strip() else [], note="AI 대화 추출").model_dump()
        if new != data.get(k):
            data[k] = new
            changed.append(k)
    if a.record_type and a.record_type != data.get("record_type"):
        data["record_type"] = a.record_type
        changed.append("record_type")
    if a.customer_id:
        data["customer_id"] = str(a.customer_id)
    if a.device_id:
        data["device_id"] = str(a.device_id)
    if (data.get("outcome") or {}).get("value"):
        data["outcome_verification"] = "STAFF_REPORTED"
    data["raw_message_ids"] = sorted(set(data.get("raw_message_ids") or []) | {str(run.user_message_id)})
    wr.WorkRecordData.model_validate(data)
    if changed or rec.version == 0:
        rec.version += 1
        rec.data = data
        rec.extractor, rec.extractor_is_mock = "ai-direct-agent", False
        db.add(SessionWorkRecordRevision(work_record_id=rec.work_record_id, version=rec.version, actor="EXTRACTOR", run_id=run.run_id,
                                         data=data, changed_fields=changed, note="AI 대화 추출"))
    db.flush()
    return _out("OK", ctx, records=[{"work_record_id": str(rec.work_record_id), "version": rec.version, "changed": changed,
                                     "status": rec.status, "note": "업무 기록(Staging)에 반영 — 직원이 패널에서 확인·제출"}], total=1)


# ------------------------------------------------------------------ C13 QC·Cal 물질/Lot (0018)
class LinkMaterialIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    record_type: Literal["QC", "CAL"]
    record_id: uuid.UUID
    kind: Literal["CONTROL", "CALIBRATOR", "REAGENT"]
    product_name: str = Field(min_length=1, max_length=200)
    lot_no: str = Field(min_length=1, max_length=100)
    manufacturer: str = Field(default="", max_length=200)
    level_or_point: str = Field(default="", max_length=50)
    analyte: str | None = Field(default=None, max_length=100)
    expires_on: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


def link_record_material(ctx, a: LinkMaterialIn):
    """QC·Cal 기록에 사용한 물질(Control·Calibrator·Reagent)의 제품명·Lot 을 연결. 같은 물질은 재사용(중복 생성 안 함).
    원문에서 읽힌 값만 넣는다 — 읽을 수 없는 제품명·Lot 은 넣지 않는다."""
    from datetime import date as _date
    from .tools import _out
    from ..audit import audit
    from ..models import CalEvent, Material, QcResult, RecordMaterial
    db, user = ctx.db, ctx.user
    rec = db.get(QcResult if a.record_type == "QC" else CalEvent, a.record_id)
    if not rec or rec.org_id != user.org_id:
        return _out("DENIED", ctx, error="RECORD_NOT_FOUND")
    dev = db.get(Device, rec.device_id) if getattr(rec, "device_id", None) else None
    if not dev or dev.customer_id not in ctx.allowed:
        return _out("DENIED", ctx, error="RECORD_SCOPE_DENIED")
    key = dict(org_id=user.org_id, kind=a.kind, manufacturer=a.manufacturer.strip(), product_name=a.product_name.strip(),
               lot_no=a.lot_no.strip(), level_or_point=a.level_or_point.strip())
    m = db.scalar(select(Material).where(*[getattr(Material, k) == v for k, v in key.items()]))
    created = m is None
    if created:
        m = Material(**key, analyte=a.analyte, expires_on=_date.fromisoformat(a.expires_on) if a.expires_on else None, created_by=user.user_id)
        db.add(m)
        db.flush()
    link = db.scalar(select(RecordMaterial).where(RecordMaterial.record_type == a.record_type, RecordMaterial.record_id == a.record_id,
                                                  RecordMaterial.material_id == m.material_id))
    if link is None:
        db.add(RecordMaterial(org_id=user.org_id, record_type=a.record_type, record_id=a.record_id, material_id=m.material_id,
                              role=a.kind, source_ref=f"trace:{ctx.trace_id}", created_by=user.user_id))
        db.flush()
        audit(db, org_id=user.org_id, actor_id=user.user_id, action="record_material.link", target_type=a.record_type.lower(),
              target_id=a.record_id, trace_id=ctx.trace_id, detail={"material_id": str(m.material_id), "new_material": created})
    return _out("OK", ctx, records=[{"material_id": str(m.material_id), "kind": m.kind, "product_name": m.product_name, "lot_no": m.lot_no,
                                     "level_or_point": m.level_or_point or None, "new_material": created}], total=1)


# ------------------------------------------------------------------ C14 공통 업무 활동(A34, 0018)
ACTIVITY_TYPES = ("VISIT", "REMOTE", "CALL", "EDUCATION", "SALES_CONTACT", "QUOTE", "DEMO", "INSTALL", "SETUP", "INTERNAL", "OTHER")   # SETUP = 신규 거래처 세팅(Owner 2026-12-30)


class RecordActivityIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    activity_type: Literal[ACTIVITY_TYPES]  # type: ignore[valid-type]
    occurred_on: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    customer_id: uuid.UUID | None = None
    device_id: uuid.UUID | None = None
    start_time: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    end_time: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    travel_min: int | None = Field(default=None, ge=0, le=1440)
    face_to_face: bool | None = None
    purpose: str | None = Field(default=None, max_length=1000)
    detail: str | None = Field(default=None, max_length=2000)
    action: str | None = Field(default=None, max_length=2000)
    result: str | None = Field(default=None, max_length=1000)
    follow_up: str | None = Field(default=None, max_length=1000)
    resolution_status: Literal["RESOLVED", "UNRESOLVED", "UNKNOWN"] | None = None
    allow_duplicate: bool = False  # 같은 날·거래처·유형·시작시각 활동이 이미 있을 때 사용자가 '별개 활동'이라고 확인한 경우만 true
    co_performer_user_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10,
                                                   description="함께 수행한 직원 user_id(get_team_members). 각자 개인 실적 1건, 팀 집계는 활동 1건")
    links: list["ActivityLinkIn"] = Field(default_factory=list, max_length=10)            # 관련 콜(CONSULT)·일정(EVENT)·실무(TASK)·SR(REPORT)·판매(SALE)
    incident_ref_type: Literal["SERVICE_REPORT", "FAILURE_CASE", "CONSULT", "TASK"] | None = Field(
        default=None, description="같은 장애 사건으로 묶을 기록 종류(여러 방문 = 사건 1건). incident_ref_id 와 함께")
    incident_ref_id: uuid.UUID | None = None


class ActivityLinkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_type: Literal["REPORT", "EVENT", "CONSULT", "TASK", "SALE"]
    target_id: uuid.UUID


RecordActivityIn.model_rebuild()


def record_activity(ctx, a: RecordActivityIn):
    """직원이 말한 업무(방문·원격·통화·교육·영업 접촉 등)를 공통 업무 활동 초안(DRAFT)으로 기록. 직원이 확인하면 CONFIRMED.
    말하지 않은 시간·결과는 넣지 않는다(빈 값은 0 으로 집계하지 않음). 같은 실행의 재시도는 중복 생성하지 않는다."""
    from .memory_tools import WEB_BYPASS, web_context
    if web_context(ctx, include_prev=False):   # 지시서 §2: 웹 자료 우회 저장 차단
        from .tools import _out as _o
        return _o("DENIED", ctx, error="WEB_CONTENT", message=WEB_BYPASS)
    from datetime import date as _date, datetime as _dt
    from zoneinfo import ZoneInfo
    from .tools import _out
    from ..audit import audit
    from ..models import WorkActivity, WorkActivityLink, WorkActivityRevision
    db, user = ctx.db, ctx.user
    if a.customer_id:
        c = db.get(Customer, a.customer_id)
        if not c or c.org_id != user.org_id or c.customer_id not in ctx.allowed:
            return _out("DENIED", ctx, error="CUSTOMER_SCOPE_DENIED")
    if a.device_id:
        d = db.get(Device, a.device_id)
        if not d or d.org_id != user.org_id or d.customer_id not in ctx.allowed or (a.customer_id and d.customer_id != a.customer_id):
            return _out("DENIED", ctx, error="DEVICE_SCOPE_DENIED")
    from .. import activity_participants as ap
    co, err_code = ap.resolve(db, user, a.co_performer_user_ids)
    if err_code:
        return _out("ERROR", ctx, error=err_code, detail="공동 수행자는 같은 회사의 활성 직원 user_id(get_team_members)여야 합니다")
    for l in a.links:
        if not ap.check_target(db, user.org_id, l.target_type, l.target_id, ap.LINK_TYPES):
            return _out("ERROR", ctx, error="LINK_TARGET_NOT_FOUND", detail=f"{l.target_type} {l.target_id}")
    if bool(a.incident_ref_type) != bool(a.incident_ref_id) or (
            a.incident_ref_type and not ap.check_target(db, user.org_id, a.incident_ref_type, a.incident_ref_id, ap.INCIDENT_TYPES)):
        return _out("ERROR", ctx, error="INCIDENT_REF_INVALID")
    run, sess = _run_and_session(ctx)
    if not run:
        return _out("DENIED", ctx, error="SESSION_NOT_BOUND")
    day = _date.fromisoformat(a.occurred_on)
    kst = ZoneInfo("Asia/Seoul")
    at = lambda t: _dt.combine(day, _dt.strptime(t, "%H:%M").time(), tzinfo=kst) if t else None  # noqa: E731
    start, end = at(a.start_time), at(a.end_time)
    if start and end and end < start:
        return _out("ERROR", ctx, error="END_BEFORE_START")
    from .. import setup_activity
    draft = setup_activity.draft_of(db, a.customer_id, user.user_id)
    if draft and a.activity_type != "SETUP" and not (   # 같은 말에서 등록과 세팅을 함께 말하면 유형을 설치·방문으로 불러도 같은 일이다. 두 번 만들지 않는다
            a.activity_type in ("INSTALL", "VISIT") and str(run.user_message_id) in (draft.source_message_ids or []) and draft.start_at in (None, start)):
        draft = None
    if draft:   # 거래처 등록 때 만든 세팅 초안이 있으면 새로 만들지 않고 거기에 보충한다
        from ..api.practice import activity_dict
        try:
            with db.begin_nested():
                setup_activity.fill(db, draft, user, setup_activity.SetupInfo(occurred_on=a.occurred_on, start_time=a.start_time, end_time=a.end_time,
                                    detail="\n".join(x for x in (a.detail, a.action) if x)[:2000] or None, result=a.result, follow_up=a.follow_up),
                                    message_ids=[run.user_message_id])
        except setup_activity.SetupError as e:
            return _out("ERROR", ctx, error="INVALID_TIME", detail=str(e))
        return _out("OK", ctx, records=[activity_dict(db, draft) | {"note": "거래처 등록 때 만든 세팅 초안에 보충함 — 직원이 카드에서 확인하면 확정"}], total=1)
    # FX-01: 같은 직원의 활동 저장은 직렬화(동시 실행 중복 방지) 후, 같은 날·거래처·유형·시작시각 활동이 있으면 저장하지 않고 알린다.
    from sqlalchemy import text as _sql
    db.execute(_sql("select pg_advisory_xact_lock(hashtext(:k))"), {"k": f"activity:{user.user_id}"})
    if not a.allow_duplicate:
        same = db.scalar(select(WorkActivity).where(   # REC-05: 공동 수행자로 이미 들어간 활동을 다시 등록하는 것도 중복
            WorkActivity.org_id == user.org_id, ap.participant_clause(user.user_id), WorkActivity.occurred_on == day,
            WorkActivity.activity_type == a.activity_type, WorkActivity.confirmation_status != "CANCELLED",
            (WorkActivity.customer_id == a.customer_id) if a.customer_id else WorkActivity.customer_id.is_(None),
            (WorkActivity.start_at == start) if start else WorkActivity.start_at.is_(None)).order_by(WorkActivity.created_at).limit(1))
        if same:
            from ..api.practice import activity_dict
            return _out("DUPLICATE_SUSPECT", ctx, records=[activity_dict(db, same)], total=1,
                        detail="같은 날·거래처·유형·시작시각 활동이 이미 있어 저장하지 않았습니다. 같은 활동이면 기존 기록을 안내하고, "
                               "사용자가 별개 활동이라고 하면 allow_duplicate=true 로 다시 호출하세요.")
    n = db.scalar(select(func.count()).select_from(WorkActivity).where(WorkActivity.request_key.like(f"run:{run.run_id}:%"))) or 0
    key = f"run:{run.run_id}:{n + 1}"
    act = WorkActivity(org_id=user.org_id, request_key=key, performer_user_id=user.user_id, performer_department=user.department,
                       occurred_on=day, start_at=start, end_at=end,
                       duration_min=int((end - start).total_seconds() // 60) if start and end else None,
                       travel_min=a.travel_min, customer_id=a.customer_id, activity_type=a.activity_type, purpose=a.purpose,
                       face_to_face=a.face_to_face, detail=a.detail, action=a.action, result=a.result, follow_up=a.follow_up,
                       resolution_status=a.resolution_status, source_session_id=sess.session_id,
                       source_message_ids=[str(run.user_message_id)], co_performer_ids=co,
                       incident_ref_type=a.incident_ref_type, incident_ref_id=a.incident_ref_id)
    db.add(act)
    db.flush()
    if a.device_id:
        db.add(WorkActivityLink(activity_id=act.activity_id, target_type="DEVICE", target_id=a.device_id))
    for l in {(x.target_type, x.target_id) for x in a.links}:
        db.add(WorkActivityLink(activity_id=act.activity_id, target_type=l[0], target_id=l[1]))
    from ..api.practice import activity_dict
    db.add(WorkActivityRevision(activity_id=act.activity_id, version=1, actor_id=user.user_id, before=None,
                                after=activity_dict(db, act), note="AI 대화 초안"))
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="work_activity.draft", target_type="work_activity",
          target_id=act.activity_id, trace_id=ctx.trace_id)
    db.flush()
    return _out("OK", ctx, records=[activity_dict(db, act) | {"note": "초안 — 직원이 채팅 카드에서 확인하면 확정"}], total=1)


class ActivityKpiIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    end: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    group: Literal["day", "week", "month", "quarter", "year"] = "month"
    scope: Literal["mine", "team", "org"] = "mine"
    by_performer: bool = False


def get_activity_kpi(ctx, a: ActivityKpiIn):
    """확정 업무 활동 집계(건수·대면/비대면·해결/미해결·기록된 시간). 평가 점수·순위는 없다. 팀=팀장, 전사=관리자."""
    from datetime import date as _date
    from .tools import _out
    from .. import kpi
    s, e = _date.fromisoformat(a.start), _date.fromisoformat(a.end)
    if e < s or (e - s).days > 400:
        return _out("ERROR", ctx, error="INVALID_RANGE")
    out = kpi.aggregate(ctx.db, ctx.user, start=s, end=e, group=a.group, scope=a.scope, by_performer=a.by_performer and a.scope != "mine")
    if out is None:
        return _out("DENIED", ctx, error="KPI_SCOPE_DENIED")
    return _out("OK" if out["items"] else "EMPTY", ctx, records=out["items"], total=out["totals"]["confirmed"],
                coverage=out["coverage"], definitions=out["definitions"])


# ------------------------------------------------------------------ 자산 대장 보류함(0019) — 직원 요청 시 AI 가 구조화해 DB 등록
def _holding_dict(h):
    return {"holding_id": str(h.holding_id), "ledger_row": h.ledger_row, "reason": h.reason, "sn": h.sn_raw, "sn_issue": h.sn_issue,
            "category": h.category, "maker": h.maker, "model": h.model_raw, "location": h.location, "note": h.note, "status": h.status,
            "resolved_device_id": str(h.resolved_device_id) if h.resolved_device_id else None}


def holding_query(db, org_id, q: str, status: str = "HOLD", limit: int = 20):
    from sqlalchemy import or_
    from ..models import AssetLedgerHolding as H
    cond = [H.org_id == org_id]
    if status in ("HOLD", "RESOLVED", "DISMISSED"):
        cond.append(H.status == status)
    for word in [w for w in (q or "").split() if w][:5]:
        like = f"%{word}%"
        cond.append(or_(H.sn_raw.ilike(like), H.location.ilike(like), H.model_raw.ilike(like), H.maker.ilike(like), H.category.ilike(like)))
    total = db.scalar(select(func.count()).select_from(H).where(*cond)) or 0
    rows = db.scalars(select(H).where(*cond).order_by(H.ledger_row).limit(limit))
    return [_holding_dict(h) for h in rows], total


class SearchHoldingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(default="", max_length=200)
    limit: int = Field(default=20, ge=1, le=50)


def search_asset_holdings(ctx, a: SearchHoldingsIn):
    """자산 대장 보류함 검색(병원명·S/N·모델·제조사). DB 장비 목록에 없는 장비를 찾을 때."""
    from .tools import _out
    rows, total = holding_query(ctx.db, ctx.user.org_id, a.query, "HOLD", a.limit)
    return _out("OK" if rows else "EMPTY", ctx, records=rows, total=total,
                note="보류함 = 자산 대장에는 있으나 DB 에 아직 없는 장비(거래처 미등록·S/N 없음/손상/중복 등). 정본 아님")


class RegisterHoldingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    holding_id: uuid.UUID
    customer_id: uuid.UUID
    serial_no: str | None = Field(default=None, max_length=100)  # 대장 S/N 이 없거나 손상이면 직원이 확인한 S/N
    model: str | None = Field(default=None, max_length=100)


def register_asset_holding(ctx, a: RegisterHoldingIn):
    """보류함 장비를 직원이 확인한 거래처(·S/N)로 DB 에 등록. 같은 S/N 장비가 이미 있으면 새로 만들지 않고 연결만 한다."""
    from datetime import datetime as _dt, timezone as _tz
    from .tools import _out
    from ..audit import audit
    from ..models import AssetLedgerHolding
    db, user = ctx.db, ctx.user
    h = db.get(AssetLedgerHolding, a.holding_id, populate_existing=True, with_for_update=True)
    if not h or h.org_id != user.org_id:
        return _out("DENIED", ctx, error="HOLDING_NOT_FOUND")
    if h.status != "HOLD":
        return _out("ERROR", ctx, error="ALREADY_RESOLVED", detail=h.status)
    cust = db.get(Customer, a.customer_id)
    if not cust or cust.org_id != user.org_id or cust.customer_id not in ctx.allowed:
        return _out("DENIED", ctx, error="CUSTOMER_SCOPE_DENIED")
    import re as _re
    sn = (a.serial_no or "").strip() or ("" if h.sn_issue else (h.sn_raw or "").strip())
    if not sn or _re.search(r"[가-힣]", sn):
        return _out("NEEDS_INPUT", ctx, error="SERIAL_REQUIRED", detail="대장 S/N 이 없거나 손상 — 장비 명판의 S/N 을 사용자에게 물어 serial_no 로 다시 호출")
    model = (a.model or "").strip() or (h.model_raw or "").split(",", 1)[-1].strip()
    if not model:
        return _out("NEEDS_INPUT", ctx, error="MODEL_REQUIRED")
    existing = db.scalar(select(Device).where(Device.org_id == user.org_id, func.upper(func.replace(Device.serial_no, " ", "")) == sn.replace(" ", "").upper()))
    if existing:
        h.status, h.resolved_device_id, h.resolution_note = "RESOLVED", existing.device_id, "이미 있는 장비에 연결(새로 만들지 않음)"
    else:
        req = MasterChangeRequest(org_id=user.org_id, kind="CREATE", target_type="DEVICE", source="LEDGER", parser="asset-holding-1",
                                  requested_by=user.user_id, status="PROPOSED", reason=f"자산 대장 보류함 행 {h.ledger_row}: {h.location}"[:900],
                                  changes={"customer_id": {"new": str(cust.customer_id), "new_label": cust.canonical_name}, "model": {"new": model},
                                           "serial_no": {"new": sn}, **({"manufacturer": {"new": h.maker}} if h.maker else {}),
                                           **({"attr:acquisition_type": {"new": h.note}} if h.note in ("임대", "판매", "구매", "지원임대") else {})})
        db.add(req)
        db.flush()
        try:
            with db.begin_nested():
                mc.apply(db, req, user, "자산 대장 보류함 → 직원 확인 등록")
        except mc.Stale as e:
            return _out("ERROR", ctx, error="DUPLICATE", detail=str(e)[:200])
        h.status, h.resolved_device_id, h.resolution_note = "RESOLVED", req.target_id, f"MC-{req.request_code:06d} 로 등록"
    h.resolved_by, h.resolved_at = user.user_id, _dt.now(_tz.utc)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="asset_holding.resolve", target_type="asset_holding", target_id=h.holding_id,
          trace_id=ctx.trace_id, detail={"device_id": str(h.resolved_device_id), "customer_id": str(cust.customer_id)})
    db.flush()
    return _out("OK", ctx, records=[_holding_dict(h) | {"customer": cust.canonical_name}], total=1)


# ------------------------------------------------------------------ C16 에이전트(내부 업무 채팅): 본인 업무 활동 목록(읽기 전용)
class MyActivitiesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    end: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    limit: int = Field(default=100, ge=1, le=200)


def get_my_activities(ctx, a: MyActivitiesIn):
    """본인이 수행한 업무 활동(초안 포함, 취소 제외) 목록 — 일일·주간 보고 초안의 근거. 쓰기 없음.

    다른 직원 활동은 조회하지 않는다. 현재 권한 밖 거래처는 이름을 숨긴다."""
    from datetime import date as _date
    from .tools import _out
    from ..models import WorkActivity
    from ..api.practice import activity_dict
    from .. import activity_participants as ap
    s, e = _date.fromisoformat(a.start), _date.fromisoformat(a.end)
    if e < s or (e - s).days > 62:
        return _out("ERROR", ctx, error="INVALID_RANGE", detail="시작≤종료, 최대 62일")
    rows = list(ctx.db.scalars(select(WorkActivity).where(
        WorkActivity.org_id == ctx.user.org_id, ap.participant_clause(ctx.user.user_id),   # REC-05: 공동 수행 활동 포함
        WorkActivity.confirmation_status != "CANCELLED", WorkActivity.occurred_on >= s, WorkActivity.occurred_on <= e)
        .order_by(WorkActivity.occurred_on, WorkActivity.created_at).limit(a.limit)))
    out = []
    for r in rows:
        d = activity_dict(ctx.db, r) | {"my_role": "주담당" if r.performer_user_id == ctx.user.user_id else "공동 수행"}
        if r.customer_id and r.customer_id not in ctx.allowed:
            d["customer_id"], d["customer"] = None, "(권한 밖 거래처)"
        out.append(d)
    return _out("OK" if out else "EMPTY", ctx, records=out, total=len(out), source_ids=[x["activity_id"] for x in out],
                scope={"owner": "SELF", "start": a.start, "end": a.end},
                note="confirmation_status=DRAFT 는 직원 미확인 초안. 보고에는 확정/초안을 구분해 적는다.")



# ------------------------------------------------------------------ 장비 비교검사 조회(Owner 2026-12-08, 0020)
class ComparisonSearchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str | None = Field(default=None, max_length=100, description="검사명(예: Albumin)·검사장비 일부")
    customer_id: uuid.UUID | None = None
    limit: int = Field(default=10, ge=1, le=50)
    chart: bool = Field(default=False, description="상관성 그래프(항목별 X=기준·Y=비교 장비 산점 + 회귀선 y=ax+b, R²)를 답변에 함께 표시")


def search_comparisons(ctx, a: ComparisonSearchIn):
    """비교검사(타 기관 결과 vs 원내 결과) 조회. 검체는 순번만(환자 정보 없음). 차이=원내−외부, 차이율=차이/외부."""
    from .tools import _out
    from .. import comparison as cmp
    from ..models import ComparisonResult, ComparisonStudy
    if a.customer_id and a.customer_id not in ctx.allowed:
        return _out("DENIED", ctx, error="CUSTOMER_SCOPE_DENIED")
    q = select(ComparisonStudy).where(ComparisonStudy.org_id == ctx.user.org_id, ComparisonStudy.status == "ACTIVE",
                                      or_(ComparisonStudy.customer_id.is_(None), ComparisonStudy.customer_id.in_(ctx.allowed)))
    if a.customer_id:
        q = q.where(ComparisonStudy.customer_id == a.customer_id)
    if a.query:
        like = f"%{a.query.strip()}%"
        q = q.where(or_(ComparisonStudy.instrument.ilike(like),
                        ComparisonStudy.study_id.in_(select(ComparisonResult.study_id).where(ComparisonResult.analyte.ilike(like)))))
    total = ctx.db.scalar(select(func.count()).select_from(q.subquery()))
    rows = ctx.db.scalars(q.order_by(ComparisonStudy.created_at.desc(), ComparisonStudy.sample_no).limit(a.limit)).all()
    recs = [cmp.study_dict(ctx.db, s, with_results=True) for s in rows]
    if a.query:
        for r in recs:
            r["results"] = [x for x in r["results"] if a.query.lower() in x["analyte"].lower()] or r["results"]
    extra = {}
    if a.chart and recs:   # Owner 2026-12-14: 그래프는 채팅 화면이 그린다(값·회귀는 서버 계산) — 답변에는 회귀식·R² 를 그대로 인용
        charts = cmp.correlation_charts(recs)
        extra["charts"] = charts
        extra["chart_summary"] = [{"analyte": c["analyte"], "n": len(c["points"]), **(c.get("fit") or {})} for c in charts]
    return _out("OK" if recs else "EMPTY", ctx, records=recs, total=total, source_ids=[r["study_id"] for r in recs], **extra)



# ------------------------------------------------------------------ 채팅에서 사내 DB 바로 저장(Owner 2026-12-14)
# "원래는 gemini 채팅에서도 사내 db에 저장이 되어야 하고 헤르메스가 사후 검증을 한번 더 하는거야"
# 카드의 '제출·DB 직접 등록' 버튼과 같은 서버 경로(재검증·중복 차단·권한·감사). 저장 후 Hermes 가 독립 사후 검증.
def _session_of(ctx):
    from ..models import AgentRun, ChatSession
    run = ctx.db.scalar(select(AgentRun).where(AgentRun.trace_id == ctx.trace_id, AgentRun.user_id == ctx.user.user_id, AgentRun.org_id == ctx.user.org_id))
    sess = ctx.db.get(ChatSession, run.session_id) if run else None
    return sess if sess and not sess.archived and sess.user_id == ctx.user.user_id else None


class SaveWorkRecordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")


def save_work_record(ctx, a: SaveWorkRecordIn):
    """이 대화의 업무 기록(서비스리포트)을 제출하고, 검증을 통과하면 바로 사내 DB 정식 리포트로 등록."""
    from .tools import _out
    from ..audit import audit
    from ..candidates import CandidateError, latest_case
    from ..direct_records import register, serialize
    from ..models import FailureItem
    from . import work_records
    db, user = ctx.db, ctx.user
    sess = _session_of(ctx)
    if not sess:
        return _out("DENIED", ctx, error="SESSION_NOT_BOUND")
    rec = work_records.current(db, sess.session_id)
    if not rec:
        return _out("NEEDS_INPUT", ctx, error="NO_WORK_RECORD", detail="먼저 update_work_record 로 업무 내용을 기록")
    try:
        cid = work_records.submit(db, rec, user)
    except ValueError as e:
        return _out("ERROR", ctx, error="INVALID_STATE", detail=str(e))
    cand = db.get(RecordCandidate, cid)
    reg, reg_err = None, None
    if cand.status == "VERIFIED" and (rec.data or {}).get("record_type") == "SERVICE_EVENT":
        try:
            with db.begin_nested():
                reg = serialize(db, register(db, user, cid, cand.version, sess.session_id))
        except CandidateError as exc:
            reg_err = exc.code
    lc = latest_case(db, cand)
    missing = [i.message for i in db.scalars(select(FailureItem).where(FailureItem.case_id == lc.case_id))] if lc and cand.status != "VERIFIED" else []
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="work_record.submit", target_type="work_record", target_id=rec.work_record_id,
          trace_id=ctx.trace_id, detail={"candidate_id": str(cid), "by": "AI", "registered": bool(reg)})
    db.flush()
    status = "OK" if reg else "NEEDS_INPUT"
    return _out(status, ctx, records=[{"candidate_id": str(cid), "candidate_status": cand.status, "registered": bool(reg), "registration": reg,
                                       "registration_error": reg_err, "missing": missing[:8]}], total=1,
                scope={"saved_to_company_db": bool(reg), "hermes_post_review": bool(reg)})


class RegisterRecordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    candidate_id: uuid.UUID


def register_record(ctx, a: RegisterRecordIn):
    """첨부에서 만든 QC·Cal·서비스리포트 후보(검증 통과)를 사내 DB 에 바로 등록(카드의 'DB 직접 등록'과 같은 처리)."""
    from .tools import _out
    from ..candidates import CandidateError
    from .. import direct_records as svc
    db, user = ctx.db, ctx.user
    c = db.get(RecordCandidate, a.candidate_id)
    if not c or c.org_id != user.org_id or c.record_type not in svc.TYPES:
        return _out("DENIED", ctx, error="CANDIDATE_NOT_ACCESSIBLE")
    sess = _session_of(ctx)
    try:
        with db.begin_nested():
            r = svc.serialize(db, svc.register(db, user, c.candidate_id, c.version, sess.session_id if sess else None))
    except CandidateError as e:
        return _out("NEEDS_INPUT", ctx, error=e.code, detail=e.message)
    return _out("OK", ctx, records=[r], total=1, scope={"saved_to_company_db": True, "hermes_post_review": True})



# ------------------------------------------------------------------ 직원 질문·협조 요청(Owner 2026-12-14)
# 개인 에이전트가 먼저 묻고(답할 질문), 받은 답만 사내 DB(practical_tasks.result)에 남긴다. 대화 원문은 공유하지 않는다.
class MyQuestionsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")


def get_my_questions(ctx, a: MyQuestionsIn):
    from .tools import _out
    from .. import staff_questions as sq
    rows = [sq.as_dict(ctx.db, t) for t in sq.mine(ctx.db, ctx.user)]
    return _out("OK" if rows else "EMPTY", ctx, records=rows, total=len(rows), source_ids=[r["task_id"] for r in rows])


class AnswerQuestionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: uuid.UUID
    answer: str = Field(min_length=1, max_length=4000, description="질문에 대한 답만(대화의 다른 내용·개인 메모는 넣지 않음)")


def answer_question(ctx, a: AnswerQuestionIn):
    from .tools import _out
    from .. import staff_questions as sq
    try:
        t = sq.answer(ctx.db, ctx.user, a.task_id, a.answer)
    except sq.QuestionError as e:
        return _out("ERROR", ctx, error="QUESTION", detail=str(e))
    return _out("OK", ctx, records=[sq.as_dict(ctx.db, t)], total=1, scope={"saved_to_company_db": "answer_only"})


class AskColleagueIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    to: str = Field(min_length=1, max_length=200, description="물을 직원 이름(예: 김태훈) 또는 이메일")
    question: str = Field(min_length=2, max_length=1000)
    context: str = Field(default="", max_length=2000, description="상대가 알아야 할 배경(대화 원문 복사 금지, 필요한 사실만)")


def ask_colleague(ctx, a: AskColleagueIn):
    from .tools import _out
    from .. import staff_questions as sq
    try:
        t = sq.ask(ctx.db, ctx.user, sq.find_staff(ctx.db, ctx.user.org_id, a.to), a.question, a.context)
    except sq.QuestionError as e:
        return _out("NEEDS_INPUT", ctx, error="QUESTION", detail=str(e))
    return _out("OK", ctx, records=[sq.as_dict(ctx.db, t)], total=1)



# ------------------------------------------------------------------ 지식 그래프 유사 묶음(Owner 2026-12-15)
class FindRelatedIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=100, description="병원명·장비 모델·증상 낱말(예: R/O, CRP, 누수)")


def find_related(ctx, a: FindRelatedIn):
    """병원·장비·증상으로 연결된 것과 유사 서비스리포트(같은 증상 분류·핵심어 공유)를 그래프에서 한 번에 찾기."""
    from .tools import _out
    from .. import kgraph
    g = kgraph.build(ctx.db, ctx.user.org_id, ctx.allowed)
    hits = kgraph.find(g, a.query)
    if not hits:
        return _out("EMPTY", ctx, records=[], total=0)
    top = kgraph.neighbors(g, hits[0]["id"], 15)
    return _out("OK", ctx, records=[{"matches": hits, "focus": top["node"], "neighbors": top["neighbors"], "similar_reports": top["similar_reports"]}],
                total=len(top["similar_reports"]), source_ids=[n["id"] for n in top["similar_reports"]])


class SemanticCasesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=300, description="증상·상황을 직원이 말한 그대로(예: 전원이 안 켜짐, 결과가 늦게 나옴). "
                       "병원명·모델명을 함께 넣으면 그 범위로 좁힌다(예: OO병원 BS-360S 전원 안 켜짐 — 하이픈·공백 차이는 같은 모델)")
    model: str | None = Field(default=None, max_length=100, description="장비 모델로 좁히기(선택, BS-360S = BS360S, BS-360E 는 다른 모델)")
    k: int = Field(default=8, ge=1, le=20)


def semantic_case_search(ctx, a: SemanticCasesIn):
    """의미 기반 사례 검색(v2.4): 표현이 달라도 비슷한 과거 수리 사례(원본 리포트 근거 포함)."""
    from .tools import _out
    from .. import semantic
    r = semantic.search(ctx.db, ctx.user.org_id, ctx.allowed, a.query, a.k, a.model)
    if not r["items"]:
        return _out("EMPTY", ctx, records=[], total=0, method=r["method"], filters=r.get("filters"), index=r.get("index"))
    return _out("OK", ctx, records=r["items"], total=len(r["items"]), source_ids=[x["report_id"] for x in r["items"]],
                method=r["method"], filters=r.get("filters"), index=r.get("index"), query_symptom_class=r.get("query_symptom_class"), note=r.get("note"))


class NearbySameModelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: uuid.UUID = Field(description="기준 거래처(먼저 resolve_customer 로 확정)")
    model: str | None = Field(default=None, max_length=100, description="정확한 장비 모델(선택, 비우면 그 거래처 장비 모델 전부)")
    k: int = Field(default=5, ge=1, le=20)


def nearby_same_model_customers(ctx, a: NearbySameModelIn):
    """같은 모델 장비를 쓰는 가까운 거래처(직선거리 추정, 사람이 입력한 좌표만)."""
    from .tools import _out
    from .. import assignment as asg
    try:
        r = asg.nearby_same_model(ctx.db, ctx.user.org_id, ctx.allowed, a.customer_id, a.model, a.k)
    except asg.AssignError:
        return _out("DENIED", ctx, scope={"customer_id": str(a.customer_id)})
    return _out("OK" if r["items"] else "EMPTY", ctx, records=r["items"], total=len(r["items"]), source_ids=[x["customer_id"] for x in r["items"]],
                models=r["models"], without_location=r.get("without_location"), has_location=r.get("has_location"), note=r["note"])


# ------------------------------------------------------------------ 지시서 §20 업무 그래프 · §21 업무 자료 파일
class MakeChartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(pattern="^(QC_TREND|CAL_HISTORY|ACTIVITY_TREND|FAILURES_BY_MODEL|VISITS_BY_CUSTOMER|REPORT_OUTCOME|MONTHLY_REPORTS)$",
                      description="QC_TREND(항목별 QC 값 추세, analyte 필수)·CAL_HISTORY·ACTIVITY_TREND·FAILURES_BY_MODEL·VISITS_BY_CUSTOMER·REPORT_OUTCOME(해결·재발)·MONTHLY_REPORTS")
    customer_id: uuid.UUID | None = Field(default=None, description="거래처로 좁히기(resolve_customer 로 확정한 ID)")
    serial: str | None = Field(default=None, max_length=100, description="장비 S/N 로 좁히기")
    analyte: str | None = Field(default=None, max_length=100, description="QC·Cal 검사 항목")
    date_from: str | None = Field(default=None, max_length=10, description="YYYY-MM-DD(기본 1년 전)")
    date_to: str | None = Field(default=None, max_length=10, description="YYYY-MM-DD(기본 오늘)")


def make_chart(ctx, a: MakeChartIn):
    """실제 DB 를 서버가 계산한 그래프 데이터(화면이 그림). 데이터가 없으면 만들지 않는다."""
    from .tools import _out
    from .. import charts
    try:
        r = charts.build(ctx.db, ctx.user, ctx.allowed, a.kind, a.customer_id, a.serial, a.analyte, a.date_from, a.date_to)
    except ValueError as e:
        return _out("ERROR", ctx, error=str(e))
    if r["status"] != "OK":
        return _out("EMPTY", ctx, records=[], total=0, reason=r["reason"], conditions=r["conditions"], note=r["note"])
    c = r["chart"]
    return _out("OK", ctx, records=[{"title": c["title"], "n": c["n"], "conditions": c["conditions"], "series": [s["name"] for s in c["series"]]}],
                total=c["n"], source_ids=c["source_ids"][:50], chart=c,
                note="그래프는 서버가 DB 값으로 계산했습니다 — 답변에는 조건·기간·표본 수를 함께 말하고 숫자를 바꿔 쓰지 마세요.")


class DocTableIn(BaseModel):
    """Gemini 함수 스키마는 속성 없는 object 를 받지 않는다(HTTP 400) — 표는 열 이름·행(문자열 칸)으로 명시."""
    model_config = ConfigDict(extra="forbid")
    columns: list[str] = Field(default_factory=list, max_length=30, description="열 이름")
    rows: list[list[str]] = Field(default_factory=list, max_length=2000, description="행마다 칸 값(숫자도 글자로)")

    @field_validator("rows", mode="before")
    @classmethod
    def _cells_text(cls, v):   # 모델이 숫자 칸을 보내도 받는다(글자로)
        return [[("" if c is None else str(c)) for c in (r or [])] for r in (v or [])] if isinstance(v, list) else v


class DocSectionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    heading: str = Field(default="", max_length=200)
    paragraphs: list[str] = Field(default_factory=list, max_length=50)
    bullets: list[str] = Field(default_factory=list, max_length=50)
    table: DocTableIn = Field(default_factory=DocTableIn, description="표(열 이름·행, 없으면 비움)")   # anyOf 를 만들지 않게 선택값 대신 빈 표 기본


class MakeDocumentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: str = Field(pattern="^(XLSX|DOCX|PPTX|PDF|MD)$", description="XLSX(엑셀)·DOCX(워드)·PPTX(발표)·PDF·MD")
    title: str = Field(min_length=1, max_length=120)
    sections: list[DocSectionIn] = Field(min_length=1, max_length=40)
    source_note: str = Field(default="", max_length=500, description="근거(조회한 기록 번호·기간·직원 제공 자료 등)")


def make_document(ctx, a: MakeDocumentIn):
    """업무 자료 파일 생성 → 내려받기 링크. 회사 DB(정본)에 등록하지 않는다."""
    from .tools import _out
    from .. import docgen
    try:
        f = docgen.create(ctx.user, a.format, a.title, [x.model_dump() for x in a.sections], a.source_note, ctx.trace, ctx.context)
    except docgen.DocError as e:
        return _out("ERROR", ctx, error=str(e))
    from ..audit import audit
    audit(ctx.db, org_id=ctx.user.org_id, actor_id=ctx.user.user_id, action="document.generate", target_type="generated_file", target_id=f["file_id"],
          trace_id=ctx.trace_id, detail={"format": f["format"], "size": f["size"], "db_registered": False})
    return _out("OK", ctx, records=[{k: f[k] for k in ("file_id", "filename", "format", "size", "url", "status", "download", "db_registered")}], total=1,
                note=f["note"])


# ------------------------------------------------------------------ 지시서 §25 콜 접수·처리
class RegisterCallIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: uuid.UUID = Field(description="resolve_customer 로 확정한 거래처")
    device_id: uuid.UUID | None = Field(default=None, description="장비(알면)")
    title: str = Field(min_length=2, max_length=200, description="콜 요지(예: BS-360S 전원 안 켜짐)")
    detail: str = Field(default="", max_length=4000, description="문의·장애 내용 그대로")
    channel: str = Field(default="PHONE", pattern="^(PHONE|SLACK|EMAIL|VISIT|MESSENGER|OTHER)$")
    category: str = Field(default="FAILURE", pattern="^(FAILURE|QC|INQUIRY|SUPPLY|INSTALL|OTHER)$")
    caller: str = Field(default="", max_length=100, description="연락한 사람(직함·부서 정도, 환자 정보 금지)")
    priority: str = Field(default="NORMAL", pattern="^(LOW|NORMAL|HIGH|URGENT)$")


def register_call(ctx, a: RegisterCallIn):
    """콜 접수 등록(회사 DB). 배정·처리·해결 여부·리포트 연결은 콜 화면 또는 update_call."""
    from .tools import _out
    from .. import calls
    try:
        t = calls.create(ctx.db, ctx.user, ctx.allowed, customer_id=a.customer_id, device_id=a.device_id, title=a.title, detail=a.detail,
                         channel=a.channel, category=a.category, caller=a.caller, priority=a.priority, request_key=f"{ctx.trace_id}:{a.title}"[:80])
    except calls.CallError as e:
        return _out("ERROR", ctx, error=str(e))
    d = calls.as_dict(ctx.db, t, ctx.user)
    return _out("OK", ctx, records=[{k: d[k] for k in ("call_id", "title", "customer", "device", "status_label", "resolution_label")}], total=1,
                note="콜이 접수되었습니다(콜 접수·처리 화면 /calls). 담당 배정·처리 결과·해결 여부는 따로 기록합니다.")


class UpdateCallIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    call_id: uuid.UUID
    expected_revision: int = Field(description="콜 조회로 받은 현재 개정")
    status: str | None = Field(default=None, pattern="^(ASSIGNED|IN_PROGRESS|WAITING|FOLLOW_UP|COMPLETED|CANCELLED)$")
    assignee_email: str | None = Field(default=None, max_length=200)
    resolution: str | None = Field(default=None, pattern="^(RESOLVED|WORKAROUND|UNRESOLVED|UNKNOWN)$")
    result: str | None = Field(default=None, max_length=4000)
    follow_up: str | None = Field(default=None, max_length=2000)
    report_id: uuid.UUID | None = None


def update_call(ctx, a: UpdateCallIn):
    """콜 진행·종결·해결 여부·서비스리포트 연결(종결과 해결 여부는 별개)."""
    from sqlalchemy import select as _sel
    from .tools import _out
    from .. import calls
    from ..models import User as _U
    try:
        t = calls.get(ctx.db, ctx.user, a.call_id)
        aid = None
        if a.assignee_email:
            u = ctx.db.scalar(_sel(_U).where(_U.org_id == ctx.user.org_id, _U.email == a.assignee_email.strip().lower()))
            if not u:
                return _out("ERROR", ctx, error="담당 직원 이메일을 찾을 수 없습니다")
            aid = u.user_id
        calls.update(ctx.db, ctx.user, t, a.expected_revision, status=a.status, assignee_id=aid, resolution=a.resolution, result=a.result,
                     follow_up=a.follow_up, report_id=a.report_id)
    except calls.CallError as e:
        return _out("ERROR", ctx, error=str(e))
    d = calls.as_dict(ctx.db, t, ctx.user)
    return _out("OK", ctx, records=[{k: d[k] for k in ("call_id", "status_label", "resolution_label", "assignee", "reports", "revision")}], total=1)


class ListCallsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str | None = Field(default="OPEN_ALL", pattern="^(OPEN_ALL|OPEN|ASSIGNED|IN_PROGRESS|WAITING|FOLLOW_UP|COMPLETED|CANCELLED)$")
    mine: bool = False


def list_calls(ctx, a: ListCallsIn):
    """콜 목록(기본: 아직 끝나지 않은 콜) + 최근 30일 접수·종결·해결 통계."""
    from .tools import _out
    from .. import calls
    rows = calls.listing(ctx.db, ctx.user, ctx.allowed, a.status, a.mine, 90, 50)
    return _out("OK" if rows else "EMPTY", ctx, records=[calls.as_dict(ctx.db, t, ctx.user) for t in rows], total=len(rows),
                stats=calls.stats(ctx.db, ctx.user, ctx.allowed, 30))


# ------------------------------------------------------------------ 지시서 §19 이미지 생성(운영 미활성 — Owner 승인 후)
class GenerateImageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: str = Field(min_length=3, max_length=2000, description="만들 이미지 설명(교육 자료·안내문·인포그래픽 등). 검사 수치 그래프는 make_chart")
    edit_file_id: str | None = Field(default=None, max_length=32, description="고칠 이전 생성 이미지 file_id(지원 모델에서만)")


def generate_image(ctx, a: GenerateImageIn):
    """이미지 생성 — 꺼져 있으면 BLOCKED(호출 없음). 이미지가 오지 않으면 실패(가짜 이미지 없음)."""
    from .tools import _out
    from .. import imagegen
    try:
        f = imagegen.generate(ctx.db, ctx.user, a.prompt, a.edit_file_id)
    except imagegen.ImageGenBlocked as e:
        return _out("BLOCKED", ctx, error=str(e), note="이미지를 만들지 못했다고 사실대로 답하세요(만들었다고 말하지 않음).")
    except imagegen.ImageGenError as e:
        return _out("ERROR", ctx, error=str(e))
    from ..audit import audit
    audit(ctx.db, org_id=ctx.user.org_id, actor_id=ctx.user.user_id, action="image.generate", target_type="generated_file", target_id=f["file_id"],
          trace_id=ctx.trace_id, detail={"model": f["model"], "cost_usd": f["cost_usd"], "edited_from": a.edit_file_id})
    return _out("OK", ctx, records=[{k: f.get(k) for k in ("file_id", "filename", "format", "size", "url", "model", "cost_usd", "caption", "db_registered")}], total=1)

