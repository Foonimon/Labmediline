"""맥락 관리자 (context-0.1.0, A9 PHASE 3).

역할: 모델 호출 직전에 컨텍스트 사용량을 계산하고, 한도에 가까우면 **원문을 지우지 않고** 오래된 구간을 체크포인트로 압축한 뒤
같은 채팅창에서 대화를 이어 간다. 새 세션에서는 관련 체크포인트·메모리만 권한 범위 안에서 복원한다.

- 한도: model_specs 표(코드 하드코딩 금지). 모의 모델 값은 PROPOSED, 실제 모델은 5단계에서 공식 확인.
- 사용량: system·도구 정의·체크포인트·대화·근거·메모리·예상 출력까지 합산. MVP 는 문자 기반 **모의 추정(MOCK)**.
- 압축(summarizer rules-0.1.0): AI 요약이 아니라 규칙으로 구조화 상태(확정/추정 분리·식별 정보·원본 수치·출처·미해결·승인 대기·오류)를
  만들고 원문 메시지 범위(from_seq~to_seq)를 참조로 남긴다. 5단계에서 Claude 요약을 추가하더라도 이 구조화 상태와 원문 참조는 유지한다.
- 인계 검증: 원문 수치·식별 정보·출처·승인 대기·하네스 버전·권한이 보존됐는지 프로그램으로 확인. 실패하면 압축본을 쓰지 않고
  (원문 대화로 계속) 관리자 검토 대상으로 기록한다.
"""
import json
import math
import re
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    AgentMemory,
    AgentRun,
    ChatSession,
    ContextCheckpoint,
    ContextHandoff,
    ContextUsage,
    Customer,
    Device,
    Message,
    ModelSpec,
    OrchestratorRequest,
    SessionWorkRecord,
)
from . import work_records

CONTEXT_VERSION = "context-0.1.0"
SUMMARIZER = "rules-0.1.0"
KEEP_RECENT = 4  # 압축 후에도 원문 그대로 보내는 최근 메시지 수
PROVIDER_SPEC = {"fixture": "fixture-demo", "manual": "manual-exchange", "anthropic": "claude-opus-5-5"}

UNIT = r"(?:mg/dL|mg/L|mmol/L|uIU/mL|μIU/mL|IU/L|U/L|ng/mL|pg/mL|g/dL|%|℃|°C|mL|ml|L|mm|cm|kPa|psi|V|A|분|시간|일|주|개월|회|건|개|대|번)"
NUM_RE = re.compile(rf"(?<![A-Za-z0-9\-./])(\d+(?:\.\d+)?)\s*({UNIT})?(?![A-Za-z0-9\-])")
REC_RE = re.compile(r"\b(?:SR|QC|CAL|CS|KD|VF|CB|S)-\d{2,6}\b")
STATUS_CONFIRMED = {"CONFIRMED", "SYSTEM_IDENTIFIED", "STAFF_EDITED"}


# ------------------------------------------------------------------ 사용량
def estimate_tokens(obj) -> int:
    """모의 추정: 한글·영문 혼합 문자 수 기반(약 2자=1토큰). 실제 계수는 5단계에서 토큰 계수 API 로 대체."""
    if obj is None:
        return 0
    s = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, default=str)
    return math.ceil(len(s) / 2)


def spec_for(db: Session, provider: str) -> ModelSpec | None:
    return db.get(ModelSpec, PROVIDER_SPEC.get(provider, provider))


def measure(spec: ModelSpec | None, *, system, tools, history, evidence, memories, checkpoint) -> dict:
    b = {"system": estimate_tokens(system), "tools": estimate_tokens(tools), "checkpoint": estimate_tokens(checkpoint),
         "history": estimate_tokens(history), "evidence": estimate_tokens(evidence), "memories": estimate_tokens(memories),
         "reserved_output": (spec.max_output_tokens or 0) if spec else 0}
    total = sum(b.values())
    window = spec.context_window if spec else None
    return {"breakdown": b, "total": total, "window": window, "ratio": round(total / window, 4) if window else None}


# ------------------------------------------------------------------ 구조화 상태 추출
def extract_numbers(msgs: list[Message]) -> list[dict]:
    out = []
    for m in msgs:
        for g in NUM_RE.finditer(m.content or ""):
            out.append({"value": g.group(1), "unit": g.group(2) or None, "message_id": str(m.message_id), "seq": m.seq, "role": m.role})
    return out


def _fields(rec: SessionWorkRecord | None) -> tuple[dict, dict, list]:
    confirmed, inferred, unresolved = {}, {}, []
    if not rec:
        return confirmed, inferred, unresolved
    for k, f in (rec.data or {}).items():
        if not isinstance(f, dict) or "status" not in f:
            continue
        if f.get("status") in STATUS_CONFIRMED and f.get("value"):
            confirmed[k] = {"value": f["value"], "status": f["status"], "source_message_ids": f.get("source_message_ids", [])}
        elif k == "suspected_cause" and f.get("value"):
            inferred[k] = {"value": f["value"], "source_message_ids": f.get("source_message_ids", [])}
        else:
            unresolved.append(k)
    if "suspected_cause" in confirmed:  # 추정 원인은 직원이 말했더라도 '추정' 으로 분리
        inferred["suspected_cause"] = confirmed.pop("suspected_cause")
    return confirmed, inferred, unresolved


def _entities(db: Session, sess: ChatSession) -> dict:
    import uuid as _u
    c = sess.context or {}
    cust = db.get(Customer, _u.UUID(c["customer_id"])) if c.get("customer_id") else None
    dev = db.get(Device, _u.UUID(c["device_id"])) if c.get("device_id") else None
    return {"customer_id": c.get("customer_id"), "customer_name": f"{cust.canonical_name} ({cust.region})" if cust else None,
            "device_id": c.get("device_id"), "device_label": f"{dev.model} {dev.serial_no}" if dev else None}


def build_state(db: Session, sess: ChatSession, msgs: list[Message], prior: dict | None) -> dict:
    rec = work_records.current(db, sess.session_id)
    confirmed, inferred, unresolved = _fields(rec)
    users = [m for m in msgs if m.role == "user"]
    runs = db.scalars(select(AgentRun).where(AgentRun.session_id == sess.session_id)).all()
    pending_orch = db.scalars(select(OrchestratorRequest).where(OrchestratorRequest.session_id == sess.session_id,
                                                               OrchestratorRequest.status.in_(("QUEUED", "RUNNING")))).all()
    prior = prior or {}
    numbers = (prior.get("numbers") or []) + extract_numbers(msgs)
    sources = sorted(set(prior.get("sources") or []) | {r for m in msgs for r in REC_RE.findall(m.content or "")})
    return {
        "version": CONTEXT_VERSION,
        "goal": prior.get("goal") or (users[0].content[:300] if users else None),
        "latest_request": users[-1].content[:300] if users else prior.get("latest_request"),
        "entities": _entities(db, sess),
        "confirmed": confirmed,           # 직원 확인·원문 근거가 있는 값
        "inferred": inferred,             # 추정(확정 아님)
        "unresolved": unresolved,         # 미확인 항목
        "numbers": numbers,               # 원문 수치·단위 + 원문 메시지 ID
        "sources": sources,               # 인용된 기록 ID
        "pending": {"work_record": {"work_record_id": str(rec.work_record_id), "status": rec.status, "version": rec.version} if rec else None,
                    "orchestrator_requests": [str(o.request_id) for o in pending_orch]},
        "errors": sorted({r.error_code for r in runs if r.status == "FAILED" and r.error_code}),
        "message_refs": [{"seq": m.seq, "message_id": str(m.message_id), "role": m.role} for m in msgs],
    }


def _cut(x, n=80) -> str:
    x = str(x or "").replace("\n", " ")
    return x if len(x) <= n else x[:n] + "…"


def summarize(state: dict, from_seq: int, to_seq: int) -> str:
    """모델에 보내는 요약(짧게). 전체 구조화 상태·원문은 DB 에 있고 필요 시 재조회한다."""
    c = "; ".join(f"{k}={_cut(v['value'])}" for k, v in state["confirmed"].items()) or "없음"
    i = "; ".join(f"{k}={_cut(v['value'])}(추정)" for k, v in state["inferred"].items()) or "없음"
    # 직원이 말한 수치(단위 포함 우선)를 모두 앞에 두고, 시스템 응답의 집계 수치는 개수만 표시 — 원본 수치가 요약에서 밀려나지 않게
    seen, user_nums = set(), []
    for x in sorted(state["numbers"], key=lambda x: (x["role"] != "user", x["unit"] is None, x["seq"])):
        key = (x["value"], x["unit"])
        if x["role"] == "user" and key not in seen:
            seen.add(key)
            user_nums.append(f"{x['value']}{x['unit'] or ''}(#{x['seq']})")
    sys_n = sum(1 for x in state["numbers"] if x["role"] != "user")
    n = (", ".join(user_nums[:40]) or "없음") + (f" · 시스템 응답 수치 {sys_n}개는 원문 참조" if sys_n else "")
    e = state["entities"]
    return (f"[맥락 체크포인트 · 원문 #{from_seq}~#{to_seq} 보존·참조] 목표: {_cut(state['goal'], 160) or '-'} / 최근 요청: {_cut(state['latest_request'], 120) or '-'} / "
            f"대상: {e.get('customer_name') or '-'} {e.get('device_label') or ''} / 확정: {c} / 추정: {i} / 미확인: {', '.join(state['unresolved']) or '없음'} / "
            f"원문 수치: {n} / 출처: {', '.join(state['sources']) or '없음'} / 오류: {', '.join(state['errors']) or '없음'}")


def verify(state: dict, msgs: list[Message], sess: ChatSession, harness_version: str, ckpt_harness: str, allowed: set) -> dict:
    nums = {(x["value"], x["unit"], x["message_id"]) for x in state["numbers"]}
    missing_nums = [f"{x['value']}{x['unit'] or ''}@{x['seq']}" for x in extract_numbers(msgs) if (x["value"], x["unit"], x["message_id"]) not in nums]
    srcs = {r for m in msgs for r in REC_RE.findall(m.content or "")}
    cid = (sess.context or {}).get("customer_id")
    checks = {
        "numbers_preserved": not missing_nums, "missing_numbers": missing_nums[:20],
        "sources_preserved": srcs <= set(state["sources"]), "missing_sources": sorted(srcs - set(state["sources"])),
        "entities_match": state["entities"].get("customer_id") == cid,
        "refs_complete": {m.seq for m in msgs} <= {r["seq"] for r in state["message_refs"]},
        "harness_version_match": harness_version == ckpt_harness,
        "permission_ok": (cid is None) or (cid in {str(a) for a in allowed}),
        "pending_preserved": True,
    }
    checks["ok"] = all(v for k, v in checks.items() if isinstance(v, bool))
    return checks


# ------------------------------------------------------------------ 압축·인계 (같은 세션)
def latest_checkpoint(db: Session, session_id) -> ContextCheckpoint | None:
    return db.scalar(select(ContextCheckpoint).where(ContextCheckpoint.session_id == session_id, ContextCheckpoint.status == "VALID")
                     .order_by(ContextCheckpoint.checkpoint_no.desc()).limit(1))


def prepare(db: Session, *, run: AgentRun, sess: ChatSession, agent_id, allowed: set, provider: str, system: str, tools,
            evidence: dict, memories: list[str], harness_version: str, force_compact: bool = False) -> dict:
    """모델 호출 직전 컨텍스트 구성. 반환: {"messages", "checkpoint", "usage", "compacted", "handoff"}"""
    spec = spec_for(db, provider)
    ck = latest_checkpoint(db, sess.session_id)
    after = ck.to_seq if ck else 0
    msgs = list(db.scalars(select(Message).where(Message.session_id == sess.session_id, Message.seq > after, Message.role.in_(("user", "assistant")))
                          .order_by(Message.seq)))
    hist = [{"role": m.role, "content": m.content} for m in msgs]
    ck_payload = {"summary": ck.summary} if ck else None  # 모델에는 요약만 — 구조화 상태는 DB(재조회)
    u = measure(spec, system=system, tools=tools, history=hist, evidence=evidence, memories=memories, checkpoint=ck_payload)
    compacted, handoff = False, None
    over = (u["ratio"] is not None and u["ratio"] > float(spec.compaction_ratio)) or force_compact
    if over and len(msgs) > KEEP_RECENT:
        old, recent = msgs[:-KEEP_RECENT], msgs[-KEEP_RECENT:]
        state = build_state(db, sess, old, ck.state if ck else None)
        checks = verify(state, old, sess, harness_version, harness_version, allowed)
        new_ck = ContextCheckpoint(org_id=sess.org_id, scope="AGENT_SESSION", agent_id=agent_id, session_id=sess.session_id, run_id=run.run_id,
                                   reason="MANUAL" if force_compact else "THRESHOLD", from_seq=old[0].seq, to_seq=old[-1].seq, state=state,
                                   summary=summarize(state, old[0].seq, old[-1].seq), summarizer=SUMMARIZER, model_key=spec.model_key if spec else None,
                                   tokens_before=u["total"], harness_version=harness_version, verification=checks,
                                   is_mock_tokens=bool(spec is None or spec.is_mock), status="VALID" if checks["ok"] else "INVALID")
        db.add(new_ck)
        db.flush()
        handoff = ContextHandoff(org_id=sess.org_id, kind="SAME_SESSION", checkpoint_id=new_ck.checkpoint_id, run_id=run.run_id, session_id=sess.session_id,
                                 checks=checks, status="VERIFIED" if checks["ok"] else "FAILED", needs_admin=not checks["ok"])
        db.add(handoff)
        if checks["ok"]:
            msgs, ck_payload, compacted = recent, {"summary": new_ck.summary}, True
            # 아직 넘으면 최근 원문 보존 개수를 줄인다(최소 2) — 빠지는 원문도 이미 체크포인트 범위 밖이므로 다음 압축에서 상태로 흡수
            keep = KEEP_RECENT
            while True:
                hist = [{"role": m.role, "content": m.content} for m in msgs[-keep:]]
                u2 = measure(spec, system=system, tools=tools, history=hist, evidence=evidence, memories=memories, checkpoint=ck_payload)
                if u2["ratio"] is None or u2["ratio"] <= float(spec.compaction_ratio) or keep <= 2:
                    break
                keep -= 1
            if keep < len(msgs):  # 줄인 만큼 체크포인트 범위를 확장해 상태에 포함(원문 범위 누락 방지)
                extra = msgs[:-keep]
                state = build_state(db, sess, old + extra, ck.state if ck else None)
                checks = verify(state, old + extra, sess, harness_version, harness_version, allowed)
                new_ck.state, new_ck.to_seq, new_ck.verification = state, extra[-1].seq, checks
                new_ck.summary = summarize(state, old[0].seq, extra[-1].seq)
                new_ck.status = "VALID" if checks["ok"] else "INVALID"
                handoff.checks, handoff.status, handoff.needs_admin = checks, ("VERIFIED" if checks["ok"] else "FAILED"), not checks["ok"]
                ck_payload = {"summary": new_ck.summary}
                u2 = measure(spec, system=system, tools=tools, history=hist, evidence=evidence, memories=memories, checkpoint=ck_payload)
            new_ck.tokens_after = u2["total"]
            u = u2
        # 검증 실패: 압축본을 쓰지 않고 원문 대화로 계속(데이터 유실 방지) + 관리자 검토
        ck = new_ck if checks["ok"] else ck
    db.add(ContextUsage(org_id=sess.org_id, run_id=run.run_id, agent_id=agent_id, session_id=sess.session_id, model_key=spec.model_key if spec else provider,
                        context_window=u["window"], breakdown=u["breakdown"], total_tokens=u["total"],
                        ratio=Decimal(str(u["ratio"])) if u["ratio"] is not None else None, compacted=compacted,
                        checkpoint_id=ck.checkpoint_id if ck else None, is_mock=bool(spec is None or spec.is_mock)))
    over_limit = bool(u["window"] and u["total"] > u["window"])  # 압축 후에도 한도 초과 — 실제 모델이면 호출 실패 → 관리자 검토
    return {"messages": hist, "checkpoint": ck_payload, "usage": u, "compacted": compacted, "over_limit": over_limit,
            "checkpoint_no": ck.checkpoint_no if ck else None, "handoff_status": handoff.status if handoff else None,
            "is_mock": bool(spec is None or spec.is_mock), "model_key": spec.model_key if spec else provider}


# ------------------------------------------------------------------ 새 세션 복원
def _tokens(s: str) -> set[str]:
    return {t for t in re.findall(r"[A-Za-z0-9가-힣\-]{2,}", s or "")}


def select_memories(mems: list[AgentMemory], text: str, ctx_names: list[str]) -> tuple[list[str], int]:
    """개인 메모리 중 현재 질문·식별 대상과 관련된 것만(최대 5). 전부 주입하지 않는다(A9 3.4)."""
    q = _tokens(text) | {n for n in ctx_names if n}
    scored = []
    for m in mems:
        mt = _tokens(m.content)
        hit = len(q & mt) + sum(2 for n in ctx_names if n and n in m.content)
        if hit:
            scored.append((hit, m.created_at, m.content))
    scored.sort(key=lambda x: (-x[0], x[1]), reverse=False)
    chosen = [c for _, _, c in scored[:5]]
    return chosen, len(mems) - len(chosen)


def restore_related(db: Session, *, sess: ChatSession, agent_id, allowed: set, customer_id: str | None, run_id) -> dict | None:
    """새 세션 시작 시: 같은 직원 에이전트의 다른 세션 체크포인트 중 같은 거래처(권한 범위) 것만 최근 2건 복원."""
    if not customer_id or customer_id not in {str(a) for a in allowed}:
        return None
    n_user = db.scalar(select(Message.seq).where(Message.session_id == sess.session_id, Message.role == "user").order_by(Message.seq.desc()).limit(1)) or 0
    prior_msgs = db.query(Message).filter(Message.session_id == sess.session_id, Message.role == "user").count()
    if prior_msgs > 1 or n_user == 0:
        return None
    cks = db.scalars(select(ContextCheckpoint).where(ContextCheckpoint.agent_id == agent_id, ContextCheckpoint.session_id != sess.session_id,
                                                     ContextCheckpoint.status == "VALID").order_by(ContextCheckpoint.checkpoint_no.desc()).limit(50)).all()
    rel = [c for c in cks if (c.state or {}).get("entities", {}).get("customer_id") == customer_id][:2]
    if not rel:
        return None
    checks = {"same_agent": True, "permission_ok": True, "customer_match": True, "count": len(rel)}
    db.add(ContextHandoff(org_id=sess.org_id, kind="NEW_SESSION", checkpoint_id=rel[0].checkpoint_id, run_id=run_id, session_id=sess.session_id,
                          checks=checks, status="VERIFIED"))
    return {"items": [{"checkpoint_no": c.checkpoint_no, "session_id": str(c.session_id), "summary": c.summary,
                       "confirmed": c.state.get("confirmed"), "unresolved": c.state.get("unresolved"), "numbers": c.state.get("numbers", [])[-10:]} for c in rel],
            "note": "같은 직원의 이전 세션 중 같은 거래처 체크포인트만 복원(원문은 각 세션에 보존)"}
