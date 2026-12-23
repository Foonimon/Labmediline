"""선제 안내 — 직원이 묻기 전에 에이전트 탭에 그 직원의 할 일을 먼저 알려준다(기획서 v2.4 §2·C23, A33 WP08 개정, Owner 2026-12-15).

- 구현 주체는 Gemini(직원 개인 에이전트): 서버가 모은 사실(오늘 방문·기한 업무·답할 질문·검수 확인 요청·배정 추천)을
  Gemini 가 짧은 '오늘 먼저 챙길 것'으로 쓴다. 사실에 없는 내용은 쓰지 않는다. Gemini 를 쓸 수 없으면(키 없음·하루 비용 상한 차단·오류)
  같은 사실을 규칙으로 정리해 보여 준다(mode=RULE — AI 가 쓴 것처럼 표시하지 않음).
- 안내만 한다: 업무·일정·기록을 바꾸지 않는다(읽기만, 결과는 메모리 캐시 — 사실이 바뀌면 다시 씀).
- 어떤 항목을 언제 알릴지는 Owner 미정(§2) → 지금은 에이전트 탭을 열 때(하루 단위, 사실이 바뀌면 갱신).
"""
from __future__ import annotations

import hashlib
import json
from datetime import timedelta

import httpx
from sqlalchemy import select

from ..config import get_settings
from ..models import Customer, PracticalTask
from . import practical

TRANSPORT = None
_CACHE: dict = {}
PROMPT = ("너는 이 직원의 개인 업무 비서다. 아래 '사실'만 보고 직원이 오늘 먼저 챙길 일을 한국어로 3~6줄 글머리표로 알려라. "
          "급한 것(기한 지남·오늘 방문·맡은 온라인 접수(my_online_requests)의 할 일·답해야 할 질문·검수 확인 요청)부터. 사실에 없는 내용·숫자·시간은 쓰지 않는다. "
          "업무를 대신 처리했다고 말하지 않는다. 인사말 없이 바로.")


def facts(db, user, day=None) -> dict:
    from .. import service_requests as sr
    from ..request_plan import plans
    from ..security import allowed_customer_ids
    day = day or practical.today()
    scope = allowed_customer_ids(db, user)
    cname = lambda cid: (db.get(Customer, cid).canonical_name if cid and cid in scope else None)   # noqa: E731
    visits = [{"time": e.start_time or None, "customer": cname(e.customer_id) or e.title, "done": e.status == "DONE"}
              for e in practical.own_events(db, user, day, day) if e.kind == "VISIT"]
    tasks = [t for t in practical.own_tasks(db, user) if t.status not in practical.TERMINAL and t.kind != "QUESTION"]
    overdue = [{"title": t.title, "due": t.due_date.isoformat()} for t in tasks if t.due_date and t.due_date < day]
    soon = [{"title": t.title, "due": t.due_date.isoformat()} for t in tasks if t.due_date and day <= t.due_date <= day + timedelta(days=2)]
    qs = list(db.scalars(select(PracticalTask).where(PracticalTask.org_id == user.org_id, PracticalTask.kind == "QUESTION",
                                                     PracticalTask.assignee_id == user.user_id,
                                                     PracticalTask.status.not_in(("COMPLETED", "CANCELLED")))))
    reviews = [q.title for q in qs if (q.follow_up or "").startswith("review:")]
    assigns = [q.title for q in qs if (q.follow_up or "").startswith("assign:")]
    others = [q.title for q in qs if not (q.follow_up or "").startswith(("review:", "assign:"))]
    tomorrow = [{"time": e.start_time or None, "customer": cname(e.customer_id) or e.title}
                for e in practical.own_events(db, user, day + timedelta(days=1), day + timedelta(days=1)) if e.kind == "VISIT"]
    # 맡은 온라인 접수: 신청자가 적은 글(증상·기관명)은 넣지 않고 번호·등록 거래처명·할 일만
    repair = [{"no": x["no"], "handler": x["handler"]} for x in sr.repair_brief(db, user, scope)]   # 전 직원이 알아야 할 입고수리 건
    mine = [{"no": p["request"]["no"], "customer": cname(p["customer_id"]), "next": p["next"]} for p in plans(db, user, day)]
    return {"date": day.isoformat(), "today_visits": visits, "tomorrow_visits": tomorrow, "my_online_requests": mine[:10], "repair_in_requests": repair[:10], "overdue_tasks": overdue[:10], "due_soon_tasks": soon[:10],
            "questions_to_answer": others[:10], "review_requests": reviews[:10], "assignment_recommendations": assigns[:10]}


def _rule(f: dict) -> list[str]:
    out = [f"온라인 접수 {m['no']}번{' ' + m['customer'] if m['customer'] else ''}: {m['next']}" for m in f["my_online_requests"][:5]]
    if f["repair_in_requests"]:
        out.append(f"입고수리 진행 중 {len(f['repair_in_requests'])}건: " + ", ".join(f"{x['no']}번" for x in f["repair_in_requests"][:5]) + " — 장비가 회사로 들어옵니다. 온라인 접수에서 확인하세요")
    if f["review_requests"]:
        out.append(f"검수 확인 요청 {len(f['review_requests'])}건 — 리포트를 확인하고 답해 주세요")
    if f["questions_to_answer"]:
        out.append(f"답해야 할 질문 {len(f['questions_to_answer'])}건: " + ", ".join(f["questions_to_answer"][:3]))
    if f["overdue_tasks"]:
        out.append(f"기한 지난 업무 {len(f['overdue_tasks'])}건: " + ", ".join(t["title"] for t in f["overdue_tasks"][:3]))
    todo = [v for v in f["today_visits"] if not v["done"]]
    if todo:
        out.append("오늘 방문: " + ", ".join(((v["time"] + " ") if v["time"] else "") + v["customer"] for v in todo[:5]) + " — 방문 준비 확인")
    if f["due_soon_tasks"]:
        out.append(f"이틀 안 마감 {len(f['due_soon_tasks'])}건: " + ", ".join(t["title"] for t in f["due_soon_tasks"][:3]))
    if f["assignment_recommendations"]:
        out.append(f"배정 추천 {len(f['assignment_recommendations'])}건 — 캘린더에서 배정해 주세요")
    if f["tomorrow_visits"]:
        out.append("내일 방문: " + ", ".join(v["customer"] for v in f["tomorrow_visits"][:5]))
    return out or ["오늘 먼저 챙길 일이 없습니다."]


def _gemini(org_id, f: dict) -> tuple[str | None, str | None]:
    from .. import gemini_budget
    from ..db import SessionLocal
    from ..providers import test_ai
    s = get_settings()
    key = test_ai.api_key("test_gemini")
    if not (key and (s.test_ai_enabled or TRANSPORT is not None)):
        return None, None
    models = [m.strip() for m in (s.chat_agent_gemini_models or "").split(",") if m.strip()] or [test_ai.model_for("test_gemini")]
    facts_txt = json.dumps(f, ensure_ascii=False)
    lane = gemini_budget.acquire(org_id, key, models, gemini_budget.estimate(models[0], len(facts_txt) + len(PROMPT), 2048),
                                 purpose="proactive")   # 지시서 §3: 예약 → 정산
    if lane["mode"] == "BLOCKED":
        return None, None
    kw = {"transport": TRANSPORT} if TRANSPORT is not None else {}
    try:
        with httpx.Client(timeout=httpx.Timeout(25.0, connect=8.0), **kw) as c:
            for m in lane["models"]:
                r = c.post(f"{test_ai.BASE_URL}/chat/completions", headers={"Authorization": f"Bearer {lane['key']}"},
                           json={"model": m, "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": "사실:\n" + facts_txt}]})
                if r.status_code != 200:
                    continue
                doc = r.json()
                u = doc.get("usage") or {}
                gemini_budget.settle(lane, org_id, m, int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0),
                                     usage_known=bool(u), purpose="proactive")
                text = (((doc.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
                if text:
                    return text[:2000], m
    except (httpx.HTTPError, ValueError):
        return None, None
    finally:
        gemini_budget.release(lane)
    return None, None


def guide(db, user) -> dict:
    f = facts(db, user)
    h = hashlib.sha256(json.dumps(f, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
    key = (str(user.user_id), f["date"])
    hit = _CACHE.get(key)
    if hit and hit["hash"] == h:
        return hit["out"]
    items = _rule(f)
    empty = items == ["오늘 먼저 챙길 일이 없습니다."]
    text, model = (None, None) if empty else _gemini(user.org_id, f)
    out = {"date": f["date"], "mode": "GEMINI" if text else "RULE", "model": model, "text": text, "items": items,
           "counts": {k: len(v) for k, v in f.items() if isinstance(v, list)},
           "note": "안내만 합니다(기록·일정을 바꾸지 않음)." + ("" if text else " AI 문장 대신 규칙 정리로 보여 줍니다.")}
    _CACHE[key] = {"hash": h, "out": out}
    return out
