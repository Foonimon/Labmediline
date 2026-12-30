"""개별 에이전트 실행 런타임 (runtime-0.1.0).

QUEUED → RUNNING → RETRIEVING → MODEL → VERIFYING → COMPLETED
예외: NEEDS_INPUT(식별 모호) | WAITING_MANUAL(수동 응답 대기) | FAILED | CANCELLED
- user_id + session_id + request_id UNIQUE → 동일 요청 중복 실행 차단, 세션당 활성 실행 1개.
- 외부 호출(모델·웹) 중에는 DB 트랜잭션을 유지하지 않는다 (단계별 commit).
- 이벤트는 run_events 에 순번 저장 → SSE 는 이를 재생 (실행과 분리).
- 실행은 영속 업무 큐(work_jobs, ADR-032)로 처리: 요청 트랜잭션에서 업무 생성 → API 내 job loop / 별도 worker 가 점유·실행.
  서버가 죽어도 lease 만료 후 재개되며, 외부 호출(총괄 분석·웹 검색) 결과는 업무 체크포인트에 저장해 재시도 시 재사용한다.
  최종 응답·평가·완료 표시는 한 트랜잭션 → 커밋 직후 장애에도 중복 응답이 생기지 않는다.
- R1(Owner 2026-12-01): 모든 대화는 AI 직접 에이전트(direct_agent). 규칙 엔진·planner 응답 경로는 제거했다.
"""
import re
import time
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import audit, new_trace
from ..config import get_settings
from ..db import SessionLocal
from ..models import (
    Agent,
    AgentRun,
    ChatSession,
    ContextHandoff,
    FailureItem,
    Message,
    RunEvent,
    Score,
    SessionInbox,
    User,
    ValidationCase,
)
from ..providers import gateway
from ..providers.base import PROMPT_VERSION
from ..security import allowed_customer_ids
from ..validation.rules import RULE_VERSION, Finding
from ..validation.scoring import RUN_NOT_APPLICABLE, SCORING_VERSION, score
from . import h01
from .. import jobs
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
    _s = get_settings()
    jobs.enqueue(db, org_id=user.org_id, kind="AGENT_RUN", ref_id=run.run_id, key=f"run:{run.run_id}", user_id=user.user_id,
                 session_id=sess.session_id, harness_version=agent.policy_version,
                 timeout_seconds=None if _s.chat_agent_deadline_seconds else _s.chat_agent_job_timeout_seconds)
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
    blocks.setdefault("execution_route", (run.plan or {}).get("execution_route") or "DIRECT_AGENT")
    m = Message(session_id=sess.session_id, seq=_next_seq(db, sess.session_id), role="assistant", content=text, content_blocks=blocks, run_id=run.run_id, status=status)
    db.add(m)
    db.flush()
    from .. import hermes_verify
    from ..models import User
    if hermes_verify.should_verify(blocks):  # 웹 근거 답변 → Hermes 사후 웹 검증(비동기)
        hermes_verify.enqueue(db, m, db.get(User, run.user_id))
    run.assistant_message_id = m.message_id
    return m


def _direct_agent(db, run, sess, user, umsg, text, task, allowed, findings, t0):
    """직접 대화형 에이전트. 성공하면 None, 실패하면 실패 코드(호출자가 _direct_failure_reply 로 실패만 안내, 규칙 엔진 미사용)."""
    from . import cbr_tools, direct_agent

    h01.put_task(sess, task)
    run.plan = {**(run.plan or {}), "execution_route": "DIRECT_AGENT"}
    _status(db, run, "MODEL")
    try:
        out = direct_agent.run(db, user, sess, run, umsg, text, allowed, provider=run.provider,
                               allow_schedule_write=True)
    except Exception as e:  # 모델 혼잡·키 없음·형식 오류 등: 성공으로 표시하지 않고 실패 안내(규칙 엔진 없음)
        code = getattr(e, "code", None) or type(e).__name__
        trace = getattr(e, "trace", None) or []
        try:
            db.rollback()
        except Exception:
            pass
        run = db.get(AgentRun, run.run_id)
        run.plan = {**(run.plan or {}), "execution_route": "DIRECT_AGENT", "ai_first_failed": {
            "reason": f"DIRECT_{code}", "mode": "DIRECT_AGENT", "calls": (getattr(e, "calls", None) or [])[-20:],   # HT-602: 호출별 상태·오류 문구
            **({"detail": e.detail} if str(code).startswith("GEMINI_HTTP") and getattr(e, "detail", None) else {})}}
        db.commit()
        return (code, trace)
    cancelled = _cancelled(db, run)   # 지시서 §17.3: 답이 끝나기 전에 중단을 눌렀으면 부분 답변으로 남기고 실행은 CANCELLED 유지
    tools_used = [{k: v for k, v in t.items() if k != "result"} | {"result": _trim_result(t["result"])} for t in out["trace"]]
    evidence = {"direct_tools": [t for t in tools_used if t["tool"] != "web_search"]}  # 회사 DB 조회만(웹검색은 evidence.web)
    if out["web_sources"]:
        evidence["web_sources"] = out["web_sources"]
    if out.get("web_evidence"):  # 외부 자료 탭(WebPanel) — 웹검색 결과는 회사 DB 조회(direct_tools)와 분리
        evidence["web"] = out["web_evidence"]
    # Owner 2026-11-30: 직접 경로에 규칙 엔진 후처리(답 고쳐 쓰기)는 두지 않는다. 지시서 §6(2026-12-16): 회사 DB 주장(기록 번호·건수·
    # 완료 주장)만 실제 도구 결과와 대조해 기록·표시한다(fact_check — 근거 없는 번호는 모델에게 한 번 되돌려 확인). 권한은 도구 실행 시 서버 강제.
    if out.get("model_error"):   # 도구를 빼고 다시 보내 답은 나갔지만 AI 서버가 요청을 거부(400)했던 이유(HT-602)
        run.plan = {**(run.plan or {}), "model_error": out["model_error"]}
    run.model_id = out["model_id"]
    run.verification = out.get("verification") or {"status": "NOT_RUN", "mode": "DIRECT_AGENT_FACTCHECK"}
    run.retrieval = {"direct_agent": {"usage": out["usage"], "transport": out["transport"], "tools": [t["tool"] for t in tools_used]},
                     "inbox": [{"inbox_id": i} for i in out.get("inbox") or []]}  # 공용 메모리 전달 완료 처리(_finish)
    cbr_tools.remember_cases(sess, run.run_id, [{"tool": t["tool"], "result": t["result"]} for t in tools_used])
    direct_agent.remember_customers(db, sess, out["trace"])  # S-014: 확인한 거래처 ID 를 다음 대화로 이어 줌
    from . import task_status
    ts = task_status.classify(out["trace"], out["answer"], text)   # A18 §2.7 업무 완료 상태(실행 도구 기록 기준, REC-02)
    h01.put_task(sess, {**task, "intent": "DIRECT", "status": (ts or {}).get("state") or "COMPLETED", "task_status": ts})
    run.retrieval["task_status"] = ts
    blocks = {"provider": run.provider, "is_demo": out["is_demo"], "model_id": out["model_id"], "evidence": evidence,
              "verification": run.verification, "trace_id": run.trace_id, "execution_route": "DIRECT_AGENT",
              "agent_usage": out["usage"], "web_available": out["web_available"], "web_search": out.get("web"), "task": (run.plan or {}).get("task"),
              **({"answer_rules": out["answer_rules"]} if out.get("answer_rules") else {}),   # 어떤 답변 규칙이 붙은 답인지(효과 측정)
              **({"task_status": ts} if ts else {})}
    # AI 가 만든 초안·등록 제안은 채팅 카드로 직원이 확정(원본 trace 의 전체 결과 사용)
    ok = [t for t in out["trace"] if (t.get("result") or {}).get("status") == "OK"]
    mc = [x["request_id"] for t in ok if t["tool"] == "draft_master_change" for x in t["result"].get("records") or [] if x.get("request_id")]
    mc += [x["request_id"] for t in ok if t["tool"] == "submit_master_change" for x in t["result"].get("records") or [] if x.get("setup_activity_id")]   # 함께 저장된 세팅 활동을 카드에서 확인
    if mc:
        blocks["master_change_ids"] = list(dict.fromkeys(mc))
    acts = [x["activity_id"] for t in ok if t["tool"] == "record_activity" for x in t["result"].get("records") or []]
    if acts:
        blocks["activity_ids"] = acts
    failed = direct_agent.save_failures(out["trace"])
    if failed:   # AI 가 뭐라고 답했든 저장되지 않은 것은 화면에 사실대로 보인다(Owner 2026-12-30)
        blocks["save_failures"] = failed
    rg = [x for t in ok if t["tool"] == "propose_record_registration" for x in t["result"].get("records") or []]
    if rg:
        blocks["registration_proposals"] = [{k: x.get(k) for k in ("candidate_id", "record_type", "status", "eligible", "reason", "document_id")} for x in rg]
    charts = [c for t in ok if t["tool"] == "search_comparisons" for c in (t["result"].get("charts") or [])]
    if charts:   # Owner 2026-12-14: 비교검사 상관성 그래프(채팅 화면이 그림, 거래처 범위는 도구가 이미 확인)
        blocks["comparison_charts"] = charts[:30]
    dcharts = [t["result"]["chart"] for t in ok if t["tool"] == "make_chart" and t["result"].get("chart")]
    if dcharts:   # 지시서 §20: 서버가 DB 로 계산한 업무 그래프(화면 코드가 그림)
        blocks["charts"] = dcharts[:6]
    imgs = [x for t in ok if t["tool"] == "generate_image" for x in t["result"].get("records") or []]
    if imgs:      # 지시서 §19: 실제로 받은 이미지만(가짜 없음)
        blocks["generated_images"] = imgs
    pages = [x for t in ok if t["tool"] == "show_source_pages" for x in t["result"].get("records") or []]
    if pages:     # Owner 2026-12-22: 원본 쪽·엑셀 시트 이미지 그대로(열람 권한은 이미지 주소에서 다시 확인)
        blocks["source_pages"] = list({x["url"]: x for x in pages}.values())[:10]
    files = [x for t in ok if t["tool"] == "make_document" for x in t["result"].get("records") or []]
    if files:     # 지시서 §21: 생성 파일(내려받기) — 회사 DB 등록 아님
        blocks["generated_files"] = files
    pend = [x for t in out["trace"] if t["tool"] == "apply_schedule" and (t.get("result") or {}).get("status") == "AWAITING_CONFIRMATION"
            for x in t["result"].get("records") or []]
    if pend:
        blocks["calendar_proposal"] = {"proposal_id": pend[-1]["proposal_id"]}
    if any(t["tool"] == "apply_schedule" and (t["result"] or {}).get("status") == "OK" for t in tools_used):
        receipts = [r for t in tools_used if t["tool"] == "apply_schedule" for r in (t["result"] or {}).get("records") or []]
        blocks["calendar_changes"] = receipts
    if out["usage"].get("truncated"):
        blocks["truncated"] = True   # 출력 한도 도달 — 화면 '이어서 쓰기'
    if cancelled:
        blocks["cancelled"] = True
    _assistant(db, run, sess, out["answer"], blocks, status="PARTIAL" if cancelled else "COMPLETE")
    _finish(db, run, sess, findings, t0, status="CANCELLED" if cancelled else "COMPLETED")
    return None


DIRECT_FAILURE_TEXT = {
    "AGENT_TIMEOUT": "AI 응답 시간이 초과되었습니다",
    "AGENT_MAX_ROUNDS": "AI가 조회를 너무 많이 반복해 중단했습니다",
    "AGENT_EMPTY_ANSWER": "AI가 빈 답을 돌려주었습니다",
    "AGENT_LEASE_LOST": "작업이 다른 처리기로 넘어가 중단했습니다",
    "AGENT_USER_REVOKED": "계정 권한이 바뀌어 중단했습니다",
    "GEMINI_KEY_MISSING": "AI 연결 설정(키)이 없습니다",
    "GEMINI_DAILY_CAP": "오늘 AI 사용 비용 상한(조직 하루 한도)에 도달했고 무료 전환용 키가 설정되지 않았습니다. 내일 0시에 다시 열립니다(관리자에게 알려 주세요)",
    "AI_NOT_CONNECTED": "사용할 수 있는 AI 모델이 연결되어 있지 않습니다(관리자 확인 필요)",
}


def _persisted_writes(db, trace) -> tuple[dict, list[str]]:
    """FX-02: 실패 직전까지 실행된 쓰기 도구 중 DB 에 실제로 남은 것만 카드·문장으로 돌려준다(롤백된 것은 제외)."""
    from ..models import CustomerNote, MasterChangeRequest, TeamEvent, WorkActivity
    blocks, said = {}, []
    ok = [t for t in trace or [] if (t.get("result") or {}).get("status") == "OK"]
    acts = [x["activity_id"] for t in ok if t["tool"] == "record_activity" for x in t["result"].get("records") or []
            if db.get(WorkActivity, uuid.UUID(x["activity_id"]))]
    if acts:
        blocks["activity_ids"] = acts
        said.append(f"업무 활동 초안 {len(acts)}건")
    rc = [x for t in ok if t["tool"] == "apply_schedule" for x in t["result"].get("records") or []
          if x.get("change_id") and x.get("event_id") and db.get(TeamEvent, uuid.UUID(x["event_id"]))]
    if rc:
        blocks["calendar_changes"] = rc
        said.append(f"캘린더 반영 {len(rc)}건")
    mcs = [x["request_id"] for t in ok if t["tool"] in ("draft_master_change", "submit_master_change") for x in t["result"].get("records") or []
           if x.get("request_id") and db.get(MasterChangeRequest, uuid.UUID(x["request_id"]))]
    if mcs:
        blocks["master_change_ids"] = list(dict.fromkeys(mcs))
        said.append(f"거래처·장비 등록/정정 {len(blocks['master_change_ids'])}건")
    notes = [x for t in ok if t["tool"] == "save_customer_note" for x in t["result"].get("records") or []
             if x.get("note_id") and db.get(CustomerNote, uuid.UUID(x["note_id"]))]
    if notes:
        said.append(f"거래처 메모 {len(notes)}건")
    if any(t["tool"] == "update_work_record" for t in ok):
        said.append("업무 기록(Staging) 반영")
    return blocks, said


def _direct_failure_reply(db, run, sess, code, findings, t0, trace=None):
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
    if code == "RUN_CANCELLED" or run.status == "CANCELLED":   # 지시서 §17.3 직원 생성 중단 — 실패가 아님, 이미 저장된 쓰기는 다시 하지 않음
        saved, said = _persisted_writes(db, trace)
        note = f"\n중단 전에 이미 저장된 작업: {', '.join(said)} — 다시 실행되지 않습니다." if said else ""
        _assistant(db, run, sess, f"[생성 중단] 요청하신 대로 답변 생성을 멈췄습니다.{note}",
                   {"provider": "system", "is_demo": False, "execution_route": "DIRECT_AGENT_CANCELLED", **saved,
                    **({"saved_before_cancel": said} if said else {})}, status="PARTIAL")
        _finish(db, run, sess, findings, t0, status="CANCELLED")
        return
    run.error_code = f"DIRECT_{code}"[:60]
    run.error = why
    run.verification = {"status": "NOT_VERIFIED", "task_status": "FAILED", "mode": "DIRECT_AGENT", "reason": run.error_code}
    findings.append(Finding("AI-01", "MAJOR", f"직접 대화 실패: {code}", target="direct_agent"))
    saved, said = _persisted_writes(db, trace)
    note = (f"\n단, 실패 전에 다음 작업은 이미 저장되었습니다: {', '.join(said)}. 아래 카드에서 확인하고, 같은 요청을 다시 보내지 마세요(중복 저장 위험)."
            if said else "")
    _assistant(db, run, sess, f"[AI 응답 실패] {why}. 회사 자료를 대신 정리한 답은 만들지 않았습니다. 잠시 후 다시 시도해 주세요. (사유 코드: {code}){note}",
               {"provider": "system", "is_demo": False, "execution_route": "DIRECT_AGENT_FAILED", "error_code": run.error_code,
                **saved, **({"saved_before_failure": said} if said else {})})
    _finish(db, run, sess, findings, t0, status="FAILED")


def _trim_result(res: dict) -> dict:
    """메시지에 남기는 도구 결과는 목록 앞부분만(권한 회수 시 재노출 차단 검사를 위해 customer_id 는 보존)."""
    res = dict(res or {})
    res.pop("chart", None)   # 그래프 데이터는 blocks.charts 에 한 번만 저장
    if res.get("status") in ("DENIED", "ERROR"):
        return {"status": res["status"], "error": res.get("error"), "records": []}  # 요청한 대상 ID 는 남기지 않음
    if isinstance(res.get("records"), list) and len(res["records"]) > 20:
        from .direct_agent import _customer_ids   # REC-03: 잘라도 전체 기록의 거래처 ID 는 남긴다(권한 회수 재노출 검사가 빠지지 않게)
        res["evidence_customer_ids"] = sorted(_customer_ids(res["records"], set()))
        res["records_total_in_answer"] = len(res["records"])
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
        _status(db, run, "RUNNING")
        allowed = allowed_customer_ids(db, user)
        findings: list[Finding] = []
        task = (run.plan or {}).get("task") or h01.new_task(run, umsg, text)
        run.plan = {**(run.plan or {}), "task": task}
        # 사용자가 화면의 '확정' 버튼으로 승인한 일정 변경(완료·휴가 일정)만 서버가 적용 — AI 대신 답을 만들지 않는다.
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
        # Owner 2026-11-30/12-01: 모든 대화는 AI 직접 에이전트. 규칙 엔진·planner 응답 경로 없음(R1에서 제거).
        if run.provider in ("test_gemini", "claude") and gateway.provider_for_user(run.provider, user) == run.provider:
            failed = _direct_agent(db, run, sess, user, umsg, text, task, allowed, findings, t0)
            if failed is not None:
                _direct_failure_reply(db, run, sess, failed[0], findings, t0, trace=failed[1])
            return
        _direct_failure_reply(db, run, sess, "AI_NOT_CONNECTED", findings, t0)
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
