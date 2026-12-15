"""v2.4 서비스리포트 사후 검수(Owner 2026-12-15 통화, 기획서 v2.4 §2·§18.2·C18).

- Gemini 가 직원 자료를 등록하면 승인 없이 바로 사내 DB(direct_records.register). 관리자·Owner 승인 단계는 없다.
- 대신 Hermes 사후 검수는 항상 필수: 등록을 만든 직원–Gemini 대화와 원본(첨부 쪽 이미지)을 보고 DB 값과 대조한다.
  등록 모델(Gemini)과 검수 모델(Hermes)이 다른 것이 독립 검수의 조건.
- Hermes 는 승인하지 않는다. 바뀌는 값은 등록 검수 상태(review_status: PENDING_AI → AI_REVIEWED | REVIEW_REQUIRED)와 감사 기록뿐.
- 문제가 있으면 등록한 담당 직원의 에이전트 탭에 '확인 요청'(직원 질문 경로 재사용, ref=review:<candidate_id>)을 보낸다.
  직원이 리포트를 고치고 답하면 다시 PENDING_AI 로 돌아가 Hermes 가 재검수한다.
- Hermes 가 확실한 오류를 직접 고치는 범위는 Owner 미정(§19-D15) → 여기서는 안내만, 수정은 직원.
- migration 없음(record_registrations.review_status, work_jobs RECORD_REVIEW, practical_tasks QUESTION 재사용).
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from .audit import audit
from .models import (CalEvent, ChatSession, Customer, Device, Document, Message, QcResult, RecordCandidate, RecordRegistration,
                     ServiceReport, User, WorkJob)

PENDING, OK, FLAGGED = "PENDING_AI", "AI_REVIEWED", "REVIEW_REQUIRED"   # 0017 check 제약 값 그대로(migration 없음)
REF = "review:"


class ReviewError(ValueError):
    pass


def _code(db, reg: RecordRegistration) -> str:
    if reg.report_id:
        r = db.get(ServiceReport, reg.report_id)
        return f"SR-{r.report_no:04d}" if r else "SR-?"
    return "QC" if reg.qc_id else "CAL" if reg.cal_id else "REC"


def pending(db, org_id, limit: int = 20) -> list[dict]:
    """검수 대기(PENDING_AI) 등록 — 오래된 것부터."""
    rows = list(db.scalars(select(RecordRegistration).where(RecordRegistration.org_id == org_id, RecordRegistration.review_status == PENDING)
                           .order_by(RecordRegistration.registered_at).limit(limit)))
    out = []
    for reg in rows:
        c = db.get(RecordCandidate, reg.candidate_id)
        u = db.get(User, reg.registered_by)
        doc = db.get(Document, c.document_id) if c and c.document_id else None
        out.append({"candidate_id": str(reg.candidate_id), "code": _code(db, reg), "record_type": c.record_type if c else None,
                    "registered_by": u.name if u else None, "registered_at": reg.registered_at.isoformat() if reg.registered_at else None,
                    "has_conversation": bool(reg.session_id), "document": f"DOC-{doc.doc_no:04d}" if doc else None,
                    "document_id": str(doc.document_id) if doc else None})
    return out


def source(db, org_id, reader: User, candidate_id) -> dict:
    """검수 재료: 등록된 DB 값 + 등록을 만든 업무 대화(가림 처리) + 원본 문서 쪽 번호(view_page 로 보기). 접근은 감사 기록."""
    from .hermes_bridge import redact
    reg = db.get(RecordRegistration, uuid.UUID(str(candidate_id)))
    if not reg or reg.org_id != org_id:
        raise ReviewError("등록을 찾을 수 없습니다")
    c = db.get(RecordCandidate, reg.candidate_id)
    cust = db.get(Customer, reg.customer_id)
    dev = db.get(Device, reg.device_id) if reg.device_id else None
    values: dict = {"customer": cust.canonical_name if cust else None, "device": f"{dev.model} {dev.serial_no}" if dev else None}
    if reg.report_id:
        r = db.get(ServiceReport, reg.report_id)
        values |= {"code": f"SR-{r.report_no:04d}", "report_id": str(r.report_id), "revision": r.revision,
                   "occurred_at": r.occurred_at.isoformat(), "technician": r.technician,
                   **{k: getattr(r, k) for k in ("symptom", "suspected_cause", "confirmed_cause", "action", "outcome", "follow_up")}}
    elif reg.qc_id:
        q = db.get(QcResult, reg.qc_id)
        values |= {"qc": {"measured_at": q.measured_at.isoformat(), "analyte": q.analyte, "level": q.level, "lot": q.lot,
                          "value": q.value_raw or (str(q.value) if q.value is not None else None), "unit": q.unit, "page_no": q.page_no}}
    elif reg.cal_id:
        e = db.get(CalEvent, reg.cal_id)
        values |= {"cal": {"performed_at": e.performed_at.isoformat(), "analyte": e.analyte, "lot": e.lot, "result": e.result, "page_no": e.page_no}}
    msgs, masked = [], 0
    ev_ids = evidence_message_ids(db, reg)   # 지시서 §9.5: 등록 근거 메시지만(등록과 무관한 개인 대화는 읽지 않음)
    if reg.session_id:
        q = select(Message).where(Message.session_id == reg.session_id)
        if ev_ids:
            q = q.where(Message.message_id.in_(ev_ids))
        else:   # 근거 ID 가 없는 예전 등록: 등록 직전 대화 30개로 한정
            q = q.where(Message.created_at <= reg.registered_at).order_by(Message.seq.desc()).limit(30)
        rows = sorted(db.scalars(q).all(), key=lambda m: m.seq)
        for m in rows:
            txt, n = redact(m.content or "")
            masked += n
            msgs.append({"message_id": str(m.message_id), "seq": m.seq, "role": m.role, "content": txt})
    doc = db.get(Document, c.document_id) if c and c.document_id else None
    rep = db.get(ServiceReport, reg.report_id) if reg.report_id else None
    audit(db, org_id=org_id, actor_id=reader.user_id, action="hermes.post_review.read", target_type="record_registration",
          target_id=reg.candidate_id, detail={"messages": len(msgs), "masked": masked})
    return {"candidate_id": str(reg.candidate_id), "record_type": c.record_type if c else None, "review_status": reg.review_status,
            "version": reg.version, "candidate_version": c.version if c else None, "report_revision": rep.revision if rep else None,
            "values": values, "messages": msgs, "evidence_message_ids": [str(x) for x in ev_ids], "masked": masked,
            "document": {"document_id": str(doc.document_id), "code": f"DOC-{doc.doc_no:04d}", "filename": doc.filename,
                         "pages": doc.page_count, "sha256": doc.sha256} if doc else None,
            "history": history(db, reg),
            "how": "대화·원본(document 가 있으면 view_page 로 쪽 이미지)과 values 를 대조한다. 원문과 다른 값·원문에 없는 값만 문제로 든다. "
                   "빈 값은 문제가 아니다. 판정은 owner_action post_review {candidate_id, report_revision(여기 값 그대로), verdict: OK|ISSUES, issues:[{field, problem, suggestion}], pages?:[본 쪽]}. "
                   "판정 직전에 서버가 개정 번호를 다시 확인해 그 사이 수정됐으면 거절한다(다시 읽고 검수). "
                   "Hermes 는 승인하지 않고 고치지 않는다 — 문제는 등록한 직원 에이전트 탭으로 확인 요청이 간다."}


def _close_jobs(db, reg: RecordRegistration):
    for j in db.scalars(select(WorkJob).where(WorkJob.org_id == reg.org_id, WorkJob.kind == "RECORD_REVIEW", WorkJob.ref_id == reg.candidate_id,
                                              WorkJob.status.in_(("QUEUED", "RUNNING")))):
        j.status, j.completed_at = "SUCCEEDED", datetime.now(timezone.utc)


def record(db, reviewer: User, candidate_id, verdict: str, issues: list | None = None, note: str = "", report_revision=None,
           pages: list | None = None) -> dict:
    """Hermes 판정 기록. OK → AI_REVIEWED. ISSUES → REVIEW_REQUIRED + 등록 직원에게 확인 요청(에이전트 탭).
    지시서 §5: 판정 저장 직전에 리포트 개정 번호를 다시 확인 — Hermes 가 읽은 개정(report_revision)과 다르면 거절(다시 읽고 검수)."""
    from . import staff_questions as sq
    verdict = (verdict or "").upper()
    if verdict not in ("OK", "ISSUES"):
        raise ReviewError("verdict 는 OK 또는 ISSUES")
    reg = db.get(RecordRegistration, uuid.UUID(str(candidate_id)), with_for_update=True)
    if not reg or reg.org_id != reviewer.org_id:
        raise ReviewError("등록을 찾을 수 없습니다")
    if reg.review_status != PENDING:
        return {"candidate_id": str(reg.candidate_id), "review_status": reg.review_status, "skipped": "이미 검수됨(다시 대기로 돌아오면 재검수)"}
    rep = db.get(ServiceReport, reg.report_id, with_for_update=True) if reg.report_id else None
    if rep is not None:
        if report_revision is None:
            raise ReviewError("report_revision 이 필요합니다 — read_registration_source 의 report_revision 값을 그대로 보내세요")
        if int(report_revision) != rep.revision:
            raise ReviewError(f"STALE_REVISION: 검수한 개정 {report_revision} ≠ 현재 개정 {rep.revision} — 다시 읽고 검수하세요")
    items = [{"field": str(i.get("field") or "")[:60], "problem": str(i.get("problem") or "")[:300], "suggestion": str(i.get("suggestion") or "")[:300]}
             for i in (issues or []) if isinstance(i, dict) and (i.get("problem") or i.get("field"))][:10]
    if verdict == "ISSUES" and not items:
        raise ReviewError("ISSUES 에는 issues(무엇이 문제인지)가 1건 이상 필요")
    code = _code(db, reg)
    out = {"candidate_id": str(reg.candidate_id), "code": code}
    if verdict == "OK":
        reg.review_status = OK
    else:
        reg.review_status = FLAGGED
        staff = db.get(User, reg.registered_by)
        lines = "\n".join(f"- {i['field'] or '내용'}: {i['problem']}" + (f" → 제안: {i['suggestion']}" if i["suggestion"] else "") for i in items)
        link = f"/reports/{reg.report_id}" if reg.report_id else ""
        ctx = (f"Hermes 사후 검수에서 {code} 에 원본·대화와 다른 부분이 보였습니다.\n{lines}\n"
               + (f"리포트 열기: {link}\n" if link else "") + "확인하고 필요하면 리포트를 고친 뒤 '수정했어요' 또는 '맞게 적혀 있어요'로 답해 주세요."
               + (f"\n메모: {note[:500]}" if note else ""))
        if staff and staff.active:
            t = sq.ask(db, reviewer, staff, f"[검수 확인 요청] {code} 문서에 확인이 필요합니다", ctx, f"{REF}{reg.candidate_id}")
            out["question_task_id"] = str(t.task_id)
            out["sent_to"] = staff.name
        else:
            out["sent_to"] = None
            out["note"] = "등록 직원이 비활성 — Owner 확인 필요"
    _close_jobs(db, reg)
    c = db.get(RecordCandidate, reg.candidate_id)
    doc = db.get(Document, c.document_id) if c and c.document_id else None
    from datetime import datetime as _dt, timezone as _tz
    audit(db, org_id=reg.org_id, actor_id=reviewer.user_id, action="hermes.post_review", target_type="record_registration",
          target_id=reg.candidate_id, status=reg.review_status,
          detail={"version": reg.version, "code": code, "issues": items, "reviewer": "hermes", "model": "hermes(Claude)",
                  "report_id": str(reg.report_id) if reg.report_id else None, "report_revision": rep.revision if rep else None,
                  "candidate_version": c.version if c else None, "document_id": str(doc.document_id) if doc else None,
                  "document_sha256": doc.sha256 if doc else None, "pages": [int(x) for x in (pages or []) if str(x).isdigit()][:30],
                  "evidence_message_ids": [str(x) for x in evidence_message_ids(db, reg)][:50], "reviewed_at": _dt.now(_tz.utc).isoformat()})
    db.flush()
    return out | {"review_status": reg.review_status, "issues": items}


def on_answer(db, task) -> None:
    """직원이 검수 확인 요청에 답하면 그 등록을 다시 검수 대기로(Hermes 재검수 → 고쳐졌으면 REVIEWED)."""
    ref = task.follow_up or ""
    if not ref.startswith(REF):
        return
    try:
        reg = db.get(RecordRegistration, uuid.UUID(ref[len(REF):]), with_for_update=True)
    except ValueError:
        return
    if reg and reg.org_id == task.org_id:
        rep = db.get(ServiceReport, reg.report_id) if reg.report_id else None
        flagged_rev = _last_review_revision(db, reg)
        edited = bool(rep and flagged_rev is not None and rep.revision != flagged_rev)
        # 지시서 §5: '답만 함'과 '실제 수정'을 구분해 기록. 어느 쪽이든 최신 개정으로 Hermes 재검수(답한 내용은 history 로 전달)
        audit(db, org_id=reg.org_id, actor_id=task.assignee_id, action="post_review.staff_answer", target_type="record_registration",
              target_id=reg.candidate_id, detail={"answer_chars": len(task.result or ""), "edited": edited,
                                                  "report_revision": rep.revision if rep else None, "flagged_revision": flagged_rev})
        if reg.review_status == FLAGGED:
            reg.review_status = PENDING


def summary(db, org_id) -> dict:
    from sqlalchemy import func
    rows = db.execute(select(RecordRegistration.review_status, func.count()).where(RecordRegistration.org_id == org_id)
                      .group_by(RecordRegistration.review_status)).all()
    return {s: n for s, n in rows}



def evidence_message_ids(db, reg) -> list:
    """등록 근거 메시지(업무 기록의 원본 대화 ID·필드별 근거 ID). 없으면 빈 목록."""
    from .models import SessionWorkRecord
    ids = []
    wr = db.get(SessionWorkRecord, reg.work_record_id) if reg.work_record_id else None
    data = (wr.data or {}) if wr else {}
    for x in data.get("raw_message_ids") or []:
        ids.append(x)
    for v in data.values():
        if isinstance(v, dict):
            ids.extend(v.get("source_message_ids") or [])
    out = []
    for x in ids:
        try:
            u = uuid.UUID(str(x))
        except ValueError:
            continue
        if u not in out:
            out.append(u)
    return out


def _last_review_revision(db, reg):
    from .models import AuditLog
    a = db.scalar(select(AuditLog).where(AuditLog.action == "hermes.post_review", AuditLog.target_id == str(reg.candidate_id))
                  .order_by(AuditLog.audit_id.desc()).limit(1))
    return (a.detail or {}).get("report_revision") if a else None


def history(db, reg) -> list[dict]:
    """이 등록의 검수 이력(판정·직원 답·개정 변경) — Hermes 재검수 때 맥락."""
    from .models import AuditLog
    rows = db.scalars(select(AuditLog).where(AuditLog.target_id == str(reg.candidate_id),
                                             AuditLog.action.in_(("hermes.post_review", "post_review.staff_answer", "post_review.revision_changed")))
                      .order_by(AuditLog.audit_id))
    out = []
    for a in rows:
        d = a.detail or {}
        out.append({"at": a.created_at.isoformat(), "action": a.action, "status": a.status, "report_revision": d.get("report_revision"),
                    "issues": d.get("issues"), "edited": d.get("edited")})
    return out


def on_report_edit(db, report, actor_id, old_revision: int) -> None:
    """지시서 §5: 검수 끝난(또는 확인 요청 중인) 리포트가 수정되면 이전 판정을 최신 개정에 쓰지 않는다 → 재검수 대기."""
    reg = db.scalar(select(RecordRegistration).where(RecordRegistration.report_id == report.report_id))
    if not reg or reg.review_status == PENDING:
        return
    prev = reg.review_status
    reg.review_status = PENDING
    audit(db, org_id=reg.org_id, actor_id=actor_id, action="post_review.revision_changed", target_type="record_registration",
          target_id=reg.candidate_id, detail={"from_status": prev, "old_revision": old_revision, "report_revision": report.revision})


def stale(db, org_id, hours: int = 24) -> list[dict]:
    """지시서 §4: 검수 대기 시간 초과 — Owner 보고용."""
    from datetime import datetime as _dt, timedelta as _td, timezone as _tz
    cut = _dt.now(_tz.utc) - _td(hours=hours)
    rows = list(db.scalars(select(RecordRegistration).where(RecordRegistration.org_id == org_id, RecordRegistration.review_status == PENDING,
                                                            RecordRegistration.registered_at < cut).order_by(RecordRegistration.registered_at).limit(50)))
    return [{"candidate_id": str(r.candidate_id), "code": _code(db, r), "registered_at": r.registered_at.isoformat()} for r in rows]
