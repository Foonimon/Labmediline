"""엔지니어 배정 추천(기획서 v2.4 §2·§18.6·C16, Owner 2026-12-15 — R-MAP-01 개정).

1. 배정할 방문(담당자 없는 VISIT 일정: 병원·날짜)이 생기면, 그날 각 엔지니어(팀원) 일정의 방문 병원을 본다.
2. 엔지니어별로 그날 방문 병원 중 대상 병원에 가장 가까운 곳 기준 거리와 이동 시간을 함께 계산하고 근거(출발 병원·거리·시간·계산 방식)를 남긴다.
3. 먼 엔지니어도 후보에서 빼지 않고 전원을 가까운 순으로 정렬한다(휴가·출발지 미정도 표시만 하고 포함).
4. 추천은 배정 담당 관리자의 에이전트 탭(직원 질문 카드)으로 보낸다. Owner 에게는 보내지 않는다.
5. 배정 확정·변경은 관리자가 캘린더에서 한다. 이 모듈은 일정·배정을 바꾸지 않는다.

거리·시간(§19-D12 미정 → 유료 지도 API 없이 시작, PROPOSED):
- 좌표는 거래처에 사람이 입력한 위치만(attributes.location). 주소·모델 추정 좌표는 쓰지 않는다(distance.py 원칙). 없으면 '좌표 없음'.
- 거리 = 직선거리(하버사인), 이동 시간 = 직선거리 × 우회계수(ASSIGN_DETOUR_FACTOR) ÷ 평균 속도(ASSIGN_AVG_SPEED_KMH) — '추정'으로 표시.
- 좌표가 없으면 같은 지역(region) 여부만 참고로 표시하고 거리 칸은 비운다(만들지 않음).
"""
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import select

from .audit import audit
from .config import get_settings
from .harness.distance import Location, straight_line
from .models import Customer, PracticalTask, TeamEvent, TeamMember, User

REF = "assign:"


class AssignError(ValueError):
    pass


def location(c: Customer | None) -> tuple[float, float] | None:
    loc = ((c.attributes or {}).get("location") or {}) if c else {}
    try:
        lat, lng = float(loc["lat"]), float(loc["lng"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return None
    return lat, lng


def set_location(db, user: User, c: Customer, lat: float, lng: float, source: str = "manual") -> dict:
    """사람이 지도에서 확인한 좌표만 저장(거래처 attributes.location, 이전 값은 감사 기록에 보존)."""
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise AssignError("좌표 범위가 맞지 않습니다(위도 -90~90, 경도 -180~180)")
    before = (c.attributes or {}).get("location")
    loc = {"lat": round(lat, 6), "lng": round(lng, 6), "source": source[:40], "by": str(user.user_id), "at": datetime.now(timezone.utc).isoformat()}
    c.attributes = {**(c.attributes or {}), "location": loc}
    audit(db, org_id=c.org_id, actor_id=user.user_id, action="customer.location", target_type="customer", target_id=c.customer_id,
          detail={"before": before, "after": {"lat": loc["lat"], "lng": loc["lng"], "source": loc["source"]}})
    return loc


def _est(meters: float) -> dict:
    s = get_settings()
    km = meters / 1000
    minutes = km * float(s.assign_detour_factor) / max(1.0, float(s.assign_avg_speed_kmh)) * 60
    return {"km": round(km, 1), "minutes": int(round(minutes)),
            "method": f"직선거리 × {s.assign_detour_factor} ÷ 시속 {s.assign_avg_speed_kmh}km 추정(실제 도로 시간 아님)"}


def _mins(t: str | None) -> int | None:
    try:
        h, m = (t or "").split(":")
        return int(h) * 60 + int(m)
    except ValueError:
        return None


def duty(m: TeamMember, u: User | None, kws: list[str]) -> str:
    """ENGINEER | OTHER | UNKNOWN — 팀원 직함·연결 직원 부서에 엔지니어 키워드가 있는지(지시서 §9.3 '엔지니어와 다른 직무 구분')."""
    text = " ".join(x for x in (m.title, u.department if u else "") if x).lower()
    if not text.strip():
        return "UNKNOWN"
    return "ENGINEER" if any(k.lower() in text for k in kws) else "OTHER"


def recommend(db, ev: TeamEvent) -> dict:
    """대상 방문 일정 1건의 엔지니어 후보 — 엔지니어 전원(직무 정보 없으면 전원), 가까운 순. 다른 직무는 따로 표시.
    방문 시각이 있으면 그 직전 방문지(출발)·직후 방문지(다음 이동)로 동선을 본다. 휴가·같은 시간대 일정은 '충돌'로 표시(제외 안 함)."""
    if not ev or ev.kind != "VISIT" or not ev.start_date or not ev.customer_id:
        raise AssignError("병원·날짜가 있는 방문 일정만 추천할 수 있습니다")
    s = get_settings()
    kws = [k.strip() for k in (s.assign_engineer_keywords or "").split(",") if k.strip()]
    target = db.get(Customer, ev.customer_id)
    tloc = location(target)
    day: date = ev.start_date
    tmin = _mins(ev.start_time)
    members = list(db.scalars(select(TeamMember).where(TeamMember.org_id == ev.org_id, TeamMember.active.is_(True))
                              .order_by(TeamMember.sort_order, TeamMember.name)))
    users = {u.user_id: u for u in db.scalars(select(User).where(User.user_id.in_([m.user_id for m in members if m.user_id])))} if members else {}
    same_day = list(db.scalars(select(TeamEvent).where(TeamEvent.org_id == ev.org_id, TeamEvent.active.is_(True), TeamEvent.start_date <= day,
                                                     TeamEvent.event_id != ev.event_id)))
    same_day = [e for e in same_day if e.start_date <= day <= (e.end_date or e.start_date)]
    duties = {m.member_id: duty(m, users.get(m.user_id), kws) for m in members}
    any_eng = any(d == "ENGINEER" for d in duties.values())

    def leg(a: Customer | None, b_loc) -> tuple[float, Customer] | None:
        al = location(a)
        if not (al and b_loc):
            return None
        return straight_line(Location(str(a.customer_id), al[0], al[1], "manual", False), Location("t", b_loc[0], b_loc[1], "manual", False)), a

    rows, others = [], []
    for m in members:
        mine = [e for e in same_day if str(m.member_id) in (e.assignee_ids or [])]
        on_leave = any(e.kind == "LEAVE" for e in mine)
        visits = [e for e in mine if e.kind == "VISIT" and e.customer_id]
        conflicts = []
        for e in mine:
            em = _mins(e.start_time)
            if e.kind == "LEAVE":
                conflicts.append("휴가")
            elif tmin is not None and em is not None and abs(em - tmin) < int(s.assign_conflict_minutes):
                conflicts.append(f"{e.start_time} {e.title[:30]}")
        same_region = False
        custs = {e.event_id: db.get(Customer, e.customer_id) for e in visits}
        for oc in custs.values():
            if target and oc and (oc.region or "").strip() and (oc.region or "").strip() == (target.region or "").strip():
                same_region = True
        timed = sorted([e for e in visits if _mins(e.start_time) is not None], key=lambda e: _mins(e.start_time))
        prev = [e for e in timed if tmin is not None and _mins(e.start_time) <= tmin]
        nxt = [e for e in timed if tmin is not None and _mins(e.start_time) > tmin]
        origin, basis = None, None
        if prev:
            origin, basis = leg(custs[prev[-1].event_id], tloc), "방문 시각 직전 방문지에서 출발"
        if origin is None:   # 시각 정보 없음 → 그날 방문지 중 가장 가까운 곳
            for e in visits:
                x = leg(custs[e.event_id], tloc)
                if x and (origin is None or x[0] < origin[0]):
                    origin, basis = x, "그날 방문 병원 중 가장 가까운 곳"
        row = {"member_id": str(m.member_id), "name": m.name, "title": m.title, "duty": duties[m.member_id],
               "visits_that_day": len(visits), "on_leave": on_leave, "conflicts": conflicts, "same_region": same_region}
        if origin:
            ev0 = next((e for e in visits if custs[e.event_id] is origin[1]), None)
            row |= {"from": origin[1].canonical_name, "from_time": (ev0.start_time if ev0 else None) or None, **_est(origin[0]), "basis": basis,
                    "location_status": "OK"}
        else:
            status = "TARGET_UNKNOWN" if not tloc else ("NO_ORIGIN" if not visits else "ORIGIN_UNKNOWN")
            row |= {"km": None, "minutes": None, "location_status": status,
                    "basis": {"TARGET_UNKNOWN": "대상 병원 좌표 미확인 — 거리 계산 안 함", "NO_ORIGIN": "그날 방문 일정 없음(출발지 미정)",
                              "ORIGIN_UNKNOWN": "그날 방문 병원 좌표 미확인 — 거리 계산 안 함"}[status]}
        if nxt and tloc:
            x = leg(custs[nxt[0].event_id], tloc)
            row["next_stop"] = {"to": custs[nxt[0].event_id].canonical_name if custs[nxt[0].event_id] else None, "time": nxt[0].start_time,
                                **(_est(x[0]) if x else {"km": None, "minutes": None, "location_status": "UNKNOWN"})}
        (others if any_eng and duties[m.member_id] == "OTHER" else rows).append(row)

    def key(r):
        return (0 if r["km"] is not None else 1 if r["same_region"] else 2, bool(r["conflicts"]), r["km"] if r["km"] is not None else 0, r["name"])
    rows.sort(key=key)
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return {"event_id": str(ev.event_id), "date": day.isoformat(), "time": ev.start_time or None, "customer": target.canonical_name if target else None,
            "region": target.region if target else None, "target_has_location": bool(tloc), "candidates": rows,
            "other_duties": [{k: r[k] for k in ("member_id", "name", "title", "duty", "on_leave", "conflicts")} for r in others],
            "duty_rule": ("팀원 직함·직원 부서의 엔지니어 키워드로 구분(ASSIGN_ENGINEER_KEYWORDS)" if any_eng
                          else "직무 정보로 엔지니어를 가릴 수 없어 팀원 전원을 후보로 표시"),
            "rule": "엔지니어 후보에서 빼지 않고 전원을 가까운 순으로(휴가·같은 시간대 일정은 '충돌' 표시만). 배정 확정은 관리자가 캘린더에서.",
            "distance_note": "거리·시간은 사람이 입력한 거래처 좌표 기준 직선거리 추정(실제 도로 이동 시간 아님 — §19-D12 결정 전, 유료 지도 API 미사용)."}


def _manager_entries() -> list[str]:
    s = get_settings()
    raw = ",".join(x for x in (s.assignment_managers or "", s.assignment_manager_emails or "") if x)
    return [e.strip() for e in raw.split(",") if e.strip()]


def resolve_managers(db, org_id) -> tuple[list[User], list[str]]:
    """설정 ASSIGNMENT_MANAGERS(이름 또는 이메일, 쉼표) → (찾은 직원, 못 찾은 항목). 이름은 직함(부장·차장 등)을 떼고
    활성 직원 중 정확히 1명일 때만 — 동명이인·없음은 못 찾음으로 남김(엉뚱한 사람에게 보내지 않음)."""
    from . import staff_questions as sq
    found, missing = [], []
    for e in _manager_entries():
        try:
            u = sq.find_staff(db, org_id, e)
        except sq.QuestionError:
            missing.append(e)
            continue
        if u.user_id not in {x.user_id for x in found}:
            found.append(u)
    return found, missing


def managers(db, org_id) -> list[User]:
    """배정 담당 관리자(역할). 설정 ASSIGNMENT_MANAGERS(이름·이메일 — 실명은 저장소가 아닌 운영 설정에만) → 없으면 실무 팀장 역할.
    둘 다 없으면 보내지 않음(엉뚱한 관리자에게 가지 않게 — 지정은 Owner 몫). Owner 에게는 보내지 않는다."""
    from .models import UserPracticeRole
    s = get_settings()
    owner = (s.hermes_owner_email or "").strip().lower()
    if _manager_entries():
        rows, _missing = resolve_managers(db, org_id)
    else:
        q = select(User).where(User.org_id == org_id, User.active.is_(True))
        lead_ids = list(db.scalars(select(UserPracticeRole.user_id).where(UserPracticeRole.org_id == org_id, UserPracticeRole.role == "TEAM_LEAD",
                                                                          UserPracticeRole.revoked_at.is_(None))))
        rows = list(db.scalars(q.where(User.user_id.in_(lead_ids)))) if lead_ids else []
    return [u for u in rows if u.email.lower() != owner]


def pending(db, org_id, limit: int = 20, days: int = 14) -> list[TeamEvent]:
    """담당자 없는 오늘~days 일 안 방문 일정 중 아직 추천을 보내지 않은 것(배정 담당자가 없으면 없음 — 보낼 곳이 없음)."""
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    if not managers(db, org_id):
        return []
    today = datetime.now(ZoneInfo("Asia/Seoul")).date()
    evs = list(db.scalars(select(TeamEvent).where(TeamEvent.org_id == org_id, TeamEvent.active.is_(True), TeamEvent.kind == "VISIT",
                                                TeamEvent.status != "DONE", TeamEvent.start_date >= today,
                                                TeamEvent.start_date <= today + timedelta(days=days), TeamEvent.customer_id.is_not(None))
                          .order_by(TeamEvent.start_date).limit(500)))
    evs = [e for e in evs if not (e.assignee_ids or [])]
    if not evs:
        return []
    from sqlalchemy import func
    from .models import AuditLog
    sent = dict(db.execute(select(PracticalTask.follow_up, func.max(PracticalTask.created_at)).where(
        PracticalTask.org_id == org_id, PracticalTask.kind == "QUESTION",
        PracticalTask.follow_up.in_([REF + str(e.event_id) for e in evs])).group_by(PracticalTask.follow_up)).all())
    moved = dict(db.execute(select(AuditLog.target_id, func.max(AuditLog.created_at)).where(
        AuditLog.org_id == org_id, AuditLog.action == "customer.location",
        AuditLog.target_id.in_([str(e.customer_id) for e in evs])).group_by(AuditLog.target_id)).all())

    def due(e):   # 지시서 §9.3: 보낸 뒤 일정(날짜·시각·병원)이나 병원 위치가 바뀌었으면 다시 추천
        at = sent.get(REF + str(e.event_id))
        return at is None or (e.updated_at is not None and e.updated_at > at) or (moved.get(str(e.customer_id)) is not None and moved[str(e.customer_id)] > at)
    return [e for e in evs if due(e)][:limit]


def deliver(db, sender: User, ev: TeamEvent) -> dict:
    """추천을 배정 담당 관리자 에이전트 탭으로(직원 질문 카드 재사용, ref=assign:<event_id>)."""
    from . import staff_questions as sq
    rec = recommend(db, ev)
    tops = rec["candidates"]
    lines = []
    for r in tops:
        dist = (f"직선 {r['km']}km·약 {r['minutes']}분 추정 ({r['from']}{' ' + r['from_time'] if r.get('from_time') else ''}에서)" if r["km"] is not None
                else r["basis"] + (" · 같은 지역" if r["same_region"] else ""))
        nx = r.get("next_stop")
        nxt = f" · 다음 {nx['time']} {nx['to']}" + (f" 직선 {nx['km']}km" if nx.get("km") is not None else " (좌표 미확인)") if nx else ""
        warn = f" · 충돌: {', '.join(r['conflicts'])}" if r["conflicts"] else ""
        lines.append(f"{r['rank']}. {r['name']}{(' ' + r['title']) if r['title'] else ''} — {dist}{nxt}{warn}")
    if rec["other_duties"]:
        lines.append("다른 직무(후보 아님, 참고): " + ", ".join(x["name"] for x in rec["other_duties"]))
    when = rec["date"] + (f" {rec['time']}" if rec["time"] else "")
    refresh = bool(db.scalar(select(PracticalTask.task_id).where(PracticalTask.org_id == ev.org_id, PracticalTask.follow_up == REF + str(ev.event_id)).limit(1)))
    ctx = (f"배정할 방문: {when} {rec['customer']}" + (f" ({rec['region']})" if rec["region"] else "") + "\n"
           f"엔지니어 후보(가까운 순, 제외 없음 — {rec['duty_rule']}):\n" + "\n".join(lines) + "\n"
           f"{rec['distance_note']}\n배정은 캘린더에서 직접 정해 주세요(Hermes 는 추천만 합니다). 링크: /dashboard")
    out = {"event_id": rec["event_id"], "candidates": len(tops), "sent_to": [], "refresh": refresh}
    if refresh:   # 일정·위치가 바뀌어 다시 보냄 — 이전 미답 추천은 대체 표시(삭제 아님)
        for old in db.scalars(select(PracticalTask).where(PracticalTask.org_id == ev.org_id, PracticalTask.follow_up == REF + str(ev.event_id),
                                                          PracticalTask.status.not_in(("COMPLETED", "CANCELLED")))):
            old.status, old.result = "CANCELLED", "일정·위치 변경으로 새 추천으로 대체"
    for u in managers(db, ev.org_id):
        t = sq.ask(db, sender, u, f"[배정 추천{' 갱신' if refresh else ''}] {when} {rec['customer']} 방문 엔지니어 후보", ctx, REF + str(ev.event_id))
        out["sent_to"].append({"name": u.name, "task_id": str(t.task_id)})
    if not out["sent_to"]:
        out["note"] = "배정 담당 관리자가 지정되지 않았습니다(ASSIGNMENT_MANAGER_EMAILS 또는 실무 팀장 역할 지정 필요)"
    audit(db, org_id=ev.org_id, actor_id=sender.user_id, action="assignment.recommend", target_type="team_event", target_id=ev.event_id,
          detail={"candidates": [{k: r[k] for k in ("rank", "member_id", "km", "minutes")} for r in tops], "sent_to": [x["name"] for x in out["sent_to"]]})
    return out


def get_event(db, org_id, event_id) -> TeamEvent:
    try:
        ev = db.get(TeamEvent, uuid.UUID(str(event_id)))
    except ValueError:
        ev = None
    if not ev or ev.org_id != org_id:
        raise AssignError("일정을 찾을 수 없습니다")
    return ev


def _norm_model(m: str | None) -> str:
    from .names import model_key   # 의미 검색·지식 그래프와 같은 기준(지시서 §8.3)
    return model_key(m)


def nearby_same_model(db, org_id, allowed, customer_id, model: str | None = None, k: int = 5) -> dict:
    """v2.3 R-MAP-01(v2.4 에서 Owner 확인 전까지 유지): 같은 모델 장비를 쓰는 다른 거래처를 거리순 최대 k곳.
    모델은 정확 일치(구분자·대소문자만 무시 — BS-360S ≠ BS-360E, Owner 12-13). 좌표는 사람이 입력한 위치만, 없으면 '좌표 없음' 건수만."""
    from .models import Device, EquipmentModel
    target = db.get(Customer, customer_id)
    if not target or target.org_id != org_id or (allowed is not None and target.customer_id not in allowed):
        raise AssignError("거래처를 찾을 수 없습니다")
    std = {m.model_id: m.standard_name for m in db.scalars(select(EquipmentModel).where(EquipmentModel.org_id == org_id))}
    name = lambda d: std.get(d.model_id) or d.model   # noqa: E731
    devs = list(db.scalars(select(Device).where(Device.org_id == org_id, Device.status == "ACTIVE")))
    mine = {_norm_model(name(d)): name(d) for d in devs if d.customer_id == target.customer_id}
    want = {_norm_model(model): model} if model else mine
    if not want:
        return {"customer": target.canonical_name, "models": [], "items": [], "note": "이 거래처에 등록된 장비 모델이 없습니다"}
    tloc = location(target)
    by_cust: dict = {}
    for d in devs:
        key = _norm_model(name(d))
        if key in want and d.customer_id != target.customer_id and (allowed is None or d.customer_id in allowed):
            by_cust.setdefault(d.customer_id, set()).add(name(d))
    items, no_loc = [], 0
    for cid, models in by_cust.items():
        c = db.get(Customer, cid)
        if not c or not c.active:
            continue
        cl = location(c)
        if not (tloc and cl):
            no_loc += 1
            continue
        meters = straight_line(Location(str(target.customer_id), tloc[0], tloc[1], "manual", False), Location(str(cid), cl[0], cl[1], "manual", False))
        items.append({"customer_id": str(cid), "customer": c.canonical_name, "region": c.region, "models": sorted(models), **_est(meters)})
    items.sort(key=lambda x: x["km"])
    return {"customer": target.canonical_name, "has_location": bool(tloc), "models": sorted(want.values()), "items": items[:k],
            "without_location": no_loc, "total_same_model_customers": len(by_cust),
            "note": "같은 모델(정확 일치) 장비를 쓰는 거래처, 직선거리 추정 순. 좌표가 없는 곳은 거리를 만들지 않고 건수만 표시."
                    + ("" if tloc else " 이 거래처 위치가 입력되지 않아 거리를 계산하지 못했습니다(거래처 화면 '위치').")}
