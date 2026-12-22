"""Hermes 작업별 선택 로딩 읽기 도구 (P2-C1).

- Hermes 기본 도구 목록에는 메타 도구 2개(load_tool_group·call_read_tool)만 추가한다. 묶음별 도구 정의는 필요할 때만 불러온다
  (요청당 입력 토큰 절감 — P1-T6 기준 유지).
- 전부 읽기 전용. 임의 SQL 없음. 호출은 tool_calls(caller=HERMES)에 기록. 출력은 hermes_bridge.mcp_call 출구에서
  grounding_guard.scrub_for_hermes 를 지난다(Owner 2026-12-07 B: 웹 결과는 Hermes 이중 검수용으로 전달, 검색 제안 칩만 제거).
- 검수·등록 묶음은 건수·코드·ID 만 돌려준다(업무 원문 없음). CBR 묶음은 기존 총괄 도구 10종 중 읽기 8종을 같은 계산 코드로 노출
  (request_orchestrator_analysis·publish_session_context 는 세션 쓰기라 제외).
"""
import re
import time
import uuid
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import cast, or_, func, select
from sqlalchemy.dialects.postgresql import JSONPATH
from sqlalchemy.orm import Session

from . import cbr
from .models import (Document, FailureCase, FailureItem, RecordCandidate, RecordRegistration, ToolCall, User, ValidationCase, WorkActivity,
                     WorkJob)
from .harness import material_tools as _mat, orchestrator as orch
from .security import allowed_customer_ids


class NoArgs(BaseModel):
    pass


class DaysIn(BaseModel):
    days: int = Field(default=7, ge=1, le=90)


class LimitIn(BaseModel):
    limit: int = Field(default=20, ge=1, le=50)


def _now():
    return datetime.now(timezone.utc)


# ------------------------------------------------------------------ 검수·차단
def review_queue_summary(db, org, _user, a: NoArgs) -> dict:
    rows = db.execute(select(RecordCandidate.record_type, RecordCandidate.source_type, RecordCandidate.status, func.count(), func.min(RecordCandidate.created_at))
                      .where(RecordCandidate.org_id == org, RecordCandidate.status.in_(("VALIDATING", "VERIFIED", "NEEDS_INPUT", "FAILED")))
                      .group_by(RecordCandidate.record_type, RecordCandidate.source_type, RecordCandidate.status)).all()
    return {"pending": [{"record_type": t, "source_type": s, "status": st, "count": n,
                         "oldest_days": (_now() - oldest).days if oldest else None} for t, s, st, n, oldest in rows],
            "total": sum(r[3] for r in rows)}


def blocked_codes(db, org, _user, a: LimitIn) -> dict:
    """검수 대기 후보의 최신 검증 사례 차단 코드별 건수와 예시 후보 ID(내용 없음)."""
    latest = (select(ValidationCase.candidate_id, func.max(ValidationCase.case_no).label("n"))
              .join(RecordCandidate, RecordCandidate.candidate_id == ValidationCase.candidate_id)
              .where(RecordCandidate.org_id == org, RecordCandidate.status.in_(("NEEDS_INPUT", "FAILED")))
              .group_by(ValidationCase.candidate_id).subquery())
    rows = db.execute(select(FailureItem.code, FailureItem.severity, ValidationCase.candidate_id)
                      .join(ValidationCase, ValidationCase.case_id == FailureItem.case_id)
                      .join(latest, (latest.c.candidate_id == ValidationCase.candidate_id) & (latest.c.n == ValidationCase.case_no))).all()
    agg: dict = {}
    for code, sev, cid in rows:
        e = agg.setdefault(code, {"code": code, "severity": sev, "count": 0, "examples": []})
        e["count"] += 1
        if len(e["examples"]) < 5:
            e["examples"].append(str(cid))
    items = sorted(agg.values(), key=lambda x: -x["count"])[: a.limit]
    return {"codes": items, "candidates_blocked": len({r[2] for r in rows})}


# ------------------------------------------------------------------ 직접 등록·독립 검수
def direct_registrations(db, org, _user, a: DaysIn) -> dict:
    since = _now() - timedelta(days=a.days)
    by = db.execute(select(RecordRegistration.review_status, func.count()).where(RecordRegistration.org_id == org, RecordRegistration.registered_at >= since)
                    .group_by(RecordRegistration.review_status)).all()
    kind = db.execute(select(RecordCandidate.record_type, func.count()).join(RecordRegistration, RecordRegistration.candidate_id == RecordCandidate.candidate_id)
                      .where(RecordRegistration.org_id == org, RecordRegistration.registered_at >= since).group_by(RecordCandidate.record_type)).all()
    recent = db.execute(select(RecordRegistration.candidate_id, RecordRegistration.version, RecordRegistration.review_status, RecordRegistration.registered_at)
                        .where(RecordRegistration.org_id == org).order_by(RecordRegistration.registered_at.desc()).limit(20)).all()
    return {"days": a.days, "by_review_status": {s: n for s, n in by}, "by_record_type": {t: n for t, n in kind},
            "recent": [{"candidate_id": str(c), "version": v, "review_status": s, "registered_at": t.isoformat()} for c, v, s, t in recent]}


def independent_review_status(db, org, _user, a: NoArgs) -> dict:
    act = db.execute(select(WorkActivity.review_status, func.count(), func.min(WorkActivity.updated_at)).where(WorkActivity.org_id == org)
                     .group_by(WorkActivity.review_status)).all()
    reg = db.execute(select(RecordRegistration.review_status, func.count(), func.min(RecordRegistration.registered_at)).where(RecordRegistration.org_id == org)
                     .group_by(RecordRegistration.review_status)).all()
    q = db.execute(select(WorkJob.kind, WorkJob.status, func.count()).where(WorkJob.org_id == org, WorkJob.kind.in_(("AI_REVIEW", "RECORD_REVIEW")))
                   .group_by(WorkJob.kind, WorkJob.status)).all()
    fmt = lambda rows: {s: {"count": n, "oldest_days": (_now() - t).days if t else None} for s, n, t in rows}  # noqa: E731
    return {"work_activities": fmt(act), "registrations": fmt(reg), "review_jobs": [{"kind": k, "status": s, "count": n} for k, s, n in q],
            "note": "독립 검수는 업무 기록을 바꾸지 않고 상태·감사만 남긴다(A32)."}


# ------------------------------------------------------------------ CBR(기존 총괄 도구 10종 중 읽기 8종)
def _allowed(db, user):
    return allowed_customer_ids(db, user)


def cbr_resolve_model(db, org, user, a: orch.ResolveModelIn):
    return cbr.resolve_equipment_model(db, org, a.text)


def cbr_expand_symptom(db, org, user, a: orch.ExpandSymptomIn):
    codes = cbr.classify_symptom(db, org, a.text)
    syms = {s.code: s for s in cbr.symptom_dict(db, org)}
    return {"codes": codes, "labels": [syms[c].label for c in codes if c in syms], "dictionary_version": cbr.dictionary_version(db, org)}


def _agg(db, org, user, a):
    return cbr.aggregate(db, org, _allowed(db, user), a.model, a.symptom_codes, getattr(a, "date_from", None), getattr(a, "date_to", None))


def cbr_similar_cases(db, org, user, a: orch.SimilarCasesIn):
    agg = _agg(db, org, user, a)
    rows = cbr.case_rows(agg, db)[-a.limit:][::-1]
    return {"items": rows, "total_count": agg["stats"]["unique_cases"], "note": "상세 Top-K — 통계 계산에 쓰지 말 것(aggregate 사용)"}


def cbr_failure_history(db, org, user, a: orch.FailureHistoryIn):
    allowed = _allowed(db, user)
    rows = db.scalars(select(FailureCase).where(FailureCase.org_id == org, FailureCase.device_id == a.device_id, FailureCase.customer_id.in_(allowed))
                      .order_by(FailureCase.occurred_at.desc()).limit(50)).all()
    return {"items": [{"case_no": c.case_no, "occurred_at": c.occurred_at.isoformat(), "model": c.model, "symptom_code": c.symptom_code,
                       "error_code": c.error_code, "is_repeat": c.is_repeat, "resolution_status": c.resolution_status,
                       "recurrence_status": c.recurrence_status} for c in rows], "total_count": len(rows)}


def cbr_aggregate(db, org, user, a: orch.AggregateIn):
    agg = _agg(db, org, user, a)
    return {"stats": agg["stats"], "actions": agg["actions"], "params": agg["params"], "approved_only": True}


def cbr_recurrence(db, org, user, a: orch.AggregateIn):
    return {"recurrence": _agg(db, org, user, a)["stats"]["recurrence"]}


def cbr_rank_actions(db, org, user, a: orch.RankIn):
    agg = _agg(db, org, user, a)
    guides, _, old_conf = cbr.guidelines_for(db, org, a.model)
    return {"items": cbr.rank_actions(agg, guides, old_conf, agg["params"]), "rule": "규칙 정렬(AI 판단 아님), 제조사 금지 조치 제외"}


def cbr_validate_sources(db, org, user, a: orch.ValidateIn):
    agg = _agg(db, org, user, a)
    return cbr.validate_sources(db, org, _allowed(db, user), agg, a.model, a.symptom_codes)


# ------------------------------------------------------------------ 일일·중대 오류 보고
def daily_report(db, org, _user, a: NoArgs) -> dict:
    """최근 24시간 운영 요약 + 중대 항목 판정(결정론). 업무 원문 없음."""
    from .backup import summary as backup_summary
    from .hermes_bridge import killed
    since = _now() - timedelta(hours=24)
    jobs = db.execute(select(WorkJob.kind, WorkJob.status, func.count()).where(WorkJob.org_id == org, WorkJob.updated_at >= since,
                                                                               WorkJob.status.in_(("FAILED", "DEAD", "QUARANTINED")))
                      .group_by(WorkJob.kind, WorkJob.status)).all()
    docs_failed = db.scalar(select(func.count()).select_from(Document).where(Document.org_id == org, Document.status == "FAILED", Document.updated_at >= since)) or 0
    new_cands = db.execute(select(RecordCandidate.status, func.count()).where(RecordCandidate.org_id == org, RecordCandidate.created_at >= since)
                           .group_by(RecordCandidate.status)).all()
    regs = db.scalar(select(func.count()).select_from(RecordRegistration).where(RecordRegistration.org_id == org, RecordRegistration.registered_at >= since)) or 0
    bk = backup_summary(db)
    critical = []
    if not bk:
        critical.append("BACKUP_NEVER_RUN")
    else:
        if not bk.get("ok"):
            critical.append("BACKUP_FAILED")
        if _now() - datetime.fromisoformat(bk["last_at"]) > timedelta(hours=30):
            critical.append("BACKUP_STALE")
        lr = bk.get("last_restore")
        if not lr or not lr.get("ok") or _now() - datetime.fromisoformat(lr["at"]) > timedelta(days=8):
            critical.append("RESTORE_CHECK_MISSING_OR_FAILED")
    if any(s == "DEAD" for _, s, _n in jobs):
        critical.append("DEAD_JOBS")
    if killed(db, org):
        critical.append("HERMES_KILLED")
    from . import post_review as _pr
    stale_reviews = _pr.stale(db, org, 24)   # 지시서 §4: 사후 검수 24시간 넘게 대기 → Owner 보고
    if stale_reviews:
        critical.append("POST_REVIEW_OVERDUE")
    from .hermes_changes import recent_changes
    changes = [c for c in recent_changes(db, org, 50) if c["at"] >= since.isoformat()]
    staff_changes = recent_db_changes(db, org, _user, ChangesIn(hours=24, limit=500))
    return {"window_hours": 24, "hermes_changes": changes, "staff_db_changes": {"total": staff_changes["total"], "by_action": staff_changes["by_action"]}, "failed_jobs": [{"kind": k, "status": s, "count": n} for k, s, n in jobs], "failed_documents": docs_failed,
            "new_candidates": {s: n for s, n in new_cands}, "new_registrations": regs, "backup": bk, "critical": critical,
            "post_review_overdue": stale_reviews[:20],
            "severity": "CRITICAL" if critical else "OK"}


# ------------------------------------------------------------------ OD-03 업무 채팅 원문 검수(기본 꺼짐)
class ChatListIn(BaseModel):
    days: int = Field(default=7, ge=1, le=365)
    limit: int = Field(default=20, ge=1, le=100)
    staff_user_id: uuid.UUID | None = None  # 위임 요청한 직원 대화만


class ChatReadIn(BaseModel):
    session_id: uuid.UUID
    limit: int = Field(default=50, ge=1, le=200)


_CRED = re.compile(r"(?i)(비밀\s*번호|패스워드|password|passwd|pw|암호|인증\s*번호|otp|api\s*key|토큰|token)\s*[:=은는이]?\s*\S+")


def _web_msg():
    """웹검색 근거 AI 답변(Gemini 그라운딩 결과 또는 웹 출처가 붙은 답변)."""
    from .models import Message
    jp = lambda path: func.jsonb_path_exists(Message.content_blocks, cast(path, JSONPATH))
    return or_(jp("$.evidence.web.results[0]"), jp("$.evidence.web_sources[0]"))


def _work_session_ids(db, org, since, staff_user_id=None):
    """검수 대상 세션. Owner 2026-12-07 C: 업무 채팅 검수는 웹검색 답변이 있는 세션만(직원 답변 대기 없음 — 검수는 비동기).
    예외: 그 직원이 Hermes 에 위임(ask_hermes)한 작업을 Hermes 가 처리 중이면 그 직원의 보관되지 않은 대화 전체(위임 해결용, REC-03).
    개인 기억(agent_memories)은 어느 경우에도 대상 아님."""
    from .models import ChatSession, Message, SessionWorkRecord
    web = select(Message.session_id).where(Message.role == "assistant", _web_msg())
    q = select(ChatSession.session_id).where(ChatSession.org_id == org, ChatSession.updated_at >= since)
    if staff_user_id and _delegation_open(db, org, staff_user_id):   # REC-03: 위임 처리 중에는 그 직원의 보관되지 않은 대화 전체
        return q.where(ChatSession.user_id == staff_user_id, ChatSession.archived.is_(False))
    return q.where(ChatSession.session_id.in_(web))


def _delegation_open(db, org, staff_user_id) -> bool:
    from .models import WorkJob
    return bool(db.scalar(select(func.count()).select_from(WorkJob).where(
        WorkJob.org_id == org, WorkJob.kind == "HERMES_DELEGATE", WorkJob.user_id == staff_user_id, WorkJob.status == "RUNNING", WorkJob.lease_until > func.now())))   # Hermes 가 지금 처리 중인 위임만


def _enabled():
    from .config import get_settings
    if not get_settings().hermes_chat_review_enabled:
        raise ValueError("업무 채팅 원문 검수는 꺼져 있습니다(직원 고지 확인 후 Owner 가 HERMES_CHAT_REVIEW_ENABLED 로 켬)")


def list_work_chats(db, org, user, a: ChatListIn) -> dict:
    _enabled()
    from .models import ChatSession, Message
    since = _now() - timedelta(days=a.days)
    rows = db.execute(select(ChatSession.session_id, ChatSession.title, ChatSession.updated_at, User.name, func.count(Message.message_id))
                      .join(User, User.user_id == ChatSession.user_id).join(Message, Message.session_id == ChatSession.session_id)
                      .where(ChatSession.session_id.in_(_work_session_ids(db, org, since, a.staff_user_id)),
                             *([ChatSession.user_id == a.staff_user_id] if a.staff_user_id else []))
                      .group_by(ChatSession.session_id, ChatSession.title, ChatSession.updated_at, User.name)
                      .order_by(ChatSession.updated_at.desc()).limit(a.limit)).all()
    deleg = bool(a.staff_user_id and _delegation_open(db, org, a.staff_user_id))
    return {"items": [{"session_id": str(i), "title": t, "updated_at": u.isoformat(), "staff": n, "messages": c} for i, t, u, n, c in rows],
            "scope": ("위임 처리 중인 직원의 대화 전체" if deleg else "웹검색 답변이 있는 세션만(Owner 2026-12-07 C)") + ". 개인 메모·업무 외 세션 제외"}


def read_work_chat(db, org, user, a: ChatReadIn) -> dict:
    """검수 대상 세션 원문(접근 감사). 기본은 웹검색 답변과 그 질문만(C), 위임 진행 중이면 그 직원 세션 전체.
    인증정보·연락처 가림. 웹 근거 답변 본문은 Hermes 에 보낸다(B: Gemini·Hermes 이중 검수, 기억·스킬 저장 금지). 개인 메모는 대상 아님."""
    _enabled()
    from .audit import audit
    from .harness import grounding_guard
    from .hermes_bridge import redact
    from .models import Message
    from .models import ChatSession
    sess = db.get(ChatSession, a.session_id)
    if not sess or sess.org_id != org:
        raise ValueError("검수 범위 밖 세션입니다")
    deleg = _delegation_open(db, org, sess.user_id)
    work = _work_session_ids(db, org, _now() - timedelta(days=3650), sess.user_id if deleg else None).where(ChatSession.session_id == a.session_id)
    if not db.scalar(select(func.count()).select_from(work.subquery())):
        raise ValueError("웹검색 답변이 없는 세션은 열람할 수 없습니다(검수 범위 밖, Owner 2026-12-07 C)")
    msgs = db.scalars(select(Message).where(Message.session_id == a.session_id).order_by(Message.seq.desc()).limit(a.limit)).all()[::-1]
    if not deleg:   # 웹검색 답변과 바로 앞 질문만
        keep, prev = [], None
        for m in msgs:
            if m.role == "assistant" and grounding_guard.is_grounded(m.content_blocks):
                keep += ([prev] if prev is not None and prev.role == "user" else []) + [m]
            prev = m
        msgs = keep
    out, masked = [], 0
    for m in msgs:
        txt, n = redact(m.content or "")
        txt, k = _CRED.subn(lambda mm: mm.group(1) + " [인증정보]", txt)
        masked += n + k
        item = {"seq": m.seq, "role": m.role, "content": txt, "created_at": m.created_at.isoformat()}
        if m.role == "assistant" and grounding_guard.is_grounded(m.content_blocks):
            item["web"] = True
            item["hermes_verification"] = (m.content_blocks or {}).get("hermes_verification")
        out.append(item)
    audit(db, org_id=org, actor_id=user.user_id, action="hermes.chat_review.read", target_type="chat_session", target_id=a.session_id,
          detail={"messages": len(out), "masked": masked, "scope": "DELEGATION" if deleg else "WEB_ONLY"})
    return {"session_id": str(a.session_id), "messages": out, "masked": masked,
            "rule": "웹 내용은 검수 판정에만 사용. Hermes 기억·스킬 저장 금지(Google 약관)."}


# ------------------------------------------------------------------ SR 분리 판독(Owner 2026-12-11: 직원이 'CRP건·CRE건 따로' 요청했는데 한 건으로 뭉친 리포트)
_SPLIT_HINT = re.compile(r"따로|각각|별도|분리|나눠|나누어|두\s*건|2\s*건|건\s*별|건씩")


class ReportSourceIn(BaseModel):
    report: str = Field(description="리포트 번호(SR-0002) 또는 report_id")
    limit: int = Field(default=80, ge=1, le=200)


class MergeScanIn(BaseModel):
    days: int = Field(default=60, ge=1, le=365)
    limit: int = Field(default=30, ge=1, le=100)


def _report_by_ref(db, org, ref: str):
    from .models import ServiceReport
    ref = (ref or "").strip()
    m = re.match(r"(?i)^SR-?0*(\d+)$", ref)
    if m:
        r = db.scalar(select(ServiceReport).where(ServiceReport.org_id == org, ServiceReport.report_no == int(m.group(1))))
    else:
        try:
            r = db.get(ServiceReport, uuid.UUID(ref))
        except ValueError:
            r = None
    if not r or r.org_id != org:
        raise ValueError("리포트를 찾을 수 없습니다")
    return r


def read_report_source(db, org, user, a: ReportSourceIn) -> dict:
    """채팅으로 등록된 SR 의 정본 값 + 원본 업무 대화(가림 처리·접근 감사). 분리 판단용."""
    from .audit import audit
    from .hermes_bridge import redact
    from .models import Customer, Device, Message
    r = _report_by_ref(db, org, a.report)
    c, d = db.get(Customer, r.customer_id), (db.get(Device, r.device_id) if r.device_id else None)
    rep = {"code": f"SR-{r.report_no:04d}", "report_id": str(r.report_id), "revision": r.revision, "occurred_at": r.occurred_at.isoformat(),
           "customer": c.canonical_name, "device": f"{d.model} {d.serial_no}" if d else None, "technician": r.technician,
           **{k: getattr(r, k) for k in ("symptom", "suspected_cause", "confirmed_cause", "action", "outcome", "follow_up")},
           "source_type": r.source_type}
    msgs, masked = [], 0
    if r.source_session_id:
        for m in db.scalars(select(Message).where(Message.session_id == r.source_session_id).order_by(Message.seq.desc()).limit(a.limit)).all()[::-1]:
            txt, n = redact(m.content or "")
            txt, k = _CRED.subn(lambda mm: mm.group(1) + " [인증정보]", txt)
            masked += n + k
            msgs.append({"seq": m.seq, "role": m.role, "content": txt})
    audit(db, org_id=org, actor_id=user.user_id, action="hermes.report_source.read", target_type="service_report", target_id=r.report_id,
          detail={"messages": len(msgs), "masked": masked})
    return {"report": rep, "messages": msgs, "masked": masked,
            "how_to_split": "직원이 건별(예: CRP건·CRE건) 따로 작성을 요청했는데 한 리포트에 섞였으면 owner_action split_report 로 "
                            "parts(건마다 symptom·suspected_cause·confirmed_cause·action·outcome·follow_up, 대화에 있는 내용만)를 보낸다. "
                            "첫 번째 건은 기존 리포트 개정, 나머지는 새 리포트. Owner 지시 중에만 실행된다."}


def find_merged_reports(db, org, user, a: MergeScanIn) -> dict:
    """채팅 등록 SR 중 원본 대화에 '따로·각각·별도·분리·두 건' 요청이 있는 것(분리 판독 후보). 판정은 Hermes 가 원문을 읽고 한다."""
    from .models import Message, ServiceReport
    since = _now() - timedelta(days=a.days)
    reps = db.scalars(select(ServiceReport).where(ServiceReport.org_id == org, ServiceReport.source_session_id.is_not(None),
                                                  or_(ServiceReport.approved_at >= since, ServiceReport.approved_at.is_(None))).order_by(ServiceReport.report_no.desc()).limit(500)).all()
    out = []
    for r in reps:
        hits = [m.seq for m in db.scalars(select(Message).where(Message.session_id == r.source_session_id, Message.role == "user"))
                if _SPLIT_HINT.search(m.content or "")]
        if hits:
            out.append({"code": f"SR-{r.report_no:04d}", "report_id": str(r.report_id), "split_request_message_seqs": hits[:10]})
        if len(out) >= a.limit:
            break
    return {"candidates": out, "checked": len(reps), "next": "read_report_source 로 원문을 읽고, 실제로 섞였으면 split_report 로 분리 후 Owner 에게 보고"}


# ------------------------------------------------------------------ 직원 DB 변경 보고(Owner 2026-12-07: 거래처 DB 권한 전 직원 허용 → 변경 내용은 Hermes 가 Owner 에게 전달)
DB_CHANGE_ACTIONS = ("master_change.submit", "master_change.direct_create", "master_change.apply", "customer_note.create", "customer_note.deactivate",
                     "candidate.approve", "candidate.revise", "candidate.reject", "candidate.force_approve", "candidate.discard", "record.direct_register",
                     "report.revise", "report.edit", "report.direct_sync", "chat_knowledge.save", "chat_knowledge.edit", "chat_knowledge.delete", "work_activity.confirm", "work_activity.participants", "record_material.link", "team_event.create", "team_event.update", "team_event.delete",
                     "team_event.chat_create", "team_event.batch_update", "practical.create", "practical.update", "asset_reconcile.apply",
                     "asset_holding.resolve", "web_finding.save", "user.update", "practice_role.grant", "practice_role.revoke")


class ChangesIn(BaseModel):
    hours: int = Field(default=24, ge=1, le=24 * 31)
    limit: int = Field(default=100, ge=1, le=500)


def recent_db_changes(db, org, _user, a: ChangesIn) -> dict:
    """최근 직원 DB 변경(누가·언제·무엇을·대상). 감사 기록 기준, 변경 상세는 기록된 요약만."""
    from .models import AuditLog
    since = _now() - timedelta(hours=a.hours)
    rows = db.execute(select(AuditLog, User.name).outerjoin(User, User.user_id == AuditLog.actor_id)
                      .where(AuditLog.org_id == org, AuditLog.created_at >= since, AuditLog.action.in_(DB_CHANGE_ACTIONS))
                      .order_by(AuditLog.created_at.desc()).limit(a.limit)).all()
    by: dict = {}
    for r, _n in rows:
        by[r.action] = by.get(r.action, 0) + 1
    return {"hours": a.hours, "total": len(rows), "by_action": by,
            "items": [{"at": r.created_at.isoformat(), "staff": n or "시스템", "action": r.action, "target_type": r.target_type,
                       "target_id": r.target_id, "detail": {k: v for k, v in (r.detail or {}).items() if not isinstance(v, (dict, list))}}
                      for r, n in rows]}


# ------------------------------------------------------------------ 외부 웹 재확인(웹 근거 답변 사후 검증용)
class WebCheckIn(BaseModel):
    query: str = Field(min_length=2, max_length=300)


def web_check(db, org, user, a: WebCheckIn) -> dict:
    """독립 웹 재검색(Gemini Google 검색 grounding, 같은 정제·일일 상한). 검증 목적 — 결과는 판정에만 쓰고 기억·스킬에 저장하지 않는다."""
    from .harness.gemini_web import standalone_search
    r = standalone_search(db, user, a.query)
    return {"status": r.get("status"), "summary": r.get("summary"), "sources": r.get("sources") or [], "message": r.get("message"),
            "rule": "검증 판정에만 사용. Hermes 기억·스킬에 저장 금지(Google 약관: 분석·학습 금지)."}


class AnswerEvidenceIn(BaseModel):
    message_id: uuid.UUID


def get_answer_evidence(db, org, _user, a: AnswerEvidenceIn) -> dict:
    """답변 검증용: 그 답변 본문과 답변이 실제로 받은 회사 DB 조회 결과(웹 결과 제외)."""
    from .hermes_verify import answer_evidence
    return answer_evidence(db, org, a.message_id)


class RegRefIn(BaseModel):
    candidate_id: uuid.UUID


def pending_post_reviews(db, org, _user, a: LimitIn) -> dict:
    """v2.4 사후 검수 대기(Gemini 가 바로 등록한 리포트·QC/Cal) — 오래된 것부터."""
    from . import post_review as pr
    return {"items": pr.pending(db, org, a.limit), "by_status": pr.summary(db, org)}


def read_registration_source(db, org, user, a: RegRefIn) -> dict:
    """검수 재료: 등록된 DB 값 + 등록을 만든 업무 대화(가림·접근 감사) + 원본 문서(view_page 로 쪽 보기)."""
    from . import post_review as pr
    return pr.source(db, org, user, a.candidate_id)


class FeedbackListIn(BaseModel):
    status: str = Field(default="OPEN", pattern="^(OPEN|CLASSIFIED|RESOLVED|CONFIRMED_OK|ALL)$")
    limit: int = Field(default=20, ge=1, le=50)


class OpsSearchIn(BaseModel):
    query: str = Field(default="", max_length=200)
    kind: str | None = Field(default=None, max_length=30)


def answer_feedback(db, org, user, a: FeedbackListIn) -> dict:
    from . import hermes_learning as hl
    items = hl.feedback_items(db, org, user, a.status, a.limit)
    return {"items": items, "total_count": len(items), "causes": hl.CAUSES, "remedies": hl.REMEDIES,
            "rule": "직원이 피드백으로 제출한 답변 한 쌍만. 웹 근거 답변 본문은 받지 않으며 기억·스킬에 저장 금지. 평가 데이터는 인사 평가에 쓰지 않음."}


def feedback_repeats(db, org, _user, a: DaysIn) -> dict:
    from . import hermes_learning as hl
    return hl.repeats(db, org, a.days)


def tool_gap_signals(db, org, _user, a: DaysIn) -> dict:
    from . import hermes_learning as hl
    return hl.tool_gap_signals(db, org, a.days)


def skills_list(db, org, _user, _a: NoArgs) -> dict:
    from . import hermes_learning as hl
    return {"items": hl.skills(db, org, include_history=True),
            "rule": "활성(ACTIVE) 버전 절차를 따른다. 새 절차는 owner_action skill_propose → 격리 평가 skill_evaluate → Owner 승인(화면)으로 활성."}


def ops_memory_search(db, org, _user, a: OpsSearchIn) -> dict:
    from . import hermes_learning as hl
    return {"items": hl.ops_search(db, org, a.query, a.kind)}


def proposals(db, org, _user, a: LimitIn) -> dict:
    from .hermes_bridge import TASK_KIND, task_dict
    rows = db.scalars(select(WorkJob).where(WorkJob.org_id == org, WorkJob.kind == TASK_KIND).order_by(WorkJob.created_at.desc()).limit(a.limit))
    return {"items": [task_dict(j) | {"stage": (j.checkpoint or {}).get("stage"), "proposal": (j.checkpoint or {}).get("proposal")} for j in rows]}


# ------------------------------------------------------------------ 묶음 정의
GROUPS: dict[str, dict] = {
    "review": {"title": "검수 대기·차단 코드", "tools": {
        "review_queue_summary": (NoArgs, "검수 대기 후보 유형·출처·상태별 건수와 가장 오래된 대기 일수", review_queue_summary),
        "blocked_codes": (LimitIn, "검수 차단(NEEDS_INPUT·FAILED) 후보의 최신 검증 차단 코드별 건수·예시 ID", blocked_codes)}},
    "registration": {"title": "직원 직접 등록", "tools": {
        "direct_registrations": (DaysIn, "최근 N일 직접 등록 건수(검수 상태·자료 유형별)와 최근 20건 ID", direct_registrations)}},
    "post_review": {"title": "서비스리포트 사후 검수(v2.4 항상 필수) — 등록 대화·원본과 DB 값 대조, 판정은 owner_action post_review", "tools": {
        "pending_post_reviews": (LimitIn, "사후 검수 대기 등록(오래된 순)과 검수 상태별 건수", pending_post_reviews),
        "read_registration_source": (RegRefIn, "등록 DB 값 + 등록을 만든 업무 대화(가림) + 원본 문서 정보", read_registration_source)}},
    "independent_review": {"title": "독립 검수", "tools": {
        "independent_review_status": (NoArgs, "업무 활동·직접 등록의 독립 검수 상태별 건수·대기 일수, 검수 작업 큐", independent_review_status)}},
    "cbr": {"title": "장애 사례 분석(CBR) 읽기 8종 — 승인 정본만, 결정론 계산", "tools": {
        "resolve_equipment_model": (orch.ResolveModelIn, "장비 모델 표준명 식별", cbr_resolve_model),
        "expand_symptom_query": (orch.ExpandSymptomIn, "표준 장애 분류·동의어 확장", cbr_expand_symptom),
        "search_similar_service_cases": (orch.SimilarCasesIn, "유사 장애 사례 상세 Top-K(통계 계산 금지)", cbr_similar_cases),
        "get_equipment_failure_history": (orch.FailureHistoryIn, "특정 장비 장애 사례 이력", cbr_failure_history),
        "aggregate_action_outcomes": (orch.AggregateIn, "승인 사례 SQL 집계(해결·조치·출처)", cbr_aggregate),
        "analyze_recurrence": (orch.AggregateIn, "관찰 기간 충족 사례 재발 분석", cbr_recurrence),
        "rank_supported_actions": (orch.RankIn, "제조사 지침+사례 결과 규칙 정렬(금지 조치 제외)", cbr_rank_actions),
        "validate_case_sources": (orch.ValidateIn, "ID·날짜·권한·집계 재계산 독립 검증", cbr_validate_sources)}},
    "chat_review": {"title": "업무 채팅 검수(OD-03, 웹검색 답변 세션만 — Owner 2026-12-07 C)", "tools": {
        "list_work_chats": (ChatListIn, "최근 업무 세션 목록(제목·직원·메시지 수)", list_work_chats),
        "read_work_chat": (ChatReadIn, "업무 세션 원문 열람(인증정보·연락처 가림, 웹검색 근거 답변 제외, 접근 감사 기록)", read_work_chat)}},
    "verify": {"title": "내부 DB 근거 답변 검증", "tools": {
        "get_answer_evidence": (AnswerEvidenceIn, "답변 본문과 그 답변이 받은 회사 DB 조회 결과(대조용)", get_answer_evidence)}},
    "web": {"title": "외부 웹 재확인(웹 자료 사내 DB 반영 전 검수 전용)", "tools": {
        "web_check": (WebCheckIn, "공개 웹을 독립 재검색해 주장 확인(회사 내부 정보 넣지 말 것)", web_check)}},
    "learning": {"title": "학습·자율 개선(지시서 §12~§16) — 답변 피드백·반복 오류·도구 공백 신호·스킬·운영 기억·개선 제안", "tools": {
        "answer_feedback": (FeedbackListIn, "직원이 AI 답변에 남긴 피드백(그 답변·바로 앞 질문·도구 상태·사실 대조, 웹 근거 본문 제외). 판정은 owner_action classify_feedback", answer_feedback),
        "feedback_repeats": (DaysIn, "피드백 종류·원인별 건수, 반복 원인, 회귀 평가 사례 현황", feedback_repeats),
        "tool_gap_signals": (DaysIn, "직원 AI 실행 기록 집계: 도구별 성공·빈 결과·오류, 반복 조회, 반복 호출, 사실 대조 실패, 피드백 반복 → 개선 힌트", tool_gap_signals),
        "skills_list": (NoArgs, "Hermes 업무 스킬(활성 절차·후보·평가·버전 이력) — 작업 전 활성 스킬 절차 확인", skills_list),
        "ops_memory_search": (OpsSearchIn, "Hermes 운영 기억 검색(과거 검수 오류·품질 문제·실패 원인·정책·절차·결정·결과)", ops_memory_search),
        "proposals": (LimitIn, "개선 제안(HERMES_TASK) 목록 — 단계·구조화 제안·결정 이력", proposals)}},
    "materials": {"title": "직원 자료 만들기 — 등록 매뉴얼·공용 지식 본문과 원본 쪽 이미지", "tools": {
        "find_material_sources": (_mat.MaterialSearchIn, "검색어로 매뉴얼 쪽·공용 지식 카드 본문과 답에 붙일 원본 이미지(image_markdown)", _mat.find_material_sources)}},
    "report_split": {"title": "SR 분리 판독(한 건으로 뭉친 채팅 등록 리포트)", "tools": {
        "find_merged_reports": (MergeScanIn, "원본 대화에 건별 분리 요청(따로·각각·두 건)이 있는 채팅 등록 SR 후보", find_merged_reports),
        "read_report_source": (ReportSourceIn, "SR 정본 값 + 원본 업무 대화(가림·접근 감사) — 분리 판단용", read_report_source)}},
    "ops": {"title": "운영 보고", "tools": {
        "daily_report": (NoArgs, "최근 24시간 실패 작업·문서·신규 후보·등록·백업 상태와 중대 항목(CRITICAL) 판정", daily_report),
        "recent_db_changes": (ChangesIn, "직원이 바꾼 DB 변경 목록(거래처·장비·특이사항·정본·일정·업무·권한) — Owner 에게 변경 내용 보고용", recent_db_changes)}},
}
_INDEX = {name: (g, spec) for g, d in GROUPS.items() for name, spec in d["tools"].items()}


def load_group(group: str | None) -> dict:
    if not group:
        return {"groups": [{"group": g, "title": d["title"], "tools": list(d["tools"])} for g, d in GROUPS.items()],
                "how": "load_tool_group(group) 로 도구 정의를 불러온 뒤 call_read_tool(name, arguments) 로 실행"}
    if group not in GROUPS:
        raise ValueError(f"unknown group: {group}")
    return {"group": group, "tools": [{"name": n, "description": d, "input_schema": m.model_json_schema()} for n, (m, d, _f) in GROUPS[group]["tools"].items()]}


def call(db: Session, agent: User, name: str, arguments: dict) -> dict:
    if name not in _INDEX:
        raise ValueError(f"unknown read tool: {name}")
    group, (model, _desc, fn) = _INDEX[name]
    t0 = time.time()
    try:
        a = model.model_validate(arguments or {})
    except ValidationError as e:
        raise ValueError(str(e)[:300])
    status, err, out = "OK", None, None
    try:
        out = fn(db, agent.org_id, agent, a)
        return {"tool": name, "group": group, "result": out}
    except Exception as e:
        status, err = "ERROR", str(e)[:300]
        raise
    finally:
        safe = {k: (str(v) if not isinstance(v, (int, float, list, type(None))) else v) for k, v in (arguments or {}).items()}
        db.add(ToolCall(org_id=agent.org_id, caller="HERMES", tool=name, args=safe, status=status,
                        total_count=(out or {}).get("total_count") if isinstance(out, dict) else None,
                        latency_ms=int((time.time() - t0) * 1000), error=err))
        db.flush()
