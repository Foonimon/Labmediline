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


# 지시서 §2(2026-12-16): 문장 어딘가에 '예·네·저장·해 줘'가 들어 있다고 승인으로 보던 오판 수정 — 짧은 '명시적 승인 문장' 전체가 일치할 때만.
# 질문(?·누가·얼마·어떻게…)·거절·보류 표현은 승인이 아니다. 예: '예상 비용은 얼마야?', '네트워크 상태부터 알려줘', '그 내용은 더 설명해 줘' → 아님.
_Q = re.compile(r"(\?|？|누가|누구|뭐|무엇|얼마|어떻게|어떤|왜|언제|어디|어느|할까|될까|되나|인가|건가|나요|까요|볼\s*수|있어|있나)")
_HOLD = re.compile(r"(아직|나중|보류|고민|생각해\s*볼|결정\s*(안|못|하지))")
_STRICT_YES = re.compile(
    r"^(?:(?:응|어|네|넹|예|그래|좋아|좋습니다|오케이|ok|okay|yes|ㅇㅇ|ㅇㅋ|확인)[\s,.!~]*)*"
    r"(?:(?:이\s*내용\s*|그\s*내용\s*)?(?:사내\s*)?(?:db|디비|공용\s*지식)?\s*(?:에|로)?\s*"
    r"저장(?:\s*(?:해|해\s*줘|해\s*주세요|해\s*주십시오|해도\s*(?:돼|좋아|됩니다)|하자|합시다|부탁(?:해|해요|드려요|합니다)?))?)?[\s.!~]*$", re.I)
_REQ = re.compile(r"(저장|db|디비|기록|남겨)", re.I)
_IMPERATIVE = re.compile(r"(해\s*줘|해\s*주세요|해\s*줄래|하자|해라|해$|해\.$|부탁|남겨\s*(줘|주세요)?|기록해)")
PROPOSAL_TTL_MIN = 30


def approved(text: str) -> bool:
    """REC-01·지시서 §2: 저장 제안에 대한 사용자 답이 명시적 승인인지(서버 확인). 짧은 승인 문장 전체가 일치해야 하고,
    질문·거절·보류 표현이 있으면 승인 아님."""
    t = re.sub(r"\s+", " ", (text or "").strip().lower())
    if not t or len(t) > 30 or _NO.search(t) or _Q.search(t) or _HOLD.search(t):
        return False
    return bool(re.sub(r"[\s,.!~]", "", t)) and bool(_STRICT_YES.match(t))


def save_requested(text: str) -> bool:
    """사용자 메시지가 '저장해 달라'는 명령인지(질문·거절·보류 제외). 이것만으로는 저장하지 않고 '제안'을 만든다."""
    t = (text or "").strip().lower()
    return bool(t) and not _NO.search(t) and not _Q.search(t) and not _HOLD.search(t) and bool(_REQ.search(t)) and bool(_IMPERATIVE.search(t))


def _hash(target: str, customer_id, content: str) -> str:
    import hashlib
    return hashlib.sha256(f"{target}|{customer_id or ''}|{content.strip()}".encode()).hexdigest()


def _proposal(ctx, tool: str, target: str, content: str, customer_id=None, source_urls=None, source_type: str = "CHAT") -> dict:
    """저장 제안(아직 저장 안 함) — 화면에 내용 카드 + [저장] 버튼. 승인은 버튼(서버 API) 또는 다음 차례의 명시적 승인 문장."""
    from datetime import datetime, timedelta, timezone
    from .tools import _out
    exp = datetime.now(timezone.utc) + timedelta(minutes=PROPOSAL_TTL_MIN)
    rec = {"proposal_id": str(uuid.uuid4()), "tool": tool, "target": target, "customer_id": str(customer_id) if customer_id else None,
           "content": content.strip(), "content_hash": _hash(target, customer_id, content), "source_type": source_type,
           "source_urls": list(source_urls or [])[:10], "expires_at": exp.isoformat(),
           "scope": "모든 직원 AI 검색(웹 자료는 Hermes 검수 통과 후)" if target == "SHARED_KNOWLEDGE" else "거래처 특이사항(Hermes 검수·팀장 승인 후 공유)"}
    return _out("NEEDS_CONFIRMATION", ctx, records=[rec], total=1,
                message="아직 저장하지 않았습니다. 이 내용을 사용자에게 그대로 보여 주고 '사내 DB로 저장할까요?'라고 물으세요. "
                        "화면 카드의 [저장] 버튼 또는 '응, 저장해' 같은 명시적 승인 후에만 저장됩니다.")


def find_proposal(db, session_id, proposal_id: str | None = None, tool: str | None = None) -> tuple:
    """세션의 최근 AI 답변에 남은 저장 제안(최신 우선). 반환 (proposal dict, message) 또는 (None, None)."""
    from ..models import Message
    msgs = db.scalars(select(Message).where(Message.session_id == session_id, Message.role == "assistant").order_by(Message.seq.desc()).limit(6))
    for m in msgs:
        for t in reversed(((m.content_blocks or {}).get("evidence") or {}).get("direct_tools") or []):
            res = t.get("result") or {}
            if res.get("status") != "NEEDS_CONFIRMATION":
                continue
            for r in res.get("records") or []:
                if r.get("proposal_id") and (proposal_id is None or r["proposal_id"] == proposal_id) and (tool is None or r.get("tool") == tool):
                    return r, m
        if proposal_id is None:
            break   # 텍스트 승인은 바로 앞 AI 답변의 제안만
    return None, None


def proposal_state(db, org_id, proposal_id: str) -> str | None:
    from ..models import AuditLog
    a = db.scalar(select(AuditLog).where(AuditLog.org_id == org_id, AuditLog.action == "knowledge_save.decide",
                                         AuditLog.target_id == proposal_id).limit(1))
    return a.status if a else None


def decide_proposal(db, user, sess, prop: dict, decision: str, via: str, approval_message_id=None) -> dict:
    """제안 승인·거절(버튼 API·텍스트 승인 공통). 저장되는 것은 제안 당시 내용 그대로(해시 확인). 이미 결정된 제안은 다시 하지 않음."""
    from datetime import datetime, timezone
    from ..audit import audit
    st = proposal_state(db, user.org_id, prop["proposal_id"])
    if st:
        return {"status": st, "already": True}
    if datetime.fromisoformat(prop["expires_at"]) < datetime.now(timezone.utc):
        audit(db, org_id=user.org_id, actor_id=user.user_id, action="knowledge_save.decide", target_type="save_proposal",
              target_id=prop["proposal_id"], status="EXPIRED", detail={"via": via})
        return {"status": "EXPIRED"}
    if _hash(prop["target"], prop.get("customer_id"), prop["content"]) != prop["content_hash"]:
        raise ValueError("CONTENT_HASH_MISMATCH")
    if decision != "APPROVE":
        audit(db, org_id=user.org_id, actor_id=user.user_id, action="knowledge_save.decide", target_type="save_proposal",
              target_id=prop["proposal_id"], status="REJECTED", detail={"via": via})
        db.flush()
        return {"status": "REJECTED"}
    saved = _commit(db, user, sess, prop, approval_message_id)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="knowledge_save.decide", target_type="save_proposal", target_id=prop["proposal_id"],
          status="APPROVED", detail={"via": via, "approver": str(user.user_id), "approval_message_id": str(approval_message_id) if approval_message_id else None,
                                     "content_hash": prop["content_hash"], "target": prop["target"], "scope": prop.get("scope"),
                                     "source_type": prop.get("source_type"), "source_urls": prop.get("source_urls"),
                                     "approved_at": datetime.now(timezone.utc).isoformat(), "expires_at": prop["expires_at"], "saved": saved})
    db.flush()   # 같은 트랜잭션의 재시도도 '이미 결정됨'을 보게(자동 flush 꺼진 세션)
    return {"status": "APPROVED", "saved": saved}


def _commit(db, user, sess, prop: dict, approval_message_id) -> dict:
    """실제 저장: 웹 자료는 Hermes 검수 대기로(정책 유지), 대화 지식은 공용 지식으로."""
    from ..models import Customer, CustomerNote, MemoryVersion
    body = prop["content"]
    anchor = approval_message_id or uuid.uuid5(uuid.NAMESPACE_URL, "proposal:" + prop["proposal_id"])
    if prop["source_type"] == "CHAT":
        from .. import chat_knowledge as ck
        mv = ck.save(db, user, body, anchor, None)
        return {"saved_to": "공용 지식", **ck.item(db, mv)}
    urls = [u for u in prop.get("source_urls") or [] if isinstance(u, str) and u.startswith("http")]
    body = body + ("\n[웹 출처] " + " · ".join(urls) if urls else "\n[웹 출처] (URL 없음)")
    key = uuid.uuid5(uuid.NAMESPACE_URL, f"webfinding:{prop['proposal_id']}")
    if prop["target"] == "CUSTOMER_NOTE":
        cust = db.get(Customer, uuid.UUID(prop["customer_id"])) if prop.get("customer_id") else None
        from ..security import allowed_customer_ids
        if not cust or cust.org_id != user.org_id or cust.customer_id not in allowed_customer_ids(db, user):
            raise ValueError("CUSTOMER_SCOPE_DENIED")
        note = CustomerNote(org_id=user.org_id, customer_id=cust.customer_id, content=body, created_by=user.user_id,
                            source_message_id=approval_message_id, status="PROPOSED", active=False, review_reason=NOTE_PENDING)
        db.add(note)
        db.flush()
        tid, out = note.note_id, {"saved_to": "거래처 특이사항(Hermes 검수 대기)", "note_id": str(note.note_id)}
    else:
        mv = db.scalar(select(MemoryVersion).where(MemoryVersion.subject_type.like("WEB_FINDING%"), MemoryVersion.subject_id == key))
        if mv is None:   # 같은 제안은 한 번만
            mv = MemoryVersion(org_id=user.org_id, subject_type=PENDING_TYPE, subject_id=key, version=1, summary=body, approved_by=user.user_id)
            db.add(mv)
            db.flush()
        tid, out = mv.memory_version_id, {"saved_to": "공용 지식(Hermes 검수 대기)", "memory_version_id": str(mv.memory_version_id)}
    from .. import hermes_verify
    hermes_verify.enqueue_finding(db, user, sess.session_id, prop["target"], tid)   # 사내 DB 반영 전 Hermes 웹 검수(정책 유지)
    return out
NOTE_PENDING = "Hermes 웹 검수 대기"
_HIDDEN = ("HERMES_SKILL", "HERMES_OPS", "ANSWER_RULE")   # Hermes 전용(스킬·운영 기억)·답변 규칙(한 직원에게만 적용되는 것도 있음) — 직원 공용 지식 검색 제외(지시서 §12)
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
    # 지시서 §2: 바로 앞 제안에 대한 명시적 승인일 때만 저장 — 저장되는 것은 제안 당시 내용 그대로
    prop, _m = find_proposal(ctx.db, um.session_id, tool="save_chat_knowledge")
    if prop and approved(um.content):
        sess = ctx.db.get(__import__("app.models", fromlist=["ChatSession"]).ChatSession, um.session_id)
        r = decide_proposal(ctx.db, ctx.user, sess, prop, "APPROVE", via="TEXT", approval_message_id=um.message_id)
        if r["status"] == "APPROVED" or r.get("already"):
            return _out("OK", ctx, records=[(r.get("saved") or {}) | {"proposal_id": prop["proposal_id"], "visibility": "모든 직원 AI 검색 대상"}], total=1)
        return _out("DENIED", ctx, error=r["status"], message="저장 제안이 만료됐습니다. 다시 제안하세요.")
    return _proposal(ctx, "save_chat_knowledge", "SHARED_KNOWLEDGE", a.content, source_type="CHAT")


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
    if web_context(ctx):
        return _out("DENIED", ctx, error="WEB_CONTENT", message=WEB_BYPASS)
    m = db.scalar(select(AgentMemory).where(AgentMemory.agent_id == agent.agent_id, AgentMemory.source_message_id == um.message_id))
    if m is None:   # 같은 메시지 재시도는 중복 저장 안 함
        m = AgentMemory(agent_id=agent.agent_id, content=a.content.strip(), source_message_id=um.message_id)
        db.add(m)
        db.flush()
        audit(db, org_id=user.org_id, actor_id=user.user_id, action="memory.save", target_type="agent_memory", target_id=m.memory_id,
              trace_id=ctx.trace_id, detail={"by": "AI"})
    return _out("OK", ctx, records=[{"memory_id": str(m.memory_id), "content": m.content, "visibility": "본인만(다음 대화부터 AI 가 참고)"}], total=1)


def web_context(ctx, include_prev: bool = True) -> bool:
    """지시서 §2: 이번 실행에서 웹 검색을 했거나(또는 바로 앞 AI 답변이 웹 근거) → 웹 자료를 다른 저장 도구로 우회 저장하지 못하게."""
    if any(t.get("tool") == "web_search" for t in getattr(ctx, "trace", None) or []):
        return True
    if include_prev:
        try:
            _r, _um, prev = _run_msgs(ctx)
        except Exception:   # noqa: BLE001 — 세션이 없는 호출(시험·내부)은 웹 맥락 아님
            return False
        return bool(prev and _web_grounded(prev.content_blocks))
    return False


WEB_BYPASS = ("웹검색 내용은 이 도구로 저장하지 않습니다 — save_web_finding 으로 저장 제안을 만들고 직원 승인·Hermes 검수를 거칩니다. "
              "웹과 무관한 직원 본인 내용이면 다음 차례에 웹 내용 없이 다시 요청하세요.")


def _web_grounded(blocks) -> bool:
    ev = (blocks or {}).get("evidence") or {}
    return bool(((ev.get("web") or {}).get("results")) or ev.get("web_sources"))


def save_web_finding(ctx, a: SaveWebFindingIn):
    from ..audit import audit
    from ..models import Customer, CustomerNote, MemoryVersion
    from .tools import _out
    db, user = ctx.db, ctx.user
    run, um, prev = _run_msgs(ctx)
    if not um:
        return _out("DENIED", ctx, error="SESSION_NOT_BOUND")
    urls0 = [u for u in a.source_urls if isinstance(u, str) and u.startswith("http")][:10]
    if a.target == "CUSTOMER_NOTE":
        cust0 = db.get(Customer, a.customer_id) if a.customer_id else None
        if not cust0 or cust0.org_id != user.org_id or cust0.customer_id not in ctx.allowed:
            return _out("DENIED", ctx, error="CUSTOMER_SCOPE_DENIED")
    # 지시서 §2: 바로 앞 AI 답변의 저장 제안 + 명시적 승인일 때만 저장(내용은 제안 그대로). 그 밖에는 제안만 만든다.
    prop, _m = find_proposal(db, um.session_id, tool="save_web_finding")
    if prop and approved(um.content):
        from ..models import ChatSession
        r = decide_proposal(db, user, db.get(ChatSession, um.session_id), prop, "APPROVE", via="TEXT", approval_message_id=um.message_id)
        if r["status"] == "APPROVED" or r.get("already"):
            return _out("OK", ctx, records=[(r.get("saved") or {}) | {"proposal_id": prop["proposal_id"], "content": prop["content"],
                                                                     "visibility": "Hermes 웹 검수 통과 후 공유"}], total=1)
        return _out("DENIED", ctx, error=r["status"], message="저장 제안이 만료됐습니다. 다시 제안하세요.")
    if not (prev and _web_grounded(prev.content_blocks)) and not any(t.get("tool") == "web_search" for t in getattr(ctx, "trace", None) or []):
        return _out("DENIED", ctx, error="NOT_WEB", message="웹검색 결과가 있는 대화에서만 웹 자료 저장을 제안할 수 있습니다.")
    return _proposal(ctx, "save_web_finding", a.target, a.content, a.customer_id, urls0, source_type="WEB")


def search_shared_knowledge(ctx, a: SearchSharedKnowledgeIn):
    from ..models import MemoryVersion
    from .tools import _out
    terms = [t for t in a.query.split() if len(t) >= 2][:6]
    latest = select(MemoryVersion.subject_type, MemoryVersion.subject_id, func.max(MemoryVersion.version).label("v")).where(
        MemoryVersion.org_id == ctx.user.org_id).group_by(MemoryVersion.subject_type, MemoryVersion.subject_id).subquery()
    q = select(MemoryVersion).join(latest, and_(latest.c.subject_type == MemoryVersion.subject_type, latest.c.subject_id == MemoryVersion.subject_id,
                                                latest.c.v == MemoryVersion.version)).where(   # REC-04: 같은 대상은 최신 버전만(개정 전 요약 제외)
        MemoryVersion.org_id == ctx.user.org_id, MemoryVersion.subject_type.not_in((PENDING_TYPE, "WEB_FINDING_REJECTED", *_HIDDEN)))
    if terms:
        q = q.where(or_(*[MemoryVersion.summary.ilike(f"%{t}%") for t in terms]))
    rows = ctx.db.scalars(q.order_by(MemoryVersion.created_at.desc()).limit(a.limit)).all()
    from ..chat_knowledge import DELETED
    from ..hermes_learning import present
    from .material_tools import source_ref   # 원본 쪽 이미지: show_source_pages(document_code, page_no)
    recs = [{"kind": {"WEB_FINDING": "웹 출처 공용 지식(직원 승인 저장)", "SERVICE_REPORT": "서비스리포트 요약",
                      "CHAT_KNOWLEDGE": "직원 대화 저장 지식", "CASE_KNOWLEDGE": "사례 지식(Hermes 정리 — 사실/가설·적용 조건 확인)"}.get(m.subject_type, m.subject_type),
             "summary": m.summary, **present(ctx.db, m), "saved_at": m.created_at.isoformat(),
             "knowledge_id": str(m.subject_id), "subject_type": m.subject_type, "version": m.version,
             **({"source_page": ref} if (ref := source_ref(m.summary)) else {})}   # 지시서 §8.2: 정본 버전 연결
            for m in rows if not m.summary.startswith(DELETED)]
    return _out("OK" if recs else "EMPTY", ctx, records=recs, total=len(recs))


# ------------------------------------------------------------------ 직원 → Hermes 위임(Owner 2026-12-07)
class AskHermesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=2, max_length=6000)
    kind: str = Field(default="ANSWER", pattern="^(ANSWER|MATERIAL)$", description="ANSWER=찾아서 답하기, MATERIAL=그림·도식·안내 자료 만들기")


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
        j.checkpoint = {**(j.checkpoint or {}), "question": a.question, "ask_kind": a.kind}
    return _out("OK", ctx, records=[{"status": "Hermes 에 요청함", "note": "Hermes 답변은 준비되면 이 대화에 자동으로 표시된다."}], total=1)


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
        res = hermes_bridge.delegate(db, staff, q, sess.session_id, **({"material": True} if (j.checkpoint or {}).get("ask_kind") == "MATERIAL" else {}))
        text, status = res["answer"] or "(Hermes 가 빈 답을 보냈습니다)", "OK"
    except hermes_bridge.HermesUnavailable as e:
        if e.code in ("CALL_FAILED", "CIRCUIT_OPEN"):
            raise  # 일시 장애 → 큐 재시도
        text, status = f"Hermes 에 요청하지 못했습니다: {e}", e.code
    db.add(Message(session_id=sess.session_id, seq=_next_seq(db, sess.session_id), role="assistant", content=text,
                   content_blocks={"kind": "hermes_reply", "provider": "hermes", "status": status, "question": q[:500]}))
    jobs.complete_in_tx(db)
    db.commit()
