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


def recommend(db, ev: TeamEvent) -> dict:
    """대상 방문 일정 1건의 엔지니어 후보 — 전원, 가까운 순."""
    if not ev or ev.kind != "VISIT" or not ev.start_date or not ev.customer_id:
        raise AssignError("병원·날짜가 있는 방문 일정만 추천할 수 있습니다")
    target = db.get(Customer, ev.customer_id)
    tloc = location(target)
    day: date = ev.start_date
    members = list(db.scalars(select(TeamMember).where(TeamMember.org_id == ev.org_id, TeamMember.active.is_(True))
                              .order_by(TeamMember.sort_order, TeamMember.name)))
    same_day = list(db.scalars(select(TeamEvent).where(TeamEvent.org_id == ev.org_id, TeamEvent.active.is_(True), TeamEvent.start_date <= day,
                                                     TeamEvent.event_id != ev.event_id)))
    same_day = [e for e in same_day if e.start_date <= day <= (e.end_date or e.start_date)]
    rows = []
    for m in members:
        mine = [e for e in same_day if str(m.member_id) in (e.assignee_ids or [])]
        on_leave = any(e.kind == "LEAVE" for e in mine)
        visits = [e for e in mine if e.kind == "VISIT" and e.customer_id]
        best = None
        same_region = False
        for e in visits:
            oc = db.get(Customer, e.customer_id)
            if target and oc and (oc.region or "").strip() and (oc.region or "").strip() == (target.region or "").strip():
                same_region = True
            ol = location(oc)
            if tloc and ol:
                meters = straight_line(Location(str(oc.customer_id), ol[0], ol[1], "manual", False),
                                       Location(str(target.customer_id), tloc[0], tloc[1], "manual", False))
                if best is None or meters < best[0]:
                    best = (meters, oc, e)
        row = {"member_id": str(m.member_id), "name": m.name, "title": m.title, "visits_that_day": len(visits), "on_leave": on_leave,
               "same_region": same_region}
        if best:
            row |= {"from": best[1].canonical_name, "from_time": best[2].start_time or None, **_est(best[0]), "basis": "그날 방문 병원 중 가장 가까운 곳"}
        else:
            row |= {"km": None, "minutes": None,
                    "basis": "그날 방문 일정 없음(출발지 미정)" if not visits else ("대상 병원 좌표 없음" if not tloc else "그날 방문 병원 좌표 없음")}
        rows.append(row)

    def key(r):
        return (0 if r["km"] is not None else 1 if r["same_region"] else 2, r["km"] if r["km"] is not None else 0, r["on_leave"], r["name"])
    rows.sort(key=key)
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return {"event_id": str(ev.event_id), "date": day.isoformat(), "time": ev.start_time or None, "customer": target.canonical_name if target else None,
            "region": target.region if target else None, "target_has_location": bool(tloc), "candidates": rows,
            "rule": "후보에서 빼지 않고 전원을 가까운 순으로(휴가·출발지 미정은 표시만). 배정 확정은 관리자가 캘린더에서.",
            "distance_note": "거리·시간은 사람이 입력한 거래처 좌표 기준 직선거리 추정(PROPOSED, 유료 지도 API 미사용 — §19-D12)."}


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
    sent = set(db.scalars(select(PracticalTask.follow_up).where(PracticalTask.org_id == org_id, PracticalTask.kind == "QUESTION",
                                                               PracticalTask.follow_up.in_([REF + str(e.event_id) for e in evs]))))
    return [e for e in evs if REF + str(e.event_id) not in sent][:limit]


def deliver(db, sender: User, ev: TeamEvent) -> dict:
    """추천을 배정 담당 관리자 에이전트 탭으로(직원 질문 카드 재사용, ref=assign:<event_id>)."""
    from . import staff_questions as sq
    rec = recommend(db, ev)
    tops = rec["candidates"]
    lines = []
    for r in tops:
        dist = f"{r['km']}km·약 {r['minutes']}분 ({r['from']}에서)" if r["km"] is not None else r["basis"] + (" · 같은 지역" if r["same_region"] else "")
        lines.append(f"{r['rank']}. {r['name']}{(' ' + r['title']) if r['title'] else ''} — {dist}{' · 휴가' if r['on_leave'] else ''}")
    when = rec["date"] + (f" {rec['time']}" if rec["time"] else "")
    ctx = (f"배정할 방문: {when} {rec['customer']}" + (f" ({rec['region']})" if rec["region"] else "") + "\n"
           f"엔지니어 후보(가까운 순, 제외 없음):\n" + "\n".join(lines) + "\n"
           f"{rec['distance_note']}\n배정은 캘린더에서 직접 정해 주세요(Hermes 는 추천만 합니다). 링크: /dashboard")
    out = {"event_id": rec["event_id"], "candidates": len(tops), "sent_to": []}
    for u in managers(db, ev.org_id):
        t = sq.ask(db, sender, u, f"[배정 추천] {when} {rec['customer']} 방문 엔지니어 후보", ctx, REF + str(ev.event_id))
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
