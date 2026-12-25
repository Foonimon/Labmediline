"""Hermes 중앙 오케스트레이터 — 관리자 지휘 API 와 Hermes 용 MCP 엔드포인트."""
import hmac
import json

from fastapi import APIRouter, Depends, File, Header, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import hermes_bridge as hb
from ..config import get_settings
from ..db import get_db
from ..models import User, WorkJob
from ..security import require_admin
from .common import err, parse_uuid

router = APIRouter(tags=["hermes"])


def require_owner(admin: User = Depends(require_admin)) -> User:
    """Hermes 지휘는 Owner 1명 전용(일반 관리자·직원 불가). 기존 사이트 로그인과 별도로 Owner 계정을 설정값으로 고정."""
    owner = (get_settings().hermes_owner_email or "").strip().lower()
    if not owner or admin.email.lower() != owner:
        raise err(403, "OWNER_ONLY", "Hermes 지휘는 Owner 전용입니다")
    return admin


# ------------------------------------------------------------------ 관리자 지휘
@router.get("/api/admin/hermes/status")
def status(admin: User = Depends(require_owner), db: Session = Depends(get_db)):
    s = get_settings()
    pending = db.query(WorkJob).filter(WorkJob.org_id == admin.org_id, WorkJob.kind == hb.TASK_KIND, WorkJob.status == "AWAITING_APPROVAL").count()
    return {"enabled": s.hermes_enabled, "configured": bool(s.hermes_base_url and s.hermes_api_key), "mcp_configured": len(s.hermes_mcp_token) >= 32,
            "killed": hb.killed(db, admin.org_id), "circuit": hb.BREAKER.state(), "health": hb.health(), "pending_approvals": pending}


class ChatMsg(BaseModel):
    role: str
    content: str = Field(max_length=20000)


class InstructIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    history: list[ChatMsg] = Field(default_factory=list, max_length=400)   # 긴 대화도 거부하지 않음 — 서버가 최근 20개만 사용(Owner 2026-12-14 '42개' 오류)
    images: list[str] = Field(default_factory=list, max_length=4)   # Owner 가 올린 사진 번호(Owner 2026-12-14)


@router.post("/api/admin/hermes/instruct")
def instruct(body: InstructIn, admin: User = Depends(require_owner), db: Session = Depends(get_db)):
    """Owner 지시 → 서버 작업(HERMES_INSTRUCT)으로 접수하고 바로 job_id 를 돌려준다. 화면은 GET …/instruct/{job_id} 로 결과를 받는다."""
    import threading
    from .. import jobs
    try:
        from .. import hermes_media
        for i in body.images:
            try:
                hermes_media.path(i)
            except hermes_media.MediaError as e:
                raise err(422, "IMAGE", str(e))
        j = hb.enqueue_instruct(db, admin, body.text, [m.model_dump() for m in body.history], images=body.images)
        db.commit()
    except hb.HermesUnavailable as e:
        db.commit()
        raise err(503, e.code, str(e))
    threading.Thread(target=jobs.claim_and_process, args=(j.job_id,), name="hermes-instruct", daemon=True).start()
    return hb.instruct_dict(j)


@router.post("/api/admin/hermes/upload")
async def upload_image(file: UploadFile = File(...), admin: User = Depends(require_owner)):
    """Owner → Hermes 사진 올리기(Owner 2026-12-14). JPEG 로 줄여 보관, 번호를 돌려준다."""
    from .. import hermes_media
    data = await file.read(hermes_media.MAX_BYTES + 1)
    try:
        return {"image_id": hermes_media.save(data)}
    except hermes_media.MediaError as e:
        raise err(422, "IMAGE", str(e))
    except OSError:
        raise err(507, "STORAGE_FULL", "저장 공간 부족")


@router.get("/api/admin/hermes/image/{image_id}")
def get_image(image_id: str, admin: User = Depends(require_owner)):
    from fastapi.responses import FileResponse
    from .. import hermes_media
    try:
        return FileResponse(hermes_media.path(image_id), media_type="image/jpeg")
    except hermes_media.MediaError:
        raise err(404, "NOT_FOUND", "사진 없음")


@router.get("/api/admin/hermes/instruct/{job_id}")
def instruct_result(job_id: str, admin: User = Depends(require_owner), db: Session = Depends(get_db)):
    j = db.get(WorkJob, parse_uuid(job_id))
    if not j or j.org_id != admin.org_id or j.kind != hb.INSTRUCT_KIND or j.user_id != admin.user_id:
        raise err(404, "NOT_FOUND", "지시 없음")
    return hb.instruct_dict(j)


@router.get("/api/admin/hermes/conversation")
def conversation(limit: int = 30, admin: User = Depends(require_owner), db: Session = Depends(get_db)):
    """서버에 남은 최근 Owner 지시·응답(다른 기기·브라우저에서도 이어 보기)."""
    rows = db.scalars(select(WorkJob).where(WorkJob.org_id == admin.org_id, WorkJob.kind == hb.INSTRUCT_KIND, WorkJob.user_id == admin.user_id)
                      .order_by(WorkJob.job_no.desc()).limit(max(1, min(limit, 100)))).all()
    return {"items": [hb.instruct_dict(j) for j in reversed(rows)]}


@router.get("/api/admin/hermes/tasks")
def tasks(status: str | None = None, admin: User = Depends(require_owner), db: Session = Depends(get_db)):
    q = select(WorkJob).where(WorkJob.org_id == admin.org_id, WorkJob.kind == hb.TASK_KIND)
    if status:
        q = q.where(WorkJob.status.in_(status.split(",")))
    return {"items": [hb.task_dict(j) for j in db.scalars(q.order_by(WorkJob.job_no.desc()).limit(100))]}


class DecideIn(BaseModel):
    decision: str
    note: str | None = None


@router.post("/api/admin/hermes/tasks/{task_id}/decide")
def decide(task_id: str, body: DecideIn, admin: User = Depends(require_owner), db: Session = Depends(get_db)):
    try:
        j = hb.decide(db, admin, parse_uuid(task_id), body.decision.upper(), body.note)
    except LookupError:
        raise err(404, "NOT_FOUND", "작업 없음")
    except ValueError:
        raise err(409, "INVALID_TRANSITION", "현재 상태에서 할 수 없는 처리입니다")
    db.commit()
    return hb.task_dict(j)


# ------------------------------------------------------------------ 지시서 PART B 학습·자율 개선(Owner 전용)
@router.get("/api/admin/hermes/learning")
def learning(admin: User = Depends(require_owner), db: Session = Depends(get_db)):
    """피드백·반복 원인·회귀 사례·스킬(버전 이력)·개선 제안 단계·사례 지식·운영 기억 수."""
    from .. import hermes_learning as hl
    return hl.summary(db, admin.org_id)


class RuleIn(BaseModel):
    action: str = Field(pattern="^(off|on|share)$")


@router.post("/api/admin/hermes/answer-rules/run")
def coach_run(admin: User = Depends(require_owner), db: Session = Depends(get_db)):
    """직원 대화 답변 개선 검토를 지금 시작(하루 횟수 안에서)."""
    from .. import answer_coach
    return {"result": answer_coach.maybe_run(db, by_owner=True)}


@router.post("/api/admin/hermes/answer-rules/{rule_id}")
def coach_rule(rule_id: str, body: RuleIn, admin: User = Depends(require_owner), db: Session = Depends(get_db)):
    """직원 반응에서 배운 답변 규칙: 끄기·다시 켜기·모두에게 적용."""
    from .. import answer_coach
    try:
        out = answer_coach.owner_set(db, admin, parse_uuid(rule_id), body.action)
    except answer_coach.CoachError as e:
        raise err(404, "NOT_FOUND", str(e))
    db.commit()
    return out


@router.get("/api/admin/hermes/tasks/{task_id}/dev-spec")
def dev_spec(task_id: str, admin: User = Depends(require_owner), db: Session = Depends(get_db)):
    """승인된 개선 제안 → Claude Code 개발세션에 줄 개발 명세(복사해 전달 — 자동 연결 없음)."""
    from .. import hermes_learning as hl
    j = db.scalar(select(WorkJob).where(WorkJob.job_id == parse_uuid(task_id), WorkJob.org_id == admin.org_id, WorkJob.kind == hb.TASK_KIND))
    if not j:
        raise err(404, "NOT_FOUND", "제안 없음")
    return {"task_id": str(j.job_id), "no": j.job_no, "stage": (j.checkpoint or {}).get("stage"), "markdown": hl.dev_spec(j),
            "delivery": "MANUAL_COPY — 개발 시스템 자동 연결 없음"}


class StageIn(BaseModel):
    stage: str = Field(max_length=20)
    note: str | None = Field(default=None, max_length=1000)


@router.post("/api/admin/hermes/tasks/{task_id}/stage")
def task_stage(task_id: str, body: StageIn, admin: User = Depends(require_owner), db: Session = Depends(get_db)):
    """Owner 협의·승인·반려·개발·시험·배포 단계 기록(발견→…→효과 검증)."""
    from .. import hermes_learning as hl
    try:
        out = hl.set_stage(db, admin, parse_uuid(task_id), body.stage.upper(), body.note or "", None, by_owner=True)
    except hl.LearningError as e:
        db.rollback()
        raise err(409, "INVALID_STAGE", str(e))
    db.commit()
    return out


class SkillIn(BaseModel):
    version: int | None = None


@router.post("/api/admin/hermes/skills/{name}/activate")
def skill_activate(name: str, body: SkillIn, admin: User = Depends(require_owner), db: Session = Depends(get_db)):
    from .. import hermes_learning as hl
    try:
        out = hl.skill_activate(db, admin, name, body.version)
    except hl.LearningError as e:
        db.rollback()
        raise err(409, "SKILL", str(e))
    db.commit()
    return out


@router.post("/api/admin/hermes/skills/{name}/rollback")
def skill_rollback(name: str, body: SkillIn, admin: User = Depends(require_owner), db: Session = Depends(get_db)):
    from .. import hermes_learning as hl
    if body.version is None:
        raise err(422, "VERSION_REQUIRED", "되돌릴 버전을 지정하세요")
    try:
        out = hl.skill_rollback(db, admin, name, body.version)
    except hl.LearningError as e:
        db.rollback()
        raise err(409, "SKILL", str(e))
    db.commit()
    return out


class KillIn(BaseModel):
    on: bool
    reason: str | None = None


@router.post("/api/admin/hermes/kill")
def kill(body: KillIn, admin: User = Depends(require_owner), db: Session = Depends(get_db)):
    hb.set_killed(db, admin, body.on, body.reason)
    db.commit()
    return {"killed": hb.killed(db, admin.org_id)}


# ------------------------------------------------------------------ Hermes 변경 목록·되돌리기(Owner 2026-12-15 D4)
@router.get("/api/admin/hermes/changes")
def hermes_changes(days: int = 14, admin: User = Depends(require_owner), db: Session = Depends(get_db)):
    from .. import hermes_audit
    return {"items": hermes_audit.changes(db, admin.org_id, days)}


@router.post("/api/admin/hermes/changes/{audit_id}/undo")
def hermes_change_undo(audit_id: int, admin: User = Depends(require_owner), db: Session = Depends(get_db)):
    from fastapi import HTTPException
    from .. import hermes_audit
    try:
        return hermes_audit.undo(db, admin, audit_id)
    except hermes_audit.UndoError as e:
        db.rollback()
        raise HTTPException(409, str(e))


# ------------------------------------------------------------------ 처리 현황 원형 시각화(Owner 2026-12-09)
@router.get("/api/admin/hermes/overview")
def overview(admin: User = Depends(require_owner), db: Session = Depends(get_db)):
    """서버 처리 흐름 단계별 '남은 것·처리 중·완료·문제' 건수 + Hermes 가 참조하는 기억(서버 보관분) 요약. 내용·이름 없음."""
    from sqlalchemy import func
    from ..models import ComparisonStudy, Document, FailureCase, KnowledgeDocument, MemoryVersion, RecordCandidate
    org = admin.org_id
    d = {s: n for s, n in db.execute(select(Document.status, func.count()).where(Document.org_id == org).group_by(Document.status))}
    c = {s: n for s, n in db.execute(select(RecordCandidate.status, func.count()).where(RecordCandidate.org_id == org).group_by(RecordCandidate.status))}
    jb = db.execute(select(WorkJob.kind, WorkJob.status, func.count()).where(WorkJob.org_id == org).group_by(WorkJob.kind, WorkJob.status)).all()
    def jobs(prefix=None, kinds=None, statuses=("QUEUED",)):
        return sum(n for k, s, n in jb if s in statuses and ((kinds and k in kinds) or (prefix and k.startswith(prefix)) or (not kinds and not prefix)))
    cmp = {s: n for s, n in db.execute(select(ComparisonStudy.status, func.count()).where(ComparisonStudy.org_id == org).group_by(ComparisonStudy.status))}
    stages = [
        {"key": "upload", "label": "업로드 접수", "waiting": d.get("QUEUED", 0), "running": d.get("PROCESSING", 0), "done": None, "problem": 0,
         "hint": "원본 저장 후 처리 대기"},
        {"key": "extract", "label": "OCR·추출", "waiting": 0, "running": d.get("PROCESSING", 0), "done": d.get("NEEDS_REVIEW", 0) + d.get("APPROVED", 0),
         "problem": d.get("FAILED", 0), "hint": "글자 인식·후보 생성"},
        {"key": "review", "label": "검수", "waiting": c.get("VERIFIED", 0), "running": c.get("VALIDATING", 0) + c.get("DRAFT", 0),
         "done": None, "problem": c.get("NEEDS_INPUT", 0) + c.get("FAILED", 0), "hint": "검수 통과=승인 가능, 문제=보완 필요"},
        {"key": "approve", "label": "승인·사내 DB", "waiting": 0, "running": 0, "done": c.get("APPROVED", 0) + c.get("REGISTERED", 0), "problem": 0,
         "hint": "승인된 정본"},
        {"key": "ai_review", "label": "독립 검수", "waiting": jobs(kinds=("AI_REVIEW", "RECORD_REVIEW")), "running": jobs(kinds=("AI_REVIEW", "RECORD_REVIEW"), statuses=("RUNNING",)),
         "done": None, "problem": jobs(kinds=("AI_REVIEW", "RECORD_REVIEW"), statuses=("FAILED", "QUARANTINED", "DEAD")), "hint": "총괄 AI 사후 검수"},
        {"key": "hermes", "label": "Hermes 작업", "waiting": jobs(prefix="HERMES_"), "running": jobs(prefix="HERMES_", statuses=("RUNNING",)),
         "done": None, "problem": jobs(prefix="HERMES_", statuses=("FAILED", "QUARANTINED", "DEAD")), "hint": "지시·판독·검증·위임"},
        {"key": "comparison", "label": "비교검사", "waiting": cmp.get("PROPOSED", 0), "running": 0, "done": cmp.get("ACTIVE", 0), "problem": 0,
         "hint": "판독 결과 승인 대기"},
        {"key": "failed", "label": "실패·격리", "waiting": 0, "running": 0, "done": None,
         "problem": d.get("FAILED", 0) + sum(n for k, s, n in jb if s in ("FAILED", "QUARANTINED", "DEAD")), "hint": "재시도 또는 Owner 승인 삭제"},
    ]
    since = select(WorkJob).where(WorkJob.org_id == org, WorkJob.kind == hb.INSTRUCT_KIND, WorkJob.user_id == admin.user_id)
    memory = {"conversations": db.scalar(select(func.count()).select_from(since.subquery())),
              "last_conversation": db.scalar(select(func.max(WorkJob.created_at)).where(WorkJob.org_id == org, WorkJob.kind == hb.INSTRUCT_KIND)),
              "shared_memory_versions": db.scalar(select(func.count()).select_from(MemoryVersion).where(MemoryVersion.org_id == org)),
              "manuals": db.scalar(select(func.count()).select_from(KnowledgeDocument).where(KnowledgeDocument.org_id == org)),
              "cbr_cases": db.scalar(select(func.count()).select_from(FailureCase).where(FailureCase.org_id == org)),
              "proposals_waiting": sum(n for k, s, n in jb if k == hb.TASK_KIND and s == "AWAITING_APPROVAL"),
              "owner_actions_enabled": get_settings().hermes_owner_actions_enabled}
    return {"stages": stages, "memory": memory}


# ------------------------------------------------------------------ 실패·격리 정리(Owner 승인 삭제, 2026-12-09)
def _short(t, n=160):
    import re
    return re.sub(r"/[^\s'\"]+", "<경로>", (t or "").splitlines()[0] if t else "")[:n] or None


@router.get("/api/admin/hermes/cleanup")
def cleanup_list(admin: User = Depends(require_owner), db: Session = Depends(get_db)):
    """처리 실패 문서·격리/실패 작업 목록 — Owner 가 골라 '승인 삭제'(보존형)한다."""
    from ..models import Document
    docs = db.scalars(select(Document).where(Document.org_id == admin.org_id, Document.status == "FAILED").order_by(Document.doc_no)).all()
    jobs = db.scalars(select(WorkJob).where(WorkJob.org_id == admin.org_id, WorkJob.status.in_(("FAILED", "DEAD", "QUARANTINED")))
                      .order_by(WorkJob.job_no)).all()
    return {"documents": [{"document_id": str(d.document_id), "code": f"DOC-{d.doc_no:04d}", "filename": d.filename, "data_type": d.data_type,
                           "pages": d.page_count, "error": _short(d.last_error), "created_at": d.created_at.isoformat(),
                           "storage_full": "No space left" in (d.last_error or "")} for d in docs],
            "jobs": [{"job_id": str(j.job_id), "code": f"JOB-{j.job_no}", "kind": j.kind, "status": j.status, "attempts": j.attempts,
                      "error": _short(j.last_error), "created_at": j.created_at.isoformat() if getattr(j, "created_at", None) else None} for j in jobs]}


class CleanupIn(BaseModel):
    document_ids: list[str] = Field(default_factory=list, max_length=500)
    job_ids: list[str] = Field(default_factory=list, max_length=500)
    note: str | None = Field(None, max_length=500)


@router.post("/api/admin/hermes/cleanup")
def cleanup(body: CleanupIn, admin: User = Depends(require_owner), db: Session = Depends(get_db)):
    """Owner 승인 삭제(보존형): 실패 문서 → REJECTED, 격리·실패 작업 → CANCELLED. 원본 파일·추출 행·작업 이력은 지우지 않고
    '[Owner 승인 삭제 날짜]' 표시와 이전 오류를 남긴다(개발 세션·감사에서 확인 가능). 실패·격리 상태가 아닌 항목은 건너뛴다."""
    from datetime import datetime, timezone
    from ..audit import audit
    from ..models import Document
    stamp = f"[Owner 승인 삭제 {datetime.now(timezone.utc).date().isoformat()}]" + (f" {body.note.strip()}" if body.note and body.note.strip() else "")
    done_d, done_j, skipped = [], [], []
    for x in dict.fromkeys(body.document_ids):
        d = db.get(Document, parse_uuid(x), with_for_update=True)
        if not d or d.org_id != admin.org_id or d.status != "FAILED":
            skipped.append({"id": x, "reason": "실패 상태 문서 아님"}); continue
        d.status, d.last_error = "REJECTED", f"{stamp} 이전 오류: {(d.last_error or '')[:1500]}"
        d.lease_until = d.locked_by = None
        done_d.append(f"DOC-{d.doc_no:04d}")
    for x in dict.fromkeys(body.job_ids):
        j = db.get(WorkJob, parse_uuid(x), with_for_update=True)
        if not j or j.org_id != admin.org_id or j.status not in ("FAILED", "DEAD", "QUARANTINED"):
            skipped.append({"id": x, "reason": "실패·격리 상태 작업 아님"}); continue
        prev = j.status
        j.status, j.needs_admin, j.lease_until = "CANCELLED", False, None
        j.checkpoint = {**(j.checkpoint or {}), "owner_deleted": stamp, "previous_status": prev}
        done_j.append(f"JOB-{j.job_no}")
    audit(db, org_id=admin.org_id, actor_id=admin.user_id, action="owner.cleanup_failed", target_type="org", target_id=admin.org_id,
          detail={"documents": done_d, "jobs": done_j, "skipped": len(skipped), "note": stamp})
    db.commit()
    return {"documents": done_d, "jobs": done_j, "skipped": skipped, "mark": stamp}


# ------------------------------------------------------------------ MCP (Streamable HTTP, JSON 응답만)
def _agent(db: Session) -> User:
    email = (get_settings().hermes_agent_email or "").strip().lower()
    u = db.scalar(select(User).where(User.email == email)) if email else None
    if not u or not u.active:
        raise err(503, "HERMES_AGENT_NOT_SET", "HERMES_AGENT_EMAIL 활성 계정 없음")
    return u


def _rpc(id_, result=None, error=None):
    return {"jsonrpc": "2.0", "id": id_, **({"error": error} if error else {"result": result})}


def _tools_call(db: Session, id_, name, args):
    agent = _agent(db)
    try:
        out = hb.mcp_call(db, agent, name, args)
        db.commit()
        content = []
        imgs = out.pop("_images", None) if isinstance(out, dict) else None   # view_page: Hermes 가 원본 쪽을 직접 보기(MCP 이미지 결과)
        content.append({"type": "text", "text": json.dumps(out, ensure_ascii=False, default=str)})
        for im in imgs or []:
            content.append({"type": "image", "data": im, "mimeType": "image/jpeg"})
        return JSONResponse(_rpc(id_, {"content": content, "isError": False}))
    except KeyError:
        return JSONResponse(_rpc(id_, error={"code": -32602, "message": f"unknown tool: {name}"}))
    except PermissionError:
        db.rollback()
        return JSONResponse(_rpc(id_, {"content": [{"type": "text", "text": "관리자가 Hermes 를 비상 중지했습니다"}], "isError": True}))
    except ValueError as e:
        db.rollback()
        return JSONResponse(_rpc(id_, {"content": [{"type": "text", "text": f"입력 오류: {e}"}], "isError": True}))


@router.post("/api/hermes/mcp")
async def mcp(request: Request, authorization: str | None = Header(None), db: Session = Depends(get_db)):
    token = get_settings().hermes_mcp_token
    if len(token) < 32:
        raise err(404, "NOT_FOUND", "없음")
    if not authorization or not hmac.compare_digest(authorization.encode(), f"Bearer {token}".encode()):
        raise err(401, "UNAUTHORIZED", "토큰 오류")
    try:
        msg = json.loads(await request.body())
    except Exception:
        return JSONResponse(_rpc(None, error={"code": -32700, "message": "parse error"}))
    if isinstance(msg, list):
        return JSONResponse(_rpc(None, error={"code": -32600, "message": "batch not supported"}))
    method, id_, params = msg.get("method"), msg.get("id"), msg.get("params") or {}
    if id_ is None:                                   # notification (e.g. notifications/initialized)
        return Response(status_code=202)
    if method == "initialize":
        return JSONResponse(_rpc(id_, {"protocolVersion": params.get("protocolVersion") or "2025-06-18",
                                        "capabilities": {"tools": {"listChanged": False}},
                                        "serverInfo": {"name": "labmediline-ops", "version": "0.1.0"},
                                        "instructions": ("랩메디라인 업무지원 사이트 도구. 읽기 전용이며, 변경이 필요하면 propose_task 로 관리자 승인을 요청한다(자율 정정은 call_change_tool, 게이트가 열렸을 때만). "
                                                         "규칙(Owner 2026-12-07): ① 웹검색 결과는 직원이 '사내 DB로 저장'을 승인해 저장된 것(공용 지식·거래처 특이사항)만 회사 자료로 취급한다. "
                                                         "② 웹 검수는 Gemini·Hermes 이중 검수다 — Gemini 웹 결과도 틀릴 수 있으니 web_check(Gemini 재검색)와 자체 웹검색으로 확인한다. 웹 내용(직원 답변의 웹 출처 포함)은 검수 판정에만 쓰고 기억·스킬에 저장하지 않는다. 업무 채팅 검수(chat_review)는 웹검색 답변이 있는 세션만 대상이다(직원 위임 진행 중에는 그 직원 업무 세션 포함). ③ 직원 위임 요청은 그 직원의 업무 대화(chat_review)와 회사 DB 로 찾아 답하고, 못 찾으면 못 찾았다고 한다. "
                                                         "④ Owner 가 변경 내용을 물으면 recent_db_changes(ops 묶음)로 직원 DB 변경을 보고한다. "
                                                         "⑤ Owner 가 대화창에서 실행을 요청하면(일괄 승인·반려·재시도·실패·격리 정리·제안 결정·비교검사 처리) owner_action 으로 바로 실행하고, "
                                                         "실행 전 대상 건수를 조회로 확인한 뒤 실행 결과(성공·건너뜀 사유)를 그대로 보고한다. Owner 요청이 없는 변경은 실행하지 말고 propose_task 로 제안한다. "
                                                         "owner_action 에 없는 일(스키마·영구 삭제·계정·권한·과금·배포)은 할 수 없다고 말한다. "
                                                         "⑥ (Owner 2026-12-11) 직원이 건별(예: CRP건·CRE건) 따로 작성을 요청했는데 한 리포트로 뭉친 채팅 등록 SR 은 report_split 묶음"
                                                         "(find_merged_reports → read_report_source)으로 원문을 읽어 판독하고, Owner 지시 중이면 owner_action split_report 로 분리한 뒤 "
                                                         "분리 전·후 리포트 번호와 건별 내용을 Owner 에게 보고한다. 대화에 없는 내용은 만들지 않는다.")}))
    if method == "ping":
        return JSONResponse(_rpc(id_, {}))
    if method == "tools/list":
        return JSONResponse(_rpc(id_, {"tools": [{"name": n, "description": d, "inputSchema": s} for n, (s, d) in hb.MCP_TOOLS.items()]}))
    if method == "tools/call":
        name, args = params.get("name"), params.get("arguments") or {}
        # 도구는 동기 DB 작업(대량 승인 포함)이다 — 이벤트 루프에서 직접 실행하면 그동안 모든 요청이 멈춘다. 스레드풀로 보낸다.
        return await run_in_threadpool(_tools_call, db, id_, name, args)
    return JSONResponse(_rpc(id_, error={"code": -32601, "message": "method not found"}))
