"""Hermes Agent 중앙 오케스트레이터 연결 계층 (HM-P3~5, PROPOSED — 기본 꺼짐).

Hermes 는 별도 서비스(내부망)로 돌고, 이 모듈은 기존 사이트 쪽의 '문지기'다.
- 기존 사이트 → Hermes: 관리자 지시만 전달(HERMES_ENABLED + 비상 중지 해제 + 회로 차단기 닫힘일 때). 시간 제한·민감정보 가림.
- Hermes → 기존 사이트: MCP(JSON-RPC over HTTP, 고정 Bearer 토큰)로 '읽기 전용 점검 도구'와 '승인 대기 제안'만 연다.
  임의 SQL·업무 데이터 쓰기·배포·권한 변경 도구는 없다. 제안은 work_jobs(kind=HERMES_TASK, AWAITING_APPROVAL)에 기록되고
  작업 큐가 집어 가지 않는다(claim 은 QUEUED/RUNNING 만). 승인·거절·중지는 관리자만.
- 상태(비상 중지)는 audit_logs 의 마지막 hermes.kill / hermes.resume 으로 영속(재시작 후 유지, 새 테이블 없음).
Hermes 장애는 기존 사이트 기능에 영향을 주지 않는다(호출부만 실패, 회로 차단).
"""
import hashlib
import re
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .audit import audit
from .config import get_settings
from .models import AuditLog, Document, OrchestratorRequest, RecordCandidate, User, WorkJob

TASK_KIND = "HERMES_TASK"
RISKS = ("LOW", "MEDIUM", "HIGH")
# Human Gate 대상(사이트 정책): 제안은 가능하지만 실행은 항상 관리자 승인 후 기존 결정론 코드가 수행.
GATED_ACTIONS = ("DB_CHANGE", "MANUAL_CHANGE", "REPROCESS", "BULK_LOAD", "DEPLOY", "PERMISSION_CHANGE", "EXTERNAL_CONNECT",
                 "COST", "SENSITIVE_EXPORT", "NEW_AUTOMATION", "NEW_TOOL", "SKILL_CHANGE", "REPORT", "INVESTIGATE", "OTHER")


class HermesUnavailable(RuntimeError):
    def __init__(self, code: str, msg: str):
        super().__init__(msg)
        self.code = code


# ------------------------------------------------------------------ 회로 차단기(프로세스 단위)
class Breaker:
    def __init__(self, threshold=3, cooldown=60.0):
        self.threshold, self.cooldown, self.fails, self.opened_at = threshold, cooldown, 0, None
        self.lock = threading.Lock()

    def allow(self) -> bool:
        with self.lock:
            if self.opened_at is None:
                return True
            if time.monotonic() - self.opened_at >= self.cooldown:
                self.opened_at, self.fails = None, self.threshold - 1   # half-open: 한 번 더 실패하면 다시 열림
                return True
            return False

    def ok(self):
        with self.lock:
            self.fails, self.opened_at = 0, None

    def fail(self):
        with self.lock:
            self.fails += 1
            if self.fails >= self.threshold:
                self.opened_at = time.monotonic()

    def state(self) -> str:
        return "OPEN" if self.opened_at is not None and time.monotonic() - self.opened_at < self.cooldown else "CLOSED"


BREAKER = Breaker()


# ------------------------------------------------------------------ 비상 중지
def killed(db: Session, org_id) -> bool:
    last = db.scalar(select(AuditLog.action).where(AuditLog.org_id == org_id, AuditLog.action.in_(("hermes.kill", "hermes.resume")))
                     .order_by(AuditLog.created_at.desc()).limit(1))
    return last == "hermes.kill"


def set_killed(db: Session, user: User, on: bool, reason: str | None) -> None:
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="hermes.kill" if on else "hermes.resume", detail={"reason": reason})


# ------------------------------------------------------------------ 외부 모델 전송 전 민감정보 가림
_PATTERNS = [
    (re.compile(r"\b\d{6}\s*-\s*[1-4]\d{6}\b"), "[주민번호]"),
    (re.compile(r"\b01[016-9]\s*-?\s*\d{3,4}\s*-?\s*\d{4}\b"), "[전화번호]"),
    (re.compile(r"\b0\d{1,2}\s*-\s*\d{3,4}\s*-\s*\d{4}\b"), "[전화번호]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[이메일]"),
    (re.compile(r"(?i)\b(sk-[a-z0-9-]{10,}|AIza[0-9A-Za-z_-]{20,}|ghp_[0-9A-Za-z]{20,})\b"), "[비밀값]"),
]


def redact(text: str) -> tuple[str, int]:
    n = 0
    for p, rep in _PATTERNS:
        text, k = p.subn(rep, text)
        n += k
    return text, n


# ------------------------------------------------------------------ Hermes 호출
def _cfg():
    s = get_settings()
    return s.hermes_enabled, (s.hermes_base_url or "").rstrip("/"), s.hermes_api_key, s.hermes_timeout_seconds


def gate(db: Session, org_id) -> None:
    enabled, base, key, _ = _cfg()
    if not enabled or not base or not key:
        raise HermesUnavailable("DISABLED", "Hermes 연결이 꺼져 있습니다(HERMES_ENABLED·주소·키 미설정)")
    if killed(db, org_id):
        raise HermesUnavailable("KILLED", "관리자가 Hermes 를 비상 중지했습니다")
    if not BREAKER.allow():
        raise HermesUnavailable("CIRCUIT_OPEN", "Hermes 응답 실패가 반복돼 잠시 차단 중입니다")


def health() -> dict:
    enabled, base, key, t = _cfg()
    if not enabled or not base:
        return {"reachable": False, "reason": "DISABLED"}
    try:
        r = httpx.get(base + "/health", timeout=min(t, 5))
        return {"reachable": r.status_code == 200, "detail": r.json() if r.status_code == 200 else r.status_code}
    except Exception as e:
        return {"reachable": False, "reason": type(e).__name__}


INSTRUCT_KIND = "HERMES_INSTRUCT"


AUTO_LABEL = "🤖 자동 점검"
AUTO_PROMPT = """[자동 점검 — Owner 가 사전 승인한 자율 처리(Owner 2026-12-14: "헤르메스가 지시 없이도 자료를 스스로 판단 검증해 db에 넣도록")]
지금은 Owner 지시가 아니라 서버가 주기적으로 시작한 점검이다. owner_action 도구를 그대로 쓸 수 있다. 순서:
1) review 묶음(review_queue_summary·blocked_codes)으로 대기 현황 확인.
2) 검증 통과(VERIFIED) 후보는 approve_verified 로 승인.
3) 보완 필요(NEEDS_INPUT) 후보: view_page 로 원본을 직접 보고, 원문으로 확실한 값(방문일 YYYY-MM-DD·병원명·거래처 연결)은 revise_candidate 로 고친 뒤
   서비스리포트는 force_approve_sr, 그 밖은 approve_candidates. 거래처 후보는 site_api GET /api/admin/sr/customer-suggestions 로 확인한다.
   원문으로 확실하지 않으면 추측하지 말고 show_to_owner 로 해당 원본 쪽을 한 건씩 띄워 무엇을 확인해 달라는지 묻는다(같은 건을 매번 다시 묻지 않는다).
4) 사후 검수(항상 필수 — 기획서 v2.4, Owner 2026-12-15): post_review 묶음 pending_post_reviews 로 대기 등록을 보고, 건마다
   read_registration_source(문서가 있으면 view_page 로 원본 쪽도)로 등록 대화·원본과 DB 값을 대조한 뒤 owner_action post_review 로 판정한다.
   문제 없으면 verdict OK. 원문과 다르거나 원문에 없는 값이면 verdict ISSUES + issues(필드·무엇이 다른지·원문 근거 제안) — 서버가 등록한
   담당 직원 에이전트 탭으로 확인 요청을 보내고 직원이 고친다. Hermes 는 승인하지 않고 리포트 값을 직접 고치지 않는다(§19-D15 미정).
   건별로 따로 작성 요청했는데 한 건으로 뭉친 리포트는 split_report 로 나눈다.
4-0) 배정 대기(담당자 없는 방문 일정)가 있으면 owner_action recommend_assignment {all_pending: true} 로 엔지니어 후보를 배정 담당 관리자에게 보낸다(배정은 하지 않음).
4-1) 직원에게 보낸 질문에 답이 왔으면(owner_action questions_asked) 그 답대로 처리한다(예: 병원 확인 → comparison_store 로 거래처 연결·확정). 답이 애매하면 다시 묻는다(ask_staff).
4-2) 학습·개선(지시서 §12~§16, learning 묶음): 작업 전 skills_list 의 활성 스킬 절차를 따른다. answer_feedback 의 새 피드백은 질문·답·도구 상태를
   보고 classify_feedback(원인·조치, 교정 답이 확실하면 register_regression=true)로 분류한다. 리포트 데이터 오류면 근거 확인 후 교정.
   'REACTION' 은 직원 대화에서 자동으로 찾은 불만이다 — 원인을 확인해 고치되, 보고·제안에 대화 내용이나 직원 이름을 쓰지 않는다. 도구 부족이
   반복되면(feedback_repeats·tool_gap_signals) propose_task(action_type NEW_TOOL, proposal{...})로 Owner 에게 제안한다(같은 제안 반복 금지).
   사후 검수를 통과한 리포트에서 다른 직원에게 도움이 될 경험은 case_knowledge(사실/직원 경험 가설 구분, 같은 모델·적용 조건)로 남기고,
   검수에서 배운 오류·품질 문제는 ops_memory_save 로 남긴다. 웹 자료는 기억·스킬·사례 지식에 넣지 않는다.
5) 하지 않는 것: DOC-0020·DOC-0021 비교검사(K1 — 다른 직원 검수 대기), 계정·권한·비밀번호, 삭제. 원문에 없는 값 만들기.
마지막에 한국어로 짧게: 승인 n건 · 정정 n건 · 사후 검수 n건(이상 n건, 확인 요청 보낸 직원) · 분리 n건 · 피드백 분류 n건 · 개선 제안 n건 · Owner 확인 요청 n건(무엇을) · 손대지 않은 것과 이유."""


DOC_PROMPT = """[자료 판독 — Owner 사전 승인 자율 처리(Owner 2026-12-14, K3 해제: "올리는 즉시 Hermes 가 자가 판단 후 구조화해 DB 저장")]
대상: DOC-{no:04d} · {filename} · {pages}쪽 · 자료 유형 {data_type} · 상태 {status} (document_id={document_id})
1) owner_action view_page 로 모든 쪽(최대 15쪽)을 직접 보고 무엇인지 판단한다. 손글씨도 읽는다. 원문에 없는 값은 만들지 않는다.
2) 판단에 따라 저장(여러 성격이 섞이면 나눠서 각각):
   - 서비스리포트·QC/Cal·상담 기록·매뉴얼/SOP → retype_document(data_type) — 서버가 그 유형 후보를 만들고 검증한다(이후 자동 점검에서 승인·정정).
   - 장비 비교검사 표(기준 vs 비교 장비, 검체별 값) → comparison_store(ref=기준/병원 원본 X, comp=비교 장비 Y, 항목·단위·측정일, approve=true).
     병원은 hospital 이름으로, 안 맞으면 site_api GET /api/lookup/customers?q=… 로 찾아 customer_id 로. 값은 원본과 한 번 더 대조한 뒤 저장한다.
   - 학술·원리·시약 비교 결론 등 지식 → save_knowledge(cards: 제목·내용·쪽) — 원문 근거 내용만, 나중에 직원 AI 가 찾아 쓸 수 있게 핵심 위주로.
3) 읽기 불확실한 값·병원 미확정 등은 show_to_owner 로 해당 쪽을 띄워 무엇을 확인해 달라는지 묻는다(추측 금지).
4) 마지막에 document_done(result: 무엇으로 저장했는지)을 남기고, 한국어로 짧게 보고: 판단한 유형 · 저장한 것(건수) · 확인 요청."""


def doc_label(d) -> str:
    return f"🤖 자료 판독 · DOC-{d.doc_no:04d} {d.filename}"[:200]


def enqueue_doc_triage(db: Session, doc, owner: User | None = None) -> str:
    """업로드 자료(주로 채팅 첨부)를 Hermes 가 바로 판독·구조화하도록 Owner 계정 자동 작업 접수(Owner 2026-12-14 '올리는 즉시 처리').
    같은 자료는 한 번만(진행 중·완료된 판독 작업이 있으면 건너뜀, 실패한 것은 다시)."""
    from sqlalchemy import func
    s = get_settings()
    if not (s.hermes_autonomous_enabled and s.hermes_read_enabled and s.hermes_enabled and (s.hermes_owner_email or "").strip()):
        return "disabled"
    owner = owner or db.scalar(select(User).where(User.email == s.hermes_owner_email.strip().lower(), User.role == "ADMIN", User.active.is_(True)))
    if not owner or owner.org_id != doc.org_id:
        return "no_owner"
    if killed(db, owner.org_id):
        return "killed"
    done = db.scalar(select(func.count()).select_from(WorkJob).where(
        WorkJob.org_id == owner.org_id, WorkJob.kind == INSTRUCT_KIND, WorkJob.checkpoint["document_id"].astext == str(doc.document_id),
        WorkJob.status.in_(("QUEUED", "RUNNING", "SUCCEEDED"))))
    if done:
        return "already"
    prompt = DOC_PROMPT.format(no=doc.doc_no, filename=doc.filename, pages=doc.page_count or "?", data_type=doc.data_type, status=doc.status,
                               document_id=doc.document_id)
    j = enqueue_instruct(db, owner, prompt, [], auto=True)
    j.checkpoint = {**(j.checkpoint or {}), "question": doc_label(doc), "document_id": str(doc.document_id)}
    audit(db, org_id=owner.org_id, actor_id=owner.user_id, action="hermes.doc_triage", target_type="document", target_id=doc.document_id)
    return "enqueued"


def pending_docs(db: Session, org_id, limit: int = 3) -> list:
    """판독만 끝나고(OCR_DONE) 아직 Hermes 가 구조화하지 않은 채팅 첨부(판독 작업이 성공·진행 중이거나 처리 기록이 있으면 제외)."""
    from sqlalchemy import String, cast, exists
    doc_id = cast(Document.document_id, String)
    jobs = select(WorkJob.job_id).where(WorkJob.org_id == org_id, WorkJob.kind == INSTRUCT_KIND, WorkJob.checkpoint["document_id"].astext == doc_id,
                                        WorkJob.status.in_(("QUEUED", "RUNNING", "SUCCEEDED")))
    marked = select(AuditLog.target_id).where(AuditLog.action == "hermes.doc_structured", AuditLog.target_id == doc_id)
    return list(db.scalars(select(Document).where(Document.org_id == org_id, Document.data_type == "CHAT_FILE", Document.status == "OCR_DONE",
                                                  ~exists(jobs), ~exists(marked)).order_by(Document.created_at).limit(limit)))


def enqueue_instruct(db: Session, user: User, text: str, history: list[dict] | None = None, images: list[str] | None = None,
                     auto: bool = False):
    """Owner 1:1 지시를 서버 작업으로(Owner 2026-12-09): 화면 연결이 끊기거나(30초 프록시·배포 재시작) 브라우저를 닫아도 처리·보관된다.
    저장은 가린 문장만(전화·주민번호·이메일·키 형태 가림 후). 응답은 작업 checkpoint 에 남아 다른 기기에서도 대화를 이어 볼 수 있다."""
    import uuid as _uuid
    from . import jobs
    gate(db, user.org_id)
    clean, masked = redact(text)
    hist = []
    for m in (history or [])[-20:]:
        if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str):
            hist.append({"role": m["role"], "content": redact(m["content"][:8000])[0]})
    j = jobs.enqueue(db, org_id=user.org_id, kind=INSTRUCT_KIND, ref_id=user.user_id, key=f"hermes-instruct:{_uuid.uuid4().hex}", user_id=user.user_id,
                     max_attempts=2, timeout_seconds=900)
    j.checkpoint = {**(j.checkpoint or {}), "question": AUTO_LABEL if auto else clean, "history": hist, "masked": masked,
                    "images": list(images or [])[:4], **({"auto": True, "prompt": clean} if auto else {})}
    return j


def maybe_auto(db: Session) -> str:
    """서버 주기 점검(작업 루프 30초마다 호출): 대기 자료나 직접 등록이 바뀌었고 간격이 지났으면 Hermes 자동 점검 1건 접수.
    돌려주는 값은 사유(시험·운영 확인용). 비상 중지·꺼짐·Owner 미설정·처리 중 지시 있음이면 건너뜀."""
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import func, text as _t
    s = get_settings()
    if not (s.hermes_autonomous_enabled and s.hermes_enabled and (s.hermes_owner_email or "").strip()):
        return "disabled"
    owner = db.scalar(select(User).where(User.email == s.hermes_owner_email.strip().lower(), User.role == "ADMIN", User.active.is_(True)))
    if not owner:
        return "no_owner"
    if killed(db, owner.org_id):
        return "killed"
    busy = db.scalar(select(func.count()).select_from(WorkJob).where(WorkJob.org_id == owner.org_id, WorkJob.kind == INSTRUCT_KIND,
                                                                     WorkJob.status.in_(("QUEUED", "RUNNING"))))
    docs = pending_docs(db, owner.org_id) if s.hermes_read_enabled else []
    if docs:   # 판독만 끝난 채팅 첨부가 있으면 자료 판독부터(올릴 때 놓친 것·이전 자료 포함)
        for d in docs:
            enqueue_doc_triage(db, d, owner)
        db.commit()
        return "doc_triage"
    if busy:
        return "busy"
    row = db.execute(_t("""SELECT (SELECT count(*) FROM record_candidates c WHERE c.org_id = :o AND c.status IN ('VERIFIED','NEEDS_INPUT')
                              AND NOT EXISTS (SELECT 1 FROM record_candidates n WHERE n.lineage_id = c.lineage_id AND n.version > c.version)),
                             (SELECT coalesce(max(registered_at)::text, '') FROM record_registrations WHERE org_id = :o),
                             (SELECT coalesce(max(created_at)::text, '') FROM record_candidates WHERE org_id = :o),
                             (SELECT coalesce(max(completed_at)::text, '') FROM practical_tasks WHERE org_id = :o AND kind = 'QUESTION'
                                AND created_by = :u),
                             (SELECT count(*) FROM record_registrations WHERE org_id = :o AND review_status = 'PENDING_AI'),
                             (SELECT count(*) FROM failure_items f JOIN validation_cases v ON v.case_id = f.case_id
                                WHERE v.org_id = :o AND f.category = 'FB' AND f.status = 'OPEN')"""),
                     {"o": owner.org_id, "u": owner.user_id}).first()
    pending, last_reg, last_cand, last_ans, to_review, feedback = int(row[0]), row[1], row[2], row[3], int(row[4]), int(row[5])
    from . import assignment
    to_assign = len(assignment.pending(db, owner.org_id))   # v2.4 배정 추천 대기
    fp = f"{pending}|{last_reg}|{last_cand}|{last_ans}|{to_review}|{to_assign}|{feedback}"   # 사후 검수·배정·답변 피드백 대기(§16)가 줄면 다음 묶음 계속
    last = db.scalar(select(WorkJob).where(WorkJob.org_id == owner.org_id, WorkJob.kind == INSTRUCT_KIND,
                                           WorkJob.checkpoint["auto"].astext == "true").order_by(WorkJob.created_at.desc()).limit(1))
    last_ok = bool(last and last.status == "SUCCEEDED" and not (last.checkpoint or {}).get("error"))
    if last and last_ok and (last.checkpoint or {}).get("fingerprint") == fp:
        # 지시서 §4: 점검이 '성공'으로 끝났어도 사후 검수·배정 대기가 남아 있으면 간격의 2배가 지나면 다시 처리(놓친 건 재처리)
        if not (to_review or to_assign or feedback) or (last.created_at and datetime.now(timezone.utc) - last.created_at
                                            < timedelta(minutes=2 * max(5, s.hermes_auto_interval_minutes))):
            return "unchanged"   # 실패한 점검(배포 중 재시작 등)은 간격이 지나면 다시 시도
    if last and last.created_at and datetime.now(timezone.utc) - last.created_at < timedelta(minutes=max(5, s.hermes_auto_interval_minutes)):
        return "too_soon"
    parts = ((last.checkpoint or {}).get("fingerprint") or "").split("|") if last else []
    prev_reg = parts[1] if len(parts) > 1 else None
    prev_ans = parts[3] if len(parts) > 3 else None
    if pending == 0 and to_review == 0 and to_assign == 0 and feedback == 0 and (not last_reg or last_reg == prev_reg) and (not last_ans or last_ans == prev_ans):   # 대기·검수·피드백·새 등록·새 답 모두 없음
        return "nothing"
    j = enqueue_instruct(db, owner, AUTO_PROMPT, [], auto=True)
    j.checkpoint = {**(j.checkpoint or {}), "fingerprint": fp}
    audit(db, org_id=owner.org_id, actor_id=owner.user_id, action="hermes.auto_check", detail={"pending": pending, "post_review": to_review, "assign": to_assign,
                                                                                             "feedback": feedback})
    db.commit()
    return "enqueued"


def execute_instruct(db: Session, j) -> None:
    from . import jobs
    ck = j.checkpoint or {}
    user = db.get(User, j.user_id)
    try:
        res = instruct(db, user, ck.get("prompt") or ck.get("question") or "", ck.get("history") or [], images=ck.get("images") or [])
    except HermesUnavailable as e:
        if e.code in ("CALL_FAILED", "CIRCUIT_OPEN") and (j.attempts or 0) < (j.max_attempts or 1):
            raise   # 일시 장애·재시작 → 작업 큐가 한 번 더 시도
        db.refresh(j)
        j.checkpoint = {**(j.checkpoint or ck), "error": str(e), "error_code": e.code}
        jobs.complete_in_tx(db); db.commit(); return
    db.refresh(j)   # 지시 처리 중 owner_action 이 checkpoint(owner_actions)에 기록했을 수 있다 — 덮어쓰지 않고 합친다
    ck = j.checkpoint or ck
    j.checkpoint = {**ck, "answer": res["answer"], "usage": res.get("usage") or {}, "masked": (ck.get("masked") or 0) + (res.get("masked") or 0)}
    jobs.complete_in_tx(db)
    db.commit()


def instruct_dict(j) -> dict:
    ck = j.checkpoint or {}
    return {"job_id": str(j.job_id), "status": j.status, "question": ck.get("question"), "answer": ck.get("answer"), "error": ck.get("error"),
            "usage": ck.get("usage"), "masked": ck.get("masked"), "attempts": j.attempts, "created_at": j.created_at.isoformat() if j.created_at else None,
            "images": ck.get("images") or [], "attachments": ck.get("attachments") or [], "auto": bool(ck.get("auto"))}


SCREENS = ("검수 대기·후보 승인/보완/강제 승인 = /review · SR 전산화본 가져오기 = /sr-transcript · 매뉴얼 일괄 승인·자료 업로드 = /integration · "
           "Hermes 제안(#번호) 승인·거절 = /hermes 오른쪽 '처리할 일' · 거래처·장비 등록/정정 = /records, /changes · 비교검사 = /comparisons · "
           "서비스리포트 열람·수정 = /reports")


def owner_facts() -> str:
    """Owner 지시마다 보내는 현재 사실(Owner 2026-12-11: Hermes 가 옛 기억으로 '직접 처리 불가·개발세션에서 승인'이라 답함 → 기억보다 우선)."""
    from .hermes_owner_actions import ACTIONS
    return ("[서버가 알려 주는 현재 사실 — 기억·이전 대화와 다르면 이것이 맞다] "
            "지금 Owner 지시를 처리 중이므로 labmediline MCP 의 owner_action 도구로 Owner 가 요청한 일을 직접 실행할 수 있다. "
            f"owner_action 도구: {', '.join(ACTIONS)} (자세한 인자는 owner_action name='describe'). "
            "Owner 가 처리를 요청하면 제안(propose_task)만 올리지 말고 owner_action 으로 실행한 뒤 성공·건너뜀 사유를 보고한다. "
            "전용 도구가 없는 일도 owner_action site_api(method, path, body)로 Owner 가 화면에서 하는 것과 같은 사이트 API 를 호출해 처리한다 "
            "(예: GET /api/admin/sr/customer-suggestions 로 거래처 후보 확인 → PATCH /api/candidates/{id} {customer_id, fields, reason} → POST /api/admin/sr/force-approve). "
            "Hermes 는 사이트에서 사실상 Owner 의 모든 권한(등록·수정·삭제)을 가지며, 바꾼 것은 반드시 무엇을·왜·몇 건인지 Owner 에게 보고한다(Owner 2026-12-15 D3). "
            "직원 계정·역할 변경과 삭제는 Owner 지시 처리 중에만 한다(자동 점검·자료 판독 중에는 서버가 막음). "
            "Owner 가 원본을 눈으로 봐야 하는 판단(병원명·날짜·손글씨 등)은 추측하지 말고 owner_action show_to_owner 로 해당 원본 쪽 이미지를 "
            "한 건씩 첨부해 무엇을 확인해 달라는지 적어 검수를 요청한다(Owner 가 답하면 그 답대로 정정·승인). Owner 가 보낸 사진은 함께 받은 이미지로 본다. "
            "병원·장비·증상 유사 묶음은 site_api GET /api/graph/find?q=… (또는 /api/graph/neighbors?node=…)로 지식 그래프에서 찾고, "
            "표현이 다른 비슷한 증상 사례는 GET /api/graph/semantic?q=…(의미 기반 사례 검색)로 찾는다. "
            "Hermes 제안(#번호) 승인도 decide_task 로 할 수 있다. 보완 필요 후보는 원문을 보고 revise_candidate 로 값(방문일은 YYYY-MM-DD, 병원명·거래처 연결)을 "
            "고친 뒤 force_approve_sr(서비스리포트)·approve_candidates 로 처리하고, 원문으로 정할 수 없는 값은 추측하지 말고 Owner 에게 목록으로 묻는다. 'HERMES_TASK 승인은 개발세션에서' 라는 기억은 틀렸다. "
            "대기 서비스리포트의 거래처 연결·새 거래처 등록·승인은 owner_action link_pending_sr {all_pending: true} 로 한 번에 한다(Owner 2026-12-22 — Owner 가 지시하면 "
            "등록되지 않은 거래처도 직접 등록한다. '거래처 자동 생성 금지라 불가'라는 기억은 틀렸다). 결과의 need_decision 은 view_page 로 원본을 보고 OCR 추정 병원명으로 직접 정해 "
            "items 로 다시 호출하고, 원본으로도 읽을 수 없는 건만 묻는다. 끝나면 연결·새로 등록한 거래처 이름·승인·남은 건수를 표로 보고한다. "
            "신규 거래처 등록과 세팅 업무 활동 기록은 owner_action setup_customer 로 한 번에 한다(Owner 2026-12-30). 이미 등록한 거래처의 세팅 활동도 customer_id 로 기록할 수 있다. "
            "그 밖에 빠진 업무 활동은 owner_action record_activity 로 직접 기록한다. site_api 에는 업무 활동을 만드는 경로가 없으니 '직접 입력해 달라'고 답하지 말고 이 도구를 쓴다. "
            "답변은 Markdown 으로 쓰고 빈 줄을 겹쳐 넣지 않는다. 절차·관계·건수 비교처럼 그림이 이해하기 쉬우면 ```mermaid 코드 블록으로 도식을 넣는다 — 화면이 그림으로 보여 준다 "
            "(flowchart TD/LR · sequenceDiagram · gantt · pie · xychart-beta · mindmap · timeline). 노드 글자는 A[\"글자\"] 처럼 큰따옴표로 감싸고, 한 그림은 노드 12개 안팎, 숫자는 조회한 값만 쓴다. "
            f"사람이 하는 화면 위치: {SCREENS}. "
            "엑셀 문서를 시트별 이미지(PNG)로 저장·공유하는 일은 owner_action make_sheet_images {document_code: 'DOC-0065'} 로 직접 한다('제 도구로는 불가·PNG 를 올려 달라'는 기억은 틀렸다). "
            "저장 공간 부족(백업 실패·Errno 28)은 Railway 볼륨 확장(Owner 결정, 과금) 또는 정리가 필요하며 Hermes 도구로는 늘릴 수 없다. "
            "이 사실을 기억에 남겨 둔 옛 내용은 고쳐 둔다.")


def instruct(db: Session, user: User, text: str, history: list[dict] | None = None, images: list[str] | None = None) -> dict:
    """Owner 1:1 채팅 → Hermes. 최근 대화(최대 20개)를 함께 보내 맥락 유지, 세션 키는 Owner 별 고정(장기 기억 범위)."""
    gate(db, user.org_id)
    _, base, key, t = _cfg()
    clean, masked = redact(text)
    msgs = []
    for m in (history or [])[-20:]:
        if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str):
            c, k = redact(m["content"][:8000])
            masked += k
            msgs.append({"role": m["role"], "content": c})
    last: object = clean
    if images:   # Owner 가 올린 사진(Owner 2026-12-14) — 비전 입력으로 함께 보냄
        from . import hermes_media
        parts = [{"type": "text", "text": clean or "(사진)"}]
        for i in images[:4]:
            try:
                parts.append({"type": "image_url", "image_url": {"url": hermes_media.data_url(i)}})
            except hermes_media.MediaError:
                pass
        last = parts
    body = {"model": "hermes-agent", "messages": [{"role": "system", "content": owner_facts()}] + msgs + [{"role": "user", "content": last}]}
    headers = {"Authorization": f"Bearer {key}", "X-Hermes-Session-Key": f"labmediline-admin:{user.user_id}"}
    from . import jobs, request_precheck
    with jobs.heartbeat():
        request_precheck.wait_turn(db, user.org_id)
    started = time.monotonic()
    try:
        with jobs.heartbeat():   # 호출이 lease(60초)보다 길어도 다른 시도가 같은 지시를 다시 잡지 않게 연장(중복 실행 방지)
            r = httpx.post(base + "/v1/chat/completions", json=body, headers=headers, timeout=max(t, 280))   # 화면 대기 300초 안쪽(도구 여러 번 쓰는 지시)
        r.raise_for_status()
        data = r.json()
        BREAKER.ok()
    except Exception as e:
        BREAKER.fail()
        audit(db, org_id=user.org_id, actor_id=user.user_id, action="hermes.instruct", status="ERROR", detail={"error": type(e).__name__})
        raise HermesUnavailable("CALL_FAILED", f"Hermes 호출 실패: {type(e).__name__}")
    answer = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    usage = data.get("usage") or {}
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="hermes.instruct",
          detail={"chars": len(clean), "masked": masked, "ms": int((time.monotonic() - started) * 1000), "usage": usage})
    return {"answer": answer, "masked": masked, "usage": usage}


def _call(db: Session, org_id, actor_id, prompt: str, session_key: str, action: str, target_id=None, detail: dict | None = None,
          min_timeout: int = 0):
    """Hermes 1회 호출(OpenAI 호환). 실패는 HermesUnavailable(CALL_FAILED) — 회로 차단기·감사 기록 포함."""
    _, base, key, t = _cfg()
    t = max(t, min_timeout)   # 긴 변환 작업(비교검사 판독 등)은 기본 대기 시간보다 길게
    from . import jobs, request_precheck
    with jobs.heartbeat():
        request_precheck.wait_turn(db, org_id)
    started = time.monotonic()
    try:
        with jobs.heartbeat():   # 판독·검수 같은 긴 호출 동안 lease 연장(업무 밖 호출이면 무동작)
            r = httpx.post(base + "/v1/chat/completions", json={"model": "hermes-agent", "messages": [{"role": "user", "content": prompt}]},
                           headers={"Authorization": f"Bearer {key}", "X-Hermes-Session-Key": session_key}, timeout=t)
        r.raise_for_status()
        data = r.json()
        BREAKER.ok()
    except Exception as e:
        BREAKER.fail()
        audit(db, org_id=org_id, actor_id=actor_id, action=action, status="ERROR", detail={"error": type(e).__name__})
        raise HermesUnavailable("CALL_FAILED", f"Hermes 호출 실패: {type(e).__name__}")
    answer = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    audit(db, org_id=org_id, actor_id=actor_id, action=action, target_type="chat_session" if target_id else None, target_id=target_id,
          detail={**(detail or {}), "ms": int((time.monotonic() - started) * 1000), "usage": data.get("usage") or {}})
    return answer, data.get("usage") or {}


def delegate(db: Session, staff: User, question: str, session_id, material: bool = False) -> dict:
    """직원 → Hermes 위임(Owner 2026-12-07, OD-01 변경): 직원 AI 채팅이 기억·맥락을 못 찾을 때 Hermes 가 그 직원의 업무 대화를 찾아 답한다.
    세션 키는 직원별(Hermes 장기 기억 범위 분리). 개인 기억·인증정보는 다루지 않는다(OD-03). 동시 1(Hermes 설정)이라 대기할 수 있다."""
    if not get_settings().hermes_staff_delegation_enabled:
        raise HermesUnavailable("DELEGATION_DISABLED", "직원 → Hermes 위임이 꺼져 있습니다")
    gate(db, staff.org_id)
    _, base, key, t = _cfg()
    clean, masked = redact(question)
    prompt = (f"[직원 위임 요청] 직원 '{staff.name}'(user_id {staff.user_id})이 AI 업무 채팅에서 필요한 기억·맥락을 찾지 못했습니다. "
              f"요청 세션 {session_id}. labmediline 도구(load_tool_group 'chat_review' → list_work_chats(staff_user_id) · read_work_chat, "
              f"필요하면 'review'·'cbr' 묶음)로 이 직원의 업무 대화와 회사 DB 를 찾아 아래 질문에 답하세요. 답은 직원 채팅에 그대로 표시됩니다. "
              f"찾지 못하면 못 찾았다고 말하고 추측하지 마세요. 개인 메모·인증정보는 다루지 않습니다. "
              f"웹검색 결과는 직원이 승인해 사내 DB 로 저장한 것만 회사 자료로 취급합니다.\n\n질문: {clean}")
    from .harness.material_tools import DRAW_RULE
    if material:   # Owner 2026-12-22: Gemini 가 못 만드는 그림·자료를 Hermes 가 만들어 직원 채팅에 바로 표시
        prompt = (f"[직원 자료 제작 요청] 직원 '{staff.name}'이 AI 업무 채팅에서 요청한 자료를 만드세요. 답은 직원 채팅에 그대로 표시되므로 인사·과정 설명 없이 완성된 자료만 Markdown 으로 쓰세요. "
                  f"내용은 labmediline 도구(load_tool_group 'materials' → find_material_sources, 필요하면 'cbr')로 확인한 회사 자료와 아래 요청에 적힌 값만 쓰고, 없는 값은 만들지 말고 없다고 적으세요. "
                  f"원본 시트·매뉴얼 쪽을 보여 달라는 요청이면 결과의 image_markdown 을 그대로 넣으세요. {DRAW_RULE} 자료 끝에 근거(문서 번호·쪽)를 한 줄로 적으세요.\n\n요청: {clean}")
    else:
        prompt += "\n\n[표시 형식] Markdown. 원본 쪽 이미지가 도움이 되면 load_tool_group 'materials' 의 image_markdown 을 넣을 수 있습니다. " + DRAW_RULE
    answer, usage = _call(db, staff.org_id, staff.user_id, prompt, f"labmediline-staff:{staff.user_id}", "hermes.delegate", session_id,
                          {"chars": len(clean), "masked": masked})
    return {"answer": answer, "masked": masked}


# ------------------------------------------------------------------ 제안(승인 대기 작업)
def propose(db: Session, agent: User, *, title: str, description: str, action_type: str, risk: str, proposal: dict | None = None,
            stage: str | None = None) -> tuple[WorkJob, bool]:
    if action_type not in GATED_ACTIONS:
        action_type = "OTHER"
    risk = risk if risk in RISKS else "MEDIUM"
    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    key = "hermes-task:" + hashlib.sha256(f"{agent.org_id}|{action_type}|{title.strip()}|{day}".encode()).hexdigest()[:40]
    existing = db.scalar(select(WorkJob).where(WorkJob.idempotency_key == key))
    if existing:
        return existing, False                      # 같은 날 같은 제안 중복 방지(멱등)
    j = WorkJob(org_id=agent.org_id, kind=TASK_KIND, ref_id=uuid.uuid4(), idempotency_key=key, user_id=agent.user_id, status="AWAITING_APPROVAL",
                attempts=0, max_attempts=1, needs_admin=True,
                checkpoint={"title": title[:200], "description": description[:4000], "action_type": action_type, "risk": risk, "proposed_by": "hermes",
                            **({"proposal": _clean_proposal(proposal)} if proposal else {}),
                            "stage": stage if stage in ("DISCOVERED", "ANALYZED", "PROPOSED") else "PROPOSED"},
                history=[{"at": datetime.now(timezone.utc).isoformat(), "outcome": "PROPOSED", "by": "hermes"}])
    db.add(j)
    db.flush()
    audit(db, org_id=agent.org_id, actor_id=agent.user_id, action="hermes.propose", target_type="work_job", target_id=j.job_id,
          detail={"action_type": action_type, "risk": risk})
    return j, True


def _clean_proposal(p):
    from .hermes_learning import clean_proposal
    return clean_proposal(p)


def decide(db: Session, admin: User, job_id, decision: str, note: str | None) -> WorkJob:
    j = db.scalar(select(WorkJob).where(WorkJob.job_id == job_id, WorkJob.org_id == admin.org_id, WorkJob.kind == TASK_KIND).with_for_update())
    if not j:
        raise LookupError("NOT_FOUND")
    allowed = {"APPROVE": ("AWAITING_APPROVAL",), "REJECT": ("AWAITING_APPROVAL",), "STOP": ("AWAITING_APPROVAL", "APPROVED")}
    if decision not in allowed or j.status not in allowed[decision]:
        raise ValueError("INVALID_TRANSITION")
    j.status = {"APPROVE": "APPROVED", "REJECT": "REJECTED", "STOP": "CANCELLED"}[decision]
    j.needs_admin = False
    if decision in ("APPROVE", "REJECT"):   # 지시서 §14 단계 흐름과 맞춤(승인·반려)
        j.checkpoint = {**(j.checkpoint or {}), "stage": j.status}
    if decision != "APPROVE":
        j.finished_at = datetime.now(timezone.utc)
    j.history = (j.history or []) + [{"at": datetime.now(timezone.utc).isoformat(), "outcome": j.status, "by": str(admin.user_id), "note": note}]
    audit(db, org_id=admin.org_id, actor_id=admin.user_id, action=f"hermes.task.{decision.lower()}", target_type="work_job", target_id=j.job_id,
          detail={"note": note})
    return j


def task_dict(j: WorkJob) -> dict:
    c = j.checkpoint or {}
    return {"task_id": str(j.job_id), "no": j.job_no, "status": j.status, "title": c.get("title"), "description": c.get("description"),
            "action_type": c.get("action_type"), "risk": c.get("risk"), "history": j.history or [],
            "stage": c.get("stage"), "proposal": c.get("proposal"),
            "created_at": j.created_at.isoformat() if j.created_at else None}


# ------------------------------------------------------------------ 읽기 전용 점검 도구(MCP)
def system_status(db: Session, org_id) -> dict:
    jobs = db.execute(select(WorkJob.kind, WorkJob.status, func.count()).where(WorkJob.org_id == org_id).group_by(WorkJob.kind, WorkJob.status)).all()
    docs = db.execute(select(Document.status, func.count()).where(Document.org_id == org_id).group_by(Document.status)).all()
    cands = db.execute(select(RecordCandidate.record_type, RecordCandidate.status, func.count()).where(RecordCandidate.org_id == org_id)
                       .group_by(RecordCandidate.record_type, RecordCandidate.status)).all()
    orch = db.execute(select(OrchestratorRequest.status, func.count()).where(OrchestratorRequest.org_id == org_id).group_by(OrchestratorRequest.status)).all()
    return {"work_jobs": [{"kind": k, "status": s, "count": n} for k, s, n in jobs],
            "documents": {s: n for s, n in docs},
            "candidates": [{"record_type": t, "status": s, "count": n} for t, s, n in cands],
            "orchestrator_requests": {s: n for s, n in orch},
            "backup": _backup_summary(db)}  # 백업·복원 검증 구조화 요약만(P1-T7)


def failed_jobs(db: Session, org_id, limit: int = 20) -> list[dict]:
    since = datetime.now(timezone.utc) - timedelta(days=7)
    rows = db.scalars(select(WorkJob).where(WorkJob.org_id == org_id, WorkJob.status.in_(("FAILED", "DEAD", "QUARANTINED")),
                                            WorkJob.updated_at >= since).order_by(WorkJob.updated_at.desc()).limit(max(1, min(limit, 50))))
    return [{"job_no": j.job_no, "kind": j.kind, "status": j.status, "attempts": j.attempts,
             "error": (redact(j.last_error or "")[0])[:300], "updated_at": j.updated_at.isoformat()} for j in rows]


def failed_documents(db: Session, org_id, limit: int = 20) -> list[dict]:
    rows = db.scalars(select(Document).where(Document.org_id == org_id, Document.status == "FAILED").order_by(Document.updated_at.desc())
                      .limit(max(1, min(limit, 50))))
    return [{"doc_no": d.doc_no, "data_type": d.data_type, "attempts": d.attempts, "error": (redact(d.last_error or "")[0])[:300],
             "updated_at": d.updated_at.isoformat()} for d in rows]


def _owner_action_names() -> list[str]:
    """MCP 도구 정의의 허용 이름을 실제 도구 목록에서 만든다(Owner 2026-12-14: 새 도구가 enum 에 빠져 Hermes 쪽 검증에서 전부 거부됐던 문제)."""
    from .hermes_owner_actions import ACTIONS
    return ["describe", *ACTIONS]


def _read_groups() -> list[str]:
    from .hermes_tools import GROUPS
    return list(GROUPS)


MCP_TOOLS = {
    "get_system_status": ({"type": "object", "properties": {}, "additionalProperties": False},
                          "작업 큐·문서 처리·검수 후보·총괄 분석 요청의 상태별 건수(읽기 전용, 업무 내용 없음)"),
    "list_failed_jobs": ({"type": "object", "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 50}}, "additionalProperties": False},
                         "최근 7일 실패·격리된 작업(종류·시도·오류 요약). 읽기 전용"),
    "list_failed_documents": ({"type": "object", "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 50}}, "additionalProperties": False},
                              "처리 실패한 업로드 문서(유형·오류 요약). 읽기 전용"),
    "load_tool_group": ({"type": "object", "properties": {"group": {"type": "string", "enum": _read_groups()}},
                         "additionalProperties": False},
                        "작업별 읽기 도구 묶음 정의 불러오기(group 생략 = 묶음 목록). 필요한 묶음만 불러와 call_read_tool 로 실행"),
    "call_read_tool": ({"type": "object", "required": ["name"], "additionalProperties": False,
                        "properties": {"name": {"type": "string", "maxLength": 60}, "arguments": {"type": "object"}}},
                       "load_tool_group 으로 불러온 읽기 전용 도구 실행(검수·차단 코드·직접 등록·독립 검수·CBR·일일 보고). 쓰기 없음"),
    "call_change_tool": ({"type": "object", "required": ["name"], "additionalProperties": False,
                          "properties": {"name": {"type": "string", "enum": ["describe", "retry_failed_document", "add_customer_alias", "rollback_change"]},
                                         "arguments": {"type": "object"}}},
                         "제한된 데이터 정정(기본 꺼짐, OD-09 게이트). name=describe 로 도구·조건 확인. 변경마다 변경 ID·전후 값 감사, rollback_change 로 되돌림. 게이트가 닫혀 있으면 propose_task 사용"),
    "owner_action": ({"type": "object", "required": ["name"], "additionalProperties": False,
                      "properties": {"name": {"type": "string", "enum": _owner_action_names()},
                                     "arguments": {"type": "object"}}},
                     "Owner 지시 실행(Owner 가 Hermes 화면에서 요청한 일을 지금 처리 중일 때만 동작, 스스로 실행 불가). 사이트 API 범용 실행(site_api)·후보 정정(revise_candidate)·서비스리포트 강제 승인(force_approve_sr)·리포트 분리(split_report)·일괄 승인·반려·재시도·실패 정리(보존형)·제안 결정·비교검사 처리·업로드 자료 판독(hermes_read)·판독값 확인(confirm_hermes_values, Owner 가 원본 대조했다고 말할 때만). name=describe 로 도구·인자 확인. 실행 전 대상 건수를 조회로 확인하고 결과를 그대로 보고"),
    "propose_task": ({"type": "object", "required": ["title", "description", "action_type", "risk"], "additionalProperties": False, "properties": {
        "title": {"type": "string", "maxLength": 200}, "description": {"type": "string", "maxLength": 4000},
        "action_type": {"type": "string", "enum": list(GATED_ACTIONS)}, "risk": {"type": "string", "enum": list(RISKS)},
        "stage": {"type": "string", "enum": ["DISCOVERED", "ANALYZED", "PROPOSED"]},
        "proposal": {"type": "object", "additionalProperties": False, "properties": {k: {"type": "string", "maxLength": 3000} for k in (
            "problem", "frequency", "evidence", "why_not_existing", "needed", "reuse", "io", "effect", "permissions", "data_impact",
            "implementation", "verification", "cost", "owner_questions")}}}},
        "관리자 승인 대기 작업 제안(실행하지 않음). DB 변경·재처리·배포·권한·외부 연결·비용·민감정보 전송·새 자동 실행은 반드시 이 도구로 제안만 한다. "
        "지시서 §14: 업무에 필요한 도구·기능이 없다고 판단하면(learning 묶음 tool_gap_signals 근거) action_type NEW_TOOL + proposal(문제·빈도·근거·기존 도구로 "
        "어려운 이유·필요한 도구·재사용 가능성·입출력·효과·권한·데이터 영향·구현·검증·비용·Owner 확인 사항)으로 제안 → Owner 협의(proposal_update) → 승인 시 개발 명세."),
}


def mcp_call(db: Session, agent: User, name: str, args: dict) -> dict:
    """Hermes 도구 응답은 모두 grounding_guard.scrub_for_hermes 를 거친다. Owner 2026-12-07 B(웹 검수 Gemini·Hermes 이중 검수)로
    R4 가 갱신되어 웹 결과는 Hermes 에 전달하되, 검색 제안 칩은 걷어내고 기억·스킬 저장 금지는 지침으로 유지한다."""
    from .harness import grounding_guard
    return grounding_guard.scrub_for_hermes(_mcp_call(db, agent, name, args))


def _mcp_call(db: Session, agent: User, name: str, args: dict) -> dict:
    if killed(db, agent.org_id):
        raise PermissionError("KILLED")
    from . import request_precheck
    if request_precheck.mcp_blocked(db, agent.org_id):   # 외부인 신청 글·직원 대화를 읽는 동안에는 어떤 도구도 쓰지 못한다
        raise ValueError("사전 검토 중에는 도구를 쓸 수 없습니다. 주어진 자료만으로 답하세요")
    if name == "get_system_status":
        return system_status(db, agent.org_id)
    if name == "list_failed_jobs":
        return {"items": failed_jobs(db, agent.org_id, int(args.get("limit") or 20))}
    if name == "list_failed_documents":
        return {"items": failed_documents(db, agent.org_id, int(args.get("limit") or 20))}
    if name == "load_tool_group":
        from . import hermes_tools
        return hermes_tools.load_group(args.get("group"))
    if name == "call_read_tool":
        from . import hermes_tools
        return hermes_tools.call(db, agent, str(args.get("name") or ""), args.get("arguments") or {})
    if name == "call_change_tool":
        from . import hermes_changes
        if args.get("name") == "describe":
            return hermes_changes.describe() | {"gate_closed": hermes_changes.gate(db, agent.org_id)}
        try:
            return hermes_changes.call(db, agent, str(args.get("name") or ""), args.get("arguments") or {})
        except hermes_changes.GateClosed as e:
            raise ValueError(f"자율 정정 게이트 닫힘: {e} — propose_task 로 제안하세요")
    if name == "owner_action":
        from . import hermes_owner_actions as oa
        try:
            return oa.call(db, agent, str(args.get("name") or ""), args.get("arguments") or {})
        except oa.NotAllowed as e:
            raise ValueError(str(e))
    if name == "propose_task":
        missing = [k for k in ("title", "description", "action_type", "risk") if not str(args.get(k) or "").strip()]
        if missing:
            raise ValueError("missing: " + ",".join(missing))
        j, new = propose(db, agent, title=str(args["title"]), description=str(args["description"]), action_type=str(args["action_type"]), risk=str(args["risk"]),
                         proposal=args.get("proposal"), stage=args.get("stage"))
        return {"task": task_dict(j) | {"stage": (j.checkpoint or {}).get("stage")}, "created": new, "note": "관리자 승인 전에는 실행되지 않습니다"}
    raise KeyError(name)


def _backup_summary(db):
    from .backup import summary
    return summary(db)
