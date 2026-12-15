"""4단계: 개인 에이전트 세션·실행(통합 Agent API v1)·업무 기록 Staging·개인 메모리.
세션은 소유자 본인만 접근 가능 (타인 세션은 404 로 존재 자체를 노출하지 않음)."""
import asyncio
import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import SessionLocal, get_db
from .. import jobs
from ..harness import runtime, work_records
from ..models import Agent, AgentMemory, AgentRun, ChatSession, Message, RunEvent, SessionInbox, SessionWorkRecordRevision, User, WebSearchRequest, WebSource
from ..security import current_user
from .common import Paging, err, jsonable, parse_uuid, row

router = APIRouter(tags=["sessions"])


def _session_dict(s: ChatSession) -> dict:
    return row(s, "session_id", "session_no", "title", "archived", "context", "created_at", "updated_at") | {"code": f"S-{s.session_no:03d}",
                                                                                                      "settings": runtime.session_settings(s)}


def _own_session(db: Session, user: User, session_id: str) -> ChatSession:
    s = db.get(ChatSession, parse_uuid(session_id))
    if s is not None and (s.settings or {}).get("deleted_at"):
        s = None  # 삭제 처리된 세션: 본인에게도 없는 세션으로 응답(원본은 감사·출처 보존용으로만 유지)
    if not s or s.user_id != user.user_id:
        if s:
            audit(db, org_id=user.org_id, actor_id=user.user_id, action="session.access", target_type="session", target_id=s.session_id, status="DENIED")
            db.commit()
        raise err(404, "NOT_FOUND", "세션 없음")
    return s


@router.get("/api/sessions")
def list_sessions(q: str | None = None, archived: bool = False, user: User = Depends(current_user), db: Session = Depends(get_db)):
    base = select(ChatSession).where(ChatSession.user_id == user.user_id, ChatSession.archived.is_(archived),
                                     ChatSession.settings["deleted_at"].astext.is_(None))
    if q:
        base = base.where(ChatSession.title.ilike(f"%{q}%"))
    items = [_session_dict(s) for s in db.scalars(base.order_by(ChatSession.updated_at.desc()))]
    return {"items": items, "total_count": len(items)}


class SessionIn(BaseModel):
    title: str | None = None


@router.post("/api/sessions")
def create_session(body: SessionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    agent = db.scalar(select(Agent).where(Agent.user_id == user.user_id))
    s = ChatSession(agent_id=agent.agent_id, user_id=user.user_id, org_id=user.org_id, title=(body.title or "새 대화")[:200],
                    settings={"search_mode": "AUTO", "web_enabled": True})
    db.add(s)
    db.commit()
    return _session_dict(s)


class SessionPatch(BaseModel):
    title: str | None = None
    archived: bool | None = None
    search_mode: str | None = Field(default=None, pattern="^(AUTO|INTERNAL_ONLY)$")
    web_enabled: bool | None = None
    answer_mode: str | None = Field(default=None, pattern="^(AUTO|QUICK|DETAILED|REPORT)$")   # 지시서 §17.2


@router.patch("/api/sessions/{session_id}")
def patch_session(session_id: str, body: SessionPatch, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _own_session(db, user, session_id)
    if body.title is not None:
        s.title = body.title[:200] or s.title
    if body.archived is not None:
        s.archived = body.archived
    st = runtime.session_settings(s)
    if body.search_mode is not None:
        st["search_mode"] = body.search_mode
    if body.web_enabled is not None:
        st["web_enabled"] = body.web_enabled
    if body.answer_mode is not None:
        st["answer_mode"] = body.answer_mode
    s.settings = st
    db.commit()
    return _session_dict(s)


def _message_visible(db,user,m,scope=None):
    d=row(m,"message_id","seq","role","content","content_blocks","run_id","status","created_at")
    if m.role=="assistant":
        from ..harness import schedule_runtime
        if not schedule_runtime.historical_visible(db,user,m.content_blocks or {},scope):
            d["content"]="현재 일정 또는 거래처 접근 범위가 변경되어 이전 조회 결과를 표시하지 않습니다."
            d["content_blocks"]={"provider":"system","kind":"scope_revoked","is_demo":False}
    return d


@router.get("/api/sessions/{session_id}/messages")
def messages(session_id: str, before_seq: int | None = None, limit: int = 100, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _own_session(db, user, session_id)
    q = select(Message).where(Message.session_id == s.session_id)
    if before_seq:
        q = q.where(Message.seq < before_seq)
    msgs = list(db.scalars(q.order_by(Message.seq.desc()).limit(min(limit, 200))))[::-1]
    active = db.scalar(select(AgentRun).where(AgentRun.session_id == s.session_id, AgentRun.status.in_(runtime.ACTIVE | {"WAITING_MANUAL"})).order_by(AgentRun.created_at.desc()).limit(1))
    from ..security import allowed_customer_ids
    scope = allowed_customer_ids(db, user)  # 요청당 1회: 매 답변의 저장 근거를 현재 권한과 대조(A33 §4.5)
    return {"session": _session_dict(s), "items": [_message_visible(db,user,m,scope) for m in msgs],
            "next_cursor": msgs[0].seq if msgs and msgs[0].seq > 1 else None,
            "active_run": row(active, "run_id", "status", "provider", "manual_prompt") if active else None}


@router.delete("/api/sessions/{session_id}", status_code=204)
def delete_session(session_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """대화 삭제(Owner 요청 2026-11-30): 목록·조회·이어쓰기에서 제거. 진행 중 실행은 취소.
    메시지·첨부·업무 기록 원본은 등록된 업무 자료의 출처와 감사 이력이므로 물리 삭제하지 않는다."""
    s = _own_session(db, user, session_id)
    for r in db.scalars(select(AgentRun).where(AgentRun.session_id == s.session_id, AgentRun.status.in_(runtime.ACTIVE | {"WAITING_MANUAL"}))):
        runtime.cancel(db, r)
    s.archived = True
    s.settings = {**(s.settings or {}), "deleted_at": datetime.now(timezone.utc).isoformat(), "deleted_by": str(user.user_id)}
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="session.delete", target_type="session", target_id=s.session_id)
    db.commit()
    return Response(status_code=204)


# ------------------------------------------------------------------ runs (통합 Agent API v1)
class RunIn(BaseModel):
    session_id: str
    text: str = Field(min_length=1, max_length=4000)
    request_id: str = Field(min_length=8, max_length=80)
    choice: dict | None = None  # {"customer_id"} 또는 {"device_id"} (모호성 해소 선택)
    provider: str | None = Field(default=None, pattern="^(fixture|manual|test_gemini|claude)$")  # 호출자는 anthropic/모델을 임의 지정할 수 없음


def _run_dict(db, user: User, r: AgentRun, *, include_assistant: bool = False) -> dict:
    out = row(r, "run_id", "session_id", "request_id", "status", "policy_version", "prompt_version", "provider", "model_id", "trace_id",
              "error_code", "error", "latency_ms", "created_at", "finished_at", "user_message_id", "assistant_message_id", "manual_prompt", "verification")
    if r.assistant_message_id:
        message = _message_visible(db, user, db.get(Message, r.assistant_message_id))
        if (message.get("content_blocks") or {}).get("kind") == "scope_revoked":
            out["verification"] = {"status": "NOT_VERIFIED", "reason": "SCOPE_CHANGED"}
        if include_assistant:
            out["assistant_message"] = message
            from ..harness import live
            out["search_suggestions"] = live.get_suggestions(r.run_id, user.user_id)  # 질문한 본인에게만, 응답 시점(메모리)만(R2)
    return out


@router.post("/api/v1/agent/runs", status_code=202)
def create_run(body: RunIn, bg: BackgroundTasks, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _own_session(db, user, body.session_id)
    if s.archived:
        raise err(409, "ARCHIVED", "보관된 세션입니다")
    try:
        run, created = runtime.start_run(db, user, s, body.text, body.request_id, body.choice, body.provider)
    except runtime.RunError as e:
        db.rollback()
        raise err(e.status, e.code, e.message)
    if created:  # 업무는 이미 영속 큐에 있음. 응답 후 즉시 처리 시도 — 실패·중단 시 job loop/worker 가 회수
        from .. import job_executor
        jid = runtime.job_id_for(db, run.run_id)
        if not job_executor.submit_chat(jid):   # 전용 실행기를 쓰지 않는 설정이면 기존 방식
            bg.add_task(jobs.claim_and_process, jid)
    return _run_dict(db, user, run) | {"created": created}


def _own_run(db, user, run_id) -> AgentRun:
    r = db.get(AgentRun, parse_uuid(run_id))
    if not r or r.user_id != user.user_id:
        raise err(404, "NOT_FOUND", "실행 없음")
    return r


@router.get("/api/v1/agent/runs/{run_id}")
def get_run(run_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = _own_run(db, user, run_id)
    return _run_dict(db, user, r, include_assistant=True)


@router.get("/api/v1/agent/runs/{run_id}/events")
async def run_events(run_id: str, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = _own_run(db, user, run_id)
    rid = r.run_id
    last = int(request.headers.get("last-event-id") or 0)

    from ..harness import live

    async def gen():
        nonlocal last
        sent_part = None
        for _ in range(600):  # 최대 약 3분 — 끊기면 화면이 자동 재연결
            if await request.is_disconnected():
                return
            part = live.get_text(rid)
            if part is not None and part != sent_part:  # 생성 중 답변(실시간) — id 없이 보내 재연결 순번에 영향 없음
                sent_part = part
                yield f"event: delta\ndata: {json.dumps({'text': part}, ensure_ascii=False)}\n\n"
            s = SessionLocal()
            try:
                evs = s.scalars(select(RunEvent).where(RunEvent.run_id == rid, RunEvent.seq > last).order_by(RunEvent.seq)).all()
                st = s.get(AgentRun, rid).status
                for e in evs:
                    last = e.seq
                    yield f"id: {e.seq}\nevent: {e.type}\ndata: {json.dumps(jsonable(e.data), ensure_ascii=False)}\n\n"
            finally:
                s.close()
            if st in runtime.TERMINAL or st == "WAITING_MANUAL":
                yield f"event: done\ndata: {json.dumps({'status': st})}\n\n"
                return
            await asyncio.sleep(0.3)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/api/v1/agent/runs/{run_id}/cancel")
def cancel_run(run_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = _own_run(db, user, run_id)
    try:
        runtime.cancel(db, r)
    except runtime.RunError as e:
        raise err(e.status, e.code, e.message)
    return _run_dict(db, user, r)


# ------------------------------------------------------------------ 업무 기록 Staging
def _validation(db, rec) -> dict | None:
    """제출된 기록의 최신 검증 결과 — 새로고침·재로그인 후에도 같은 상태를 보여 주기 위해 조회 응답에 포함."""
    if not rec.candidate_id:
        return None
    from ..candidates import latest_case
    from ..models import FailureItem, RecordCandidate

    cand = db.get(RecordCandidate, rec.candidate_id)
    lc = latest_case(db, cand) if cand else None
    items = [row(i, "code", "severity", "message") for i in db.scalars(select(FailureItem).where(FailureItem.case_id == lc.case_id))] if lc else []
    return {"candidate_id": str(rec.candidate_id), "candidate_status": cand.status if cand else None,
            "case_code": f"VF-{lc.case_no:03d}" if lc else None, "items": items}


def _wr_dict(db, rec) -> dict:
    revs = db.scalars(select(SessionWorkRecordRevision).where(SessionWorkRecordRevision.work_record_id == rec.work_record_id).order_by(SessionWorkRecordRevision.version)).all()
    return row(rec, "work_record_id", "session_id", "seq", "version", "schema_version", "data", "extractor", "extractor_is_mock", "status", "candidate_id", "updated_at") | {
        "field_labels": work_records.FIELD_LABELS, "field_order": [k for k, _ in work_records.FIELDS],
        "revisions": [row(r, "version", "actor", "changed_fields", "note", "created_at", "run_id") for r in revs], "validation": _validation(db, rec)}


@router.get("/api/sessions/{session_id}/work-record")
def get_work_record(session_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _own_session(db, user, session_id)
    rec = work_records.current(db, s.session_id)
    return {"record": _wr_dict(db, rec) if rec else None, "json_schema": work_records.json_schema(), "staging": True,
            "note": "업무 초안. 직원 직접 등록 경로는 기본 검증 후 실제 DB 저장, 독립 AI 검수 대기 상태로 구분됩니다. 다른 자료의 승인 정책은 유지합니다."}


class WorkRecordEdit(BaseModel):
    edits: dict
    expected_version: int | None = None


@router.patch("/api/sessions/{session_id}/work-record")
def edit_work_record(session_id: str, body: WorkRecordEdit, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _own_session(db, user, session_id)
    rec = work_records.current(db, s.session_id)
    if not rec:
        rec = work_records._open_record(db, s)
    try:
        work_records.staff_edit(db, rec, user, body.edits, body.expected_version)
    except ValueError as e:
        db.rollback()
        raise err(409 if "VERSION" in str(e) or "상태" in str(e) else 422, "INVALID_EDIT", str(e))
    db.commit()
    return _wr_dict(db, rec)


@router.post("/api/sessions/{session_id}/work-record/submit")
def submit_work_record(session_id: str, direct: bool = False, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _own_session(db, user, session_id)
    rec = work_records.current(db, s.session_id)
    if not rec:
        raise err(404, "NOT_FOUND", "업무 기록 없음")
    try:
        cid = work_records.submit(db, rec, user)
    except ValueError as e:
        db.rollback()
        raise err(409, "INVALID_STATE", str(e))
    from ..models import RecordCandidate
    cand=db.get(RecordCandidate,cid)
    registration=None
    registration_error=None
    if direct and cand.status=="VERIFIED" and rec.data.get("record_type")=="SERVICE_EVENT":
        from ..direct_records import register,serialize
        from ..candidates import CandidateError
        try:
            with db.begin_nested():
                registration=serialize(db,register(db,user,cid,cand.version,s.session_id))
        except CandidateError as exc:
            registration_error=exc.code
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="work_record.submit", target_type="work_record", target_id=rec.work_record_id, detail={"candidate_id": str(cid)})
    db.commit()
    from ..candidates import latest_case
    from ..models import FailureItem, RecordCandidate

    cand = db.get(RecordCandidate, cid)
    lc = latest_case(db, cand)
    items = [row(i, "code", "severity", "message") for i in db.scalars(select(FailureItem).where(FailureItem.case_id == lc.case_id))] if lc else []
    return {"record": _wr_dict(db, rec), "candidate_id": str(cid), "candidate_status": cand.status, "case_code": f"VF-{lc.case_no:03d}" if lc else None, "items": items, "registration":registration,"registration_error":registration_error}


# ------------------------------------------------------------------ 개인 메모리 / 전달함 / 웹 검색 이력
@router.get("/api/memories")
def memories(user: User = Depends(current_user), db: Session = Depends(get_db)):
    agent = db.scalar(select(Agent).where(Agent.user_id == user.user_id))
    return {"items": [row(m, "memory_id", "content", "active", "created_at") for m in db.scalars(select(AgentMemory).where(AgentMemory.agent_id == agent.agent_id).order_by(AgentMemory.created_at.desc()))]}


class MemoryIn(BaseModel):
    content: str = Field(min_length=1, max_length=500)


@router.post("/api/memories")
def add_memory(body: MemoryIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    agent = db.scalar(select(Agent).where(Agent.user_id == user.user_id))
    m = AgentMemory(agent_id=agent.agent_id, content=body.content.strip())
    db.add(m)
    db.commit()
    return row(m, "memory_id", "content", "active", "created_at")


@router.delete("/api/memories/{memory_id}")
def del_memory(memory_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    agent = db.scalar(select(Agent).where(Agent.user_id == user.user_id))
    m = db.get(AgentMemory, parse_uuid(memory_id))
    if not m or m.agent_id != agent.agent_id:
        raise err(404, "NOT_FOUND", "메모 없음")
    m.active = False  # 삭제 대신 비활성 (감사 가능)
    db.commit()
    return {"ok": True}


@router.get("/api/sessions/{session_id}/inbox")
def inbox(session_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _own_session(db, user, session_id)
    return {"items": [row(i, "inbox_id", "summary", "created_at", "delivered_at") for i in db.scalars(select(SessionInbox).where(SessionInbox.session_id == s.session_id).order_by(SessionInbox.created_at.desc()))]}


@router.get("/api/web-search/log")
def web_log(paging: Paging = Depends(), user: User = Depends(current_user), db: Session = Depends(get_db)):
    base = select(WebSearchRequest).where(WebSearchRequest.org_id == user.org_id)
    if user.role != "ADMIN":
        base = base.where(WebSearchRequest.user_id == user.user_id)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    items = []
    for w in db.scalars(base.order_by(WebSearchRequest.created_at.desc()).offset(paging.offset).limit(paging.page_size)):
        srcs = db.scalars(select(WebSource).where(WebSource.search_id == w.search_id).order_by(WebSource.rank)).all()
        items.append(row(w, "search_id", "run_id", "session_id", "provider", "is_mock", "sanitized_query", "redaction", "policy_version", "status", "result_count",
                         "cost_usd", "latency_ms", "error", "created_at") | {"user": db.get(User, w.user_id).name,
                                                                             "sources": [row(x, *(("rank", "url", "domain", "title", "tier", "published_at", "retrieved_at", "verification_status", "injection_flags", "conflicts", "is_mock")
                                                                                                 if w.user_id == user.user_id else ("rank", "domain", "tier", "verification_status", "is_mock"))) for x in srcs]})  # 타인 검색은 도메인만(P1-T9)
    summary = {"total": total, "cost_usd": str(db.scalar(select(func.coalesce(func.sum(WebSearchRequest.cost_usd), 0)).where(WebSearchRequest.org_id == user.org_id))),
               "by_status": {k: n for k, n in db.execute(select(WebSearchRequest.status, func.count()).where(WebSearchRequest.org_id == user.org_id).group_by(WebSearchRequest.status))}}
    return paging.wrap(items, total) | {"summary": summary}



class SaveDecisionIn(BaseModel):
    decision: str = Field(pattern="^(APPROVE|REJECT)$")
    content_hash: str = Field(min_length=64, max_length=64)


@router.post("/api/sessions/{session_id}/save-proposals/{proposal_id}")
def decide_save_proposal(session_id: str, proposal_id: str, body: SaveDecisionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """지시서 §2: 화면 카드의 [저장]/[저장 안 함] — 본인 세션의 제안만, 화면에 보인 내용 해시가 같아야, 만료 전에만. 저장 내용은 제안 그대로."""
    from ..harness import memory_tools as mt
    sess = db.get(ChatSession, parse_uuid(session_id))
    if not sess or sess.user_id != user.user_id:
        raise err(404, "NOT_FOUND", "대화 없음")
    prop, _m = mt.find_proposal(db, sess.session_id, proposal_id=proposal_id)
    if not prop:
        raise err(404, "NOT_FOUND", "저장 제안 없음")
    if prop["content_hash"] != body.content_hash:
        raise err(409, "CONTENT_CHANGED", "화면의 내용과 저장 제안 내용이 다릅니다")
    try:
        r = mt.decide_proposal(db, user, sess, prop, body.decision, via="BUTTON")
    except ValueError as e:
        db.rollback()
        raise err(409, str(e), "저장할 수 없습니다")
    if r["status"] == "EXPIRED":
        db.commit()
        raise err(409, "EXPIRED", "저장 제안 시간이 지났습니다(30분). AI 에게 다시 저장을 요청하세요.")
    db.commit()
    return r


class FeedbackIn(BaseModel):
    kind: str = Field(pattern="^(CORRECT|WRONG|INSUFFICIENT|WRONG_DEVICE|STALE|NOT_EXECUTED|SOURCE_MISMATCH)$")
    note: str | None = Field(default=None, max_length=1000)


@router.post("/api/sessions/{session_id}/messages/{message_id}/feedback")
def answer_feedback(session_id: str, message_id: str, body: FeedbackIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """지시서 §16: 본인 대화의 AI 답변 피드백(정확함·잘못됨·부족함·다른 장비·지난 정보·실행 안 됨·원본과 다름). Hermes 가 원인을 분류한다."""
    from .. import hermes_learning as hl
    from ..models import Message
    sess = db.get(ChatSession, parse_uuid(session_id))
    if not sess or sess.user_id != user.user_id:
        raise err(404, "NOT_FOUND", "대화 없음")
    msg = db.get(Message, parse_uuid(message_id))
    if not msg or msg.session_id != sess.session_id:
        raise err(404, "NOT_FOUND", "메시지 없음")
    try:
        out = hl.give_feedback(db, user, sess, msg, body.kind, body.note or "")
    except hl.LearningError as e:
        db.rollback()
        raise err(409, "FEEDBACK", str(e))
    db.commit()
    return out



@router.get("/api/files/generated/{file_id}")
def generated_file(file_id: str, user: User = Depends(current_user)):
    """지시서 §21: AI 가 만든 업무 자료 파일 내려받기 — 만든 본인만(다른 직원·관리자도 남의 생성 파일은 받을 수 없음)."""
    from urllib.parse import quote
    from fastapi.responses import FileResponse
    from .. import docgen
    try:
        path, meta = docgen.get(user, file_id)
    except FileNotFoundError:
        raise err(404, "NOT_FOUND", "파일 없음(만든 본인만 받을 수 있습니다)")
    if not path.exists():
        raise err(404, "NOT_FOUND", "파일이 정리되었습니다 — 다시 만들어 달라고 요청하세요")
    return FileResponse(path, media_type=docgen.MIME[meta["ext"]],
                        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(meta['filename'])}", "Cache-Control": "private, no-store"})
