"""기억·웹 자료 저장 도구 (Owner 2026-12-07).

- save_personal_memory: '기억해'(개인) → 이 직원의 개인 기억(agent_memories). 다음 대화부터 자동으로 AI 에 전달된다.
- save_web_finding: 웹검색으로 찾은 내용을 직원 승인 후에만 사내 DB 에 저장 — 거래처 관련이면 거래처 특이사항(팀장 승인 후 공유),
  장비·일반 지식이면 공용 지식(memory_versions). 저장 직후에는 'Hermes 검수 대기'이고, Hermes 가 웹으로 재확인해 통과해야
  공용 지식(WEB_FINDING)·팀장 승인 대기 특이사항(PROPOSED)이 된다. 서버 확인: 바로 앞 AI 답변이 웹검색 근거 답변이고
  "사내 DB로 저장할까요?"를 물었으며, 지금 사용자 메시지가 그 질문에 대한 답(승인)이어야 한다. 출처 URL·저장 직원·시각을 남긴다.
  약관 메모: Gemini 그라운딩 결과는 '직원이 개별 결과를 직접 저장'하는 경우만 허용 범위에 가깝고, 자동 수집·데이터베이스 구축은 금지 —
  그래서 자동 저장은 하지 않고 직원 승인 1건씩만 저장한다(ADR-OWNER-20261207).
- search_shared_knowledge: 공용 지식·승인된 업무 기억(memory_versions) 검색.
"""
import re
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, func, or_, select

SAVE_PROMPT = "사내 DB로 저장할까요?"
_NO = re.compile(r"(아니|아뇨|싫|하지\s*마|하지\s*말|저장\s*(하지|안\s*해|말|금지)|안\s*해|취소|됐어|괜찮아|필요\s*없|\bno\b|\bnope\b|\bcancel\b)", re.I)
_YES = re.compile(r"(응|네|넹|예|그래|좋아|좋습니다|오케이|\bok\b|okay|yes|ㅇㅇ|ㅇㅋ|저장|부탁|해\s*줘|해\s*주세요)", re.I)


def approved(text: str) -> bool:
    """REC-01: 바로 앞 '사내 DB로 저장할까요?'에 대한 사용자 답이 명시적 승인인지(서버 확인). 거절·취소 표현이 있으면 승인 아님."""
    t = (text or "").strip()
    return bool(t) and not _NO.search(t) and bool(_YES.search(t))
NOTE_PENDING = "Hermes 웹 검수 대기"
PENDING_TYPE = "WEB_FINDING_PENDING"   # Hermes 웹 검수 전(검색 대상 아님) → 통과 시 WEB_FINDING, 불일치 시 WEB_FINDING_REJECTED


class SavePersonalMemoryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=2, max_length=2000)


class SaveWebFindingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: Literal["CUSTOMER_NOTE", "SHARED_KNOWLEDGE"]
    customer_id: uuid.UUID | None = None
    content: str = Field(min_length=2, max_length=4000)
    source_urls: list[str] = Field(default_factory=list, max_length=10)


class SaveChatKnowledgeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=2, max_length=4000)


def save_chat_knowledge(ctx, a: SaveChatKnowledgeIn):
    """Owner 2026-12-08: 사용자가 '이 내용 DB에 저장해'처럼 대화 내용을 사내 DB(공용 지식)로 남기라고 할 때. 모든 직원 AI 가 검색.
    웹검색 근거 내용은 이 도구로 저장하지 않는다(save_web_finding 흐름)."""
    from .. import chat_knowledge as ck
    from .tools import _out
    run, um, prev = _run_msgs(ctx)
    if not um:
        return _out("DENIED", ctx, error="SESSION_NOT_BOUND")
    if _web_grounded(prev.content_blocks if prev else None) or any(t.get("tool") == "web_search" for t in getattr(ctx, "trace", None) or []):
        return _out("DENIED", ctx, error="WEB_CONTENT", message="웹검색 내용은 '사내 DB로 저장할까요?' 승인 흐름(save_web_finding)으로만 저장합니다.")
    mv = ck.save(ctx.db, ctx.user, a.content, um.message_id, ctx.trace_id)
    return _out("OK", ctx, records=[ck.item(ctx.db, mv) | {"visibility": "모든 직원 AI 검색 대상, 관리자·팀장이 수정 가능"}], total=1)


class SearchSharedKnowledgeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=200)
    limit: int = Field(default=20, ge=1, le=100)


def _run_msgs(ctx):
    """현재 실행·사용자 메시지·바로 앞 AI 답변(본인 세션만)."""
    from ..models import Message
    from .work_tools import _run_and_session
    run, sess = _run_and_session(ctx)
    if not run or not run.user_message_id:
        return None, None, None
    um = ctx.db.get(Message, run.user_message_id)
    prev = ctx.db.scalar(select(Message).where(Message.session_id == sess.session_id, Message.seq < um.seq, Message.role == "assistant")
                         .order_by(Message.seq.desc()).limit(1)) if um else None
    return run, um, prev


def save_personal_memory(ctx, a: SavePersonalMemoryIn):
    from ..audit import audit
    from ..models import Agent, AgentMemory
    from .tools import _out
    db, user = ctx.db, ctx.user
    agent = db.scalar(select(Agent).where(Agent.user_id == user.user_id))
    run, um, _ = _run_msgs(ctx)
    if not agent or not um:
        return _out("DENIED", ctx, error="SESSION_NOT_BOUND")
    m = db.scalar(select(AgentMemory).where(AgentMemory.agent_id == agent.agent_id, AgentMemory.source_message_id == um.message_id))
    if m is None:   # 같은 메시지 재시도는 중복 저장 안 함
        m = AgentMemory(agent_id=agent.agent_id, content=a.content.strip(), source_message_id=um.message_id)
        db.add(m)
        db.flush()
        audit(db, org_id=user.org_id, actor_id=user.user_id, action="memory.save", target_type="agent_memory", target_id=m.memory_id,
              trace_id=ctx.trace_id, detail={"by": "AI"})
    return _out("OK", ctx, records=[{"memory_id": str(m.memory_id), "content": m.content, "visibility": "본인만(다음 대화부터 AI 가 참고)"}], total=1)


def _web_grounded(blocks) -> bool:
    ev = (blocks or {}).get("evidence") or {}
    return bool(((ev.get("web") or {}).get("results")) or ev.get("web_sources"))


def save_web_finding(ctx, a: SaveWebFindingIn):
    from ..audit import audit
    from ..models import Customer, CustomerNote, MemoryVersion
    from .tools import _out
    db, user = ctx.db, ctx.user
    run, um, prev = _run_msgs(ctx)
    if not um or not prev or not _web_grounded(prev.content_blocks) or SAVE_PROMPT not in (prev.content or ""):
        return _out("DENIED", ctx, error="NOT_APPROVED",
                    message=f"웹검색 답변 끝에 '{SAVE_PROMPT}'를 묻고, 사용자가 승인한 다음 차례에만 저장할 수 있습니다.")
    if not approved(um.content):
        return _out("DENIED", ctx, error="NOT_APPROVED",
                    message="사용자 답이 명시적 승인(예: '응, 저장해')이 아니어서 저장하지 않았습니다. 저장 여부를 다시 확인하세요.")
    urls = [u for u in a.source_urls if isinstance(u, str) and u.startswith("http")][:10]
    body = a.content.strip() + ("\n[웹 출처] " + " · ".join(urls) if urls else "\n[웹 출처] (URL 없음)")
    key = uuid.uuid5(uuid.NAMESPACE_URL, f"webfinding:{um.message_id}:{a.target}:{a.customer_id}")
    if a.target == "CUSTOMER_NOTE":
        cust = db.get(Customer, a.customer_id) if a.customer_id else None
        if not cust or cust.org_id != user.org_id or cust.customer_id not in ctx.allowed:
            return _out("DENIED", ctx, error="CUSTOMER_SCOPE_DENIED")
        note = db.scalar(select(CustomerNote).where(CustomerNote.source_message_id == um.message_id, CustomerNote.customer_id == cust.customer_id))
        if note is None:
            note = CustomerNote(org_id=user.org_id, customer_id=cust.customer_id, content=body, created_by=user.user_id, source_message_id=um.message_id,
                                status="PROPOSED", active=False, review_reason=NOTE_PENDING)  # 비활성 = 어디에도 안 보임. Hermes 통과 시 활성(팀장 승인 대기)
            db.add(note)
            db.flush()
        rec, tid = {"saved_to": "거래처 특이사항(Hermes 검수 대기)", "customer": cust.canonical_name, "note_id": str(note.note_id),
                    "visibility": "Hermes 웹 검수 통과 → 팀장 승인 후 모든 직원에게 공유"}, note.note_id
    else:
        mv = db.scalar(select(MemoryVersion).where(MemoryVersion.subject_type.like("WEB_FINDING%"), MemoryVersion.subject_id == key))
        if mv is None:
            mv = MemoryVersion(org_id=user.org_id, subject_type=PENDING_TYPE, subject_id=key, version=1, summary=body, approved_by=user.user_id)
            db.add(mv)
            db.flush()
        rec, tid = {"saved_to": "공용 지식(Hermes 검수 대기)", "memory_version_id": str(mv.memory_version_id),
                    "visibility": "Hermes 웹 검수 통과 후 모든 직원 AI 검색 대상"}, mv.memory_version_id
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="web_finding.save", target_type=a.target.lower(), target_id=tid,
          trace_id=ctx.trace_id, detail={"sources": len(urls), "approved_message": str(um.message_id)})
    from .. import hermes_verify
    hermes_verify.enqueue_finding(db, user, um.session_id, a.target, tid)  # 사내 DB 반영 전 Hermes 웹 검수(Owner 2026-12-07)
    return _out("OK", ctx, records=[rec | {"content": body}], total=1)


def search_shared_knowledge(ctx, a: SearchSharedKnowledgeIn):
    from ..models import MemoryVersion
    from .tools import _out
    terms = [t for t in a.query.split() if len(t) >= 2][:6]
    latest = select(MemoryVersion.subject_type, MemoryVersion.subject_id, func.max(MemoryVersion.version).label("v")).where(
        MemoryVersion.org_id == ctx.user.org_id).group_by(MemoryVersion.subject_type, MemoryVersion.subject_id).subquery()
    q = select(MemoryVersion).join(latest, and_(latest.c.subject_type == MemoryVersion.subject_type, latest.c.subject_id == MemoryVersion.subject_id,
                                                latest.c.v == MemoryVersion.version)).where(   # REC-04: 같은 대상은 최신 버전만(개정 전 요약 제외)
        MemoryVersion.org_id == ctx.user.org_id, MemoryVersion.subject_type.not_in((PENDING_TYPE, "WEB_FINDING_REJECTED")))
    if terms:
        q = q.where(or_(*[MemoryVersion.summary.ilike(f"%{t}%") for t in terms]))
    rows = ctx.db.scalars(q.order_by(MemoryVersion.created_at.desc()).limit(a.limit)).all()
    from ..chat_knowledge import DELETED
    recs = [{"kind": {"WEB_FINDING": "웹 출처 공용 지식(직원 승인 저장)", "SERVICE_REPORT": "서비스리포트 요약",
                      "CHAT_KNOWLEDGE": "직원 대화 저장 지식"}.get(m.subject_type, m.subject_type),
             "summary": m.summary, "saved_at": m.created_at.isoformat()} for m in rows if not m.summary.startswith(DELETED)]
    return _out("OK" if recs else "EMPTY", ctx, records=recs, total=len(recs))


# ------------------------------------------------------------------ 직원 → Hermes 위임(Owner 2026-12-07)
class AskHermesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=2, max_length=2000)


def ask_hermes(ctx, a: AskHermesIn):
    """이 대화·저장된 기억에서 필요한 맥락을 못 찾을 때 Hermes(총괄 AI)에 대신 찾아 달라고 요청. 비동기 — 답이 오면 이 대화에 Hermes 답변으로 붙는다."""
    from .. import jobs
    from ..config import get_settings
    from .tools import _out
    if not get_settings().hermes_staff_delegation_enabled:
        return _out("DENIED", ctx, error="DELEGATION_DISABLED", message="Hermes 위임이 꺼져 있습니다.")
    run, um, _ = _run_msgs(ctx)
    if not um:
        return _out("DENIED", ctx, error="SESSION_NOT_BOUND")
    t = get_settings().hermes_timeout_seconds
    j = jobs.enqueue(ctx.db, org_id=ctx.user.org_id, kind="HERMES_DELEGATE", ref_id=um.message_id, key=f"hermes-delegate:{um.message_id}",
                     user_id=ctx.user.user_id, session_id=um.session_id, max_attempts=2, timeout_seconds=t + 30)
    if "question" not in (j.checkpoint or {}):
        j.checkpoint = {**(j.checkpoint or {}), "question": a.question}
    return _out("OK", ctx, records=[{"status": "Hermes 에 요청함", "note": "Hermes 답변은 준비되면 이 대화에 표시된다(잠시 후 새로 고침)."}], total=1)


def execute_delegate(db, j) -> None:
    """작업 큐: Hermes 위임 실행 → 직원 세션에 Hermes 답변 메시지 추가. Hermes 꺼짐·중지는 재시도 없이 안내."""
    from .. import jobs, hermes_bridge
    from ..models import ChatSession, Message, User
    from .runtime import _next_seq
    sess = db.get(ChatSession, j.session_id)
    staff = db.get(User, j.user_id)
    q = (j.checkpoint or {}).get("question") or ""
    if not staff or not staff.active or not sess or sess.user_id != staff.user_id or sess.org_id != staff.org_id:
        jobs.complete_in_tx(db)   # REC-01: 비활성 계정·남의 세션 위임은 Hermes 에 보내지 않는다
        db.commit()
        return
    try:
        res = hermes_bridge.delegate(db, staff, q, sess.session_id)
        text, status = res["answer"] or "(Hermes 가 빈 답을 보냈습니다)", "OK"
    except hermes_bridge.HermesUnavailable as e:
        if e.code in ("CALL_FAILED", "CIRCUIT_OPEN"):
            raise  # 일시 장애 → 큐 재시도
        text, status = f"Hermes 에 요청하지 못했습니다: {e}", e.code
    db.add(Message(session_id=sess.session_id, seq=_next_seq(db, sess.session_id), role="assistant", content=text,
                   content_blocks={"kind": "hermes_reply", "provider": "hermes", "status": status, "question": q[:500]}))
    jobs.complete_in_tx(db)
    db.commit()
