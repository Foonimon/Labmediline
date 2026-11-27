"""승인된 통합 메모리 → 권한 있는 관련 개별 채팅 세션 전달 (memory-delivery-0.1.0).

전달 대상(session_inbox)이 같은 DB 이므로 승인 트랜잭션 안에서 전달해 원자성을 보장한다(정본 반영과 전달이 함께 커밋되거나 함께 롤백).
PENDING 으로 남은 이벤트는 jobs 의 OUTBOX_SWEEP 업무가 재처리한다(ADR-033).
MVP: 승인 트랜잭션 안에서 규칙 기반 동기 전달 (세션 맥락의 거래처가 일치하고, 세션 소유 직원이 해당 거래처 접근 권한을 가진 경우).
6단계: 총괄 오케스트레이터 worker 가 outbox 를 비동기 처리 (재시도·중복 방지·SSE 알림)로 대체한다.
승인되지 않은 정보(후보·외부 웹 자료)는 이 경로로 전달되지 않는다.
"""
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import ChatSession, Outbox, SessionInbox, User
from .security import allowed_customer_ids


def deliver(db: Session, event: Outbox) -> int:
    cid = (event.payload or {}).get("customer_id")
    if not cid:
        event.status = "NO_TARGET"
        return 0
    cust = uuid.UUID(cid)
    n = 0
    for s in db.scalars(select(ChatSession).where(ChatSession.org_id == event.org_id, ChatSession.archived.is_(False))):
        if (s.context or {}).get("customer_id") != cid:
            continue
        owner = db.get(User, s.user_id)
        if cust not in allowed_customer_ids(db, owner):
            continue  # 권한 없는 세션에는 전달하지 않음
        if db.scalar(select(SessionInbox).where(SessionInbox.session_id == s.session_id, SessionInbox.event_id == event.event_id)):
            continue
        db.add(SessionInbox(session_id=s.session_id, event_id=event.event_id, summary=(event.payload or {}).get("summary")))
        n += 1
    event.status = "DELIVERED"
    event.attempts += 1
    return n


def sweep(db: Session, limit: int = 100) -> int:
    """미처리(PENDING) outbox 이벤트 재처리 — 승인 트랜잭션 내 전달이 실패·누락된 경우의 복구 경로.
    전달은 (session_id, event_id) UNIQUE 로 중복되지 않는다."""
    n = 0
    for ev in db.scalars(select(Outbox).where(Outbox.status == "PENDING").order_by(Outbox.created_at).limit(limit).with_for_update(skip_locked=True)):
        deliver(db, ev)
        n += 1
    return n
