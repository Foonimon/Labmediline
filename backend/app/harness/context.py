"""맥락 관리자 (context-0.1.0, A9 PHASE 3).

역할: 모델 호출 직전에 컨텍스트 사용량을 계산하고, 한도에 가까우면 **원문을 지우지 않고** 오래된 구간을 체크포인트로 압축한 뒤
같은 채팅창에서 대화를 이어 간다. 새 세션에서는 관련 체크포인트·메모리만 권한 범위 안에서 복원한다.

- 한도: model_specs 표(코드 하드코딩 금지). 모의 모델 값은 PROPOSED, 실제 모델은 5단계에서 공식 확인.
- 사용량: system·도구 정의·체크포인트·대화·근거·메모리·예상 출력까지 합산. MVP 는 문자 기반 **모의 추정(MOCK)**.
- 압축(summarizer rules-0.1.0): AI 요약이 아니라 규칙으로 구조화 상태(확정/추정 분리·식별 정보·원본 수치·출처·미해결·승인 대기·오류)를
  만들고 원문 메시지 범위(from_seq~to_seq)를 참조로 남긴다. 5단계에서 Claude 요약을 추가하더라도 이 구조화 상태와 원문 참조는 유지한다.
- 인계 검증: 원문 수치·식별 정보·출처·승인 대기·하네스 버전·권한이 보존됐는지 프로그램으로 확인. 원문에서 재구성·검증하고 실패하면 모델 호출을 차단해 관리자 검토 대상으로 기록한다.
"""
import hashlib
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
    MasterChangeRequest,
    SessionInbox,
    WorkJob,
    ModelSpec,
    OrchestratorRequest,
    SessionWorkRecord,
)
from . import work_records

CONTEXT_VERSION = "context-0.2.0"
SUMMARIZER = "rules-0.2.0"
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
    if provider == "test_gemini":
        from ..providers.test_ai import model_for
        return db.get(ModelSpec, model_for(provider))
    if provider == "anthropic":
        from ..config import get_settings
        return db.get(ModelSpec, get_settings().anthropic_model)
    return db.get(ModelSpec, PROVIDER_SPEC.get(provider, provider))


def payload_budgets(db, provider):
    if provider == "test_gemini":
        from ..providers.test_ai import model_for, fallback_chain
        models = [model_for(provider), *fallback_chain(provider)]
    elif provider == "anthropic":
        from ..config import get_settings
        models = [get_settings().anthropic_model]
    else:
        return {}
    result = {}
    for key in models:
        spec = db.get(ModelSpec,key)
        if spec and spec.provider == provider:
            result[key] = {"window":spec.context_window,"output":spec.max_output_tokens,"status":spec.spec_status}
    return result


def measure(spec: ModelSpec | None, *, system, tools, history, evidence, memories, checkpoint) -> dict:
    def count(obj):
        if spec and getattr(spec, "token_counter", None) == "UTF8_BYTES_ESTIMATE":
            return len(json.dumps(obj, ensure_ascii=False, default=str, separators=(",",":")).encode("utf-8"))
        return estimate_tokens(obj)
    b = {"system": count(system), "tools": count(tools), "checkpoint": count(checkpoint),
         "history": count(history), "evidence": count(evidence), "memories": count(memories),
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


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def message_refs(msgs):
    return [{"seq": m.seq, "message_id": str(m.message_id), "role": m.role,
             "sha256": digest({"content": m.content, "content_blocks": m.content_blocks})} for m in msgs]


def _task_scope(run):
    p = run.plan or {}
    task = p.get("task") or {}
    cid = (p.get("customer") or {}).get("customer_id") or task.get("customer_id")
    devices = [d.get("device_id") for d in (p.get("devices") or []) if d.get("device_id")]
    return cid, devices, p.get("status")


def pending_snapshot(db: Session, sess: ChatSession) -> dict:
    """Read actual persisted workflow/approval/step/target state; no assumed True."""
    rec = work_records.current(db, sess.session_id)
    rs = list(db.scalars(select(AgentRun).where(AgentRun.session_id == sess.session_id,
                AgentRun.org_id == sess.org_id).order_by(AgentRun.run_id)))
    requests = list(db.scalars(select(OrchestratorRequest).where(OrchestratorRequest.session_id == sess.session_id,
                OrchestratorRequest.org_id == sess.org_id).order_by(OrchestratorRequest.request_id)))
    jobs = list(db.scalars(select(WorkJob).where(WorkJob.session_id == sess.session_id, WorkJob.org_id == sess.org_id,
                WorkJob.status.in_(("QUEUED", "RUNNING", "QUARANTINED"))).order_by(WorkJob.job_id)))
    changes = list(db.scalars(select(MasterChangeRequest).where(MasterChangeRequest.session_id == sess.session_id,
                MasterChangeRequest.org_id == sess.org_id).order_by(MasterChangeRequest.request_id)))
    inbox = list(db.scalars(select(SessionInbox).where(SessionInbox.session_id == sess.session_id,
                SessionInbox.delivered_at.is_(None)).order_by(SessionInbox.inbox_id)))
    task_ctx = sess.context or {}
    def change_customer(c):
        if c.target_type == "CUSTOMER":
            return str(c.target_id) if c.target_id else None
        if c.target_id:
            d = db.get(Device, c.target_id)
            if d and d.org_id == sess.org_id:
                return str(d.customer_id)
        return (c.changes.get("customer_id") or {}).get("new")
    return {
        "work_record": {"work_record_id": str(rec.work_record_id), "status": rec.status, "version": rec.version,
                        "customer_id": (rec.data or {}).get("customer_id"), "device_id": (rec.data or {}).get("device_id"),
                        "candidate_id": str(rec.candidate_id) if rec.candidate_id else None,
                        "data_sha256": digest(rec.data)} if rec else None,
        "orchestrator_requests": [{"request_id": str(o.request_id), "run_id": str(o.run_id), "status": o.status,
                                    "steps_done": list(o.steps_done or []), "next_step": o.next_step,
                                    "target_session": str(o.session_id), "delivery_status": o.delivery_status,
                                    "result_sha256": digest(o.result)} for o in requests
                                    if o.status in ("QUEUED", "RUNNING") or o.delivery_status != "DELIVERED"],
        "jobs": [{"job_id": str(j.job_id), "ref_id": str(j.ref_id), "status": j.status,
                  "steps_done": list((j.checkpoint or {}).get("steps_done") or []),
                  "next_step": (j.checkpoint or {}).get("next_step"), "checkpoint_sha256": digest(j.checkpoint)}
                 for j in jobs],
        "master_changes": [{"request_id": str(c.request_id), "status": c.status,
                            "target_id": str(c.target_id) if c.target_id else None,
                            "target_type": c.target_type, "customer_id": change_customer(c),
                            "changes_sha256": digest(c.changes)} for c in changes],
        "inbox": [{"inbox_id": str(i.inbox_id), "event_id": str(i.event_id), "target_session": str(i.session_id),
                   "summary_sha256": digest(i.summary)} for i in inbox],
        "task": task_ctx.get("task"), "pending_task": task_ctx.get("pending_task"),
        "runs": [{"run_id": str(x.run_id), "status": x.status, "customer_id": _task_scope(x)[0],
                  "retrieval_sha256": digest(x.retrieval)} for x in rs if x.status not in ("COMPLETED", "CANCELLED")],
    }


def _related_messages(db, sess, msgs, allowed, run_id=None):
    """Keep raw messages intact; only deliver messages with compatible scope.
    Unbound legacy assistant results are not treated as current scoped evidence.
    """
    cur = sess.context or {}
    cid, did = cur.get("customer_id"), cur.get("device_id")
    permitted = {str(a) for a in allowed}
    runs = {x.run_id: x for x in db.scalars(select(AgentRun).where(AgentRun.session_id == sess.session_id,
                                                                 AgentRun.org_id == sess.org_id))}
    original = (cur.get("task") or {}).get("original_message_id")
    result = []
    for m in msgs:
        if m.run_id == run_id and run_id is not None or str(m.message_id) == original:
            result.append(m)
            continue
        r = runs.get(m.run_id)
        if not r:
            continue
        rcid, devs, status = _task_scope(r)
        if status in ("DENIED", "AMBIGUOUS"):
            continue
        if rcid and (rcid not in permitted or rcid != cid):
            continue
        if did and devs and did not in devs:
            continue
        if m.role=="assistant":
            from .schedule_runtime import historical_visible
            from ..models import User
            u=db.get(User,sess.user_id,populate_existing=True)
            if not u or not historical_visible(db,u,m.content_blocks or {}):continue
        if not rcid and m.role == "assistant":
            # Unbound historical assistant evidence can contain other customers.
            ev = r.retrieval or {}
            if cid or ev.get("org_device_search") or ev.get("org_summary") or ev.get("attachments"):
                continue
        if not rcid and cid and m.role == "user" and status != "NO_CONTEXT":
            continue
        result.append(m)
    return result


def _model_context(db, sess, msgs, pending, entities, allowed, run_id=None):
    related = _related_messages(db, sess, msgs, allowed, run_id)
    cid, did = entities.get("customer_id"), entities.get("device_id")
    rec = work_records.current(db, sess.session_id)
    wr = pending.get("work_record")
    rec_ok = wr and wr.get("customer_id") == cid and (not did or wr.get("device_id") in (None, did))
    confirmed, inferred, unresolved = _fields(rec if rec_ok else None)
    users = [m for m in related if m.role == "user"]
    task = pending.get("task") or {}
    # IDs and statuses of relevant work are explicitly delivered; cross-target snapshots stay in DB.
    related_runs = {str(m.run_id) for m in related if m.run_id}
    if run_id is not None:
        related_runs.add(str(run_id))
    model_pending = {
        "task": task if task.get("customer_id") in (None, cid) else None,
        "pending_task": pending.get("pending_task") if not cid or (pending.get("pending_task") or {}).get("customer_id") == cid else None,
        "work_record": wr if rec_ok else None,
        "master_changes": [c for c in pending.get("master_changes", []) if c.get("customer_id") == cid and cid],
        "orchestrator_requests": [o for o in pending.get("orchestrator_requests", []) if o["run_id"] in related_runs],
        "jobs": [j for j in pending.get("jobs", []) if j["ref_id"] in related_runs],
        "runs": [x for x in pending.get("runs", []) if x["run_id"] in related_runs],
    }
    return {"goal": users[0].content if users else None,
            "latest_request": task.get("original_request") or (users[-1].content if users else None),
            "entities": entities, "confirmed": confirmed, "inferred": inferred, "unresolved": unresolved,
            "pending": model_pending,
            # All relevant numbers carry source seq/role; no 40-number truncation.
            "numbers": [{"value": x["value"], "unit": x["unit"], "seq": x["seq"], "role": x["role"]}
                        for x in extract_numbers(related)],
            "sources": sorted({code for m in related for code in REC_RE.findall(m.content or "")}),
            "message_refs": [{"seq": m.seq, "message_id": str(m.message_id), "role": m.role} for m in related],
            "tool_result_refs": [{"run_id":str(x.run_id),"retrieval_sha256":digest(x.retrieval)}
                for x in db.scalars(select(AgentRun).where(AgentRun.session_id == sess.session_id,
                    AgentRun.org_id == sess.org_id).order_by(AgentRun.run_id))
                if str(x.run_id) in related_runs and x.run_id != run_id]}


def build_state(db: Session, sess: ChatSession, msgs: list[Message], prior: dict | None,
                *, allowed=None, run_id=None) -> dict:
    # Rebuild the complete compressed prefix from persisted originals. Never concatenate
    # an unverified old checkpoint or discard earlier message references.
    rec = work_records.current(db, sess.session_id)
    confirmed, inferred, unresolved = _fields(rec)
    users = [m for m in msgs if m.role == "user"]
    pending = pending_snapshot(db, sess)
    entities = _entities(db, sess)
    runs = list(db.scalars(select(AgentRun).where(AgentRun.session_id == sess.session_id,
                     AgentRun.org_id == sess.org_id).order_by(AgentRun.run_id)))
    msg_runs = {m.run_id for m in msgs}
    return {
        "version": CONTEXT_VERSION,
        "goal": users[0].content if users else None,
        "latest_request": users[-1].content if users else None,
        "entities": entities, "confirmed": confirmed, "inferred": inferred, "unresolved": unresolved,
        "numbers": extract_numbers(msgs),
        "sources": sorted({code for m in msgs for code in REC_RE.findall(m.content or "")}),
        "pending": pending,
        "tool_result_refs": [{"run_id": str(x.run_id), "retrieval_sha256": digest(x.retrieval),
                              "plan_sha256": digest(x.plan)} for x in runs if x.run_id in msg_runs],
        "errors": sorted({x.error_code for x in runs if x.status == "FAILED" and x.error_code}),
        "message_refs": message_refs(msgs),
        "model_context": _model_context(db, sess, msgs, pending, entities, allowed or set(), run_id),
    }


def summarize(state: dict, from_seq: int, to_seq: int) -> str:
    """Human-readable audit summary, not the payload used as model input."""
    m = state.get("model_context") or {}
    e = m.get("entities") or {}
    n = ", ".join(f"{x['value']}{x['unit'] or ''}(#{x['seq']})" for x in m.get("numbers", []) if x["role"] == "user")
    return (f"[맥락 체크포인트 · 원문 #{from_seq}~#{to_seq} 보존·참조] 목표: {m.get('goal') or '-'} / "
            f"대상: {e.get('customer_name') or '-'} {e.get('device_label') or ''} / 원문 수치: {n or '없음'} / "
            f"업무 상태·출처는 구조화 체크포인트 참조")


def verify(state: dict, msgs: list[Message], sess: ChatSession, harness_version: str, ckpt_harness: str,
           allowed: set, *, expected_pending: dict, expected_entities: dict, expected_model_context: dict,
           expected_tool_refs: list, payload: dict) -> dict:
    nums = extract_numbers(msgs)
    srcs = sorted({r for m in msgs for r in REC_RE.findall(m.content or "")})
    cid = (sess.context or {}).get("customer_id")
    checks = {
        "numbers_preserved": state.get("numbers") == nums,
        "sources_preserved": state.get("sources") == srcs,
        "entities_match": state.get("entities") == expected_entities,
        "refs_complete": state.get("message_refs") == message_refs(msgs),
        "harness_version_match": harness_version == ckpt_harness,
        "permission_ok": cid is None or cid in {str(a) for a in allowed},
        "pending_preserved": state.get("pending") == expected_pending,
        "tool_results_preserved": state.get("tool_result_refs") == expected_tool_refs,
        "model_context_preserved": state.get("model_context") == expected_model_context and
                                   payload == expected_model_context,
    }
    checks["ok"] = all(checks.values())
    return checks


# ------------------------------------------------------------------ 압축·인계 (같은 세션)
def latest_checkpoint(db: Session, session_id) -> ContextCheckpoint | None:
    return db.scalar(select(ContextCheckpoint).where(ContextCheckpoint.session_id == session_id,
                     ContextCheckpoint.scope == "AGENT_SESSION", ContextCheckpoint.status == "VALID")
                     .order_by(ContextCheckpoint.checkpoint_no.desc()).limit(1))


def prepare(db: Session, *, run: AgentRun, sess: ChatSession, agent_id, allowed: set, provider: str, system: str, tools,
            evidence: dict, memories: list[str], harness_version: str, force_compact: bool = False, recovery: bool = False) -> dict:
    """Build actual model history and independently verify the exact structured payload."""
    spec = spec_for(db, provider)
    ck = latest_checkpoint(db, sess.session_id)
    all_msgs = list(db.scalars(select(Message).where(Message.session_id == sess.session_id,
                  Message.role.in_(("user", "assistant"))).order_by(Message.seq)))
    related = _related_messages(db, sess, all_msgs, allowed, run.run_id)
    hist = [{"role": m.role, "content": m.content} for m in related]
    # Latest pending state is available on every model call, not only on compaction.
    pending = pending_snapshot(db, sess)
    entities = _entities(db, sess)
    evidence["work_context"] = _model_context(db, sess, [], pending, entities, allowed, run.run_id)
    u = measure(spec, system=system, tools=tools, history=hist, evidence=evidence, memories=memories, checkpoint=None)
    checkpoint, handoff, compacted, chosen = None, None, False, None
    prior_raw_ok = True
    if ck and (ck.state or {}).get("version") == CONTEXT_VERSION:
        prior_msgs = [m for m in all_msgs if ck.to_seq is not None and m.seq <= ck.to_seq]
        prior_raw_ok = (ck.org_id == sess.org_id and ck.agent_id == agent_id and
                        (ck.state or {}).get("message_refs") == message_refs(prior_msgs))
    scope_ok = (sess.org_id == run.org_id and sess.agent_id == agent_id and sess.user_id == run.user_id and
                (not entities.get("customer_id") or entities["customer_id"] in {str(a) for a in allowed}))
    over = (u["ratio"] is not None and u["ratio"] > float(spec.compaction_ratio)) or force_compact or bool(ck)
    if not prior_raw_ok or not scope_ok:
        checks = {"prior_raw_preserved": prior_raw_ok, "permission_ok": scope_ok, "ok": False}
        handoff = ContextHandoff(org_id=sess.org_id, kind="SAME_SESSION", checkpoint_id=ck.checkpoint_id if ck else None,
                                 run_id=run.run_id, session_id=sess.session_id, checks=checks, status="FAILED", needs_admin=True)
        db.add(handoff)
    elif over and len(all_msgs) > KEEP_RECENT:
        before = u["total"]
        for keep in range(KEEP_RECENT, 1, -1):
            old, recent = all_msgs[:-keep], all_msgs[-keep:]
            state = build_state(db, sess, old, None, allowed=allowed, run_id=run.run_id)
            payload = state.get("model_context")
            # Use a structured JSON message, not a lossy summary or duplicated UI metadata.
            model_message = "[검증된 이전 맥락; 과거 정보, 현재 정본과 구분]\n" + json.dumps(payload, ensure_ascii=False, sort_keys=True)
            prefix = [{"role": "user", "content": model_message},
                      {"role": "assistant", "content": "체크포인트를 확인했습니다."}]
            hist = [{"role": m.role, "content": m.content} for m in _related_messages(db, sess, recent, allowed, run.run_id)]
            u = measure(spec, system=system, tools=tools, history=hist, evidence=evidence, memories=memories, checkpoint=prefix)
            if u["ratio"] is None or u["ratio"] <= float(spec.compaction_ratio) or keep == 2:
                break
        expected_pending = pending_snapshot(db, sess)
        expected_entities = _entities(db, sess)
        expected_model = _model_context(db, sess, old, expected_pending, expected_entities, allowed, run.run_id)
        msg_runs = {m.run_id for m in old}
        expected_tools = [{"run_id": str(x.run_id), "retrieval_sha256": digest(x.retrieval), "plan_sha256": digest(x.plan)}
                          for x in db.scalars(select(AgentRun).where(AgentRun.session_id == sess.session_id,
                          AgentRun.org_id == sess.org_id).order_by(AgentRun.run_id)) if x.run_id in msg_runs]
        checks = verify(state, old, sess, harness_version, run.policy_version, allowed, expected_pending=expected_pending,
                        expected_entities=expected_entities, expected_model_context=expected_model, expected_tool_refs=expected_tools,
                        payload=json.loads(model_message.split("\n",1)[1]))
        checks["current_pending_preserved"] = evidence["work_context"] == _model_context(db, sess, [], expected_pending,
                                                                                       expected_entities, allowed, run.run_id)
        checks["ok"] = checks["ok"] and checks["current_pending_preserved"]
        checks["model_context_sha256"] = digest(payload)
        chosen = ContextCheckpoint(org_id=sess.org_id, scope="AGENT_SESSION", agent_id=agent_id, session_id=sess.session_id,
                      run_id=run.run_id, reason="RECOVERY" if recovery else "MANUAL" if force_compact else "THRESHOLD", from_seq=old[0].seq, to_seq=old[-1].seq,
                      state=state, summary=summarize(state, old[0].seq, old[-1].seq), summarizer=SUMMARIZER,
                      model_key=spec.model_key if spec else None, tokens_before=before, tokens_after=u["total"],
                      harness_version=harness_version, verification=checks, is_mock_tokens=bool(spec is None or spec.is_mock),
                      status="VALID" if checks["ok"] else "INVALID")
        db.add(chosen); db.flush()
        handoff = ContextHandoff(org_id=sess.org_id, kind="SAME_SESSION", checkpoint_id=chosen.checkpoint_id, run_id=run.run_id,
                                 session_id=sess.session_id, checks=checks, status="VERIFIED" if checks["ok"] else "FAILED",
                                 needs_admin=not checks["ok"])
        db.add(handoff)
        if checks["ok"]:
            checkpoint = {"summary": chosen.summary, "prefix": prefix}
            compacted = True
    # Extremely high ratios exceed the historic NUMERIC(6,4) column; preserve exact
    # total/window and expose the actual ratio in the response, not a DB overflow.
    persisted_ratio = Decimal(str(u["ratio"])) if u["ratio"] is not None and u["ratio"] < 99.9999 else None
    db.add(ContextUsage(org_id=sess.org_id, run_id=run.run_id, agent_id=agent_id, session_id=sess.session_id,
                        model_key=spec.model_key if spec else provider, context_window=u["window"], breakdown=u["breakdown"],
                        total_tokens=u["total"], ratio=persisted_ratio, compacted=compacted,
                        checkpoint_id=chosen.checkpoint_id if chosen else None, is_mock=bool(spec is None or spec.is_mock)))
    over_limit = bool(u["window"] and u["total"] > u["window"])
    return {"messages": hist, "checkpoint": checkpoint, "usage": u, "compacted": compacted, "over_limit": over_limit,
            "checkpoint_no": chosen.checkpoint_no if chosen else None,
            "handoff_status": handoff.status if handoff else None, "is_mock": bool(spec is None or spec.is_mock),
            "model_key": spec.model_key if spec else provider,
            # Never reconstruct over an original integrity/ownership failure.
            "recovery_eligible": prior_raw_ok and scope_ok and (over_limit or bool(handoff and handoff.status == "FAILED"))}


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
    if not customer_id or customer_id not in {str(a) for a in allowed}:
        return None
    ck_rows = db.execute(select(ContextCheckpoint, ChatSession).join(ChatSession, ChatSession.session_id == ContextCheckpoint.session_id)
                 .where(ContextCheckpoint.agent_id == agent_id, ContextCheckpoint.org_id == sess.org_id,
                        ContextCheckpoint.scope == "AGENT_SESSION", ContextCheckpoint.session_id != sess.session_id,
                        ContextCheckpoint.status == "VALID", ChatSession.user_id == sess.user_id,
                        ChatSession.org_id == sess.org_id,
                        ContextCheckpoint.state["entities"]["customer_id"].astext == customer_id)
                 .order_by(ContextCheckpoint.checkpoint_no.desc()).limit(10)).all()
    rel = []
    used_sessions = set()
    current_device = (sess.context or {}).get("device_id")
    for c, prior in ck_rows:
        if c.session_id in used_sessions or (c.state or {}).get("version") != CONTEXT_VERSION:
            continue
        model_ctx = c.state.get("model_context") or {}
        old_device = (model_ctx.get("entities") or {}).get("device_id")
        if current_device and old_device and old_device != current_device:
            continue
        raw = list(db.scalars(select(Message).where(Message.session_id == prior.session_id, Message.seq <= c.to_seq,
                               Message.role.in_(("user", "assistant"))).order_by(Message.seq)))
        if (c.state.get("message_refs") != message_refs(raw) or not (c.verification or {}).get("ok")
                or (c.verification or {}).get("model_context_sha256") != digest(model_ctx)) :
            db.add(ContextHandoff(org_id=sess.org_id, kind="NEW_SESSION", checkpoint_id=c.checkpoint_id,
                                  run_id=run_id, session_id=sess.session_id, checks={"raw_preserved": False},
                                  status="FAILED", needs_admin=True))
            continue
        # Never inject old pending approval/status as current fact. Old records are historical.
        e = model_ctx.get("entities") or {}
        rel.append({"checkpoint_no": c.checkpoint_no, "session_id": str(c.session_id),
                    "summary": f"[과거 맥락] {e.get('customer_name') or '-'} {e.get('device_label') or ''}",
                    "confirmed": model_ctx.get("confirmed"), "unresolved": model_ctx.get("unresolved"),
                    "numbers": model_ctx.get("numbers") or [], "message_refs": model_ctx.get("message_refs") or [],
                    "historical": True})
        used_sessions.add(c.session_id)
        db.add(ContextHandoff(org_id=sess.org_id, kind="NEW_SESSION", checkpoint_id=c.checkpoint_id,
                              run_id=run_id, session_id=sess.session_id,
                              checks={"same_agent": c.agent_id == agent_id, "permission_ok": customer_id in {str(a) for a in allowed},
                                      "customer_match": e.get("customer_id") == customer_id, "raw_preserved": True},
                              status="VERIFIED"))
        if len(rel) >= 2:
            break
    return {"items": rel, "note": "같은 직원·거래처의 검증된 과거 맥락. 최신 사실은 현재 DB를 우선."} if rel else None
