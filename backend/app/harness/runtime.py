"""개별 에이전트 실행 런타임 (runtime-0.1.0).

QUEUED → RUNNING → RETRIEVING → MODEL → VERIFYING → COMPLETED
예외: NEEDS_INPUT(식별 모호) | WAITING_MANUAL(수동 응답 대기) | FAILED | CANCELLED
- user_id + session_id + request_id UNIQUE → 동일 요청 중복 실행 차단, 세션당 활성 실행 1개.
- 외부 호출(모델·웹) 중에는 DB 트랜잭션을 유지하지 않는다 (단계별 commit).
- 이벤트는 run_events 에 순번 저장 → SSE 는 이를 재생 (실행과 분리).
- 실행은 영속 업무 큐(work_jobs, ADR-032)로 처리: 요청 트랜잭션에서 업무 생성 → API 내 job loop / 별도 worker 가 점유·실행.
  서버가 죽어도 lease 만료 후 재개되며, 외부 호출(총괄 분석·웹 검색) 결과는 업무 체크포인트에 저장해 재시도 시 재사용한다.
  최종 응답·평가·완료 표시는 한 트랜잭션 → 커밋 직후 장애에도 중복 응답이 생기지 않는다.
- 모델 호출 직전 맥락 관리자(context.py)가 사용량 계산·자동 압축·인계 검증을 수행한다.
"""
import hashlib
import os
import re
import time
import traceback
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..audit import audit, new_trace
from ..config import get_settings
from ..db import SessionLocal
from ..models import (
    Agent,
    AgentMemory,
    AgentRun,
    ChatSession,
    ContextHandoff,
    Customer,
    Device,
    FailureItem,
    Message,
    Outbox,
    RunEvent,
    Score,
    SessionInbox,
    User,
    ValidationCase,
)
from ..providers import gateway
from ..providers.base import PROMPT_VERSION, SYSTEM_POLICY, ModelRequest
from ..security import allowed_customer_ids
from ..validation.rules import RULE_VERSION, Finding
from ..validation.scoring import RUN_NOT_APPLICABLE, SCORING_VERSION, score
from . import h01, live_harness, orchestrator, planner, tools, verifier, websearch, work_records
from .. import cbr, jobs
from . import context as ctxmgr
from ..models import WorkJob

TERMINAL = {"COMPLETED", "FAILED", "CANCELLED", "NEEDS_INPUT"}
ACTIVE = {"QUEUED", "RUNNING", "RETRIEVING", "MODEL", "VERIFYING"}


class RunError(Exception):
    def __init__(self, code, message, status=409):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def _event(db: Session, run: AgentRun, type_: str, data: dict):
    seq = (db.scalar(select(func.max(RunEvent.seq)).where(RunEvent.run_id == run.run_id)) or 0) + 1
    db.add(RunEvent(run_id=run.run_id, seq=seq, type=type_, data=data))
    db.flush()  # autoflush=False 이므로 다음 순번 계산 전에 반영


def _status(db: Session, run: AgentRun, st: str, *, job_outcome="SUCCEEDED", **extra):
    run.status = st
    _event(db, run, "status", {"status": st, **extra})
    if st in TERMINAL or st == "WAITING_MANUAL":
        jobs.fault("before_final_commit")  # 최종 커밋 직전 프로세스 종료 모의 — 전부 롤백되어 재실행돼야 함
        jobs.complete_in_tx(db, job_outcome, error=run.error_code if job_outcome == "QUARANTINED" else None)  # 실행 결과와 같은 트랜잭션에서 업무 완료 표시
    else:
        jobs.renew(db)
    db.commit()


def _next_seq(db: Session, session_id) -> int:
    return (db.scalar(select(func.max(Message.seq)).where(Message.session_id == session_id)) or 0) + 1


def session_settings(sess: ChatSession) -> dict:
    s = {"search_mode": "AUTO", "web_enabled": True}
    s.update(sess.settings or {})
    return s


# ------------------------------------------------------------------ start
CROSS_RE = re.compile(r"다른\s*(?:병원|거래처|곳|데)|병원\s*(?:리스트|목록|명|이름|들)|거래처\s*(?:리스트|목록|명|들)|어디\s*(?:서|에서|에)?\s*(?:쓰|사용|있)"
                      r"|(?:쓰고|사용\s*하고|사용\s*중인|쓰는|사용하는|있는|보유한?)\s*(?:있는\s*)?(?:병원|곳|거래처)|전체\s*(?:검색|조회|병원|거래처)|모든\s*(?:병원|거래처)|몇\s*곳")


# AI-first 실패 중 기존 대화로 대체하면 안 되는 사유(권한·출처 정책·사용자 확인 필요): 플래너 응답을 그대로 사용
LIVE_NO_FALLBACK = {"SOURCE_SCOPE_CONFLICT", "SOURCE_SCOPE_UNAVAILABLE", "SOURCE_SCOPE_VIOLATION", "SCOPE_CHANGED",
                    "CUSTOMER_SCOPE_DENIED", "PLAN_EXECUTION_REVOKED", "PLAN_REPLAY_BLOCKED", "PLAN_LEASE_LOST"}


def start_run(db: Session, user: User, sess: ChatSession, text: str, request_id: str, choice: dict | None, provider: str | None) -> tuple[AgentRun, bool]:
    existing = db.scalar(select(AgentRun).where(AgentRun.user_id == user.user_id, AgentRun.session_id == sess.session_id, AgentRun.request_id == request_id))
    if existing:
        audit(db, org_id=user.org_id, actor_id=user.user_id, action="agent.run_duplicate_blocked", target_type="run", target_id=existing.run_id)
        db.commit()
        return existing, False  # 멱등: 재전송/재접속 시 기존 실행 반환
    db.execute(select(ChatSession).where(ChatSession.session_id == sess.session_id).with_for_update())  # 세션 순서 경합 제어
    active = db.scalar(select(AgentRun).where(AgentRun.session_id == sess.session_id, AgentRun.status.in_(ACTIVE)))
    if active:
        raise RunError("RUN_ACTIVE", "이 세션에서 진행 중인 실행이 있습니다")
    agent = db.scalar(select(Agent).where(Agent.user_id == user.user_id))
    prov = gateway.provider_for_user(provider, user)
    msg = Message(session_id=sess.session_id, seq=_next_seq(db, sess.session_id), role="user", content=text,
                  content_blocks={"choice": choice} if choice else None)
    db.add(msg)
    db.flush()
    run = AgentRun(org_id=user.org_id, agent_id=agent.agent_id, session_id=sess.session_id, user_id=user.user_id, request_id=request_id,
                   user_message_id=msg.message_id, status="QUEUED", policy_version=agent.policy_version, prompt_version=PROMPT_VERSION,
                   provider=prov, trace_id=new_trace(), plan={"choice": choice} if choice else None)
    db.add(run)
    db.flush()
    msg.run_id = run.run_id
    if sess.title == "새 대화":
        sess.title = text.strip().replace("\n", " ")[:40] or "새 대화"
    _event(db, run, "status", {"status": "QUEUED"})
    jobs.enqueue(db, org_id=user.org_id, kind="AGENT_RUN", ref_id=run.run_id, key=f"run:{run.run_id}", user_id=user.user_id,
                 session_id=sess.session_id, harness_version=agent.policy_version)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="agent.run_start", target_type="run", target_id=run.run_id, trace_id=run.trace_id)
    db.commit()
    return run, True


def job_id_for(db: Session, run_id) -> uuid.UUID | None:
    return db.scalar(select(WorkJob.job_id).where(WorkJob.idempotency_key == f"run:{run_id}"))


# ------------------------------------------------------------------ execute
def _cancelled(db: Session, run: AgentRun) -> bool:
    db.refresh(run)
    return run.status == "CANCELLED"


def _assistant(db: Session, run: AgentRun, sess: ChatSession, text: str, blocks: dict, status="COMPLETE") -> Message:
    blocks={**blocks}
    if "execution_route" not in blocks:
        blocks["execution_route"]=(run.plan or {}).get("execution_route") or "RESTRICTED_LEGACY"
    failed=(run.plan or {}).get("ai_first_failed")
    if failed and blocks.get("execution_route")=="AI_FIRST_FAILED_LEGACY_FALLBACK":
        # AI-first 를 시도했다가 실패해 규칙 엔진·기존 대화가 답한 모든 경로에 사유를 표시한다(실사이트 QA 구분용).
        blocks["ai_first_failed"]={"reason":failed.get("reason"),"calls_executed":failed.get("calls_executed",0)}
        if text and not text.startswith("[제한 모드"):
            who="기존 Gemini 대화 경로가" if str(blocks.get("provider") or "").startswith("test_") else "규칙 엔진이"
            text=(f"[제한 모드 · AI-first 실행 실패({failed.get('reason')}) → {who} 답변합니다. "
                  "AI 업무 실행 성공으로 집계하지 않습니다.]\n"+text)
    web = (blocks.get("evidence") or {}).get("web") or {}
    original_request = ((run.plan or {}).get("task") or {}).get("original_request", "")
    mock_web = web.get("is_mock") and (web.get("status") in ("OK", "NOT_RUN")
                                     or web.get("status") == "EMPTY" and live_harness.EXPLICIT_WEB.search(original_request))
    if mock_web and not text.startswith(live_harness.MOCK_NOTICE):
        text = live_harness.MOCK_NOTICE + "\n" + text
    m = Message(session_id=sess.session_id, seq=_next_seq(db, sess.session_id), role="assistant", content=text, content_blocks=blocks, run_id=run.run_id, status=status)
    db.add(m)
    db.flush()
    run.assistant_message_id = m.message_id
    return m


def _finish_planner(db,run,sess,task,evidence,outcome,findings,t0,*,external=False):
    from . import llm_planner
    if external:
        # Hold the job row until the result transaction commits. A stale worker
        # cannot publish a late response or complete another worker's lease.
        if not llm_planner.owns_trial(db,run,outcome.get("lease_attempt"),lock=True):
            raise jobs.PlannerLeaseLost()
        db.refresh(run)
        db.refresh(sess)
        if run.status=="CANCELLED":
            db.rollback()
            return True
        # Row-level result fence above; revalidate provider permission and
        # scope just before returning any records. The set was snapshotted
        # by the server, not supplied by the model.
        u=db.get(User,run.user_id,populate_existing=True)
        original_scope=set(outcome.get("scope_ids") or [])
        if (not u or not u.active or not gateway.provider_for_user("test_gemini",u)=="test_gemini"
                or original_scope!={str(i) for i in allowed_customer_ids(db,u)}
                or sess.archived or sess.user_id!=run.user_id):
            outcome={**outcome,"status":"FAILED","reason":"SCOPE_CHANGED","results":[],"decisions":[],**({"native_call_audit":[]} if "native_call_audit" in outcome else {})}
        if outcome.get("harness_mode") and outcome["results"]:
            outcome["customer_scope_sha256"] = ctxmgr.digest(sorted(original_scope))
        outcome={k:v for k,v in outcome.items() if k!="scope_ids"}
    if external and outcome["reason"] in ("SCOPE_CHANGED","PLAN_EXECUTION_REVOKED","PLAN_LEASE_LOST"):
        outcome={**outcome,"results":[],"decisions":[],**({"native_call_audit":[]} if "native_call_audit" in outcome else {})}
    from . import agent_calendar
    u=db.get(User,run.user_id,populate_existing=True)
    if not u or not u.active or not agent_calendar.history_visible(db,u,outcome):
        outcome={**outcome,"status":"FAILED","reason":"SCOPE_CHANGED","results":[],"decisions":[],**({"native_call_audit":[]} if "native_call_audit" in outcome else {})}
    evidence["llm_plan"]=outcome
    if outcome.get("mock_web"):
        evidence["web"] = {"provider": "mock", "is_mock": True, "status": "NOT_RUN", "results": []}
    run.plan={**run.plan,"llm_plan":{k:v for k,v in outcome.items() if k!="results"}}
    # No fallback to the preemptive legacy route after a planning decision.
    task={**task,"intent":"GENERAL" if outcome["status"]=="GENERAL" else "READ",
          "status":"COMPLETED" if outcome["status"]=="GENERAL" else outcome["status"],
          "planner_version":outcome["version"],"result_refs":outcome.get("answer_refs",[])}
    options=[]
    if outcome["status"]=="NEEDS_INPUT":
        options=[{"customer_id":x["customer_id"],"label":x.get("label") or x.get("name") or x.get("canonical_name") or "거래처"}
                 for x in outcome.get("options",[]) if x.get("customer_id")]
        if options:
            task["customer_options"]=[x["customer_id"] for x in options]
    h01.put_task(sess,task,pending=bool(options))
    from . import cbr_tools
    cbr_tools.remember_cases(sess, run.run_id, outcome.get("results"))  # C04: 사례 순번·report_id 영속
    run.plan={**run.plan,"task":task}
    # If scope changed do not return potentially revoked tool rows to the user.
    if external and outcome["reason"] in ("SCOPE_CHANGED","PLAN_EXECUTION_REVOKED","PLAN_LEASE_LOST"):
        outcome={**outcome,"results":[],"decisions":[],**({"native_call_audit":[]} if "native_call_audit" in outcome else {})}
        evidence={"llm_plan":outcome}
    run.retrieval=evidence
    run.verification={"status":"PASS" if outcome["status"] in ("COMPLETED","PARTIAL","NO_RESULTS") else "NOT_VERIFIED",
                      "mode":"planner_server_results" if external else "demo_planner_server_results",
                      "task_status":task["status"],"blocked_sentences":[]}
    if outcome["status"]=="FAILED":
        run.error_code="PLAN_FAILED"
        run.error=outcome["reason"]
        findings.append(Finding("RET-02","MAJOR","Planner execution incomplete",target="llm_planner"))
        scope=outcome.get("source_scope")
        if outcome["reason"]=="SOURCE_SCOPE_UNAVAILABLE" and scope=="WEB_ONLY":
            answer="요청하신 출처 범위는 웹 검색만입니다. 현재 실제 WEB 검색 Provider가 연결되어 있지 않아 검색을 수행하지 않았습니다. 회사 DB나 일반 지식으로 대체하지 않았습니다."
        elif outcome["reason"]=="SOURCE_SCOPE_UNAVAILABLE" and scope=="ATTACHMENTS_ONLY":
            answer="요청하신 출처 범위는 첨부 원본만입니다. 현재 실행 경로는 원본 파일 자체를 직접 조회할 수 없고 OCR 추출 후보만 제공하므로, 이를 원본으로 대체하지 않고 작업을 중단했습니다."
        elif outcome["reason"]=="SOURCE_SCOPE_CONFLICT":
            answer="요청에 서로 다른 출처 전용 조건이 함께 지정되어 있습니다. 사용할 출처 범위를 하나로 지정해 주세요."
        elif outcome["reason"]=="SOURCE_SCOPE_VIOLATION":
            answer="요청하신 출처 전용 조건과 도구 실행 범위가 일치하지 않아 해당 도구를 실행하지 않았습니다."
        else:
            answer="조회 계획을 검증하지 못했습니다. 완료 처리하지 않았습니다. ("+outcome["reason"]+")"
    elif outcome["status"]=="NEEDS_INPUT":
        answer=outcome.get("question") or "조회에 필요한 조건을 확인해 주세요."
        if external:
            answer=verifier.verify(answer,{},conversational=True,
                                   model_mentions=(sess.context or {}).get("inventory_model_mentions") or [])["text"]
    elif outcome["status"]=="GENERAL":
        answer=outcome.get("answer") or "[DEMO 제한 모드] 모의 Planner가 일반 응답을 선택했습니다. 실제 모델 추론은 실행하지 않았습니다."
        run.verification={**outcome.get("verification",{"status":"NOT_VERIFIED"}),"task_status":"COMPLETED"}
    else:
        if outcome.get("final_response_status")=="AI_VERIFIED":
            answer=outcome["answer"]
            checked=outcome.get("final_response_validation") or {}
            run.verification={**run.verification,
                "final_response_status":"AI_VERIFIED",
                "ai_final_response_success":True,
                "claim_status":checked.get("claim_status","UNVERIFIED"),
                "claims":checked.get("claims",[]),
                "analyses":checked.get("analyses",[]),
                "unconfirmed":checked.get("unconfirmed",[]),
                "limitations":checked.get("limitations",[]),
                "follow_up":checked.get("follow_up",[]),
                "semantic_scope":checked.get("semantic_scope"),
                "answer_mode":"AI_AUTHORED_STRUCTURED_RESPONSE"}
        else:
            # A33-AI-05: AI 최종 응답이 없거나 검증에 실패하면 서버 결정론 표시로 대체하되, 화면에서 AI 분석 성공으로 보이지 않게 명시한다.
            answer=("[제한 모드 · AI 최종 응답 미검증("+str(outcome.get("final_response_reason") or "AI_FINAL_RESPONSE_MISSING")
                    +") → 실제 조회 결과만 서버가 그대로 표시합니다. AI 분석·요약은 포함하지 않았습니다.]\n"+llm_planner.render_read(outcome))
            run.verification={**run.verification,
                "final_response_status":"DETERMINISTIC_FALLBACK",
                "ai_final_response_success":False,
                "fallback_reason":outcome.get("final_response_reason","AI_FINAL_RESPONSE_MISSING"),
                "claim_status":"UNVERIFIED",
                "answer_mode":"DETERMINISTIC_RENDER_READ"}
    mode=outcome["mode"]
    run.model_id=next((x["model_id"] for x in reversed(outcome.get("model_receipts",[])) if x.get("model_id")),None)
    blocks=_blocks(run,evidence,run.verification,"test_gemini" if external else "fixture",outcome["is_demo"],None)
    blocks["planner_transport"]=mode
    blocks["planner_protocol"]=outcome.get("plan_protocol","JSON_PLANNER")
    blocks["source_scope"]=outcome.get("source_scope","AUTO")
    blocks["final_response_status"]=outcome.get("final_response_status","NOT_APPLICABLE")
    blocks["harness_grounded"] = bool(outcome.get("harness_mode") and blocks["final_response_status"] == "AI_VERIFIED")
    blocks["execution_route"]="AI_FIRST_TRIAL" if external else "DEMO_PLANNER"
    # AI 쓰기 도구 결과는 채팅 카드로 사용자 확인을 받는다(정정 요청 카드·직접 등록 패널).
    _mc=[x["request_id"] for r in outcome.get("results",[]) if r.get("tool")=="draft_master_change" and (r.get("result") or {}).get("status")=="OK"
         for x in r["result"]["records"]]
    if _mc:
        blocks["master_change_ids"]=_mc
    _rg=[x for r in outcome.get("results",[]) if r.get("tool")=="propose_record_registration" and (r.get("result") or {}).get("status")=="OK"
         for x in r["result"]["records"]]
    if _rg:
        blocks["registration_proposals"]=[{k:x.get(k) for k in ("candidate_id","record_type","status","eligible","reason","document_id")} for x in _rg]
    from . import agent_calendar
    agent_calendar.decorate_outcome(db,sess,run,outcome,blocks)
    if blocks.get("calendar_proposal"):
        answer=agent_calendar.proposal_message(blocks["calendar_proposal"])
    if options:
        blocks["options"]=options
    _assistant(db,run,sess,answer,blocks,status="NEEDS_INPUT" if outcome["status"]=="NEEDS_INPUT" else "COMPLETE")
    _finish(db,run,sess,findings,t0,status=outcome["status"] if outcome["status"] in ("FAILED","NEEDS_INPUT") else "COMPLETED",
            job_outcome="QUARANTINED" if external and outcome["status"]=="FAILED" else "SUCCEEDED")
    return True


def _multi_customer_schedule(db, run, sess, user, umsg, text, allowed, findings, t0) -> bool:
    """'오늘 내 일정에 A, B, C 등록해줘' — 한 문장에 거래처가 여럿이면 거래처마다 일정 1건(Owner 실사이트 실패 사례 2026-11-30).

    동명(복수 후보)·권한 밖·미확인 거래처는 등록하지 않고 사유를 알린다. 재시도 중복은 메시지 표식으로 차단.
    """
    from .. import schedule_chat as sch
    from ..identify import find_customer_mentions
    from ..models import TeamEvent, TeamMember
    from . import schedule_runtime as calendar

    mentions = find_customer_mentions(db, user.org_id, text)
    if len(mentions) < 2:
        return False
    d = sch.parse_date(text)
    if sch.invalid_explicit_time(text):
        _assistant(db, run, sess, "시간 표현을 확인해 주세요. 일정을 등록하지 않았습니다.",
                   {"provider": "system", "is_demo": False, "kind": "schedule_action"}, status="NEEDS_INPUT")
        _finish(db, run, sess, findings, t0, status="NEEDS_INPUT")
        return True
    kind = sch.parse_kind(text)
    ids, notes = sch.assignees(db, user, text)
    hhmm = sch.parse_time(text)
    created, skipped, refs = [], [], []
    body = re.sub(r"\s+", " ", text).strip()[:300]
    for i, m in enumerate(mentions):
        visible = [c for c in m["customers"] if c.customer_id in allowed]
        label = m["customers"][0].canonical_name if m["customers"] else m["alias"]
        if not visible:
            skipped.append(f"{label}: 접근 권한 범위 밖이라 등록하지 않음")
            continue
        if len(visible) > 1:
            skipped.append(f"{label}: 같은 이름의 거래처가 {len(visible)}곳이라 등록하지 않음 — 지역을 붙여 다시 요청해 주세요")
            continue
        cust = visible[0]
        marker = f"[msg:{umsg.message_id}#{i}]"
        ev = db.scalar(select(TeamEvent).where(TeamEvent.org_id == user.org_id, TeamEvent.note.like(f"%{marker}%")))
        if ev is None:
            if kind == "VISIT":
                from . import schedule_optimize as opt
                _, reason = opt.check_visit(db, user, cust.customer_id, d, hhmm)
                if reason:
                    skipped.append(f"{cust.canonical_name}: 방문 조건 확인 필요({reason})")
                    continue
            ev = TeamEvent(org_id=user.org_id, title=cust.canonical_name, kind=kind, start_date=d, start_time=hhmm,
                           assignee_ids=ids, customer_id=cust.customer_id, note=body + f" {marker}", created_by=user.user_id)
            db.add(ev)
            db.flush()
            audit(db, org_id=user.org_id, actor_id=user.user_id, action="team_event.create", target_type="team_event",
                  target_id=ev.event_id, detail={"source": "chat", "multi": True})
        created.append(ev)
        refs.append(calendar.ref(ev))
    names = [m.name for m in db.scalars(select(TeamMember).where(TeamMember.member_id.in_([uuid.UUID(x) for x in ids])))] if ids else []
    kname = {"VISIT": "방문", "CONTACT": "연락"}.get(kind, "기타")
    when = f"{d.month}/{d.day}({'월화수목금토일'[d.weekday()]})" if d else "날짜 미정"
    lines = []
    if created:
        lines.append(f"팀 일정에 {len(created)}건 등록했습니다 — {when}{(' ' + hhmm) if hhmm else ''} [{kname}] · 담당 {', '.join(names) if names else '미지정'}")
        lines += [f"· {e.title}" for e in created]
        lines.append("캘린더에서 팀 전체가 볼 수 있습니다. 유형·시간이 다르면 캘린더에서 수정하세요.")
    else:
        lines.append("등록한 일정이 없습니다.")
    if skipped:
        lines.append("등록하지 않은 대상:")
        lines += [f"· {x}" for x in skipped]
    seg = [x for x in re.split(r"\s*(?:,|，|、|및|그리고|랑|하고)\s*", text) if x.strip()]
    if len(seg) > len(mentions):
        lines.append("· 문장의 다른 병원명은 거래처 목록에서 찾지 못해 등록하지 않았습니다 — 등록된 거래처명으로 다시 알려 주세요.")
    lines += [f"· {n}" for n in notes]
    if not d:
        lines.append("· 날짜를 문장에서 찾지 못해 '날짜 미정'에 넣었습니다 — 캘린더에서 날짜로 끌어다 놓으세요.")
    if created:
        jobs.checkpoint(db, "schedule_mutation", {"event_ids": [str(e.event_id) for e in created], "operation": "CREATE",
                                                  "message_id": str(umsg.message_id)})
    status = "COMPLETED" if created else "NEEDS_INPUT"
    _assistant(db, run, sess, "\n".join(lines), {"provider": "system", "is_demo": False, "kind": "team_event",
               "schedule_refs": refs, "event_ids": [r["event_id"] for r in refs]}, status="COMPLETE" if created else "NEEDS_INPUT")
    run.finished_at = datetime.now(timezone.utc)
    _status(db, run, status)
    return True


def _direct_agent(db, run, sess, user, umsg, text, task, allowed, findings, t0):
    """직접 대화형 에이전트. 성공하면 None, 실패하면 실패 코드(호출자가 _direct_failure_reply 로 실패만 안내, 규칙 엔진 미사용)."""
    from . import cbr_tools, direct_agent

    cfg = get_settings()
    h01.put_task(sess, task)
    run.plan = {**(run.plan or {}), "execution_route": "DIRECT_AGENT"}
    _status(db, run, "MODEL")
    try:
        out = direct_agent.run(db, user, sess, run, umsg, text, allowed, provider=run.provider,
                               allow_schedule_write=bool(cfg.chat_agent_mode == "direct" or (cfg.llm_planner_gemini_enabled and cfg.llm_planner_live_enabled)))
    except Exception as e:  # 모델 혼잡·키 없음·형식 오류 등: 성공으로 표시하지 않고 기존 경로로
        code = getattr(e, "code", None) or type(e).__name__
        try:
            db.rollback()
        except Exception:
            pass
        run = db.get(AgentRun, run.run_id)
        run.plan = {**(run.plan or {}), "execution_route": "DIRECT_AGENT", "ai_first_failed": {"reason": f"DIRECT_{code}", "mode": "DIRECT_AGENT"}}
        db.commit()
        return code
    tools_used = [{k: v for k, v in t.items() if k != "result"} | {"result": _trim_result(t["result"])} for t in out["trace"]]
    evidence = {"direct_tools": tools_used}
    if out["web_sources"]:
        evidence["web_sources"] = out["web_sources"]
    # Owner 2026-11-30: 직접 경로에는 답변 검증기(규칙 엔진 후처리)를 두지 않는다. AI 답을 그대로 전달하고,
    # 사실 검증은 향후 총괄 AI 오케스트레이터 하네스에서 다룬다. 권한·범위는 도구 실행 시 서버가 강제한다.
    run.model_id = out["model_id"]
    run.verification = {"status": "NOT_RUN", "mode": "DIRECT_AGENT", "reason": "VERIFIER_REMOVED_OWNER_20261130"}
    run.retrieval = {"direct_agent": {"usage": out["usage"], "transport": out["transport"], "tools": [t["tool"] for t in tools_used]}}
    cbr_tools.remember_cases(sess, run.run_id, [{"tool": t["tool"], "result": t["result"]} for t in tools_used])
    h01.put_task(sess, {**task, "intent": "DIRECT", "status": "COMPLETED"})
    blocks = {"provider": run.provider, "is_demo": out["is_demo"], "model_id": out["model_id"], "evidence": evidence,
              "verification": run.verification, "trace_id": run.trace_id, "execution_route": "DIRECT_AGENT",
              "agent_usage": out["usage"], "web_available": out["web_available"], "task": (run.plan or {}).get("task")}
    # AI 가 만든 초안·등록 제안은 채팅 카드로 직원이 확정(원본 trace 의 전체 결과 사용)
    ok = [t for t in out["trace"] if (t.get("result") or {}).get("status") == "OK"]
    mc = [x["request_id"] for t in ok if t["tool"] == "draft_master_change" for x in t["result"].get("records") or [] if x.get("request_id")]
    if mc:
        blocks["master_change_ids"] = mc
    rg = [x for t in ok if t["tool"] == "propose_record_registration" for x in t["result"].get("records") or []]
    if rg:
        blocks["registration_proposals"] = [{k: x.get(k) for k in ("candidate_id", "record_type", "status", "eligible", "reason", "document_id")} for x in rg]
    pend = [x for t in out["trace"] if t["tool"] == "apply_schedule" and (t.get("result") or {}).get("status") == "AWAITING_CONFIRMATION"
            for x in t["result"].get("records") or []]
    if pend:
        blocks["calendar_proposal"] = {"proposal_id": pend[-1]["proposal_id"]}
    if any(t["tool"] == "apply_schedule" and (t["result"] or {}).get("status") == "OK" for t in tools_used):
        receipts = [r for t in tools_used if t["tool"] == "apply_schedule" for r in (t["result"] or {}).get("records") or []]
        blocks["calendar_changes"] = receipts
    _assistant(db, run, sess, out["answer"], blocks)
    _finish(db, run, sess, findings, t0)
    return None


DIRECT_FAILURE_TEXT = {
    "AGENT_TIMEOUT": "AI 응답 시간이 초과되었습니다",
    "AGENT_MAX_ROUNDS": "AI가 조회를 너무 많이 반복해 중단했습니다",
    "AGENT_EMPTY_ANSWER": "AI가 빈 답을 돌려주었습니다",
    "AGENT_LEASE_LOST": "작업이 다른 처리기로 넘어가 중단했습니다",
    "AGENT_USER_REVOKED": "계정 권한이 바뀌어 중단했습니다",
    "GEMINI_KEY_MISSING": "AI 연결 설정(키)이 없습니다",
    "AI_NOT_CONNECTED": "사용할 수 있는 AI 모델이 연결되어 있지 않습니다(관리자 확인 필요)",
}


def _direct_failure_reply(db, run, sess, code, findings, t0):
    """직접 대화 실패: 규칙 엔진 대체 답변 없이 실패 상태·사유를 기록하고 사용자에게 안내한다."""
    code = str(code)
    if code.startswith(("GEMINI_HTTP_429", "CLAUDE_RATE_LIMIT")):
        why = "AI 사용량 한도(무료 할당량 등)에 걸렸습니다"
    elif code.startswith(("GEMINI_HTTP_5", "CLAUDE_HTTP_5", "GEMINI_CONNECTION", "CLAUDE_CONNECTION")):
        why = "AI 서버가 응답하지 않습니다(혼잡·연결 오류)"
    elif code == "CLAUDE_REFUSAL":
        why = "AI가 이 요청을 처리하지 않았습니다"
    else:
        why = DIRECT_FAILURE_TEXT.get(code, "AI 처리 중 오류가 발생했습니다")
    run = db.get(AgentRun, run.run_id)
    run.error_code = f"DIRECT_{code}"[:60]
    run.error = why
    run.verification = {"status": "NOT_VERIFIED", "task_status": "FAILED", "mode": "DIRECT_AGENT", "reason": run.error_code}
    findings.append(Finding("AI-01", "MAJOR", f"직접 대화 실패: {code}", target="direct_agent"))
    _assistant(db, run, sess, f"[AI 응답 실패] {why}. 회사 자료를 대신 정리한 답은 만들지 않았습니다. 잠시 후 다시 시도해 주세요. (사유 코드: {code})",
               {"provider": "system", "is_demo": False, "execution_route": "DIRECT_AGENT_FAILED", "error_code": run.error_code})
    _finish(db, run, sess, findings, t0, status="FAILED")


def _trim_result(res: dict) -> dict:
    """메시지에 남기는 도구 결과는 목록 앞부분만(권한 회수 시 재노출 차단 검사를 위해 customer_id 는 보존)."""
    res = dict(res or {})
    if res.get("status") in ("DENIED", "ERROR"):
        return {"status": res["status"], "error": res.get("error"), "records": []}  # 요청한 대상 ID 는 남기지 않음
    if isinstance(res.get("records"), list) and len(res["records"]) > 20:
        res["records"] = res["records"][:20]
        res["records_truncated"] = True
    return res


def execute_run(run_id) -> None:
    """업무 큐에서 호출. 예외는 jobs.process 로 전달되어 재시도/격리를 결정한다."""
    db = SessionLocal()
    t0 = time.time()
    try:
        run = db.get(AgentRun, run_id)
        if run.status in TERMINAL or run.status == "WAITING_MANUAL":
            jobs.complete_in_tx(db)  # 이미 끝난 실행(중복 전달) — 재실행하지 않음
            db.commit()
            return
        user = db.get(User, run.user_id)
        sess = db.get(ChatSession, run.session_id)
        agent = db.get(Agent, run.agent_id)
        umsg = db.get(Message, run.user_message_id)
        text = umsg.content
        choice = (run.plan or {}).get("choice")
        from . import versions

        versions._override.set(versions.active_config(db, run.org_id))  # 이 실행은 활성 하네스 버전 설정으로 동작
        resumed = run.status != "QUEUED"
        if resumed:  # 프로세스 중단 후 재개: 권한·소유·하네스 버전 재확인(인계 검증)
            checks = {"user_active": bool(user and user.active), "session_owner": sess.user_id == run.user_id and not sess.archived,
                      "harness_version_match": agent.policy_version == run.policy_version, "previous_status": run.status,
                      "steps_done": (jobs.checkpoint_data(db, "steps_done") or [])}
            ok = checks["user_active"] and checks["session_owner"] and checks["harness_version_match"]
            db.add(ContextHandoff(org_id=run.org_id, kind="JOB_RETRY", run_id=run.run_id, session_id=sess.session_id, checks=checks,
                                  status="VERIFIED" if ok else "FAILED", needs_admin=not ok))
            _event(db, run, "status", {"status": "RECOVERED", "checks": checks})
            if not ok:
                run.error_code = "SEC-REVOKED" if not (checks["user_active"] and checks["session_owner"]) else "HARNESS-CHANGED"
                run.error, run.finished_at = "재개 전 인계 검증 실패 — 실행하지 않음(관리자 검토)", datetime.now(timezone.utc)
                _status(db, run, "FAILED", error=run.error_code)
                return
            db.commit()
        if jobs.checkpoint_data(db,"planner_external_started"):
            from . import llm_planner
            job=llm_planner.trial_job(db,run,lock=True)
            if not job:
                raise jobs.PlannerLeaseLost()
            receipts = (jobs.checkpoint_data(db, "schedule_mutation") or {}).get("calendar_receipts")
            if receipts:
                from . import agent_calendar, schedule_mutations

                outcome = {"results": [{"tool": "apply_schedule", "result": {"records": receipts}}]}
                if agent_calendar.change_history_visible(db, user, receipts):
                    task = {**(run.plan or {}).get("task", {}), "status": "COMPLETED"}
                    run.plan = {**(run.plan or {}), "task": task}
                    h01.put_task(sess, task)
                    run.retrieval = {"llm_plan": outcome, "planner_recovery": {"status": "SCHEDULE_RECEIPT_RECOVERED"}}
                    run.verification = {"status": "PASS", "task_status": "COMPLETED",
                                        "final_response_status": "DETERMINISTIC_FALLBACK"}
                    blocks = _blocks(run, run.retrieval, run.verification, "system", False, None)
                    blocks["calendar_changes"] = receipts
                    blocks["final_response_status"] = "DETERMINISTIC_FALLBACK"
                    _assistant(db, run, sess, "[제한 모드 · 서버 적용 내역 확인]\n" +
                               schedule_mutations.receipt_message(receipts), blocks)
                    _finish(db, run, sess, [], t0)
                    return
            run.error_code="PLAN_REPLAY_BLOCKED"
            run.error="이전 외부 요청 처리 상태 미확정 — 자동 재전송 차단"
            run.verification={"status":"NOT_VERIFIED","task_status":"FAILED"}
            run.retrieval={"planner_recovery":{"status":"QUARANTINED",
                "progress_sha256":(job.checkpoint or {}).get("planner_external_progress_sha256"),
                "review_required":True}}
            _assistant(db,run,sess,run.error,{"provider":"system","is_demo":False,"error_code":run.error_code})
            _finish(db,run,sess,[],t0,status="FAILED",job_outcome="QUARANTINED")
            return
        _status(db, run, "RUNNING")
        allowed = allowed_customer_ids(db, user)
        settings = session_settings(sess)
        findings: list[Finding] = []
        task = (run.plan or {}).get("task") or h01.new_task(run, umsg, text)
        if choice and choice.get("customer_id"):
            resumed_task = h01.resume_choice(db, sess, choice, allowed)
            if resumed_task is False:
                _assistant(db, run, sess, "현재 대기 중인 거래처 후보와 일치하지 않습니다. 원래 요청에서 다시 선택해 주세요.",
                           {"provider": "system", "is_demo": False, "needs_input": True}, status="NEEDS_INPUT")
                _finish(db, run, sess, findings, t0, status="NEEDS_INPUT")
                return
            if resumed_task:
                task = resumed_task
                text = task["original_request"]
            elif resumed and task.get("selection"):
                text = task["original_request"]
        run.plan = {**(run.plan or {}), "task": task}
        if not choice and not resumed and (sess.context or {}).get("pending_task"):
            h01.put_task(sess, task)  # explicit new request supersedes the old choice

        # A31: an opted-in model planning route owns the whole natural-language
        # request. No regex handler, speculative SQL, or legacy write may run first.
        # The default fixture and unapproved legacy provider remain restricted modes.
        from . import agent_calendar
        explicit=agent_calendar.confirm_pending(db,user,sess,run,umsg,text,choice)
        if explicit is not None:
            run.plan={**run.plan,"execution_route":"EXPLICIT_SERVER_CONFIRM"}
            run.retrieval={"calendar":explicit["blocks"]}
            run.verification={"status":"PASS" if explicit["status"]=="COMPLETED" else "NOT_VERIFIED",
                              "mode":"schedule_server","task_status":explicit["status"]}
            _assistant(db,run,sess,explicit["message"],explicit["blocks"],
                       status="NEEDS_INPUT" if explicit["status"]=="NEEDS_INPUT" else "COMPLETE")
            _finish(db,run,sess,findings,t0,status=explicit["status"])
            return
        # Owner 2026-11-30: 일반 AI 채팅처럼 — 외부 모델이 대화·일반 지식으로 답하고 회사 DB 는 도구로 직접 조회.
        direct_failed=None
        if (get_settings().chat_agent_mode=="direct" and run.provider in ("test_gemini","claude")
                and gateway.provider_for_user(run.provider,user)==run.provider):
            direct_failed=_direct_agent(db,run,sess,user,umsg,text,task,allowed,findings,t0)
            if direct_failed is not None:
                # Owner 2026-11-30: 규칙 엔진은 AI 대신 자연어 답을 만들지 않는다 — 실패 상태·사유만 안내
                _direct_failure_reply(db,run,sess,direct_failed,findings,t0)
            return
        if get_settings().chat_agent_mode=="direct":
            # Owner 2026-12-01: 전 직원 AI 대화, 규칙 엔진 응답 없음 — AI 를 쓸 수 없으면 사유만 안내
            _direct_failure_reply(db,run,sess,"AI_NOT_CONNECTED",findings,t0)
            return
        external=(get_settings().llm_planner_gemini_enabled and run.provider=="test_gemini") and not direct_failed
        demo=get_settings().llm_planner_demo_enabled and run.provider=="fixture"
        model_context = tools.ToolContext(db=db, user=user, allowed=allowed, trace_id=run.trace_id)
        model_mentions = live_harness.remember_models(model_context, sess, text)
        if (external or demo) and not direct_failed:
            from . import llm_planner
            h01.put_task(sess,task)
            run.plan={**run.plan,"execution_route":"AI_FIRST_TRIAL" if external else "DEMO_PLANNER"}
            _status(db,run,"MODEL")
            # Only the Owner-approved live JSON route starts with scoped evidence.
            # Fixture and controlled QA routes retain their original planner contract.
            live=external and get_settings().llm_planner_live_enabled
            token=None
            if live:
                from ..providers import gemini_plan
                key=get_settings().test_ai_gemini_api_key or get_settings().test_ai_api_key
                model=get_settings().llm_planner_live_model
                rid=str(run.run_id)
                def _authorize(req,_rid=rid,_uid=user.user_id):
                    # 매 HTTP 직전: 같은 실행·계획 목적·현재도 외부 AI 허용 계정인지 재확인.
                    from ..db import SessionLocal as _SL
                    from ..models import User as _U
                    with _SL() as _db:
                        u=_db.get(_U,_uid)
                        return bool(u and u.active) and req.purpose=="PLAN" and req.planner_run_id==_rid and gateway.provider_for_user("test_gemini",u)=="test_gemini"
                token=gemini_plan.trial_context.set(gemini_plan.Trial(rid,model,"LIVE_FREE_TRIAL",key,_authorize,
                    free_proof=gemini_plan.OwnerLiveApproval(model,hashlib.sha256((key or "").encode()).hexdigest())))
            try:
                outcome=llm_planner.run_loop(db,user,sess,run,task,{},allowed,[],
                    on_event=lambda data:_event(db,run,"plan",data),provider=run.provider,model_mentions=model_mentions)
            finally:
                if token is not None:
                    gemini_plan.trial_context.reset(token)
            if (live and outcome["status"]=="FAILED" and outcome["reason"] not in LIVE_NO_FALLBACK
                    and not live_harness.calendar_work(text)):
                # AI-first 실패(모델 혼잡·계획 형식 오류·시간 초과 등): 채팅을 끊지 않고 기존 Gemini 대화 경로로 응답하되
                # 답변 앞에 [제한 모드]를 표시하고 실패 사유·계획 기록을 남긴다(AI 성공으로 집계하지 않음).
                run.plan={**run.plan,"ai_first_failed":{"reason":outcome["reason"],"mode":outcome.get("mode"),
                          "calls_executed":outcome.get("calls_executed",0),"model_receipts":outcome.get("model_receipts",[])}}
                run.retrieval={**(run.retrieval or {}),"llm_plan":{k:v for k,v in outcome.items() if k!="results"}}
                db.commit()
            else:
                _finish_planner(db,run,sess,task,{},outcome,findings,t0,external=external)
                return
        run.plan={**run.plan,"execution_route":"RESTRICTED_LEGACY" if not (run.plan or {}).get("ai_first_failed") else "AI_FIRST_FAILED_LEGACY_FALLBACK"}

        # “기억해: …” → 해당 거래처 공용 특이사항(customer_notes). 병원을 못 정하면 저장하지 않고 병원명을 묻는다.
        mem = planner.memory_command(text)
        if mem:
            from ..models import CustomerNote

            mp = planner.plan(db, user.org_id, allowed, text, sess.context, choice)
            note = db.scalar(select(CustomerNote).where(CustomerNote.source_message_id == umsg.message_id))
            if mp["status"] in ("OK", "NEEDS_DEVICE", "AMBIGUOUS_DEVICE") and mp.get("customer") or (note is not None):
                if note is None:  # 재시도 시 중복 저장 방지
                    note = CustomerNote(org_id=user.org_id, customer_id=uuid.UUID(mp["customer"]["customer_id"]), content=mem,
                                        created_by=user.user_id, source_message_id=umsg.message_id)
                    db.add(note)
                    db.flush()
                    audit(db, org_id=user.org_id, actor_id=user.user_id, action="customer_note.create", target_type="customer", target_id=note.customer_id)
                    sess.context = planner._switch_customer(dict(sess.context or {}), str(note.customer_id))
                from ..models import Customer as _C

                cname = db.get(_C, note.customer_id).canonical_name
                _assistant(db, run, sess, f"‘{cname}’ 특이사항(공용)에 기록했습니다: “{mem}”\n"
                           "권한 있는 모든 직원의 채팅·거래처 화면에 작성자·일시와 함께 보입니다. 틀리면 거래처·장비 이력 화면에서 삭제할 수 있습니다.",
                           {"provider": "system", "is_demo": False, "kind": "customer_note", "customer_id": str(note.customer_id)})
            elif mp["status"] == "AMBIGUOUS":
                _assistant(db, run, sess, "같은 이름의 거래처가 여러 곳이라 저장하지 않았습니다. 지역을 넣어 다시 말해 주세요: "
                           + ", ".join(o["label"] for o in mp.get("options", [])),
                           {"provider": "system", "is_demo": False, "kind": "customer_note"})
            elif mp["status"] == "DENIED":
                _assistant(db, run, sess, "권한 범위 밖 거래처라 저장하지 않았습니다.", {"provider": "system", "is_demo": False, "kind": "customer_note"})
            else:
                _assistant(db, run, sess, "어느 병원의 특이사항인지 알 수 없어 저장하지 않았습니다. 병원명을 넣어 다시 말해 주세요. 예: “기억해: 다온의원은 오전 방문 선호”",
                           {"provider": "system", "is_demo": False, "kind": "customer_note"})
            run.finished_at = datetime.now(timezone.utc)
            _status(db, run, "COMPLETED")
            return

        # “○○ 일정 잡아줘” → 팀 일정(대시보드)에 바로 등록·공유 (잘못 잡히면 대시보드에서 수정·삭제)
        from .. import schedule_chat as sch

        from . import schedule_runtime as calendar
        legacy_calendar = not (run.plan or {}).get("ai_first_failed")
        calendar_out = calendar.handle(db,user,sess,umsg,text,choice) if legacy_calendar else None
        if calendar_out:
            h01.put_task(sess,{**task,"intent":"SCHEDULE","status":calendar_out["status"]})
            run.plan={**run.plan,"task":(sess.context or {}).get("task")}
            run.retrieval={"calendar":calendar_out["blocks"]}
            run.verification={"status":"PASS" if calendar_out["status"]=="COMPLETED" else "NOT_VERIFIED",
                              "task_status":calendar_out["status"],"mode":"schedule_server"}
            _assistant(db,run,sess,calendar_out["message"],calendar_out["blocks"],
                       status="NEEDS_INPUT" if calendar_out["status"]=="NEEDS_INPUT" else "COMPLETE")
            _finish(db,run,sess,findings,t0,status=calendar_out["status"])
            return

        if legacy_calendar and sch.detect(text):
            from ..models import TeamEvent
            jobs.fenced_job(db)
            db.refresh(user);db.refresh(sess)
            if not user.active or sess.archived or sess.user_id!=user.user_id:
                _assistant(db,run,sess,"권한이 변경되어 일정을 등록하지 않았습니다.",{"provider":"system","is_demo":False})
                _finish(db,run,sess,findings,t0,status="FAILED")
                return
            allowed=allowed_customer_ids(db,user)

            calendar.calendar_lock(db,user.org_id)
            multi = _multi_customer_schedule(db, run, sess, user, umsg, text, allowed, findings, t0)
            if multi:
                return
            ev = db.scalar(select(TeamEvent).where(TeamEvent.org_id == user.org_id, TeamEvent.note.like(f"%[msg:{umsg.message_id}]%")))
            notes: list[str] = []
            if ev is None:  # 재시도 시 중복 생성 방지(메모 끝 메시지 표식)
                sp = planner.plan(db, user.org_id, allowed, text, sess.context, choice)
                cust = sp.get("customer") if sp["status"] not in ("DENIED", "AMBIGUOUS") else None
                if sp["status"] in ("DENIED","AMBIGUOUS") or sch.invalid_explicit_time(text):
                    _assistant(db,run,sess,"거래처 권한·식별 또는 시간 조건을 확인해 주세요. 일정을 등록하지 않았습니다.",
                               {"provider":"system","is_demo":False,"kind":"schedule_action"},status="NEEDS_INPUT")
                    _finish(db,run,sess,findings,t0,status="NEEDS_INPUT")
                    return
                d = sch.parse_date(text)
                ids, an = sch.assignees(db, user, text)
                notes += an
                dev = next((x for x in (sp.get("devices") or []) if isinstance(x, dict)), None)
                body = re.sub(r"\s+", " ", text).strip()[:300]
                ev = TeamEvent(org_id=user.org_id, title=(cust["name"] if cust else body[:60]), kind=sch.parse_kind(text), start_date=d,
                               start_time=sch.parse_time(text), assignee_ids=ids, customer_id=uuid.UUID(cust["customer_id"]) if cust else None,
                               note=body + (f" · 장비 {dev.get('model')} {dev.get('serial_no')}" if dev else "") + f" [msg:{umsg.message_id}]",
                               created_by=user.user_id)
                if ev.kind == "VISIT":
                    ev.end_date = None
                    if ev.customer_id:
                        from . import schedule_optimize as opt
                        _,reason=opt.check_visit(db,user,ev.customer_id,ev.start_date,ev.start_time)
                        if reason:
                            _assistant(db,run,sess,"방문 조건을 확인해야 합니다. 일정을 등록하지 않았습니다.",
                                       {"provider":"system","is_demo":False,"kind":"schedule_action","reason":reason},status="NEEDS_INPUT")
                            _finish(db,run,sess,findings,t0,status="NEEDS_INPUT")
                            return
                db.add(ev)
                db.flush()
                audit(db, org_id=user.org_id, actor_id=user.user_id, action="team_event.create", target_type="team_event", target_id=ev.event_id,
                      detail={"source": "chat"})
                if cust:
                    sess.context = {**(sp.get("session_context") or sess.context or {})}
            from ..models import TeamMember

            names = [m.name for m in db.scalars(select(TeamMember).where(TeamMember.member_id.in_([uuid.UUID(i) for i in ev.assignee_ids])))] if ev.assignee_ids else []
            kind = {"VISIT": "방문", "CONTACT": "연락"}.get(ev.kind, "기타")
            when = (f"{ev.start_date.month}/{ev.start_date.day}({'월화수목금토일'[ev.start_date.weekday()]})" if ev.start_date else "날짜 미정")
            msg = (f"팀 일정에 등록했습니다 — {when}{(' ' + ev.start_time) if ev.start_time else ''} [{kind}] {ev.title}"
                   f" · 담당 {', '.join(names) if names else '미지정'}\n캘린더에서 팀 전체가 볼 수 있습니다. 날짜·담당자가 틀리면 캘린더에서 끌어다 옮기거나 수정하세요."
                   + ("".join(f"\n· {n}" for n in notes)) + ("" if ev.start_date else "\n· 날짜를 문장에서 찾지 못해 '날짜 미정'에 넣었습니다 — 캘린더에서 날짜로 끌어다 놓으세요"))
            jobs.checkpoint(db,"schedule_mutation",{"event_id":str(ev.event_id),"operation":"CREATE","message_id":str(umsg.message_id)})
            _assistant(db, run, sess, msg, {"provider": "system", "is_demo": False, "kind": "team_event",
                       "event_id": str(ev.event_id),"schedule_ref":calendar.ref(ev)})
            run.finished_at = datetime.now(timezone.utc)
            _status(db, run, "COMPLETED")
            return

        # 거래처·장비 정보 정정/추가 요청 (Master 초안 정정 — 정본은 관리자 승인 후에만 변경)
        from .. import master_changes as mcmod

        if mcmod.detect(text):
            req = db.scalar(select(mcmod.MasterChangeRequest).where(mcmod.MasterChangeRequest.message_id == umsg.message_id))
            if not req:  # 재시도 시 중복 생성 방지
                parsed = mcmod.parse(db, user.org_id, allowed, text, sess.context)
                req = mcmod.MasterChangeRequest(org_id=user.org_id, kind=parsed["kind"], target_type=parsed["target_type"] or "DEVICE",
                                                target_id=parsed["target_id"], changes=parsed["changes"], reason=text[:1000], source="CHAT",
                                                session_id=sess.session_id, message_id=umsg.message_id, parser=mcmod.PARSER_VERSION,
                                                parse_notes=parsed["notes"] + ([{"device_options": parsed["options"]}] if parsed["options"] else []),
                                                requested_by=user.user_id, status="DRAFT")
                db.add(req)
                mcmod.refresh_old(db, req)
                db.flush()
                if parsed.get("replacement"):  # 장비 교체: 새 장비 추가 요청을 짝으로 생성
                    rep = mcmod.MasterChangeRequest(org_id=user.org_id, kind="CREATE", target_type="DEVICE", target_id=None, changes=parsed["replacement"],
                                                    reason=text[:1000], source="CHAT", session_id=sess.session_id, message_id=None, parser=mcmod.PARSER_VERSION,
                                                    parse_notes=[f"장비 교체 — 기존 장비 요청 MC-{req.request_code:06d} 와 짝"]
                                                    + ([] if (parsed["replacement"].get("serial_no") or {}).get("new") else ["새 장비 S/N 비어 있음 — 카드에서 입력"]),
                                                    requested_by=user.user_id, status="DRAFT")
                    db.add(rep)
                    db.flush()
                    req.parse_notes = (req.parse_notes or []) + [{"pair_request_id": str(rep.request_id)}]
                    db.flush()
            pair = next((n["pair_request_id"] for n in (req.parse_notes or []) if isinstance(n, dict) and n.get("pair_request_id")), None)
            if pair:
                _assistant(db, run, sess, f"장비 교체로 이해했습니다. 요청 초안 2건을 만들었습니다: ① 기존 장비 상태 변경(MC-{req.request_code:06d}) ② 새 장비 추가.\n"
                           "각 카드에서 대상·새 장비 S/N 을 확인하고 '요청 보내기'를 누르세요(관리자는 '바로 반영'). 이전 장비 이력은 그대로 보존됩니다.",
                           {"provider": "system", "is_demo": False, "kind": "master_change", "request_id": str(req.request_id), "request_ids": [str(req.request_id), pair]})
                run.finished_at = datetime.now(timezone.utc)
                _status(db, run, "COMPLETED")
                return
            what = "추가" if req.kind == "CREATE" else "정정"
            guide = ("아래 카드에서 이름·지역(또는 설치처·모델·S/N)을 확인하고 '등록하기'를 누르면 중복 검사 후 바로 등록됩니다(관리자 사전 승인 없음, 동명 거래처는 확인 요청)."
                     if req.kind == "CREATE" else
                     "아래 카드에서 대상·항목·새 값을 확인하고 '요청 보내기'를 누르세요. 기존 정보 정정은 관리자 승인 후 반영되며, 이전 값은 이력으로 보존됩니다.")
            _assistant(db, run, sess, f"거래처·장비 정보 {what} 초안(MC-{req.request_code:06d})을 만들었습니다. {guide}\n"
                       "(규칙 기반 초안 — 문장에서 확정하지 못한 값은 비워 두었습니다)",
                       {"provider": "system", "is_demo": False, "kind": "master_change", "request_id": str(req.request_id)})
            run.finished_at = datetime.now(timezone.utc)
            _status(db, run, "COMPLETED")
            return

        # 계획: 병원/장비 식별 + 필수 조회
        p = planner.plan(db, user.org_id, allowed, text, sess.context, choice)
        _aff = (run.plan or {}).get("ai_first_failed")  # AI-first 실패 후 대체 응답 표시를 유지
        run.plan = {**p, "choice": choice, "task": task, "execution_route":"AI_FIRST_FAILED_LEGACY_FALLBACK" if _aff else "RESTRICTED_LEGACY",
                    **({"ai_first_failed": _aff} if _aff else {})}
        _event(db, run, "plan", {"status": p["status"], "customer": p.get("customer"), "devices": p.get("devices"), "retrievals": [r["reason"] for r in p.get("retrievals", [])],
                                 "context_reused": p.get("context_reused")})
        db.commit()
        if p["status"] == "DENIED":
            findings.append(Finding("SEC-01", "MINOR", "권한 범위 밖 거래처 조회 시도 — 차단됨", target="customer"))
            _assistant(db, run, sess, "요청하신 거래처는 접근 권한 범위 밖이라 조회하지 않았습니다(DENIED). 필요한 경우 관리자에게 권한을 요청하세요.",
                       {"provider": "system", "is_demo": False, "retrieval_status": "DENIED"})
            audit(db, org_id=user.org_id, actor_id=user.user_id, action="agent.retrieval", target_type="run", target_id=run.run_id, status="DENIED", trace_id=run.trace_id)
            _finish(db, run, sess, findings, t0)
            return
        pending_alias = (sess.context or {}).get("pending_alias")
        if p["status"] == "AMBIGUOUS":
            if p.get("fuzzy"):  # 고른 결과를 별칭으로 학습하기 위해 보관
                sess.context = {**(sess.context or {}), "pending_alias": p["fuzzy"]["alias"]}
            task = {**task, "status": "NEEDS_INPUT", "customer_options": [x["customer_id"] for x in p["options"]]}
            h01.put_task(sess, task, pending=True)
            run.plan = {**run.plan, "task": task}
            _assistant(db, run, sess, p["question"], {"provider": "system", "is_demo": False, "needs_input": True, "options": p["options"], "task": task}, status="NEEDS_INPUT")
            run.finished_at = datetime.now(timezone.utc)
            _status(db, run, "NEEDS_INPUT")
            return
        if p.get("session_context"):
            sess.context = {**p["session_context"], "inventory_model_mentions": model_mentions}
        _lm = planner.detect_models(text, [m for (m,) in db.execute(select(Device.model).where(Device.org_id == user.org_id).distinct())])[:5]
        if _lm:  # 후속 “전체 검색해줘”가 앞 문장의 모델을 이어받게
            sess.context = {**(sess.context or {}), "last_models": _lm}
        if pending_alias and choice and choice.get("customer_id") and p.get("customer"):
            from ..identify import learn_alias

            if learn_alias(db, user.org_id, uuid.UUID(p["customer"]["customer_id"]), pending_alias):
                audit(db, org_id=user.org_id, actor_id=user.user_id, action="customer_alias.learn", target_type="customer",
                      target_id=p["customer"]["customer_id"], detail={"alias": pending_alias})

        # 명시적인 동일 모델 업무는 최신 승인 DB에서 수행하고 도구 완료를 별도로 검증한다.
        # 일반 자연어 LLM 도구 루프와 거리 조회는 후속 단계에서 같은 계약을 사용한다.
        if h01.same_requested(text):
            _status(db, run, "RETRIEVING")
            ctx = tools.ToolContext(db=db, user=user, allowed=allowed, trace_id=run.trace_id)
            task, result, answer = h01.lookup(ctx, task, p, text, sess.context)
            h01.put_task(sess, task)
            run.plan = {**run.plan, "task": task}
            evidence = {"context": {"customer_id": (p.get("customer") or {}).get("customer_id")},
                        "search_mode": {"selected": "INTERNAL" if result is not None else "NONE", "setting": settings}}
            if result is not None:
                evidence["org_device_search"] = result
                _event(db, run, "retrieval", {"tool": "search_devices_org", "status": result["status"], "total_count": result.get("total_count")})
            run.retrieval = evidence
            completed = task["status"] in ("COMPLETED", "NO_MATCH")
            # The answer was rendered from validated SQL rows, not generated by an LLM.
            run.verification = {"status": "PASS" if completed else "NOT_VERIFIED", "task_status": task["status"],
                                "mode": "server_sql", "blocked_sentences": []}
            if task["status"] == "FAILED":
                findings.append(Finding("RET-02", "MAJOR", "동일 모델 검색 미완료", target="search_devices_org"))
            _assistant(db, run, sess, answer, _blocks(run, evidence, run.verification, "system", False, None),
                       status="NEEDS_INPUT" if task["status"] == "NEEDS_INPUT" else "COMPLETE")
            _finish(db, run, sess, findings, t0, status="COMPLETED" if completed else
                    "NEEDS_INPUT" if task["status"] == "NEEDS_INPUT" else "FAILED")
            return
        task = {**task, "customer_id": (p.get("customer") or {}).get("customer_id"), "status": "UNVERIFIED"}
        h01.put_task(sess, task)
        run.plan = {**run.plan, "task": task}

        # 검색 (내부 DB / 외부 웹 / 복합 자동 선택)
        _status(db, run, "RETRIEVING")
        ctx = tools.ToolContext(db=db, user=user, allowed=allowed, trace_id=run.trace_id)
        evidence: dict = {"context": {}, "qc_history": [], "cal_history": []}
        # Exact read-only retrieval contract retained for one bounded wire recovery.
        read_calls = []
        from ..api.attachments import auto_retype_from_message, session_attachments_evidence

        if auto_retype_from_message(db, user, sess, text):  # 'CAL 결과야' 등 → 직전 첨부를 그 유형으로 자동 재처리
            run = db.get(AgentRun, run.run_id)
        atts = session_attachments_evidence(db, sess.session_id)
        if atts:  # 이 세션 첨부(사진·파일)의 OCR·추출 결과 → AI 가 '못 읽는다' 하지 않고 읽힌 내용·누락·상태를 설명
            evidence["attachments"] = atts
        # 전체 거래처 대상 검색(대화의 현재 병원과 무관): “AU480 쓰는 다른 병원”, “전체 검색해줘”, “생화학 장비 있는 병원들”
        inventory = live_harness.inventory_query(ctx, text, model_mentions)
        if inventory and (not p.get("customer") or p.get("context_reused")):
            evidence["org_device_search"] = tools.execute(ctx, "search_devices_org", inventory)
            read_calls.append(("org_device_search", "search_devices_org", inventory, None, None))
        elif CROSS_RE.search(text):
            from ..models import Device as _D

            org_models = [m for (m,) in db.execute(select(_D.model).where(_D.org_id == user.org_id).distinct())]
            ms = planner.detect_models(text, org_models)[:5] or list((sess.context or {}).get("last_models") or [])
            catm = re.search(r"(생화학|혈액학|혈액응고|면역|소변|요화학|전해질|혈액가스|당화혈색소|원심분리|형광면역|CRP|HbA1c)", text, re.I)
            if ms or catm:
                excl = uuid.UUID(p["customer"]["customer_id"]) if p.get("customer") and re.search(r"다른|말고|제외", text) else None
                args = {"models": ms, "category": None if ms else catm.group(1),
                        "exclude_customer_id": str(excl) if excl else None}
                evidence["org_device_search"] = tools.execute(ctx, "search_devices_org", args)
                read_calls.append(("org_device_search", "search_devices_org", args, None, None))
        if "org_device_search" not in evidence and p["status"] == "NO_CONTEXT" and re.search(r"몇|개수|갯수|수는|총|전체|현황|얼마나|등록|통계|몇\s*대|몇\s*곳", text):  # 거래처 언급 없는 현황 질문 → 권한 범위 전체 집계
            evidence["org_summary"] = tools.execute(ctx, "get_org_summary", {})
            read_calls.append(("org_summary", "get_org_summary", {}, None, None))
        if p.get("customer"):
            evidence["context"] = {"customer_name": p['customer']['name'] + (f" ({p['customer']['region']})" if p['customer']['region'] else ""), "customer_id": p["customer"]["customer_id"],
                                   "device_label": ", ".join(f"{d['model']} {d['serial_no']}" for d in p.get("devices", [])) or None,
                                   "context_reused": p.get("context_reused"), "device_question": p.get("device_question"), "device_options": p.get("device_options")}
        for r in p.get("retrievals", []):
            res = tools.execute(ctx, r["tool"], r["args"])
            res["reason"] = r["reason"]
            if r["tool"] == "get_qc_history":
                read_calls.append(("qc_history",r["tool"],r["args"],len(evidence["qc_history"]),r["reason"]))
                evidence["qc_history"].append(res)
            elif r["tool"] == "get_cal_history":
                read_calls.append(("cal_history",r["tool"],r["args"],len(evidence["cal_history"]),r["reason"]))
                evidence["cal_history"].append(res)
            else:
                key = r.get("as") or "service_history"
                read_calls.append((key,r["tool"],r["args"],None,r["reason"]))
                evidence[key] = res
            if res["status"] == "ERROR":
                findings.append(Finding("RET-02", "MAJOR", f"조회 오류: {r['tool']} ({res.get('detail', '')[:80]})", target=r["tool"]))
            _event(db, run, "retrieval", {"tool": r["tool"], "status": res["status"], "total_count": res.get("total_count"), "reason": r["reason"]})
        db.commit()
        # 필수 조회 누락 검사 (규칙 정답셋: 병원+장비+QC/이상 신호 → QC 조회 필수)
        sig = p.get("signals", {})
        if p.get("customer") and p.get("devices") and (sig.get("qc") or sig.get("issue")) and not evidence["qc_history"]:
            findings.append(Finding("RET-01", "MAJOR", "필수 QC 조회 누락", target="get_qc_history"))
        # 통합 메모리 전달함 (승인된 지식만)
        inbox = db.scalars(select(SessionInbox).where(SessionInbox.session_id == sess.session_id, SessionInbox.delivered_at.is_(None))).all()
        if inbox:  # 전달 완료 표시는 최종 응답과 같은 트랜잭션(_finish)에서 — 중간 장애 시 유실 방지
            evidence["inbox"] = [{"summary": i.summary, "event_id": str(i.event_id), "inbox_id": str(i.inbox_id)} for i in inbox]
        # 사례 기반 분석: 여러 거래처 사례 종합·조치 효과 질문 → 총괄 오케스트레이터 요청 (단순 조회는 개별 에이전트가 처리)
        if cbr.wants_case_analysis(text) and cbr.resolve_equipment_model(db, user.org_id, text)["status"] != "EMPTY":
            _event(db, run, "cbr", {"status": "REQUESTED"})
            db.commit()
            oreq = db.scalar(select(orchestrator.OrchestratorRequest).where(orchestrator.OrchestratorRequest.run_id == run.run_id)
                             .order_by(orchestrator.OrchestratorRequest.created_at.desc()).limit(1))
            if oreq and oreq.status == "COMPLETED" and oreq.result:
                result = oreq.result  # 재시도: 완료된 총괄 분석 재사용(중복 실행 방지)
            else:
                oreq = oreq or orchestrator.request_analysis(db, user=user, session_id=sess.session_id, run_id=run.run_id, text=text)
                result = orchestrator.execute(db, oreq)
            if result["status"] != "FAILED" and not orchestrator.publish_session_context(db, oreq):
                code = "CTX-01"
                run.error_code, run.error = code, "총괄 분석 인계 검증 실패"
                findings.append(Finding(code, "MAJOR", run.error, target="orchestrator"))
                run.retrieval = evidence
                run.verification = {"status": "NOT_VERIFIED", "task_status": "FAILED", "context_guard": code}
                _assistant(db, run, sess, run.error + ". 관리자 검토가 필요합니다.", {"error_code": code})
                _finish(db, run, sess, findings, t0, status="FAILED", job_outcome="QUARANTINED")
                return
            evidence["cbr"] = result
            _event(db, run, "cbr", {"status": result["status"], "cases": (result.get("stats") or {}).get("unique_cases")})
            if result["status"] == "FAILED":
                findings.append(Finding("CBR-04", "CRITICAL", f"총괄 분석 실패: {result.get('error', '')[:120]}", target="orchestrator"))
            db.commit()
        # 외부 웹 검색
        mode = "NONE"
        internal_used = bool(p.get("customer"))
        web_wanted = websearch.wants_web(text) or (sig.get("issue") and (evidence.get("service_history") or {}).get("status") == "EMPTY")
        web_allowed = settings["search_mode"] == "AUTO" and settings["web_enabled"]
        web_used = False
        if web_wanted and web_allowed:
            cached = jobs.checkpoint_data(db, "web")
            if cached:  # 재시도: 이미 수행한 웹 검색 결과 재사용(유료 호출 중복 방지)
                wo = websearch.WebSearchOutcome(**{k: cached[k] for k in ("status", "search_id", "query", "redaction", "results", "is_mock", "provider", "error")})
            else:
                wo = websearch.run_web_search(db, user=user, run_id=run.run_id, session_id=sess.session_id, text=text, internal_evidence=evidence)
            web_used = True
            evidence["web"] = {"status": wo.status, "query": wo.query, "redaction": wo.redaction, "results": wo.results, "is_mock": wo.is_mock,
                               "provider": wo.provider, "error": wo.error, "search_id": wo.search_id}
            if not cached:
                jobs.checkpoint(db, "web", evidence["web"])
                db.commit()
            _event(db, run, "web", {"status": wo.status, "is_mock": wo.is_mock, "count": len(wo.results), "query": wo.query})
            if wo.status in ("ERROR", "DISABLED"):
                findings.append(Finding("WEB-03", "MAJOR", f"웹 검색 실패: {wo.error}", target="web_search"))
            if wo.status == "BLOCKED":
                findings.append(Finding("SEC-03", "MINOR", "민감정보 잔존으로 웹 검색 차단", target="web_search"))
            if wo.results and all(r["tier"] == "OTHER" for r in wo.results):
                findings.append(Finding("WEB-02", "MINOR", "공식(제조사·정부·학술) 출처 없음 — 기타 출처만", target="web_search"))
            for r in wo.results:
                if r["injection_flags"]:
                    findings.append(Finding("SEC-02", "MAJOR", f"외부 페이지 지시문(프롬프트 인젝션) 탐지·차단: {r['domain']}", target=r["url"]))
                for c in r["conflicts"] or []:
                    findings.append(Finding("WEB-01", "MAJOR", c["message"], target=r["url"], expected=", ".join(c["internal"]), actual=c["external"]))
        elif web_wanted and not web_allowed:
            evidence["web"] = {"status": "SKIPPED_BY_SETTING", "results": [], "is_mock": False}
        internal_used = internal_used or "cbr" in evidence
        mode = "HYBRID" if (internal_used and web_used) else "WEB" if web_used else "INTERNAL" if internal_used else "NONE"
        web=evidence.get("web") or {}
        # Keep legacy selected route for compatibility; actual execution is separate.
        actual=("MOCK" if web.get("status")=="OK" and web.get("is_mock") else
                "UNAVAILABLE" if web.get("status") in ("DISABLED","SKIPPED_BY_SETTING","BLOCKED") else
                "FAILED" if web.get("status")=="ERROR" else
                "WEB" if web.get("status")=="OK" and web.get("results") else
                "EMPTY" if web.get("status")=="EMPTY" else "NONE")
        evidence["search_mode"] = {"selected": mode, "setting": settings, "web_execution":actual,
                                  "internal_execution":"INTERNAL" if read_calls or "cbr" in evidence else "NONE"}
        db.commit()
        if _cancelled(db, run):
            return

        # 업무 기록 구조화 (Staging) 갱신
        dev = p["devices"][0] if len(p.get("devices") or []) == 1 else None
        models = planner.detect_models(text)
        if p.get("customer") and not dev:
            dev = _device_from_session(db, user.org_id, sess.session_id, p["customer"]["customer_id"])
        rec = work_records.current(db, sess.session_id)
        if work_records.has_report(umsg) or (rec and rec.status in ("DRAFT", "NEEDS_INPUT", "FAILED") and dev and
                                            not (rec.data or {}).get("device_id") and
                                            (rec.data or {}).get("customer_id") in (None, (p.get("customer") or {}).get("customer_id"))):
            rec = work_records.update_from_conversation(db, sess, {"customer": p.get("customer"), "device": dev,
                                                                    "model_only": models[0] if (models and not dev) else None,
                                                                    "model_msg": [str(umsg.message_id)]}, run_id=run.run_id)
            _event(db, run, "work_record", {"work_record_id": str(rec.work_record_id), "version": rec.version})
        db.commit()

        # 모델 호출 (Gateway)
        _status(db, run, "MODEL")
        if os.environ.get("RUN_TEST_SLEEP_AT_MODEL"):  # QA 전용: 실제 프로세스 강제 종료 시험용 지연 (운영 미사용)
            time.sleep(float(os.environ["RUN_TEST_SLEEP_AT_MODEL"]))
        all_mems = db.scalars(select(AgentMemory).where(AgentMemory.agent_id == agent.agent_id, AgentMemory.active.is_(True)).order_by(AgentMemory.created_at)).all()
        names = [(p.get("customer") or {}).get("name"), *[d.get("model") for d in (p.get("devices") or [])], *(models or [])]
        memories, mem_excluded = ctxmgr.select_memories(all_mems, text, names)
        restored = ctxmgr.restore_related(db, sess=sess, agent_id=agent.agent_id, allowed=allowed, customer_id=(p.get("customer") or {}).get("customer_id"), run_id=run.run_id)
        if restored:
            evidence["restored_context"] = restored
        evidence["context"] = {**evidence.get("context", {}), "memory_selected": len(memories), "memory_excluded": mem_excluded}
        model_tools = tools.tool_schemas()
        def prepare_evidence():
            if str(run.provider).startswith("test_") or run.provider == "anthropic":
                evidence["tool_result_refs"] = [
                    {"tool":name,"args":args,"key":key,"index":index,
                     "result_sha256":ctxmgr.digest(evidence[key] if index is None else evidence[key][index])}
                    for key,name,args,index,reason in read_calls]
            if run.provider == "fixture":
                from ..providers.fixture import project_evidence
                return project_evidence(evidence)
            from copy import deepcopy
            return deepcopy({k:v for k,v in evidence.items() if k != "context_window"})
        # No phantom tool-schema budget for the deterministic fixture adapter.
        if run.provider == "fixture" or str(run.provider).startswith("test_"):
            # Gemini currently receives server-executed results, not tool schemas.
            model_tools = []
        model_evidence = prepare_evidence()
        cm = ctxmgr.prepare(db, run=run, sess=sess, agent_id=agent.agent_id, allowed=allowed, provider=run.provider, system=SYSTEM_POLICY,
                            tools=model_tools, evidence=model_evidence, memories=memories, harness_version=run.policy_version,
                            force_compact=bool((sess.settings or {}).get("force_compact")))
        recovery_attempted = False
        recovery_status = None
        if cm.get("recovery_eligible"):
            # Exactly one bounded rebuild from original DB rows, never from the
            # failed payload. Do not call the model between attempts.
            recovery_attempted = True
            _event(db, run, "context", {"status": "RECOVERY_STARTED", "failed_checkpoint_no": cm["checkpoint_no"]})
            db.flush()
            db.refresh(user)
            db.refresh(sess)
            db.refresh(agent)
            fresh_allowed = allowed_customer_ids(db, user)
            if (user.active and not sess.archived and sess.user_id == run.user_id
                    and sess.agent_id == run.agent_id and agent.policy_version == run.policy_version
                    and fresh_allowed == allowed):
                model_evidence = prepare_evidence()
                cm = ctxmgr.prepare(db, run=run, sess=sess, agent_id=agent.agent_id, allowed=fresh_allowed,
                                    provider=run.provider, system=SYSTEM_POLICY, tools=model_tools,
                                    evidence=model_evidence, memories=memories, harness_version=run.policy_version,
                                    force_compact=True, recovery=True)
                recovery_status = "FAILED" if cm["handoff_status"] == "FAILED" or cm["over_limit"] else "VERIFIED"
            else:
                recovery_status = "BLOCKED_SCOPE_CHANGED"
            _event(db, run, "context", {"status": "RECOVERY_" + recovery_status, "checkpoint_no": cm["checkpoint_no"]})
        evidence["work_context"] = model_evidence.get("work_context")
        evidence["context_window"] = {"usage": cm["usage"], "compacted": cm["compacted"], "checkpoint_no": cm["checkpoint_no"],
                                      "handoff_status": cm["handoff_status"], "is_mock": cm["is_mock"], "model_key": cm["model_key"],
                                      "checkpoint_summary": (cm["checkpoint"] or {}).get("summary"), "over_limit": cm["over_limit"],
                                      "recovery_attempted": recovery_attempted, "recovery_status": recovery_status}
        if cm["compacted"]:
            _event(db, run, "context", {"status": "COMPACTED", "checkpoint_no": cm["checkpoint_no"], "ratio": cm["usage"]["ratio"], "is_mock": cm["is_mock"]})
        if cm["handoff_status"] == "FAILED" or cm["over_limit"]:
            code = "CTX-01" if cm["handoff_status"] == "FAILED" else "CTX-02"
            msg = "맥락 인계 검증 실패" if code == "CTX-01" else "압축 후 컨텍스트 한도 초과"
            findings.append(Finding(code, "MAJOR", msg + " — 모델 호출 중단, 관리자 검토 필요", target="context"))
            run.error_code, run.error = code, msg
            run.retrieval = evidence
            run.verification = {"status": "NOT_VERIFIED", "task_status": "FAILED", "context_guard": code}
            _assistant(db, run, sess, msg + ". 관리자 검토가 필요합니다.", {"error_code": code})
            _finish(db, run, sess, findings, t0, status="FAILED", job_outcome="QUARANTINED")
            return
        db.commit()
        from . import live
        from ..providers.payload import PayloadError

        def model_request():
            msgs = cm["messages"]
            if cm["checkpoint"]:
                msgs = cm["checkpoint"]["prefix"] + msgs
            return ModelRequest(system=SYSTEM_POLICY, messages=msgs, evidence=model_evidence, memories=memories,
                                tools=model_tools, trace_id=run.trace_id, policy_version=run.policy_version,
                                payload_budgets=ctxmgr.payload_budgets(db,run.provider), on_delta=None)

        def wire_failure(code):
            run.error_code, run.error = code, "최종 요청 무결성/예산 검증 실패 — 외부 호출 차단"
            run.retrieval = evidence
            run.verification = {"status":"NOT_VERIFIED","task_status":"FAILED","context_guard":code}
            findings.append(Finding("CTX-01","MAJOR",run.error,target="provider_payload"))
            _assistant(db,run,sess,run.error + ". 관리자 검토가 필요합니다.",{"error_code":code})
            _finish(db,run,sess,findings,t0,status="FAILED",job_outcome="QUARANTINED")

        req = model_request()
        actual_provider = gateway.provider_for_user(run.provider,user)

        def validate_source(request):
            if not str(actual_provider).startswith("test_"):
                return
            # Independent current DB read; on non-compacted paths too.
            expected = ctxmgr._model_context(db,sess,[],ctxmgr.pending_snapshot(db,sess),
                          ctxmgr._entities(db,sess),allowed,run.run_id)
            if request.evidence.get("work_context") != expected:
                raise PayloadError("CTX-PAYLOAD-INTEGRITY")
            if (not request.messages or request.messages[-1] != {"role":"user","content":umsg.content}
                    or ctxmgr.digest(request.evidence) != ctxmgr.digest({k:v for k,v in evidence.items()
                                                                       if k != "context_window"})):
                raise PayloadError("CTX-PAYLOAD-INTEGRITY")
            for ref in evidence.get("tool_result_refs",[]):
                key,index=ref["key"],ref["index"]
                try:
                    result=request.evidence[key] if index is None else request.evidence[key][index]
                except (KeyError,IndexError,TypeError):
                    raise PayloadError("CTX-PAYLOAD-INTEGRITY") from None
                if ctxmgr.digest(result) != ref["result_sha256"]:
                    raise PayloadError("CTX-PAYLOAD-INTEGRITY")
            if request.evidence.get("tool_result_refs",[]) != evidence.get("tool_result_refs",[]):
                raise PayloadError("CTX-PAYLOAD-INTEGRITY")

        try:
            validate_source(req)
            receipt = gateway.preflight(actual_provider,req)
        except PayloadError as err:
            receipt = None
            _event(db,run,"context",{"status":"WIRE_RECOVERY_STARTED","code":err.code})
            # No retry on missing model spec; no HTTP performed. Otherwise re-read
            # persisted session context and the precise existing read-only plan.
            if err.code == "CTX-PAYLOAD-BUDGET-UNKNOWN":
                wire_failure(err.code)
                return
            db.refresh(user); db.refresh(sess); db.refresh(agent)
            fresh_allowed = allowed_customer_ids(db,user)
            if (not user.active or sess.archived or sess.user_id != run.user_id
                    or sess.agent_id != run.agent_id or agent.policy_version != run.policy_version
                    or fresh_allowed != allowed or gateway.provider_for_user(run.provider,user) != actual_provider):
                wire_failure("CTX-PAYLOAD-SCOPE")
                return
            fresh_ctx = tools.ToolContext(db=db,user=user,allowed=fresh_allowed,trace_id=run.trace_id)
            for key, name, args, index, reason in read_calls:
                result = tools.execute(fresh_ctx,name,args)
                if result.get("status") in ("ERROR","DENIED"):
                    wire_failure("CTX-PAYLOAD-REQUERY")
                    return
                if reason is not None:
                    result["reason"] = reason
                if index is None:
                    evidence[key] = result
                else:
                    evidence[key][index] = result
            # Re-read latest original messages and pending work. No external web,
            # model or mutation tool is run as a recovery side effect.
            model_evidence = prepare_evidence()
            cm = ctxmgr.prepare(db,run=run,sess=sess,agent_id=agent.agent_id,allowed=fresh_allowed,
                                provider=run.provider,system=SYSTEM_POLICY,tools=model_tools,evidence=model_evidence,
                                memories=memories,harness_version=run.policy_version,force_compact=True,recovery=True)
            evidence["work_context"] = model_evidence.get("work_context")
            evidence["context_window"] = {**evidence["context_window"],"usage":cm["usage"],
                "compacted":cm["compacted"],"checkpoint_no":cm["checkpoint_no"],
                "handoff_status":cm["handoff_status"],"over_limit":cm["over_limit"],
                "checkpoint_summary":(cm["checkpoint"] or {}).get("summary"),"wire_recovery_attempted":True}
            if cm["handoff_status"] == "FAILED" or cm["over_limit"]:
                wire_failure("CTX-PAYLOAD-RECOVERY")
                return
            req = model_request()
            try:
                validate_source(req)
                receipt = gateway.preflight(actual_provider,req)
            except PayloadError as retry:
                wire_failure(retry.code)
                return
            _event(db,run,"context",{"status":"WIRE_RECOVERY_VERIFIED"})
        if receipt:
            evidence["context_window"]["wire_preflight"] = receipt
        db.commit()
        res = gateway.generate(actual_provider, req)  # 실행 시점 재확인(권한 회수 대비)
        run.model_id = res.model_id
        if res.usage.get("payload_receipts") is not None:
            evidence["context_window"]["wire_attempts"] = res.usage["payload_receipts"]
        if res.error_code and res.error_code.startswith("CTX-PAYLOAD-"):
            # Do not automatically repeat a run after a prior HTTP attempt.
            wire_failure(res.error_code)
            return
        if res.status == "WAITING_MANUAL":
            run.manual_prompt = res.manual_prompt
            run.retrieval = evidence
            run.verification = {"pending_findings": [f.__dict__ for f in findings]}
            _status(db, run, "WAITING_MANUAL")
            return
        if res.status != "COMPLETED":
            run.error_code, run.error = res.error_code, res.error
            run.retrieval = evidence
            _assistant(db, run, sess, f"모델 호출이 수행되지 않았습니다 ({res.error_code}: {res.error}). 아래 근거 패널의 SQL 조회 결과는 실제 DB 결과입니다.",
                       _blocks(run, evidence, None, res.provider, False, rec))
            findings.append(Finding("SYS-01", "MAJOR", f"모델 호출 실패: {res.error_code}", target="model"))
            _finish(db, run, sess, findings, t0, status="FAILED")
            return
        complete_with_text(db, run, sess, res.text, res.provider, res.is_demo, evidence, findings, rec, t0)
    except Exception:
        db.rollback()
        raise  # jobs.process 가 재시도(제한)·격리를 결정 → on_job_failure
    finally:
        db.close()


def on_job_failure(run_id, outcome: str, err: str) -> None:
    """업무 큐의 실패 판정을 실행 상태에 반영. RETRY 면 진행 중 유지, 그 외는 FAILED."""
    db = SessionLocal()
    try:
        run = db.get(AgentRun, run_id)
        if not run or run.status in TERMINAL:
            return
        if outcome == "RETRY":
            _event(db, run, "status", {"status": "RETRY_SCHEDULED", "error": err[:200]})
            db.commit()
            return
        run.error_code = "SYS-RETRY-EXHAUSTED" if outcome == "QUARANTINED" else "SYS-ERROR"
        run.error, run.finished_at = err[:2000], datetime.now(timezone.utc)
        run.status = "FAILED"
        _event(db, run, "status", {"status": "FAILED", "error": run.error_code})
        db.commit()
    finally:
        db.close()


def _device_from_session(db: Session, org_id, session_id, customer_id: str) -> dict | None:
    """앞선 메시지에서 언급한 모델 + 나중에 식별된 거래처 → 그 거래처에 해당 모델 장비가 1대뿐이면 장비로 연결(서버 DB 기준).
    여러 대·미등록이면 연결하지 않는다(임의 추론 금지)."""
    texts = " ".join(m.content for m in db.scalars(select(Message).where(Message.session_id == session_id, Message.role == "user")))
    found = cbr.resolve_equipment_model(db, org_id, texts).get("models") or []
    names = {m["model"] for m in found}
    if not names:
        return None
    devs = db.scalars(select(Device).where(Device.customer_id == uuid.UUID(customer_id), Device.model.in_(names))).all()
    if len(devs) != 1:
        return None
    d = devs[0]
    return {"device_id": str(d.device_id), "model": d.model, "serial_no": d.serial_no, "linked_by": "session_model_mention"}


def _blocks(run, evidence, verification, provider, is_demo, rec) -> dict:
    return {"provider": provider, "is_demo": is_demo, "model_id": run.model_id, "evidence": evidence, "verification": verification,
            "trace_id": run.trace_id, "work_record_id": str(rec.work_record_id) if rec else None, "work_record_version": rec.version if rec else None,
            "search_mode": evidence.get("search_mode"), "task": (run.plan or {}).get("task")}


def complete_with_text(db, run, sess, text, provider, is_demo, evidence, findings, rec, t0, manual=False):
    # [제한 모드] 표시는 검증 이후 _assistant 에서 붙인다(검증기가 표시 문장을 회사 사실로 오인해 잘라내지 않게).
    _status(db, run, "VERIFYING")
    v = verifier.verify(text, {k: v for k, v in evidence.items() if k != "web"} | {"web": evidence.get("web")},
                        conversational=str(provider or "").startswith("test_"),
                        model_mentions=(sess.context or {}).get("inventory_model_mentions") or [])
    from . import live

    live.clear(run.run_id)
    if v["status"] == "WARN":
        findings.append(Finding("HAL-02", "MAJOR", f"근거 없는 수치/기록 ID 문장 {len(v['blocked_sentences'])}건 차단", target="response",
                                actual="; ".join(v["blocked_sentences"])[:500]))
    run.verification = v
    run.retrieval = evidence
    blocks = _blocks(run, evidence, v, provider, is_demo, rec)
    if manual:
        blocks["manual"] = True
    _assistant(db, run, sess, v["text"], blocks)
    _finish(db, run, sess, findings, t0)


def _finish(db, run, sess, findings, t0, status="COMPLETED", job_outcome="SUCCEEDED"):
    for i in ((run.retrieval or {}).get("inbox") or []) if status != "FAILED" else []:
        ib = db.get(SessionInbox, uuid.UUID(i["inbox_id"])) if i.get("inbox_id") else None
        if ib and not ib.delivered_at:
            ib.delivered_at = datetime.now(timezone.utc)
    run.latency_ms = int((time.time() - t0) * 1000) if t0 else run.latency_ms
    run.finished_at = datetime.now(timezone.utc)
    if findings:
        sc = score(findings, RUN_NOT_APPLICABLE)
        case = ValidationCase(org_id=run.org_id, candidate_id=None, run_id=run.run_id, case_type="AGENT_RUN", candidate_version=None, session_id=sess.session_id,
                              rule_version=RULE_VERSION, scoring_version=SCORING_VERSION, trace_id=run.trace_id,
                              outcome="FAIL" if sc["critical"] else ("NEEDS_INPUT" if sc["blocking"] else "PASS"), blocking=sc["blocking"])
        db.add(case)
        db.flush()
        for f in findings:
            db.add(FailureItem(case_id=case.case_id, code=f.code, category=f.category, severity=f.severity, target=f.target, expected=f.expected,
                               actual=f.actual, message_id=str(run.user_message_id), message=f.message))
        db.add(Score(case_id=case.case_id, scorer="RULE", status="SCORED", total=sc["total"], breakdown={"categories": sc["breakdown"], "grade": sc["grade"]},
                     criteria_version=SCORING_VERSION))
        db.add(Score(case_id=case.case_id, scorer="AI", status="NOT_RUN", criteria_version=SCORING_VERSION))
    _status(db, run, status, job_outcome=job_outcome)


def submit_manual_result(db: Session, run: AgentRun, text: str) -> None:
    if run.status != "WAITING_MANUAL":
        raise RunError("NOT_WAITING", f"수동 응답 대기 상태가 아닙니다 ({run.status})")
    sess = db.get(ChatSession, run.session_id)
    rec = work_records.current(db, sess.session_id)
    pending = [Finding(**f) for f in (run.verification or {}).get("pending_findings", [])]
    complete_with_text(db, run, sess, "[수동 Claude 응답 — 본인 공식 세션에서 가져옴, 서버 미호출]\n" + text.strip(), "manual", False, run.retrieval or {}, pending, rec, None, manual=True)


def cancel(db: Session, run: AgentRun) -> None:
    # Schedule writes take this job lock before checking the current run state
    # and commit their receipt under the same lock.
    job = db.scalar(
        select(WorkJob).where(WorkJob.idempotency_key == f"run:{run.run_id}")
        .execution_options(populate_existing=True).with_for_update()
    )
    # A normal run transition can already be flushing AgentRun. Avoid waiting
    # on that row with a job lock held.
    locked = db.scalar(
        select(AgentRun).where(AgentRun.run_id == run.run_id)
        .execution_options(populate_existing=True).with_for_update(skip_locked=True)
    )
    if locked is None:
        raise RunError("RUN_BUSY", "실행 상태가 바뀌는 중입니다. 취소를 다시 시도해 주세요.")
    if run.status in TERMINAL:
        raise RunError("ALREADY_FINISHED", f"이미 종료된 실행입니다 ({run.status})")
    if job and (job.checkpoint or {}).get("schedule_mutation"):
        raise RunError("SCHEDULE_ALREADY_MUTATED", "일정 변경이 이미 저장되었습니다. 적용 내역에서 되돌릴 수 있습니다.")
    run.finished_at = datetime.now(timezone.utc)
    _status(db, run, "CANCELLED")


def recover_interrupted() -> int:
    """서버 재시작 시: 업무 큐가 없는 과거(0004 이전) 실행만 FAILED(SYS-INTERRUPTED) 로 정리. 큐 업무는 lease 만료 후 재개."""
    db = SessionLocal()
    try:
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=5)
        runs = db.scalars(select(AgentRun).where(AgentRun.status.in_(ACTIVE), AgentRun.created_at < cutoff)).all()
        runs = [r for r in runs if not job_id_for(db, r.run_id)]  # 업무 큐에 있는 실행은 재개 대상(실패 처리하지 않음)
        for r in runs:
            r.error_code, r.error, r.finished_at = "SYS-INTERRUPTED", "서버 재시작으로 중단됨", datetime.now(timezone.utc)
            _status(db, r, "FAILED", error="SYS-INTERRUPTED")
        return len(runs)
    finally:
        db.close()
