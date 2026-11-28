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
from . import orchestrator, planner, tools, verifier, websearch, work_records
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


def _status(db: Session, run: AgentRun, st: str, **extra):
    run.status = st
    _event(db, run, "status", {"status": st, **extra})
    if st in TERMINAL or st == "WAITING_MANUAL":
        jobs.fault("before_final_commit")  # 최종 커밋 직전 프로세스 종료 모의 — 전부 롤백되어 재실행돼야 함
        jobs.complete_in_tx(db, "SUCCEEDED")  # 실행 결과와 같은 트랜잭션에서 업무 완료 표시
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
    m = Message(session_id=sess.session_id, seq=_next_seq(db, sess.session_id), role="assistant", content=text, content_blocks=blocks, run_id=run.run_id, status=status)
    db.add(m)
    db.flush()
    run.assistant_message_id = m.message_id
    return m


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
        settings = session_settings(sess)
        findings: list[Finding] = []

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
                    sess.context = {"customer_id": str(note.customer_id)}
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

        if sch.detect(text):
            from ..models import TeamEvent

            ev = db.scalar(select(TeamEvent).where(TeamEvent.org_id == user.org_id, TeamEvent.note.like(f"%[msg:{umsg.message_id}]%")))
            notes: list[str] = []
            if ev is None:  # 재시도 시 중복 생성 방지(메모 끝 메시지 표식)
                sp = planner.plan(db, user.org_id, allowed, text, sess.context, choice)
                cust = sp.get("customer") if sp["status"] not in ("DENIED", "AMBIGUOUS") else None
                if sp["status"] == "AMBIGUOUS":
                    notes.append("병원 이름이 여러 곳과 맞아 병원을 비워 두었습니다 — 대시보드에서 선택")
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
                   f" · 담당 {', '.join(names) if names else '미지정'}\n대시보드에서 팀 전체가 볼 수 있습니다. 날짜·담당자가 틀리면 대시보드에서 끌어다 옮기거나 수정하세요."
                   + ("".join(f"\n· {n}" for n in notes)) + ("" if ev.start_date else "\n· 날짜를 문장에서 찾지 못해 '날짜 미정'에 넣었습니다 — 대시보드에서 날짜로 끌어다 놓으세요"))
            _assistant(db, run, sess, msg, {"provider": "system", "is_demo": False, "kind": "team_event", "event_id": str(ev.event_id)})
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
            _assistant(db, run, sess, f"거래처·장비 정보 {what} 요청 초안(MC-{req.request_code:06d})을 만들었습니다. 아래 카드에서 대상·항목·새 값을 확인하고 '요청 보내기'를 누르세요.\n"
                       "관리자가 승인해야 정본에 반영되며, 이전 값은 이력으로 보존됩니다. (규칙 기반 초안 — 문장에서 확정하지 못한 값은 비워 두었습니다)",
                       {"provider": "system", "is_demo": False, "kind": "master_change", "request_id": str(req.request_id)})
            run.finished_at = datetime.now(timezone.utc)
            _status(db, run, "COMPLETED")
            return

        # 계획: 병원/장비 식별 + 필수 조회
        p = planner.plan(db, user.org_id, allowed, text, sess.context, choice)
        run.plan = {**p, "choice": choice}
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
            _assistant(db, run, sess, p["question"], {"provider": "system", "is_demo": False, "needs_input": True, "options": p["options"]}, status="NEEDS_INPUT")
            run.finished_at = datetime.now(timezone.utc)
            _status(db, run, "NEEDS_INPUT")
            return
        if p.get("session_context"):
            sess.context = p["session_context"]
        _lm = planner.detect_models(text, [m for (m,) in db.execute(select(Device.model).where(Device.org_id == user.org_id).distinct())])[:5]
        if _lm:  # 후속 “전체 검색해줘”가 앞 문장의 모델을 이어받게
            sess.context = {**(sess.context or {}), "last_models": _lm}
        if pending_alias and choice and choice.get("customer_id") and p.get("customer"):
            from ..identify import learn_alias

            if learn_alias(db, user.org_id, uuid.UUID(p["customer"]["customer_id"]), pending_alias):
                audit(db, org_id=user.org_id, actor_id=user.user_id, action="customer_alias.learn", target_type="customer",
                      target_id=p["customer"]["customer_id"], detail={"alias": pending_alias})

        # 검색 (내부 DB / 외부 웹 / 복합 자동 선택)
        _status(db, run, "RETRIEVING")
        ctx = tools.ToolContext(db=db, user=user, allowed=allowed, trace_id=run.trace_id)
        evidence: dict = {"context": {}, "qc_history": [], "cal_history": []}
        from ..api.attachments import auto_retype_from_message, session_attachments_evidence

        if auto_retype_from_message(db, user, sess, text):  # 'CAL 결과야' 등 → 직전 첨부를 그 유형으로 자동 재처리
            run = db.get(AgentRun, run.run_id)
        atts = session_attachments_evidence(db, sess.session_id)
        if atts:  # 이 세션 첨부(사진·파일)의 OCR·추출 결과 → AI 가 '못 읽는다' 하지 않고 읽힌 내용·누락·상태를 설명
            evidence["attachments"] = atts
        # 전체 거래처 대상 검색(대화의 현재 병원과 무관): “AU480 쓰는 다른 병원”, “전체 검색해줘”, “생화학 장비 있는 병원들”
        if CROSS_RE.search(text):
            from ..models import Device as _D

            org_models = [m for (m,) in db.execute(select(_D.model).where(_D.org_id == user.org_id).distinct())]
            ms = planner.detect_models(text, org_models)[:5] or list((sess.context or {}).get("last_models") or [])
            catm = re.search(r"(생화학|혈액학|혈액응고|면역|소변|요화학|전해질|혈액가스|당화혈색소|원심분리|형광면역|CRP|HbA1c)", text, re.I)
            if ms or catm:
                excl = uuid.UUID(p["customer"]["customer_id"]) if p.get("customer") and re.search(r"다른|말고|제외", text) else None
                evidence["org_device_search"] = tools.execute(ctx, "search_devices_org", {"models": ms, "category": None if ms else catm.group(1),
                                                                                          "exclude_customer_id": str(excl) if excl else None})
        if p["status"] == "NO_CONTEXT" and re.search(r"몇|개수|갯수|수는|총|전체|현황|얼마나|등록|통계|몇\s*대|몇\s*곳", text):  # 거래처 언급 없는 현황 질문 → 권한 범위 전체 집계
            evidence["org_summary"] = tools.execute(ctx, "get_org_summary", {})
        if p.get("customer"):
            evidence["context"] = {"customer_name": p['customer']['name'] + (f" ({p['customer']['region']})" if p['customer']['region'] else ""), "customer_id": p["customer"]["customer_id"],
                                   "device_label": ", ".join(f"{d['model']} {d['serial_no']}" for d in p.get("devices", [])) or None,
                                   "context_reused": p.get("context_reused"), "device_question": p.get("device_question"), "device_options": p.get("device_options")}
        for r in p.get("retrievals", []):
            res = tools.execute(ctx, r["tool"], r["args"])
            res["reason"] = r["reason"]
            if r["tool"] == "get_qc_history":
                evidence["qc_history"].append(res)
            elif r["tool"] == "get_cal_history":
                evidence["cal_history"].append(res)
            else:
                evidence[r.get("as") or "service_history"] = res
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
                orchestrator.publish_session_context(db, oreq)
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
        evidence["search_mode"] = {"selected": mode, "setting": settings}
        db.commit()
        if _cancelled(db, run):
            return

        # 업무 기록 구조화 (Staging) 갱신
        dev = p["devices"][0] if len(p.get("devices") or []) == 1 else None
        models = planner.detect_models(text)
        if p.get("customer") and not dev:
            dev = _device_from_session(db, user.org_id, sess.session_id, p["customer"]["customer_id"])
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
        cm = ctxmgr.prepare(db, run=run, sess=sess, agent_id=agent.agent_id, allowed=allowed, provider=run.provider, system=SYSTEM_POLICY,
                            tools=tools.tool_schemas(), evidence=evidence, memories=memories, harness_version=run.policy_version,
                            force_compact=bool((sess.settings or {}).get("force_compact")))
        evidence["context"] = {**evidence.get("context", {}), "memory_selected": len(memories), "memory_excluded": mem_excluded}
        evidence["context_window"] = {"usage": cm["usage"], "compacted": cm["compacted"], "checkpoint_no": cm["checkpoint_no"],
                                      "handoff_status": cm["handoff_status"], "is_mock": cm["is_mock"], "model_key": cm["model_key"],
                                      "checkpoint_summary": (cm["checkpoint"] or {}).get("summary"), "over_limit": cm["over_limit"]}
        if cm["compacted"]:
            _event(db, run, "context", {"status": "COMPACTED", "checkpoint_no": cm["checkpoint_no"], "ratio": cm["usage"]["ratio"], "is_mock": cm["is_mock"]})
        if cm["over_limit"]:
            findings.append(Finding("CTX-02", "MAJOR", f"압축 후에도 컨텍스트 한도 초과({cm['usage']['total']}/{cm['usage']['window']}, MOCK 추정) — 근거 축약 필요", target="context"))
        if cm["handoff_status"] == "FAILED":
            findings.append(Finding("CTX-01", "MAJOR", "맥락 압축 인계 검증 실패 — 원문 대화로 계속, 관리자 검토", target="context"))
        db.commit()
        msgs = cm["messages"]
        if cm["checkpoint"]:
            msgs = [{"role": "user", "content": cm["checkpoint"]["summary"]}, {"role": "assistant", "content": "체크포인트를 확인했습니다."}] + msgs
        from . import live

        req = ModelRequest(system=SYSTEM_POLICY, messages=msgs, evidence=evidence, memories=memories,
                           tools=tools.tool_schemas(), trace_id=run.trace_id, policy_version=run.policy_version,
                           on_delta=lambda txt, _rid=run.run_id: live.set_text(_rid, txt))  # 생성 중 텍스트 → 화면 실시간 표시
        res = gateway.generate(gateway.provider_for_user(run.provider, user), req)  # 실행 시점 재확인(권한 회수 대비)
        run.model_id = res.model_id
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
            "search_mode": evidence.get("search_mode")}


def complete_with_text(db, run, sess, text, provider, is_demo, evidence, findings, rec, t0, manual=False):
    _status(db, run, "VERIFYING")
    v = verifier.verify(text, {k: v for k, v in evidence.items() if k != "web"} | {"web": evidence.get("web")},
                        conversational=str(provider or "").startswith("test_"))  # 외부 AI 대화형: 회사 사실 문장만 엄격 검증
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


def _finish(db, run, sess, findings, t0, status="COMPLETED"):
    for i in ((run.retrieval or {}).get("inbox") or []):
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
    _status(db, run, status)


def submit_manual_result(db: Session, run: AgentRun, text: str) -> None:
    if run.status != "WAITING_MANUAL":
        raise RunError("NOT_WAITING", f"수동 응답 대기 상태가 아닙니다 ({run.status})")
    sess = db.get(ChatSession, run.session_id)
    rec = work_records.current(db, sess.session_id)
    pending = [Finding(**f) for f in (run.verification or {}).get("pending_findings", [])]
    complete_with_text(db, run, sess, "[수동 Claude 응답 — 본인 공식 세션에서 가져옴, 서버 미호출]\n" + text.strip(), "manual", False, run.retrieval or {}, pending, rec, None, manual=True)


def cancel(db: Session, run: AgentRun) -> None:
    if run.status in TERMINAL:
        raise RunError("ALREADY_FINISHED", f"이미 종료된 실행입니다 ({run.status})")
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
