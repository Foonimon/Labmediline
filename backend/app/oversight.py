"""고객사 관리자(SUPERVISOR) 조회 화면 — 직원별 AI 활용·DB 저장량·작성 기록 요약 (Owner 2026-12-18, migration 없음).

- 일(day)·주(week, 월~일)·월(month) 단위. 시각은 KST 기준 날짜로 묶는다.
- AI 활용은 '횟수'만 집계한다. 직원과 에이전트의 대화 내용(메시지 본문·대화 제목·개인 기억·브리핑)은 읽지도 내보내지도 않는다.
- '작성 기록 요약'은 DB 에 저장된 업무 기록(서비스리포트·업무 활동·콜·거래처 메모·상담·일정)의 저장된 칸만 잘라 보여 준다(AI 생성 요약 아님, 외부 전송 없음).
- 읽기 전용. 쓰기 경로 없음.
"""
from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select

from .models import (AgentRun, Consultation, Customer, CustomerNote, Device, PracticalTask, RecordRegistration,
                     ServiceReport, TeamEvent, User, WorkActivity)

KST = ZoneInfo("Asia/Seoul")
PERIODS = {"day": 14, "week": 8, "month": 6}   # 추이 막대 개수
ROLE_SUPERVISOR = "SUPERVISOR"

# 화면·보고에 그대로 쓰는 정의(숫자 해석 기준)
DEFINITIONS = {
    "ai_requests": "AI 업무 채팅에 보낸 요청 수(에이전트 실행 1회 = 1건). 대화 내용은 집계·표시하지 않음",
    "ai_days": "AI 를 1번 이상 쓴 날 수 / 기간 안 평일 수(오늘까지)",
    "ai_db_runs": "AI 가 회사 DB 도구(조회·등록)를 쓴 요청 수",
    "ai_write_runs": "AI 가 저장·등록 도구(SR 등록·업무 기록·콜·일정 등)를 쓴 요청 수 — 직원 확인이 필요한 제안 포함",
    "saves": "DB 에 저장된 업무 기록 수(아래 항목 합계). 같은 기록의 수정은 다시 세지 않음",
    "sr": "서비스리포트: 직원이 직접 등록(AI 경유 포함)했거나 대화에서 만든 후보를 승인한 건",
    "doc_records": "문서(사진·PDF·엑셀)에서 읽은 서비스리포트를 승인한 건 — 대량 가져오기 포함",
    "qc_cal": "QC·Calibration 결과 직접 등록 건",
    "activities": "업무 활동(업무일지) 작성 건. confirmed=직원 확인 완료",
    "calls": "콜 접수 건", "tasks": "업무 요청·할 일 등록 건", "notes": "거래처 특이사항 메모",
    "consults": "상담 기록 승인 건", "schedules": "일정 등록 건",
    "flags": "점검 신호: 서비스리포트 조치·결과 칸 비어 있음, 확인 안 한 업무 활동, 평일 기록 0건",
}
SAVE_KEYS = ("sr", "doc_records", "qc_cal", "activities", "calls", "tasks", "notes", "consults", "schedules")


def period_range(period: str, anchor: date) -> tuple[date, date]:
    if period == "day":
        return anchor, anchor
    if period == "week":
        s = anchor - timedelta(days=anchor.weekday())
        return s, s + timedelta(days=6)
    s = anchor.replace(day=1)
    e = (s.replace(year=s.year + 1, month=1) if s.month == 12 else s.replace(month=s.month + 1)) - timedelta(days=1)
    return s, e


def _shift(period: str, start: date, n: int) -> date:
    """start 에서 n 기간 이동(음수 = 과거)한 기간의 시작일."""
    if period == "day":
        return start + timedelta(days=n)
    if period == "week":
        return start + timedelta(weeks=n)
    m = start.year * 12 + start.month - 1 + n
    return date(m // 12, m % 12 + 1, 1)


def _bounds(start: date, end: date) -> tuple[datetime, datetime]:
    return datetime.combine(start, time.min, KST), datetime.combine(end + timedelta(days=1), time.min, KST)


def _kday(col):
    return func.date(func.timezone("Asia/Seoul", col))


def workdays(start: date, end: date, today: date) -> int:
    end = min(end, today)
    return sum(1 for i in range((end - start).days + 1) if (start + timedelta(days=i)).weekday() < 5) if end >= start else 0


def _sources(org_id):
    """(키, 작성자 칸, 시각 칸, 추가 조건). 기록마다 저장한 사람 1명에게 1건."""
    return [
        ("sr", RecordRegistration.registered_by, RecordRegistration.registered_at,
         [RecordRegistration.org_id == org_id, RecordRegistration.report_id.is_not(None)]),
        ("sr", ServiceReport.approved_by, ServiceReport.approved_at,
         [ServiceReport.org_id == org_id, ServiceReport.approved_by.is_not(None), ServiceReport.source_type == "CHAT"]),
        ("doc_records", ServiceReport.approved_by, ServiceReport.approved_at,
         [ServiceReport.org_id == org_id, ServiceReport.approved_by.is_not(None), ServiceReport.source_type != "CHAT"]),
        ("qc_cal", RecordRegistration.registered_by, RecordRegistration.registered_at,
         [RecordRegistration.org_id == org_id, or_(RecordRegistration.qc_id.is_not(None), RecordRegistration.cal_id.is_not(None))]),
        ("activities", WorkActivity.performer_user_id, WorkActivity.created_at,
         [WorkActivity.org_id == org_id, WorkActivity.confirmation_status != "CANCELLED"]),
        ("calls", PracticalTask.created_by, PracticalTask.created_at, [PracticalTask.org_id == org_id, PracticalTask.kind == "CALL"]),
        ("tasks", PracticalTask.created_by, PracticalTask.created_at, [PracticalTask.org_id == org_id, PracticalTask.kind != "CALL"]),
        ("notes", CustomerNote.created_by, CustomerNote.created_at, [CustomerNote.org_id == org_id]),
        ("consults", Consultation.approved_by, Consultation.approved_at, [Consultation.org_id == org_id]),
        ("schedules", TeamEvent.created_by, TeamEvent.created_at, [TeamEvent.org_id == org_id, TeamEvent.active.is_(True)]),
        ("ai_requests", AgentRun.user_id, AgentRun.created_at, [AgentRun.org_id == org_id]),
    ]


def _bucket(period: str, d: date) -> date:
    return period_range(period, d)[0]


def summary(db, org_id, *, period: str = "week", anchor: date | None = None) -> dict:
    """한 화면: 기간 합계·이전 기간 대비, 추이(최근 N 기간), 직원별 표."""
    from .harness import direct_agent
    period = period if period in PERIODS else "week"
    today = datetime.now(KST).date()
    anchor = anchor or today
    start, end = period_range(period, anchor)
    trend_start = _shift(period, start, -(PERIODS[period] - 1))
    lo, hi = _bounds(trend_start, end)

    per_user: dict = defaultdict(lambda: defaultdict(int))          # 선택 기간 직원별
    trend: dict = defaultdict(lambda: defaultdict(int))             # 기간 시작일 → 키 → 수
    for key, who, at, cond in _sources(org_id):
        rows = db.execute(select(who, _kday(at).label("d"), func.count()).where(*cond, at >= lo, at < hi, who.is_not(None))
                          .group_by(who, "d")).all()
        for uid, d, n in rows:
            b = _bucket(period, d)
            trend[b][key] += n
            if start <= d <= end:
                per_user[uid][key] += n

    # AI 활용 세부(선택 기간만): 사용일·DB 도구·저장 도구·실패
    s_lo, s_hi = _bounds(start, end)
    days: dict = defaultdict(set)
    write_tools = set(direct_agent.WRITE_TOOLS)
    for uid, at, status, retrieval in db.execute(select(AgentRun.user_id, AgentRun.created_at, AgentRun.status, AgentRun.retrieval)
                                                 .where(AgentRun.org_id == org_id, AgentRun.created_at >= s_lo, AgentRun.created_at < s_hi)):
        days[uid].add(at.astimezone(KST).date())
        tools = set((((retrieval or {}).get("direct_agent") or {}).get("tools")) or [])
        u = per_user[uid]
        u["ai_db_runs"] += bool(tools - {"web_search"})
        u["ai_write_runs"] += bool(tools & write_tools)
        u["ai_failed"] += status in ("FAILED", "ERROR")

    # 점검 신호(선택 기간)
    sr_rows = _sr_rows(db, org_id, s_lo, s_hi)
    for r in sr_rows:
        if not (r["action"] or "").strip() or not (r["outcome"] or "").strip():
            per_user[r["author"]]["sr_incomplete"] += 1
    for uid, n in db.execute(select(WorkActivity.performer_user_id, func.count()).where(
            WorkActivity.org_id == org_id, WorkActivity.created_at >= s_lo, WorkActivity.created_at < s_hi,
            WorkActivity.confirmation_status == "DRAFT").group_by(WorkActivity.performer_user_id)):
        per_user[uid]["activities_unconfirmed"] += n

    wd = workdays(start, end, today)
    users = db.scalars(select(User).where(User.org_id == org_id, User.role != ROLE_SUPERVISOR)
                       .order_by(User.department, User.name)).all()
    staff = []
    for u in users:
        c = per_user.get(u.user_id, {})
        if not u.active and not c:
            continue
        saves = sum(c.get(k, 0) for k in SAVE_KEYS)
        flags = []
        if c.get("sr_incomplete"):
            flags.append(f"SR 조치·결과 빈칸 {c['sr_incomplete']}건")
        if c.get("activities_unconfirmed"):
            flags.append(f"확인 안 한 업무 활동 {c['activities_unconfirmed']}건")
        if wd and saves == 0:
            flags.append("기간 중 저장한 기록 없음")
        n_days = len(days.get(u.user_id, ()))
        staff.append({"user_id": str(u.user_id), "name": u.name, "department": u.department, "role": u.role, "active": u.active,
                      "ai_requests": c.get("ai_requests", 0), "ai_days": n_days, "workdays": wd,
                      "ai_day_rate": round(100 * min(n_days, wd) / wd) if wd else None,
                      "ai_db_runs": c.get("ai_db_runs", 0), "ai_write_runs": c.get("ai_write_runs", 0), "ai_failed": c.get("ai_failed", 0),
                      "saves": saves, "by_type": {k: c.get(k, 0) for k in SAVE_KEYS},
                      "activities_unconfirmed": c.get("activities_unconfirmed", 0), "sr_incomplete": c.get("sr_incomplete", 0),
                      "flags": flags})

    def tot(b):
        t = trend.get(b, {})
        return {"ai_requests": t.get("ai_requests", 0), "saves": sum(t.get(k, 0) for k in SAVE_KEYS), **{k: t.get(k, 0) for k in SAVE_KEYS}}
    series = []
    for i in range(PERIODS[period]):
        b = _shift(period, trend_start, i)
        series.append({"start": b.isoformat(), "end": period_range(period, b)[1].isoformat(), **tot(b)})
    cur, prev = series[-1], (series[-2] if len(series) > 1 else None)
    active_staff = [s for s in staff if s["active"]]
    return {"period": period, "start": start.isoformat(), "end": end.isoformat(), "anchor": anchor.isoformat(), "today": today.isoformat(),
            "workdays": wd,
            "totals": {**cur, "staff": len(active_staff), "ai_users": sum(1 for s in active_staff if s["ai_requests"]),
                       "staff_with_saves": sum(1 for s in active_staff if s["saves"])},
            "previous": prev, "trend": series, "staff": staff, "definitions": DEFINITIONS,
            "privacy": "직원과 AI 에이전트의 대화 내용은 이 화면에 나오지 않습니다(횟수만 집계)."}


def _cust_names(db, ids) -> dict:
    ids = {i for i in ids if i}
    return {c.customer_id: c.canonical_name for c in db.scalars(select(Customer).where(Customer.customer_id.in_(ids)))} if ids else {}


def _models(db, ids) -> dict:
    ids = {i for i in ids if i}
    return {d.device_id: d.model for d in db.scalars(select(Device).where(Device.device_id.in_(ids)))} if ids else {}


def _cut(s: str | None, n: int = 120) -> str:
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _sr_rows(db, org_id, lo, hi, user_id=None) -> list[dict]:
    """기간 안에 직원이 작성·승인한 서비스리포트(직접 등록 + 대화 후보 승인 + 문서 승인)."""
    out, seen = [], set()
    direct = select(ServiceReport, RecordRegistration.registered_by, RecordRegistration.registered_at).join(
        RecordRegistration, RecordRegistration.report_id == ServiceReport.report_id).where(
        RecordRegistration.org_id == org_id, RecordRegistration.registered_at >= lo, RecordRegistration.registered_at < hi)
    approved = select(ServiceReport, ServiceReport.approved_by, ServiceReport.approved_at).where(
        ServiceReport.org_id == org_id, ServiceReport.approved_by.is_not(None), ServiceReport.approved_at >= lo, ServiceReport.approved_at < hi)
    if user_id:
        direct = direct.where(RecordRegistration.registered_by == user_id)
        approved = approved.where(ServiceReport.approved_by == user_id)
    for via, q in (("직접 등록", direct), ("승인", approved)):
        for r, who, at in db.execute(q):
            if r.report_id in seen:
                continue
            seen.add(r.report_id)
            out.append({"report": r, "author": who, "saved_at": at, "via": via if r.source_type == "CHAT" or via == "직접 등록" else "문서 승인",
                        "action": r.action, "outcome": r.outcome})
    return out


def staff_detail(db, org_id, user_id: uuid.UUID, *, period: str = "week", anchor: date | None = None, limit: int = 50) -> dict | None:
    """직원 1명이 기간 안에 저장한 기록 요약. 대화 내용은 포함하지 않는다."""
    u = db.get(User, user_id)
    if not u or u.org_id != org_id or u.role == ROLE_SUPERVISOR:
        return None
    period = period if period in PERIODS else "week"
    today = datetime.now(KST).date()
    anchor = anchor or today
    start, end = period_range(period, anchor)
    lo, hi = _bounds(start, end)

    srs = sorted(_sr_rows(db, org_id, lo, hi, user_id), key=lambda x: x["saved_at"], reverse=True)
    acts = db.scalars(select(WorkActivity).where(WorkActivity.org_id == org_id, WorkActivity.performer_user_id == user_id,
                                                 WorkActivity.created_at >= lo, WorkActivity.created_at < hi,
                                                 WorkActivity.confirmation_status != "CANCELLED")
                      .order_by(WorkActivity.created_at.desc()).limit(limit)).all()
    tasks = db.scalars(select(PracticalTask).where(PracticalTask.org_id == org_id, PracticalTask.created_by == user_id,
                                                   PracticalTask.created_at >= lo, PracticalTask.created_at < hi)
                       .order_by(PracticalTask.created_at.desc()).limit(limit)).all()
    notes = db.scalars(select(CustomerNote).where(CustomerNote.org_id == org_id, CustomerNote.created_by == user_id,
                                                  CustomerNote.created_at >= lo, CustomerNote.created_at < hi)
                       .order_by(CustomerNote.created_at.desc()).limit(limit)).all()
    consults = db.scalars(select(Consultation).where(Consultation.org_id == org_id, Consultation.approved_by == user_id,
                                                     Consultation.approved_at >= lo, Consultation.approved_at < hi)
                          .order_by(Consultation.approved_at.desc()).limit(limit)).all()
    events = db.scalars(select(TeamEvent).where(TeamEvent.org_id == org_id, TeamEvent.created_by == user_id, TeamEvent.active.is_(True),
                                                TeamEvent.created_at >= lo, TeamEvent.created_at < hi)
                        .order_by(TeamEvent.created_at.desc()).limit(limit)).all()
    qc_cal = db.execute(select(func.count()).select_from(RecordRegistration).where(
        RecordRegistration.org_id == org_id, RecordRegistration.registered_by == user_id,
        RecordRegistration.registered_at >= lo, RecordRegistration.registered_at < hi,
        or_(RecordRegistration.qc_id.is_not(None), RecordRegistration.cal_id.is_not(None)))).scalar() or 0
    runs = db.execute(select(AgentRun.created_at).where(AgentRun.org_id == org_id, AgentRun.user_id == user_id,
                                                        AgentRun.created_at >= lo, AgentRun.created_at < hi)).scalars().all()

    cn = _cust_names(db, [x["report"].customer_id for x in srs] + [a.customer_id for a in acts] + [t.customer_id for t in tasks]
                     + [n.customer_id for n in notes] + [c.customer_id for c in consults] + [e.customer_id for e in events])
    md = _models(db, [x["report"].device_id for x in srs])
    sr_items = [{"report_no": x["report"].report_no, "date": x["report"].occurred_at.isoformat(), "saved_at": x["saved_at"].isoformat() if x["saved_at"] else None,
                 "customer": cn.get(x["report"].customer_id), "model": md.get(x["report"].device_id), "via": x["via"],
                 "symptom": _cut(x["report"].symptom), "action": _cut(x["report"].action), "outcome": _cut(x["report"].outcome, 80),
                 "incomplete": not (x["action"] or "").strip() or not (x["outcome"] or "").strip()} for x in srs[:limit]]
    act_items = [{"date": a.occurred_on.isoformat(), "type": a.activity_type, "customer": cn.get(a.customer_id),
                  "summary": _cut(a.purpose or a.detail), "result": _cut(a.result or a.action, 80),
                  "confirmed": a.confirmation_status == "CONFIRMED"} for a in acts]
    task_items = [{"date": t.created_at.astimezone(KST).date().isoformat(), "kind": t.kind, "title": _cut(t.title, 80),
                   "customer": cn.get(t.customer_id), "status": t.status, "result": _cut(t.result, 80)} for t in tasks]
    note_items = [{"date": n.created_at.astimezone(KST).date().isoformat(), "customer": cn.get(n.customer_id), "content": _cut(n.content),
                   "status": n.status} for n in notes]
    consult_items = [{"date": c.occurred_at.isoformat(), "customer": cn.get(c.customer_id), "content": _cut(c.content)} for c in consults]
    event_items = [{"date": (e.start_date.isoformat() if e.start_date else None), "kind": e.kind, "title": _cut(e.title, 80),
                    "customer": cn.get(e.customer_id), "status": e.status} for e in events]

    calls = sum(1 for t in tasks if t.kind == "CALL")
    customers = {i["customer"] for i in sr_items + act_items + task_items + note_items + consult_items if i.get("customer")}
    run_days = {r.astimezone(KST).date() for r in runs}
    parts = [f"서비스리포트 {len(srs)}건" if srs else "", f"업무 활동 {len(acts)}건" if acts else "", f"콜 {calls}건" if calls else "",
             f"업무 요청 {len(tasks) - calls}건" if len(tasks) - calls else "", f"QC·Cal {qc_cal}건" if qc_cal else "",
             f"거래처 메모 {len(notes)}건" if notes else "", f"상담 {len(consults)}건" if consults else "", f"일정 {len(events)}건" if events else ""]
    parts = [p for p in parts if p]
    headline = (", ".join(parts) + (f" 저장(거래처 {len(customers)}곳)" if customers else " 저장")) if parts else "기간 중 저장한 업무 기록 없음"
    headline += f" · AI 요청 {len(runs)}회({len(run_days)}일 사용)" if runs else " · AI 사용 없음"
    return {"user": {"user_id": str(u.user_id), "name": u.name, "department": u.department, "role": u.role},
            "period": period, "start": start.isoformat(), "end": end.isoformat(), "headline": headline,
            "counts": {"sr": len(srs), "activities": len(acts), "calls": calls, "tasks": len(tasks) - calls, "qc_cal": qc_cal,
                       "notes": len(notes), "consults": len(consults), "schedules": len(events), "ai_requests": len(runs), "ai_days": len(run_days)},
            "service_reports": sr_items, "activities": act_items, "tasks": task_items, "notes": note_items,
            "consults": consult_items, "schedules": event_items, "limit": limit,
            "privacy": "AI 대화 내용·대화 제목·개인 메모는 포함하지 않습니다. 아래는 DB 에 저장된 업무 기록의 저장된 칸을 줄여 보여 준 것입니다."}
