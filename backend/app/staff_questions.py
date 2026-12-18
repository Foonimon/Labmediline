"""직원 질문·협조 요청(Owner 2026-12-14): Hermes·직원이 다른 직원의 개인 에이전트를 통해 먼저 묻고, 받은 답을 사내 DB 에 남긴다.

- 저장(migration 없음): practical_tasks kind=QUESTION — title=질문, description=맥락, assignee=답할 직원, created_by=묻는 사람,
  result=받은 답, status OPEN→COMPLETED. 업무 지시와 같은 테이블이라 업무 현황·이력에도 남는다.
- 개인정보 경계: 에이전트와 직원의 대화 원문은 공유하지 않는다. 사내 DB 에는 '질문에 대한 답'만 들어간다(answer()).
- 묻는 사람(Hermes=Owner 계정·직원)은 자기가 보낸 질문의 답만 본다. Owner·관리자는 전체.
"""
import re
import uuid
from datetime import datetime, timezone

from sqlalchemy import or_, select

from .audit import audit
from .models import PracticalTask, User

KIND = "QUESTION"


class QuestionError(ValueError):
    pass


def find_staff(db, org_id, who: str) -> User:
    """이름·이메일로 답할 직원 찾기(활성 직원, 정확히 1명일 때만)."""
    w = (who or "").strip()
    if not w:
        raise QuestionError("누구에게 물을지 이름이나 이메일을 적어 주세요")
    q = select(User).where(User.org_id == org_id, User.active.is_(True), User.role != "SUPERVISOR")   # 고객사 관리자는 질문 대상 아님(조회 전용)
    if "@" in w:
        rows = list(db.scalars(q.where(User.email == w.lower())))
    else:
        name = re.sub(r"\s*(님|대리|과장|차장|부장|팀장|실장|이사|주임|사원|선임|책임|수석)+$", "", w).strip()   # 끝의 직함만 뗌
        rows = list(db.scalars(q.where(User.name == name))) or list(db.scalars(q.where(User.name.ilike(f"%{name}%"))))
    if len(rows) != 1:
        raise QuestionError(f"'{w}' 직원을 한 명으로 정할 수 없습니다(찾은 수 {len(rows)})")
    return rows[0]


def ask(db, requester: User, assignee: User, question: str, context: str = "", ref: str | None = None) -> PracticalTask:
    from .harness.practical import record_revision
    q = (question or "").strip()
    if len(q) < 2:
        raise QuestionError("질문 내용이 비어 있습니다")
    if assignee.org_id != requester.org_id:
        raise QuestionError("다른 회사 직원에게는 물을 수 없습니다")
    import hashlib
    base = "question:" + hashlib.sha256(f"{requester.user_id}|{assignee.user_id}|{q}|{ref or ''}".encode()).hexdigest()[:40]
    same = list(db.scalars(select(PracticalTask).where(PracticalTask.org_id == requester.org_id, PracticalTask.created_by == requester.user_id,
                                                       PracticalTask.request_key.like(base + "%"))))
    t = next((x for x in same if x.status not in ("COMPLETED", "CANCELLED")), None)
    if t:   # 같은 질문을 아직 답 안 했으면 1건만
        return t
    key = base if not same else f"{base}:{uuid.uuid4().hex[:12]}"   # 이미 답한 같은 질문을 다시 물으면 새 건
    t = PracticalTask(org_id=requester.org_id, created_by=requester.user_id, assignee_id=assignee.user_id, department=assignee.department or "",
                      title=q[:200], description=(context or "").strip()[:4000], kind=KIND, status="OPEN", priority="HIGH",
                      result="", follow_up=(ref or "")[:500], revision=1, request_key=key)
    db.add(t)
    db.flush()
    record_revision(db, t, requester)
    audit(db, org_id=requester.org_id, actor_id=requester.user_id, action="question.ask", target_type="practical_task", target_id=t.task_id,
          detail={"assignee": str(assignee.user_id), "ref": ref})
    return t


def answer(db, user: User, task_id, text: str) -> PracticalTask:
    """답할 직원 본인만. 사내 DB 에는 답만 남는다(대화 원문 아님)."""
    from .harness.practical import record_revision
    t = db.get(PracticalTask, uuid.UUID(str(task_id)), with_for_update=True)
    if not t or t.org_id != user.org_id or t.kind != KIND:
        raise QuestionError("질문 없음")
    if t.assignee_id != user.user_id:
        raise QuestionError("본인에게 온 질문만 답할 수 있습니다")
    if t.status in ("COMPLETED", "CANCELLED"):
        raise QuestionError("이미 답한 질문입니다")
    a = (text or "").strip()
    if not a:
        raise QuestionError("답이 비어 있습니다")
    t.result, t.status, t.completed_at, t.revision = a[:4000], "COMPLETED", datetime.now(timezone.utc), t.revision + 1
    db.flush()
    record_revision(db, t, user)
    from .post_review import on_answer   # v2.4: 검수 확인 요청에 답하면 Hermes 재검수 대기로
    on_answer(db, t)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="question.answer", target_type="practical_task", target_id=t.task_id,
          detail={"chars": len(a)})
    return t


def mine(db, user: User, include_done: bool = False) -> list[PracticalTask]:
    q = select(PracticalTask).where(PracticalTask.org_id == user.org_id, PracticalTask.kind == KIND, PracticalTask.assignee_id == user.user_id)
    if not include_done:
        q = q.where(PracticalTask.status.not_in(("COMPLETED", "CANCELLED")))
    return list(db.scalars(q.order_by(PracticalTask.created_at)))


def asked(db, user: User, open_only: bool = False, limit: int = 50) -> list[PracticalTask]:
    q = select(PracticalTask).where(PracticalTask.org_id == user.org_id, PracticalTask.kind == KIND)
    if user.role != "ADMIN":
        q = q.where(PracticalTask.created_by == user.user_id)
    if open_only:
        q = q.where(PracticalTask.status.not_in(("COMPLETED", "CANCELLED")))
    return list(db.scalars(q.order_by(PracticalTask.created_at.desc()).limit(limit)))


def as_dict(db, t: PracticalTask) -> dict:
    who = {u.user_id: u for u in db.scalars(select(User).where(or_(User.user_id == t.created_by, User.user_id == t.assignee_id)))}
    a, r = who.get(t.assignee_id), who.get(t.created_by)
    return {"task_id": str(t.task_id), "question": t.title, "context": t.description, "ref": t.follow_up or None, "status": t.status,
            "answer": t.result or None, "asked_by": r.name if r else None, "assignee": a.name if a else None,
            "asked_at": t.created_at.isoformat() if t.created_at else None, "answered_at": t.completed_at.isoformat() if t.completed_at else None,
            "link": _link(db, t.follow_up)}


def _link(db, ref: str | None) -> str | None:
    """검수 확인 요청(review:<candidate_id>)이면 고칠 리포트 화면, 배정 추천(assign:)이면 캘린더."""
    from .models import RecordRegistration
    if ref and ref.startswith("assign:"):
        return "/dashboard"   # 배정 추천 → 캘린더에서 배정
    if not ref or not ref.startswith("review:"):
        return None
    try:
        reg = db.get(RecordRegistration, uuid.UUID(ref[7:]))
    except ValueError:
        return None
    return f"/reports/{reg.report_id}" if reg and reg.report_id else None
