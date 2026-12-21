"""3단계: 검증 사례 목록·상세, 관리자 평가(판정/점수/의견) 독립 저장."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import get_db
from ..models import AdminReview, ChatSession, Document, FailureItem, Message, Page, RecordCandidate, Score, User, ValidationCase
from ..security import require_admin
from ..validation.scoring import SCORING_VERSION
from .candidates import case_dict
from .common import Paging, err, parse_uuid, row

router = APIRouter(prefix="/api/quality", tags=["quality"])


@router.get("/summary")
def summary(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    org = ValidationCase.org_id == user.org_id
    total = db.scalar(select(func.count()).select_from(ValidationCase).where(org))
    by_outcome = {k: n for k, n in db.execute(select(ValidationCase.outcome, func.count()).where(org).group_by(ValidationCase.outcome))}
    reviewed = db.scalar(select(func.count(func.distinct(AdminReview.case_id))).join(ValidationCase, ValidationCase.case_id == AdminReview.case_id).where(org))
    revalidated = db.scalar(select(func.count()).select_from(ValidationCase).where(org, ValidationCase.previous_case_id.is_not(None)))
    codes = {k: n for k, n in db.execute(select(FailureItem.code, func.count()).join(ValidationCase, ValidationCase.case_id == FailureItem.case_id)
                                         .where(org).group_by(FailureItem.code).order_by(FailureItem.code))}
    by_type = {k: n for k, n in db.execute(select(ValidationCase.case_type, func.count()).where(org).group_by(ValidationCase.case_type))}
    pending_review = db.scalar(select(func.count()).select_from(RecordCandidate).where(
        RecordCandidate.org_id == user.org_id, RecordCandidate.status.in_(["VERIFIED", "NEEDS_INPUT", "FAILED"])))
    return {"total_cases": total, "by_outcome": by_outcome, "failed": by_outcome.get("FAIL", 0) + by_outcome.get("NEEDS_INPUT", 0),
            "admin_reviewed": reviewed, "revalidated": revalidated, "codes": codes, "candidates_pending": pending_review,
            "ai_evaluation": _ai_eval(db, user.org_id), "by_type": by_type}


def _ai_eval(db, org_id) -> dict:
    """지시서 §26: 실제로 돌고 있는 AI 검수를 고정 문구('미실행') 대신 실제 상태로 — Hermes 서비스리포트·QC/Cal 사후 검수, 직원 답변 피드백 평가."""
    from ..hermes_learning import repeats
    from ..models import RecordRegistration
    pr = {k: n for k, n in db.execute(select(RecordRegistration.review_status, func.count()).where(RecordRegistration.org_id == org_id)
                                      .group_by(RecordRegistration.review_status))}
    fb = repeats(db, org_id, 30)
    return {"post_review": pr, "post_review_done": pr.get("AI_REVIEWED", 0), "post_review_pending": pr.get("PENDING_AI", 0),
            "post_review_flagged": pr.get("REVIEW_REQUIRED", 0), "feedback_open": fb["open"], "feedback_30d": sum(fb["feedback_by_kind"].values()),
            "regression_cases": fb["regression"]["total"]}


# A3-12: 관리자 평가에서 검색 누락·잘못된 출처·모순·환각 사례를 유형별로 검토 (오류 코드 묶음)
ISSUE_TYPES = {
    "MISSED_SEARCH": ("검색 누락·조회 오류", ["RET-"]),
    "SEARCH_FAILURE": ("웹 검색 실패", ["WEB-03"]),
    "BAD_SOURCE": ("잘못된·확인 불가 출처", ["SRC-01", "WEB-02", "SEC-02"]),
    "CONTRADICTION": ("내부·외부 정보 모순", ["CON-", "WEB-01"]),
    "HALLUCINATION": ("환각(근거 없는 수치·기록 ID)", ["HAL-"]),
}


def _issue_filter(issue: str):
    from sqlalchemy import or_

    prefixes = ISSUE_TYPES[issue][1]
    return select(FailureItem.case_id).where(or_(*[FailureItem.code.startswith(p) for p in prefixes]))


@router.get("/issue-types")
def issue_types(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    latest = ~ValidationCase.case_id.in_(select(ValidationCase.previous_case_id).where(ValidationCase.previous_case_id.is_not(None)))
    out = []
    for k, (label, prefixes) in ISSUE_TYPES.items():
        n = db.scalar(select(func.count()).select_from(ValidationCase).where(ValidationCase.org_id == user.org_id, latest, ValidationCase.case_id.in_(_issue_filter(k))))
        out.append({"key": k, "label": label, "codes": prefixes, "count": n})
    return {"items": out}


@router.get("/cases")
def list_cases(outcome: str | None = None, code: str | None = None, case_type: str | None = None, latest_only: bool = True, issue: str | None = None,
               discarded: bool = False, paging: Paging = Depends(), user: User = Depends(require_admin), db: Session = Depends(get_db)):
    from ..candidates import discarded_filter

    base = select(ValidationCase).where(ValidationCase.org_id == user.org_id)
    # 삭제(폐기)된 후보 계보의 검증 사례는 기본 목록에서 제외(사례 자체는 보존), discarded=true 이면 그 사례만
    gone = select(RecordCandidate.candidate_id).where(RecordCandidate.lineage_id.in_(
        select(RecordCandidate.lineage_id).where(RecordCandidate.org_id == user.org_id, discarded_filter())))
    base = base.where(ValidationCase.candidate_id.in_(gone)) if discarded else base.where(
        ValidationCase.candidate_id.is_(None) | ValidationCase.candidate_id.not_in(gone))
    if issue:
        if issue not in ISSUE_TYPES:
            raise err(422, "UNKNOWN_ISSUE", f"알 수 없는 유형: {issue}")
        base = base.where(ValidationCase.case_id.in_(_issue_filter(issue)))
    if outcome:
        base = base.where(ValidationCase.outcome.in_(outcome.split(",")))
    if code:
        base = base.where(ValidationCase.case_id.in_(select(FailureItem.case_id).where(FailureItem.code.startswith(code))))
    if case_type:
        base = base.where(ValidationCase.case_type == case_type)
    if latest_only:
        base = base.where(~ValidationCase.case_id.in_(select(ValidationCase.previous_case_id).where(ValidationCase.previous_case_id.is_not(None))))
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    items = []
    for c in db.scalars(base.order_by(ValidationCase.case_no.desc()).offset(paging.offset).limit(paging.page_size)):
        codes = sorted({i.code for i in db.scalars(select(FailureItem).where(FailureItem.case_id == c.case_id))})
        rule = db.scalar(select(Score).where(Score.case_id == c.case_id, Score.scorer == "RULE"))
        admin = db.scalar(select(AdminReview).where(AdminReview.case_id == c.case_id).order_by(AdminReview.created_at.desc()).limit(1))
        cand = db.get(RecordCandidate, c.candidate_id) if c.candidate_id else None
        x = row(c, "case_id", "case_no", "case_type", "outcome", "blocking", "candidate_id", "run_id", "candidate_version", "document_id", "session_id", "created_at")
        x |= {"code": f"VF-{c.case_no:03d}", "codes": codes, "rule_score": str(rule.total) if rule and rule.total is not None else None,
              "admin_verdict": admin.verdict if admin else None, "candidate_status": cand.status if cand else None,
              "candidate_discarded": bool(cand and cand.status == "REJECTED" and (cand.change_reason or "").startswith("[삭제]")),
              "source_type": cand.source_type if cand else "AGENT_RUN", "record_type": cand.record_type if cand else None}
        if c.document_id:
            x["doc_filename"] = db.get(Document, c.document_id).filename
        items.append(x)
    return paging.wrap(items, total)


def _msg_for(m, owner_id, viewer) -> dict:
    """관리자 검수 화면: 웹검색(Google) 근거 AI 답변은 질문 직원 본인 외에는 표지로(P1-T9 R3). 그 밖은 그대로."""
    from ..harness import grounding_guard
    from ..security import is_supervisor
    d = row(m, "message_id", "seq", "role", "content", "created_at")
    if is_supervisor(viewer):   # 고객사 관리자: 직원과 AI 의 대화 원문은 보이지 않음(Owner 원칙)
        d["content"] = "(직원과 AI 의 대화 내용 — 고객사 관리자 계정에는 표시하지 않습니다)"
        return d
    d["content"] = grounding_guard.for_viewer(m.role, m.content, m.content_blocks, owner_id=owner_id, viewer_id=viewer.user_id)
    return d


@router.get("/cases/{case_id}")
def case_detail(case_id: str, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    c = db.get(ValidationCase, parse_uuid(case_id))
    if not c or c.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "사례 없음")
    out = case_dict(db, c)
    out["case_type"] = c.case_type
    if c.run_id:
        from ..models import AgentRun, WebSource

        run = db.get(AgentRun, c.run_id)
        ids = [i for i in (run.user_message_id, run.assistant_message_id) if i]
        out["run"] = row(run, "run_id", "status", "provider", "model_id", "trace_id", "policy_version", "prompt_version", "plan", "verification", "created_at")
        from ..security import is_supervisor
        if is_supervisor(user):   # 실행 계획·검증에는 질문 문장이 들어 있을 수 있다
            out["run"]["plan"] = out["run"]["verification"] = None
        owner = db.get(ChatSession, run.session_id).user_id if run.session_id else None
        out["messages"] = [_msg_for(m, owner, user) for m in db.scalars(select(Message).where(Message.message_id.in_(ids)).order_by(Message.seq))]
        # 약관(P1-T9 A안): 그라운딩 결과는 질문한 사용자에게만 → 관리자 품질 화면은 건수·도메인만(제목·링크·발췌 비표시)
        out["web_sources"] = [row(w, "rank", "domain", "tier", "verification_status", "is_mock")
                              for w in db.scalars(select(WebSource).where(WebSource.run_id == run.run_id).order_by(WebSource.rank))]
        out["retrieval_summary"] = {k: (v.get("status") if isinstance(v, dict) else [x.get("status") for x in v]) for k, v in (run.retrieval or {}).items() if k in ("service_history", "qc_history", "cal_history", "consultations", "manuals", "similar_cases", "web")}
        out["history"], out["next_case_id"] = [], None
        return out
    cand = db.get(RecordCandidate, c.candidate_id)
    out["candidate"] = row(cand, "candidate_id", "version", "status", "source_type", "record_type", "lineage_id")
    # 관련 원본 (권한 검증 후 참조 — 원문을 복제하지 않고 위치만 연결)
    pages_needed = sorted({i["page_no"] for i in out["items"] if i["page_no"]})
    if c.document_id:
        out["document"] = {"document_id": str(c.document_id), "filename": db.get(Document, c.document_id).filename,
                           "pages": [row(p, "page_no", "ocr_text", "confidence") for p in db.scalars(
                               select(Page).where(Page.document_id == c.document_id, Page.page_no.in_(pages_needed or [1])))]}
    if cand.source_message_ids:
        import uuid as _u
        msgs = db.scalars(select(Message).where(Message.message_id.in_([_u.UUID(m) for m in cand.source_message_ids])).order_by(Message.seq)).all()
        owner = db.get(ChatSession, cand.session_id).user_id if cand.session_id else None
        out["messages"] = [_msg_for(m, owner, user) for m in msgs]
    history = []
    prev = c.previous_case_id
    while prev:
        pc = db.get(ValidationCase, prev)
        history.append({"case_id": str(pc.case_id), "code": f"VF-{pc.case_no:03d}", "outcome": pc.outcome, "candidate_version": pc.candidate_version, "created_at": pc.created_at.isoformat()})
        prev = pc.previous_case_id
    out["history"] = history
    later = db.scalar(select(ValidationCase).where(ValidationCase.previous_case_id == c.case_id))
    out["next_case_id"] = str(later.case_id) if later else None
    return out


class ReviewIn(BaseModel):
    verdict: str = Field(pattern="^(AGREE|FALSE_POSITIVE|NEEDS_MORE)$")
    score: int | None = Field(default=None, ge=0, le=100)
    comment: str | None = None
    register_regression: bool = False  # 승인된 실패 사례 → 회귀 테스트 데이터셋


@router.post("/cases/{case_id}/reviews")
def add_review(case_id: str, body: ReviewIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    c = db.get(ValidationCase, parse_uuid(case_id))
    if not c or c.org_id != user.org_id:
        raise err(404, "NOT_FOUND", "사례 없음")
    r = AdminReview(case_id=c.case_id, reviewer_id=user.user_id, verdict=body.verdict, score=body.score, comment=body.comment)
    db.add(r)
    # 관리자 점수는 규칙 점수와 독립 저장. 차단(blocking) 판정과 승인 가능 여부에는 영향을 주지 않는다.
    if body.score is not None:
        db.add(Score(case_id=c.case_id, scorer="ADMIN", status="SCORED", total=body.score, breakdown={"verdict": body.verdict},
                     criteria_version=SCORING_VERSION, created_by=user.user_id))
    cand = db.get(RecordCandidate, c.candidate_id) if c.candidate_id else None
    if cand and body.verdict == "NEEDS_MORE" and cand.status in ("VERIFIED", "NEEDS_INPUT", "FAILED"):
        cand.status = "NEEDS_INPUT"  # 보완 요청: 승인 불가 상태로 전환
    if body.register_regression:
        from ..models import RegressionCase

        if not body.comment:
            raise err(422, "EXPECTED_REQUIRED", "회귀 테스트 등록에는 '올바른 결과'(의견)가 필요합니다")
        if not db.scalar(select(RegressionCase).where(RegressionCase.case_id == c.case_id)):
            codes = sorted({i.code for i in db.scalars(select(FailureItem).where(FailureItem.case_id == c.case_id))})
            inp = {"case_type": c.case_type, "candidate_id": str(c.candidate_id) if c.candidate_id else None, "run_id": str(c.run_id) if c.run_id else None}
            if c.run_id:
                from ..models import AgentRun

                run = db.get(AgentRun, c.run_id)
                um = db.get(Message, run.user_message_id) if run and run.user_message_id else None
                inp["text"] = um.content if um else None
            db.add(RegressionCase(org_id=user.org_id, case_id=c.case_id, input=inp, expected=body.comment, failure_codes=codes, registered_by=user.user_id))
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="quality.review", target_type="validation_case", target_id=c.case_id,
          detail=body.model_dump())
    db.commit()
    return case_dict(db, c)
