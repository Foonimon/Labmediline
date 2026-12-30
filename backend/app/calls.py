"""콜 접수부터 해결까지(지시서 §25, 2026-12-16) — 기존 practical_tasks 재사용(kind=CALL), migration 없음.

흐름: 콜 접수 → 거래처·장비 식별 → 내용 확인 → 담당 배정 → 과거 사례 검색(AI 채팅 도구) → 처리 진행 → 방문·원격 → 결과 기록
→ 서비스리포트 연결(practical_task_links.report_id) → 후속 업무 → 종결 → (Hermes 사후 검수·사례 지식으로 축적).
- 업무 완료(status: OPEN·ASSIGNED·IN_PROGRESS·WAITING·FOLLOW_UP·COMPLETED·CANCELLED)와 장애 해결 여부(resolution: RESOLVED·WORKAROUND·
  UNRESOLVED·UNKNOWN)를 따로 관리한다. 해결 여부·접수 경로·연락처는 설명 끝 메타(⟦call⟧ JSON)에 둔다(표 변경 없음).
- 조회 범위: 거래처 권한 범위 안 콜 전체(전 직원 거래처 접근 정책 그대로). 수정: 접수자·담당자·관리자·실무 팀장.
- 외부 Slack 콜방은 바꾸지 않는다(내부 콜 기록만).
"""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select

from .audit import audit
from .models import Customer, Device, PracticalTask, PracticalTaskLink, ServiceReport, ServiceRequest, User

KIND = "CALL"
CHANNELS = {"PHONE": "전화", "SLACK": "Slack 콜방", "EMAIL": "메일", "VISIT": "방문 중 접수", "MESSENGER": "메신저", "ONLINE": "온라인 신청", "OTHER": "기타"}
CATEGORIES = {"FAILURE": "장애", "QC": "QC·정도관리", "INQUIRY": "문의", "SUPPLY": "시약·소모품", "INSTALL": "설치·이전", "OTHER": "기타"}
RESOLUTIONS = {"UNKNOWN": "미확인", "RESOLVED": "해결", "WORKAROUND": "임시 조치", "UNRESOLVED": "미해결"}
STATUS = {"OPEN": "접수", "ASSIGNED": "배정", "IN_PROGRESS": "처리 중", "WAITING": "대기(부품·회신)", "FOLLOW_UP": "후속 필요", "COMPLETED": "종결", "CANCELLED": "취소"}
NEXT = {"OPEN": {"ASSIGNED", "IN_PROGRESS", "CANCELLED"}, "ASSIGNED": {"IN_PROGRESS", "WAITING", "CANCELLED", "ASSIGNED"},
        "IN_PROGRESS": {"WAITING", "FOLLOW_UP", "COMPLETED", "ASSIGNED"}, "WAITING": {"IN_PROGRESS", "FOLLOW_UP", "COMPLETED"},
        "FOLLOW_UP": {"IN_PROGRESS", "COMPLETED"}, "COMPLETED": set(), "CANCELLED": set()}
META = "\n⟦call⟧"


class CallError(ValueError):
    pass


def _split(desc: str) -> tuple[str, dict]:
    body, _, raw = (desc or "").partition(META)
    try:
        return body, json.loads(raw) if raw else {}
    except ValueError:
        return body, {}


def _join(body: str, meta: dict) -> str:
    return (body or "").strip() + META + json.dumps(meta, ensure_ascii=False, default=str)


def _co_calls(user: User):
    """내가 공동 담당인 온라인 접수의 콜."""
    return select(ServiceRequest.call_id).where(ServiceRequest.org_id == user.org_id, ServiceRequest.call_id.is_not(None), ServiceRequest.co_handlers.contains([str(user.user_id)]))


def _can_edit(db, user: User, t: PracticalTask) -> bool:
    if user.role == "ADMIN" or user.user_id in (t.created_by, t.assignee_id):
        return True
    if db.scalar(_co_calls(user).where(ServiceRequest.call_id == t.task_id)):
        return True
    from . import practice
    return bool(practice.team_lead_role(db, user))


def _request_contact(db, r: ServiceRequest) -> dict:
    """온라인 신청에서 온 콜: 연락처는 신청 기록에서 읽는다(콜에 복사하지 않음 — 보유 기간 뒤 함께 사라진다)."""
    from .service_requests import TYPES, team, type_of
    return {"request_id": str(r.request_id), "no": r.request_no, "type": type_of(r.category), "type_label": TYPES[type_of(r.category)], "team": [p["name"] for p in team(db, r)], "department": r.department, "requester": r.requester, "phone": r.phone,
            "address": r.address, "photos": len(r.photos or []), "repair_in": bool(r.repair_in_at)}


def as_dict(db, t: PracticalTask, user: User | None = None) -> dict:
    body, meta = _split(t.description)
    cust = db.get(Customer, t.customer_id) if t.customer_id else None
    dev = db.get(Device, t.device_id) if t.device_id else None
    names = {u.user_id: u.name for u in db.scalars(select(User).where(User.user_id.in_([x for x in (t.created_by, t.assignee_id) if x])))}
    reps = [r for r in db.scalars(select(ServiceReport).join(PracticalTaskLink, PracticalTaskLink.report_id == ServiceReport.report_id)
                                  .where(PracticalTaskLink.task_id == t.task_id))]
    res = meta.get("resolution") or "UNKNOWN"
    req = db.scalar(select(ServiceRequest).where(ServiceRequest.call_id == t.task_id)) if meta.get("channel") == "ONLINE" else None
    return {"call_id": str(t.task_id), "request": _request_contact(db, req) if req else None, "title": t.title, "detail": body, "status": t.status, "status_label": STATUS.get(t.status, t.status),
            "resolution": res, "resolution_label": RESOLUTIONS.get(res, res), "channel": meta.get("channel"), "channel_label": CHANNELS.get(meta.get("channel"), meta.get("channel")),
            "category": meta.get("category"), "category_label": CATEGORIES.get(meta.get("category"), meta.get("category")),
            "caller": meta.get("caller"), "priority": t.priority, "customer_id": str(t.customer_id) if t.customer_id else None,
            "customer": cust.canonical_name if cust else None, "device_id": str(t.device_id) if t.device_id else None,
            "device": (f"{dev.model or ''} · S/N {dev.serial_no}" if dev else None), "assignee_id": str(t.assignee_id) if t.assignee_id else None,
            "assignee": names.get(t.assignee_id), "received_by": names.get(t.created_by), "department": t.department, "result": t.result,
            "follow_up": t.follow_up, "due_date": t.due_date.isoformat() if t.due_date else None, "revision": t.revision,
            "received_at": t.created_at.isoformat() if t.created_at else None, "completed_at": t.completed_at.isoformat() if t.completed_at else None,
            "reports": [{"report_id": str(r.report_id), "code": f"SR-{r.report_no:04d}", "link": f"/reports/{r.report_id}"} for r in reps],
            "can_edit": _can_edit(db, user, t) if user else False}


def _target(db, user, allowed, customer_id, device_id):
    if customer_id is None:
        raise CallError("거래처가 필요합니다(resolve_customer 로 확인)")
    cust = db.get(Customer, uuid.UUID(str(customer_id)))
    if cust is None or cust.org_id != user.org_id or (allowed is not None and cust.customer_id not in allowed):
        raise CallError("거래처를 찾을 수 없거나 권한 범위 밖입니다")
    dev = None
    if device_id:
        dev = db.get(Device, uuid.UUID(str(device_id)))
        if dev is None or dev.customer_id != cust.customer_id:
            raise CallError("그 거래처의 장비가 아닙니다")
    return cust, dev


def create(db, user: User, allowed, *, customer_id, device_id=None, title: str, detail: str = "", channel: str = "PHONE",
           category: str = "FAILURE", caller: str = "", priority: str = "NORMAL", due_date: str | None = None, request_key: str | None = None) -> PracticalTask:
    from .harness.practical import record_revision
    if channel not in CHANNELS or category not in CATEGORIES or priority not in ("LOW", "NORMAL", "HIGH", "URGENT"):
        raise CallError("접수 경로·분류·우선순위 값이 올바르지 않습니다")
    title = (title or "").strip()[:200]
    if len(title) < 2:
        raise CallError("콜 내용(제목)이 필요합니다")
    cust, dev = _target(db, user, allowed, customer_id, device_id)
    key = (request_key or uuid.uuid4().hex)[:100]
    same = db.scalar(select(PracticalTask).where(PracticalTask.org_id == user.org_id, PracticalTask.created_by == user.user_id,
                                                 PracticalTask.request_key == "call:" + key))
    if same:
        return same   # 같은 요청 재전송 = 1건
    t = PracticalTask(org_id=user.org_id, created_by=user.user_id, assignee_id=None, customer_id=cust.customer_id, device_id=dev.device_id if dev else None,
                      title=title, description=_join(detail[:4000], {"channel": channel, "category": category, "caller": caller[:100], "resolution": "UNKNOWN"}),
                      kind=KIND, department="", status="OPEN", priority=priority, due_date=date.fromisoformat(due_date) if due_date else None,
                      result="", follow_up="", revision=1, request_key="call:" + key)
    db.add(t)
    db.flush()
    record_revision(db, t, user)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="call.create", target_type="practical_task", target_id=t.task_id,
          detail={"channel": channel, "category": category})
    return t


def update(db, user: User, t: PracticalTask, expected_revision: int, *, status: str | None = None, assignee_id=None, resolution: str | None = None,
           result: str | None = None, follow_up: str | None = None, report_id=None, note: str = "") -> PracticalTask:
    from .harness.practical import record_revision
    if t.kind != KIND or t.org_id != user.org_id:
        raise CallError("콜을 찾을 수 없습니다")
    if not _can_edit(db, user, t):
        raise CallError("접수자·담당자·관리자·팀장만 바꿀 수 있습니다")
    if expected_revision != t.revision:
        raise CallError("REVISION_CONFLICT: 그 사이 다른 사람이 바꿨습니다 — 새로 고친 뒤 다시")
    body, meta = _split(t.description)
    if assignee_id:
        a = db.get(User, uuid.UUID(str(assignee_id)))
        if a is None or a.org_id != user.org_id or not a.active:
            raise CallError("담당 직원을 찾을 수 없습니다")
        t.assignee_id, t.department = a.user_id, a.department or ""
        if t.status == "OPEN" and not status:
            status = "ASSIGNED"
    if status and status != t.status:
        if status not in NEXT.get(t.status, set()):
            raise CallError(f"'{STATUS.get(t.status)}' 에서 '{STATUS.get(status, status)}'(으)로 바꿀 수 없습니다")
        if status == "COMPLETED" and not ((result if result is not None else t.result) or "").strip():
            raise CallError("종결하려면 처리 결과가 필요합니다")
        if status == "FOLLOW_UP" and not ((follow_up if follow_up is not None else t.follow_up) or "").strip():
            raise CallError("후속 업무 내용이 필요합니다")
        t.status = status
        if status == "COMPLETED":
            t.completed_at = datetime.now(timezone.utc)
    if resolution:
        if resolution not in RESOLUTIONS:
            raise CallError("해결 여부 값이 올바르지 않습니다")
        meta["resolution"] = resolution
        meta["resolution_at"] = datetime.now(timezone.utc).isoformat()
    if result is not None:
        t.result = result[:4000]
    if follow_up is not None:
        t.follow_up = follow_up[:2000]
    if report_id:
        rep = db.get(ServiceReport, uuid.UUID(str(report_id)))
        if rep is None or rep.org_id != user.org_id:
            raise CallError("서비스리포트를 찾을 수 없습니다")
        other = db.scalar(select(PracticalTaskLink).where(PracticalTaskLink.report_id == rep.report_id))
        if other is not None and other.task_id != t.task_id:   # 리포트 1건은 업무 1건에만 연결(표 제약)
            raise CallError(f"SR-{rep.report_no:04d} 은 이미 다른 업무(콜)에 연결되어 있습니다")
        if other is None:
            db.add(PracticalTaskLink(task_id=t.task_id, report_id=rep.report_id, created_by=user.user_id))
    t.description = _join(body, meta)
    t.revision += 1
    record_revision(db, t, user)
    audit(db, org_id=user.org_id, actor_id=user.user_id, action="call.update", target_type="practical_task", target_id=t.task_id,
          detail={"status": t.status, "resolution": meta.get("resolution"), "report": str(report_id) if report_id else None, "note": note[:200] or None})
    return t


def get(db, user, call_id) -> PracticalTask:
    try:
        t = db.get(PracticalTask, uuid.UUID(str(call_id)))
    except ValueError:
        t = None
    if t is None or t.kind != KIND or t.org_id != user.org_id:
        raise CallError("콜을 찾을 수 없습니다")
    return t


def listing(db, user: User, allowed, status: str | None = None, mine: bool = False, days: int = 90, limit: int = 200) -> list[PracticalTask]:
    q = select(PracticalTask).where(PracticalTask.org_id == user.org_id, PracticalTask.kind == KIND,
                                    PracticalTask.created_at >= datetime.now(timezone.utc) - timedelta(days=days))
    if status == "OPEN_ALL":
        q = q.where(PracticalTask.status.not_in(("COMPLETED", "CANCELLED")))
    elif status:
        q = q.where(PracticalTask.status == status)
    if mine:
        q = q.where((PracticalTask.assignee_id == user.user_id) | (PracticalTask.created_by == user.user_id) | PracticalTask.task_id.in_(_co_calls(user)))
    rows = list(db.scalars(q.order_by(PracticalTask.created_at.desc()).limit(limit)))
    co = set(db.scalars(_co_calls(user)))
    return [t for t in rows if allowed is None or t.customer_id in allowed or user.user_id in (t.assignee_id, t.created_by) or t.task_id in co]   # 배정받은 콜은 보인다


def stats(db, user: User, allowed, days: int = 30) -> dict:
    """접수·종결·해결 여부·미해결(열림)·담당자별 실적. 완료(종결)와 해결은 따로 센다."""
    rows = listing(db, user, allowed, days=days, limit=5000)
    res = {k: 0 for k in RESOLUTIONS}
    by = {}
    for t in rows:
        m = _split(t.description)[1]
        res[m.get("resolution") or "UNKNOWN"] = res.get(m.get("resolution") or "UNKNOWN", 0) + 1
        k = str(t.assignee_id) if t.assignee_id else "미배정"
        b = by.setdefault(k, {"assignee_id": None if k == "미배정" else k, "received": 0, "completed": 0, "resolved": 0, "open": 0})
        b["received"] += 1
        b["completed"] += t.status == "COMPLETED"
        b["resolved"] += (m.get("resolution") == "RESOLVED")
        b["open"] += t.status not in ("COMPLETED", "CANCELLED")
    names = {str(u.user_id): u.name for u in db.scalars(select(User).where(User.org_id == user.org_id))}
    for b in by.values():
        b["assignee"] = names.get(b["assignee_id"]) if b["assignee_id"] else "미배정"
    return {"days": days, "received": len(rows), "completed": sum(t.status == "COMPLETED" for t in rows),
            "open": sum(t.status not in ("COMPLETED", "CANCELLED") for t in rows), "cancelled": sum(t.status == "CANCELLED" for t in rows),
            "resolution": res, "by_assignee": sorted(by.values(), key=lambda x: -x["received"]),
            "note": "종결(업무 완료)과 해결(장애 해결 여부)은 따로 셉니다. 공동 수행 KPI 는 업무 활동 기록 기준 그대로."}
