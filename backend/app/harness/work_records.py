"""개별 채팅 세션 실시간 업무 기록 구조화 (Staging).

- WorkRecordData: Pydantic 모델 = JSON Schema (structured output 계약). 5단계 Claude Structured Output 도 동일 스키마 사용.
- 추출기: RulesExtractor(rules-1.0, 실제 규칙 처리) / AnthropicStructuredExtractor(5단계, 차단).
- 필드 상태: CONFIRMED(원문 근거 메시지 有) | SYSTEM_IDENTIFIED(서버 DB 식별) | STAFF_EDITED(직원 수정) | UNCONFIRMED(미확인 → value null)
- 직원이 STAFF_EDITED 로 둔 필드는 이후 자동 추출이 덮어쓰지 않는다.
- 제출 시 확인 메시지(원본 보존)를 남기고 record_candidates(CHAT) 로 넘겨 규칙 검증 → 관리자 승인.
"""
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import ChatSession, Customer, Device, Message, SessionWorkRecord, SessionWorkRecordRevision

SCHEMA_VERSION = "work-record-schema-1.0"
KST = timezone(timedelta(hours=9))
FieldStatus = Literal["CONFIRMED", "SYSTEM_IDENTIFIED", "STAFF_EDITED", "UNCONFIRMED"]

FIELDS = [
    ("customer", "거래처"), ("device_model", "장비"), ("serial_no", "시리얼번호"), ("symptom", "증상"), ("suspected_cause", "추정 원인"),
    ("confirmed_cause", "확정 원인"), ("action", "조치 내용"), ("outcome", "결과"), ("follow_up", "추가 조치"), ("staff", "담당자"),
    ("occurred_at", "발생 일시"),
]
FIELD_LABELS = dict(FIELDS)


class FieldValue(BaseModel):
    value: str | None = Field(default=None, max_length=1000)
    status: FieldStatus = "UNCONFIRMED"
    source_message_ids: list[str] = Field(default_factory=list)
    note: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def _rules(self):
        if self.value is None or not str(self.value).strip():
            self.value, self.status = None, "UNCONFIRMED"  # 확인되지 않은 정보는 값 없음 (임의 생성 금지)
        elif self.status == "UNCONFIRMED":
            raise ValueError("값이 있으면 UNCONFIRMED 일 수 없습니다")
        if self.status == "CONFIRMED" and not self.source_message_ids:
            raise ValueError("CONFIRMED 필드는 근거 메시지 ID 가 필요합니다")
        return self


class WorkRecordData(BaseModel):
    record_type: Literal["SERVICE_EVENT", "QC_ISSUE", "CONSULTATION", "OTHER"] = "SERVICE_EVENT"
    customer: FieldValue = Field(default_factory=FieldValue)
    customer_id: str | None = None
    device_model: FieldValue = Field(default_factory=FieldValue)
    serial_no: FieldValue = Field(default_factory=FieldValue)
    device_id: str | None = None
    symptom: FieldValue = Field(default_factory=FieldValue)
    suspected_cause: FieldValue = Field(default_factory=FieldValue)
    confirmed_cause: FieldValue = Field(default_factory=FieldValue)
    action: FieldValue = Field(default_factory=FieldValue)
    outcome: FieldValue = Field(default_factory=FieldValue)
    outcome_verification: Literal["STAFF_REPORTED", "DOCUMENTED", "UNVERIFIED"] = "UNVERIFIED"
    follow_up: FieldValue = Field(default_factory=FieldValue)
    staff: FieldValue = Field(default_factory=FieldValue)
    occurred_at: FieldValue = Field(default_factory=FieldValue)
    raw_message_ids: list[str] = Field(default_factory=list)  # 이 기록에 사용된 원본 대화 (Raw Data)


def json_schema() -> dict:
    return WorkRecordData.model_json_schema()


# ------------------------------------------------------------------ extractors
ISSUE_WORDS = ["이상", "오류", "에러", "고장", "벗어", "초과", "불량", "문제", "지연", "실패", "튀", "높게", "낮게"]
ACTION_WORDS = ["교체", "세척", "청소", "보정", "캘리브레이션", "재측정", "점검", "업데이트", "조치", "재부팅", "리셋", "재시작", "초기화"]
DONE_MARKERS = ["했", "함", "완료", "하였", "해줬", "해 줬", "진행"]
OUTCOME_WORDS = ["정상", "해결", "개선", "재현 안", "재발", "동일 증상", "그대로"]
FOLLOW_WORDS = ["다음 주", "다음주", "재방문", "추후", "모니터링", "지켜보", "후속", "확인 예정", "예정"]
DATE_RE = re.compile(r"(\d{4})[-./](\d{1,2})[-./](\d{1,2})")
REL_DATES = {"오늘": 0, "어제": -1, "그제": -2}


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?。])\s+|\n", text) if s.strip()]


QUESTION_END = re.compile(r"(\?|어떻게|어땠|했어\?|할까|뭐야|뭔가요|알려\s*줘|보여\s*줘|찾아\s*줘|있어\?|인가요|나요|까요)\s*$")
FACT_CLAUSE = re.compile(r"^(.+?(?:는데|인데|은데|던데|했는데))\s")
ISSUE_THEN_ACT = re.compile(r"^(.+?\S(?:서|니까|길래))\s+(.+)$")  # '에러가 떠서 점검했어' → 증상 / 조치
ACT_THEN_OUT = re.compile(r"^(.+?(?:교체|세척|청소|보정|캘리브레이션|재측정|점검|업데이트|조치|재부팅|리셋|재시작|초기화)\S*?)\s*(?:하고|했고|한 뒤|한 후|후에|해서|하니)\s*(.+)$")
OUTCOME_END = ("해결", "정상", "개선", "재현 안", "재발", "동일 증상", "그대로", "안 돼", "안돼", "안 됨", "멈췄", "사라졌")


def _is_question(s: str) -> bool:
    return bool(QUESTION_END.search(s)) or any(w in s for w in ("타병원은", "다른 병원은", "보통 어떻게"))


class RulesExtractor:
    """실제 규칙 기반 추출 (모의 AI 아님). 원문 문장(또는 그 절)을 값으로 사용하며 근거 메시지 ID 를 연결한다.
    rules-1.1(2026-11-28): 질문 문장은 사실 절만 증상으로 사용, '조치하고 결과' 문장은 조치·결과로 분리, 구어체 결과 표현 인식."""

    name, is_mock = "rules-1.2", False

    def extract(self, messages: list[Message], ctx: dict) -> dict:
        out: dict[str, FieldValue] = {}
        record_type = "SERVICE_EVENT"
        for m in messages:
            if m.role != "user" or (m.content_blocks or {}).get("kind") == "work_record_confirmation":
                continue
            mid = str(m.message_id)
            for s in _sentences(m.content):
                q = _is_question(s)
                if q:  # 질문 문장: '~는데' 앞의 사실 절만 증상 후보로 쓰고 조치·결과로는 쓰지 않는다
                    fc = FACT_CLAUSE.match(s)
                    if fc and any(w in fc.group(1) for w in ISSUE_WORDS + ["누수", "누액", "Leak", "leak"]) and "symptom" not in out:
                        out["symptom"] = FieldValue(value=fc.group(1).strip(" ,"), status="CONFIRMED", source_message_ids=[mid], note="질문 문장 중 사실 절")
                    continue
                ia = ISSUE_THEN_ACT.match(s)
                if ia and any(w in ia.group(1) for w in ISSUE_WORDS + ["누수", "누액"]) and any(w in ia.group(2) for w in ACTION_WORDS) \
                        and any(d in ia.group(2) for d in DONE_MARKERS) and not ACT_THEN_OUT.match(ia.group(2)):
                    out.setdefault("symptom", FieldValue(value=ia.group(1).strip(" ,"), status="CONFIRMED", source_message_ids=[mid]))
                    out["action"] = FieldValue(value=ia.group(2).strip(" ,."), status="CONFIRMED", source_message_ids=[mid])
                    continue
                if any(w in s for w in ISSUE_WORDS + ["누수", "누액"]) and not any(w in s for w in ("정상이라고", "해결됐", "해결되", "해결했")) and "symptom" not in out:
                    out["symptom"] = FieldValue(value=s, status="CONFIRMED", source_message_ids=[mid])
                ao = ACT_THEN_OUT.match(s)
                if ao and any(w in ao.group(2) for w in OUTCOME_END):  # '조치하고 결과' → 분리
                    out["action"] = FieldValue(value=ao.group(1).strip(" ,"), status="CONFIRMED", source_message_ids=[mid])
                    out["outcome"] = FieldValue(value=ao.group(2).strip(" ,."), status="CONFIRMED", source_message_ids=[mid], note="직원 보고 — 시스템 검증 결과 아님")
                    continue
                if any(w in s for w in ACTION_WORDS) and any(d in s for d in DONE_MARKERS):
                    out["action"] = FieldValue(value=s, status="CONFIRMED", source_message_ids=[mid])
                if any(w in s for w in OUTCOME_WORDS + list(OUTCOME_END)) and (
                        any(k in s for k in ("라고", "받았", "확인", "됐", "되었", "안 됨", "없음")) or re.search(r"(했어|했습니다|됐어|이야|입니다|이래|래|돼)\s*[.!]?$", s)):
                    out["outcome"] = FieldValue(value=s, status="CONFIRMED", source_message_ids=[mid], note="직원 보고 — 시스템 검증 결과 아님")
                if any(w in s for w in FOLLOW_WORDS):
                    out["follow_up"] = FieldValue(value=s, status="CONFIRMED", source_message_ids=[mid])
                mm = re.search(r"원인(?:은|이|은요)?\s*(.+?)(?:\s*(?:인 것 같|같아|로 추정|으로 추정|로 보여|인듯))", s)
                if mm and "모르" not in s:
                    out["suspected_cause"] = FieldValue(value=mm.group(1).strip(" .,"), status="CONFIRMED", source_message_ids=[mid])
                mc = re.search(r"원인(?:은|이)\s*(.+?)(?:\s*(?:으로|로)\s*확인|(?:으로|로)\s*확정)", s)
                if mc:
                    out["confirmed_cause"] = FieldValue(value=mc.group(1).strip(" .,"), status="CONFIRMED", source_message_ids=[mid])
                ms = re.search(r"(?:담당(?:자)?|작업자|방문자)\s*(?:은|는|:)?\s*([가-힣]{2,4})", s)
                if ms:
                    out["staff"] = FieldValue(value=ms.group(1), status="CONFIRMED", source_message_ids=[mid])
                dm = DATE_RE.search(s)
                if dm:
                    out["occurred_at"] = FieldValue(value=f"{int(dm.group(1)):04d}-{int(dm.group(2)):02d}-{int(dm.group(3)):02d}", status="CONFIRMED", source_message_ids=[mid])
                else:
                    for w, off in REL_DATES.items():
                        if w in s and "occurred_at" not in out:
                            d = (m.created_at.astimezone(KST) + timedelta(days=off)).date()
                            out["occurred_at"] = FieldValue(value=d.isoformat(), status="CONFIRMED", source_message_ids=[mid], note=f"'{w}' 기준 메시지 시각으로 환산")
                if "qc" in s.lower() or "정도관리" in s:
                    record_type = "QC_ISSUE"
                if any(w in s for w in ("문의", "상담", "통화")) and record_type == "SERVICE_EVENT":
                    record_type = "CONSULTATION"
        if ctx.get("customer"):
            c = ctx["customer"]
            out["customer"] = FieldValue(value=c["name"] + (f" ({c['region']})" if c.get("region") else ""), status="SYSTEM_IDENTIFIED", note="서버 DB 거래처 식별")
        if ctx.get("device"):
            d = ctx["device"]
            out["device_model"] = FieldValue(value=d["model"], status="SYSTEM_IDENTIFIED", note="서버 DB 장비 식별")
            out["serial_no"] = FieldValue(value=d["serial_no"], status="SYSTEM_IDENTIFIED", note="서버 DB 장비 식별")
        elif ctx.get("model_only"):
            out["device_model"] = FieldValue(value=ctx["model_only"], status="CONFIRMED", source_message_ids=ctx.get("model_msg", []) or ["context"], note="일련번호 미확인")
        out["record_type"] = record_type
        return out


class AnthropicStructuredExtractor:
    """5단계: Claude Opus 5.5 Structured Output (output_config.format = json_schema(WorkRecordData)).
    서버가 결과를 동일 Pydantic 모델로 재검증하고, 원문 근거 없는 CONFIRMED 값은 UNCONFIRMED 로 강등한다. 현재 차단."""

    name, is_mock = "anthropic-structured-output", False

    def extract(self, messages, ctx):
        raise RuntimeError("PROVIDER_DISABLED: 5단계 승인 후 연결")


def has_report(msg: Message) -> bool:
    """Only a reported service fact or explicit record request opens a service draft."""
    if (msg.content_blocks or {}).get("choice"):
        return False
    ext = RulesExtractor().extract([msg], {})
    return any(k in ext for k in ("symptom", "action", "outcome", "suspected_cause", "confirmed_cause")) or any(
        w in (msg.content or "") for w in ("기록해", "저장해"))


def extractor():
    return RulesExtractor()


# ------------------------------------------------------------------ staging operations
def current(db: Session, session_id) -> SessionWorkRecord | None:
    return db.scalar(select(SessionWorkRecord).where(SessionWorkRecord.session_id == session_id).order_by(SessionWorkRecord.seq.desc()).limit(1))


def _open_record(db: Session, sess: ChatSession) -> SessionWorkRecord:
    rec = current(db, sess.session_id)
    if rec and rec.status in ("DRAFT", "NEEDS_INPUT", "FAILED"):
        return rec
    seq = (rec.seq + 1) if rec else 1
    rec = SessionWorkRecord(org_id=sess.org_id, session_id=sess.session_id, user_id=sess.user_id, seq=seq, version=0, schema_version=SCHEMA_VERSION,
                            data=WorkRecordData().model_dump(), extractor=extractor().name, extractor_is_mock=extractor().is_mock, status="DRAFT")
    db.add(rec)
    db.flush()
    return rec


def _messages_since(db: Session, sess: ChatSession, rec: SessionWorkRecord) -> list[Message]:
    q = select(Message).where(Message.session_id == sess.session_id).order_by(Message.seq)
    if rec.seq > 1:
        prev = db.scalar(select(SessionWorkRecord).where(SessionWorkRecord.session_id == sess.session_id, SessionWorkRecord.seq == rec.seq - 1))
        if prev:
            q = q.where(Message.created_at > prev.updated_at)
    return list(db.scalars(q))


def update_from_conversation(db: Session, sess: ChatSession, ctx: dict, run_id=None) -> SessionWorkRecord:
    """대화 턴마다 호출: 추출 결과를 기존 기록과 병합 (STAFF_EDITED 는 유지). 변경 시에만 새 버전."""
    rec = _open_record(db, sess)
    msgs = _messages_since(db, sess, rec)
    ext = extractor().extract(msgs, ctx)
    data = WorkRecordData.model_validate(rec.data).model_dump()
    changed = []
    for k, _ in FIELDS:
        new = ext.get(k)
        if not new:
            continue
        old = data.get(k) or {}
        if old.get("status") == "STAFF_EDITED":
            continue
        nd = new.model_dump()
        if nd != old:
            data[k] = nd
            changed.append(k)
    if ext.get("record_type") and data.get("record_type") != ext["record_type"] and data.get("record_type") in (None, "SERVICE_EVENT"):
        data["record_type"] = ext["record_type"]
        changed.append("record_type")
    if ctx.get("customer") and (data.get("customer") or {}).get("status") != "STAFF_EDITED":
        data["customer_id"] = ctx["customer"]["customer_id"]
    if ctx.get("device") and (data.get("serial_no") or {}).get("status") != "STAFF_EDITED":
        data["device_id"] = ctx["device"]["device_id"]
    if (data.get("outcome") or {}).get("value"):
        data["outcome_verification"] = "STAFF_REPORTED"
    data["raw_message_ids"] = [str(m.message_id) for m in msgs if m.role == "user"]
    WorkRecordData.model_validate(data)  # JSON Schema 검증
    if changed or rec.version == 0:
        rec.version += 1
        rec.data = data
        db.add(SessionWorkRecordRevision(work_record_id=rec.work_record_id, version=rec.version, actor="EXTRACTOR", run_id=run_id, data=data,
                                         changed_fields=changed, note=extractor().name))
    db.flush()
    return rec


def staff_edit(db: Session, rec: SessionWorkRecord, user, edits: dict, expected_version: int | None) -> SessionWorkRecord:
    if rec.status not in ("DRAFT", "NEEDS_INPUT", "FAILED"):
        raise ValueError(f"{rec.status} 상태 기록은 수정할 수 없습니다 (제출 후 새 기록이 시작됩니다)")
    if expected_version is not None and expected_version != rec.version:
        raise ValueError("VERSION_CONFLICT: 다른 갱신이 있었습니다. 새로고침 후 수정하세요")
    data = dict(rec.data)
    changed = []
    for k, v in edits.items():
        if k == "record_type":
            data["record_type"] = v
            changed.append(k)
            continue
        if k not in FIELD_LABELS:
            raise ValueError(f"알 수 없는 필드: {k}")
        val = (v or "").strip() or None if isinstance(v, (str, type(None))) else str(v)
        data[k] = {"value": val, "status": "STAFF_EDITED" if val else "UNCONFIRMED", "source_message_ids": [], "note": "직원 수정" if val else None}
        if k == "customer":
            data["customer_id"] = None  # 직원이 텍스트로 고친 거래처는 제출 검증에서 재식별
        if k == "serial_no":
            data["device_id"] = None
        changed.append(k)
    WorkRecordData.model_validate(data)
    rec.version += 1
    rec.data = data
    db.add(SessionWorkRecordRevision(work_record_id=rec.work_record_id, version=rec.version, actor="STAFF", actor_user_id=user.user_id, data=data, changed_fields=changed))
    db.flush()
    return rec


def submit(db: Session, rec: SessionWorkRecord, user) -> "uuid.UUID":
    """제출: 확인 메시지(원본 보존) 생성 → record_candidates(CHAT) 로 규칙 검증. 정본에는 쓰지 않는다."""
    from .. import candidates as svc
    from ..identify import resolve_customer, resolve_device
    from ..ingest.extract import split_hospital

    if rec.status not in ("DRAFT", "NEEDS_INPUT", "FAILED"):
        raise ValueError(f"{rec.status} 상태 기록은 제출할 수 없습니다")
    data = WorkRecordData.model_validate(rec.data)
    sess = db.get(ChatSession, rec.session_id)
    lines = [f"{FIELD_LABELS[k]}: {getattr(data, k).value}" for k, _ in FIELDS if getattr(data, k).value]
    seq = (db.scalar(select(func.max(Message.seq)).where(Message.session_id == sess.session_id)) or 0) + 1
    confirm = Message(session_id=sess.session_id, seq=seq, role="user", content="[업무 기록 확인 제출]\n" + "\n".join(lines),
                      content_blocks={"kind": "work_record_confirmation", "work_record_id": str(rec.work_record_id), "version": rec.version})
    db.add(confirm)
    db.flush()
    cid_line = {ln.split(":", 1)[0]: ln for ln in lines}
    mapping = {"visit_date": "occurred_at", "hospital": "customer", "model": "device_model", "serial": "serial_no", "technician": "staff",
               "symptom": "symptom", "suspected_cause": "suspected_cause", "confirmed_cause": "confirmed_cause", "action": "action",
               "outcome": "outcome", "follow_up": "follow_up"}
    from ..integration import normalize

    fields = {}
    for cand_field, wr_field in mapping.items():
        fv = getattr(data, wr_field)
        if fv.value:
            # raw = 직원·AI 가 쓴 그대로(원본 보존). 정리 값: 날짜는 YYYY-MM-DD(해석 불가면 비움 → 검증 EXT-02 '방문일 해석 불가'),
            # 서술은 줄 나눔 유지·줄 안 공백 정리. 모델·S/N 은 식별·등록 단계가 같은 규칙으로 비교하므로 그대로 둔다.
            # (이전에는 정리 값=원문이라 '2026.12.08' 이 검증은 통과하고 직접 등록에서 SOURCE_VALUE_MISMATCH 로 막혔다 — 2026-12-08 운영)
            norm = fv.value if cand_field in ("model", "serial") else normalize(db, sess.org_id, "SERVICE_REPORT", cand_field, fv.value)
            fields[cand_field] = {"raw": fv.value, "normalized": norm, "source_text": cid_line.get(FIELD_LABELS[wr_field]), "source_ref": str(confirm.message_id)}
    # 식별: 서버 식별값이 있으면 사용, 직원 수정 텍스트면 재식별 (추론 매칭은 검증에서 차단)
    ident, customer_id, device_id = {}, None, None
    if data.customer_id:
        c = db.get(Customer, uuid.UUID(data.customer_id))
        customer_id = c.customer_id
        ident["customer"] = {"status": "OK", "customer_id": data.customer_id, "method": "SESSION_CONTEXT"}
        ident["customer_confirmed"] = True
    elif data.customer.value:
        name, region = split_hospital(data.customer.value)
        r = resolve_customer(db, sess.org_id, name, region)
        ident["customer"] = r
        customer_id = uuid.UUID(r["customer_id"]) if r["status"] == "OK" else None
    if data.device_id:
        d = db.get(Device, uuid.UUID(data.device_id))
        device_id = d.device_id
        ident["device"] = {"status": "OK", "device_id": data.device_id, "method": "SESSION_CONTEXT", "candidates": []}
        if customer_id and d.customer_id != customer_id:
            ident["device"]["conflict"] = "SERIAL_BELONGS_TO_OTHER_CUSTOMER"
        ident["device_confirmed"] = True
    elif data.serial_no.value:
        r = resolve_device(db, sess.org_id, customer_id, data.device_model.value, data.serial_no.value)
        ident["device"] = r
        device_id = uuid.UUID(r["device_id"]) if r["status"] == "OK" else None
    msg_ids = list(dict.fromkeys(data.raw_message_ids + [str(confirm.message_id)]))
    if rec.candidate_id:  # 재제출: 이전 후보는 보존하되 SUPERSEDED
        from ..models import RecordCandidate

        old = db.get(RecordCandidate, rec.candidate_id)
        if old and old.status not in ("APPROVED", "REGISTERED", "REJECTED"):
            old.status, old.change_reason = "SUPERSEDED", "직원 재제출"
    cand = svc.create_from_chat(db, org_id=sess.org_id, session_id=sess.session_id, user_id=user.user_id, fields=fields, message_ids=msg_ids,
                                customer_id=customer_id, device_id=device_id, ident=ident)
    rec.candidate_id = cand.candidate_id
    rec.status = {"VERIFIED": "VERIFIED", "NEEDS_INPUT": "NEEDS_INPUT", "FAILED": "FAILED"}.get(cand.status, "SUBMITTED")
    if rec.status == "VERIFIED":
        rec.status = "SUBMITTED"  # 관리자 승인 대기
    db.flush()
    return cand.candidate_id
