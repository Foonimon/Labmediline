"""직원 채팅 맥락 요약 압축(기획서 v2.4 §8·C19, Owner 2026-12-15 확정).

- 세션은 끊지 않고 이어간다. 대화가 모델 입력 한도(chat_agent_history_max_chars)에 닿으면 오래된 부분을 버리지 않고
  요약해 남긴다(최근 대화는 원문 그대로 KEEP_RATIO 만큼). 원문 메시지는 DB 에 그대로 보존(삭제·수정 없음).
- 요약은 세션 맥락(chat_sessions.context.summary)에 저장 — migration 없음. 화면(채팅 상단)에 '이전 대화 요약'으로 보인다.
- 요약 방법: Gemini(하루 비용 상한 경로·기록 포함) → 실패·불가하면 핵심 발췌 요약(규칙, 모델 호출 없음).
  어느 쪽이든 원문에 없는 내용은 만들지 않는다.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import httpx
from sqlalchemy.orm.attributes import flag_modified

from ..config import get_settings

KEEP_RATIO = 0.6          # 압축 후 원문으로 남길 최근 대화 비율(한도 대비)
SUMMARY_MAX = 8000        # 요약 글자 상한
TRANSPORT = None          # 시험용 MockTransport
PROMPT = ("너는 업무 대화 요약기다. 아래 '이전 요약'과 '이어지는 대화'를 하나의 요약으로 압축하라. 규칙: 사실만, 원문에 없는 내용 금지. "
          "거래처·장비 모델/S/N·날짜·숫자·결정 사항·직원이 요청한 일·AI 가 약속한 일·아직 답 못 한 질문을 빠짐없이 남긴다. "
          "인사·잡담·중복은 뺀다. 한국어 글머리표로, 최대 {n}자.")


def _extract(prev: str | None, msgs: list[dict]) -> str:
    """모델 없이 핵심 발췌(각 메시지 앞부분) — 버리지 않기 위한 최소 요약."""
    lines = [prev.strip()] if prev else []
    for m in msgs:
        t = " ".join((m["content"] or "").split())
        if t:
            lines.append(f"- {'직원' if m['role'] == 'user' else 'AI'}: {t[:160]}{'…' if len(t) > 160 else ''}")
    text = "\n".join(lines)
    return text[-SUMMARY_MAX:] if len(text) > SUMMARY_MAX else text


def _model_summary(org_id, prev: str | None, msgs: list[dict]) -> tuple[str | None, str | None]:
    from .. import gemini_budget
    from ..providers import test_ai
    s = get_settings()
    key = test_ai.api_key("test_gemini")
    if not (key and (s.test_ai_enabled or TRANSPORT is not None)):
        return None, None
    models = [m.strip() for m in (s.chat_agent_gemini_models or "").split(",") if m.strip()] or [test_ai.model_for("test_gemini")]
    convo = "\n".join(f"[{'직원' if m['role'] == 'user' else 'AI'}] {m['content']}" for m in msgs)
    body = {"messages": [{"role": "system", "content": PROMPT.format(n=SUMMARY_MAX // 2)},
                         {"role": "user", "content": f"이전 요약:\n{prev or '(없음)'}\n\n이어지는 대화:\n{convo}"}]}
    lane = gemini_budget.acquire(org_id, key, models, gemini_budget.estimate(models[0], len(json.dumps(body, ensure_ascii=False)), 4096),
                                 purpose="compaction")   # 지시서 §3: 예약 → 정산
    if lane["mode"] == "BLOCKED":
        return None, None
    kw = {"transport": TRANSPORT} if TRANSPORT is not None else {}
    try:
        with httpx.Client(timeout=httpx.Timeout(60.0, connect=10.0), **kw) as c:
            for m in lane["models"]:
                try:
                    r = c.post(f"{test_ai.BASE_URL}/chat/completions", headers={"Authorization": f"Bearer {lane['key']}"}, json={**body, "model": m})
                except httpx.HTTPError:
                    continue
                if r.status_code != 200:
                    continue
                doc = r.json()
                u = doc.get("usage") or {}
                gemini_budget.settle(lane, org_id, m, int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0),
                                     usage_known=bool(u), purpose="compaction")
                text = (((doc.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
                if text:
                    return text[:SUMMARY_MAX], m
    finally:
        gemini_budget.release(lane)   # 성공 못 했으면 예약 반환(정산된 경우는 아무 일 없음)
    return None, None


def compact(sess, items: list[dict], limit: int) -> tuple[list[dict], dict | None]:
    """items: [{seq, role, content}] (오래된 순, 이미 요약된 부분 제외 전). 반환: (모델에 보낼 대화, 요약 dict|None)."""
    summ = dict((sess.context or {}).get("summary") or {})
    upto = int(summ.get("upto_seq") or 0)
    recent = [x for x in items if x["seq"] > upto]
    head = len(summ.get("text") or "")
    if sum(len(x["content"]) for x in recent) + head <= limit:
        return recent, (summ or None)
    keep, acc = [], 0
    for x in reversed(recent):
        if keep and acc + len(x["content"]) > limit * KEEP_RATIO:
            break
        keep.append(x)
        acc += len(x["content"])
    keep.reverse()
    while len(keep) > 1 and keep[0]["role"] != "user":   # 원문 구간은 직원 말로 시작
        keep.pop(0)
    fold = recent[:len(recent) - len(keep)]
    if not fold:
        return keep, (summ or None)
    text, model = _model_summary(sess.org_id, summ.get("text"), fold)
    method = "MODEL" if text else "EXTRACT"
    if not text:
        text = _extract(summ.get("text"), fold)
    summ = {"text": text, "upto_seq": fold[-1]["seq"], "covered": int(summ.get("covered") or 0) + len(fold), "method": method,
            "model": model, "updated_at": datetime.now(timezone.utc).isoformat(), "times": int(summ.get("times") or 0) + 1}
    sess.context = {**(sess.context or {}), "summary": summ}
    flag_modified(sess, "context")
    return keep, summ


def as_message(summ: dict) -> str:
    return (f"[이전 대화 요약 — 앞선 대화 {summ.get('covered')}건을 압축(원문은 회사 DB 에 보존). 요약에 없는 세부는 사용자에게 다시 묻는다]\n"
            f"{summ.get('text') or ''}")


def dumps(summ: dict | None) -> str:
    return json.dumps(summ or {}, ensure_ascii=False)
