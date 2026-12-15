"""직접 에이전트(Gemini)용 실제 외부 웹 검색 도구 — Gemini Google 검색 grounding (A19 무료 공개정보 검색).

- 채팅 모델(OpenAI 호환 함수 호출)과 분리된 '별도 API 호출'이다(ADR-012). 이 호출에는 대화·회사 DB 결과를 넣지 않고,
  모델이 쓴 검색어를 서버가 정제(거래처명·별칭·S/N·직원 이름·연락처·이메일·주민번호·측정값 제거)한 문자열만 보낸다.
- OpenAI 호환 엔드포인트는 google_search 도구를 받지 않으므로(400 Unknown name) Gemini Native generateContent 를 쓴다.
- 검색 모델은 채팅 모델과 별도(GEMINI_WEB_SEARCH_MODEL). 공식 요금표(2026-12-02 확인): Gemini 3.x 는 무료 등급 grounding
  'Not available', Gemini 2.5 Flash-Lite 는 무료 등급 'Free of charge, up to 500 RPD'. 그래서 기본값은 gemini-2.5-flash-lite.
- 활성 조건: GEMINI_WEB_SEARCH_ENABLED=true + Gemini 키 + 세션 웹 검색 켜짐(내부 DB 전용 아님). 기본 꺼짐.
- 비용 상한: 실행당 WEB_SEARCH_MAX_PER_RUN, 조직 일일 GEMINI_WEB_SEARCH_DAILY_LIMIT(무료 한도보다 작게).
- 결과는 '웹검색 결과'(외부·미검증)로 회사 DB 결과와 구분해 모델에 돌려주고, web_search_requests/web_sources 에 기록한다.
  시험(MockTransport) 결과는 is_mock=True 로 표시되어 실제 검색으로 표시되지 않는다.
"""
from __future__ import annotations

import re
import time
from datetime import datetime
from decimal import Decimal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import func, select

from ..config import get_settings
from ..models import User, WebSearchRequest, WebSource
from . import websearch

PROVIDER = "gemini_google_search"
NATIVE_BASE = "https://generativelanguage.googleapis.com/v1beta"
LABEL = "웹검색 결과(외부 공개 웹 · 회사 DB 아님 · 미검증)"
TRANSPORT = None  # 시험은 httpx.MockTransport 주입. 운영은 실제 네트워크.

SPEC = {
    "name": "web_search",
    "description": ("외부 공개 웹 검색(Google 검색). 회사 DB 가 아니다. 제조사 매뉴얼·수리/점검 방법·에러 코드·제품 정보·공공기관 자료 등 "
                    "공개 정보가 필요할 때 쓴다. query 에는 장비 모델·증상·에러 코드 같은 공개 용어만 쓰고 거래처명·환자/직원 개인정보·"
                    "S/N·연락처·QC 수치는 넣지 않는다(서버가 제거한다)."),
    "schema": {"type": "object", "properties": {"query": {"type": "string", "description": "공개 웹 검색어(예: 'AFIAS-6 maintenance manual')"}},
               "required": ["query"]},
}


def availability(provider: str, settings: dict) -> dict:
    """세션 설정(체크박스)과 서버 설정을 분리해 판정한다. requested=사용자가 켰는지, available=실제 실행 가능한지."""
    s = get_settings()
    requested = bool(settings.get("web_enabled", True)) and settings.get("search_mode", "AUTO") != "INTERNAL_ONLY"
    if not requested:
        return {"requested": False, "available": False, "provider": None, "reason": "SESSION_OFF"}
    if provider == "claude":
        ok = s.web_search_provider in ("anthropic", "auto")
        return {"requested": True, "available": ok, "provider": "anthropic_web_search" if ok else None,
                "reason": "OK" if ok else "WEB_SEARCH_PROVIDER_NOT_ANTHROPIC"}
    from ..providers import test_ai
    if not s.gemini_web_search_enabled:
        return {"requested": True, "available": False, "provider": None, "reason": "GEMINI_WEB_SEARCH_ENABLED_FALSE"}
    if not test_ai.api_key("test_gemini"):
        return {"requested": True, "available": False, "provider": None, "reason": "GEMINI_KEY_MISSING"}
    return {"requested": True, "available": True, "provider": PROVIDER, "reason": "OK", "model": s.gemini_web_search_model}


def _sanitize(db, org_id, query: str) -> tuple[str, dict]:
    q, red = websearch.sanitize(db, org_id, (query or "")[:300])
    removed = dict(red["removed"])
    for n in db.scalars(select(User.name).where(User.org_id == org_id)):  # 직원 이름도 외부 질의에서 제거
        if n and len(n) >= 2 and n in q:
            q = q.replace(n, " ")
            removed["person_name"] = removed.get("person_name", 0) + 1
    q = re.sub(r"\s+", " ", q).strip()
    return q, {"removed": removed, "policy": red["policy"]}


def _domain(title: str, uri: str) -> str:
    t = (title or "").strip().lower()
    if re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", t):
        return t[:200]
    try:
        return (urlsplit(uri).hostname or "unknown")[:200]
    except ValueError:
        return "unknown"


def _parse(doc: dict) -> tuple[str, list[str], list[dict], str | None]:
    cand = (doc.get("candidates") or [{}])[0] or {}
    text = "".join(p.get("text") or "" for p in ((cand.get("content") or {}).get("parts") or []) if isinstance(p, dict)).strip()
    gm = cand.get("groundingMetadata") or {}
    queries = [q for q in gm.get("webSearchQueries") or [] if isinstance(q, str) and q.strip()]
    chunks = gm.get("groundingChunks") or []
    snippets: dict[int, list[str]] = {}
    for sup in gm.get("groundingSupports") or []:
        seg = (sup.get("segment") or {}).get("text") or ""
        for i in sup.get("groundingChunkIndices") or []:
            if seg and isinstance(i, int):
                snippets.setdefault(i, []).append(seg)
    sources = []
    for i, ch in enumerate(chunks):
        web = (ch or {}).get("web") or {}
        uri = web.get("uri")
        if not isinstance(uri, str) or not uri.startswith("https://"):
            continue
        title = (web.get("title") or "").strip() or uri
        sources.append({"url": uri[:1000], "title": title[:500], "domain": _domain(title, uri), "snippet": " ".join(snippets.get(i, []))[:500]})
    # Google 검색 제안(칩) — 약관: 그라운딩 결과는 연관 검색 제안과 함께, 수정 없이 질문한 사용자에게만 표시(P1-T9 A안)
    chip = (gm.get("searchEntryPoint") or {}).get("renderedContent")
    return text, queries, sources, (chip if isinstance(chip, str) and chip.strip() else None)


class WebSearchTool:
    """한 실행(run) 안의 웹 검색. 직접 에이전트의 _exec 가 web_search 호출을 여기로 보낸다."""

    def __init__(self, ctx, run_obj, budget):
        self.ctx, self.run, self.budget = ctx, run_obj, budget
        self.searches: list[dict] = []

    @property
    def is_mock(self) -> bool:
        return TRANSPORT is not None

    def _daily_used(self) -> int:
        start = datetime.now(ZoneInfo("Asia/Seoul")).replace(hour=0, minute=0, second=0, microsecond=0)
        return self.ctx.db.scalar(select(func.count()).select_from(WebSearchRequest).where(
            WebSearchRequest.org_id == self.ctx.user.org_id, WebSearchRequest.provider == PROVIDER,
            WebSearchRequest.is_mock.is_(False), WebSearchRequest.status.in_(("OK", "NO_RESULTS", "NOT_EXECUTED", "ERROR")),
            WebSearchRequest.created_at >= start)) or 0

    def _internal_units(self) -> dict:
        """내부 승인 QC 결과의 항목별 단위(외부 자료와 단위가 다르면 '모순'으로 표시만 — v2.4 A-5, A3)."""
        from sqlalchemy import select
        from ..direct_records import trusted
        from ..models import QcResult
        units: dict = {}
        for analyte, unit in self.ctx.db.execute(select(QcResult.analyte, QcResult.unit).where(
                trusted(QcResult), QcResult.org_id == self.ctx.user.org_id, QcResult.unit.is_not(None)).distinct().limit(500)):
            if analyte and unit:
                units.setdefault(analyte, set()).add(unit)
        return units

    def _record(self, q, redaction, status, sources, latency=None, error=None, suggestion_html=None) -> list[dict]:
        db = self.ctx.db
        req = WebSearchRequest(org_id=self.ctx.user.org_id, user_id=self.ctx.user.user_id, run_id=self.run.run_id,
                               session_id=self.run.session_id, provider=PROVIDER, is_mock=self.is_mock, sanitized_query=q or None,
                               redaction=redaction, policy_version=websearch.POLICY_VERSION, status=status, result_count=len(sources),
                               cost_usd=Decimal(str(getattr(self, "cost", 0) or 0)) if status == "OK" else Decimal("0"), latency_ms=latency, error=error)
        db.add(req)
        db.flush()
        out = []
        units = self._internal_units() if sources else {}
        for i, r in enumerate(sources):
            flags = websearch.injection_flags(r["snippet"] + " " + r["title"])
            snippet = "" if flags else r["snippet"]  # 의심 발췌는 다른 문구로 바꾸지 않고 비표시(약관: 그라운딩 결과 변경 금지)
            conf = websearch.conflicts_with_internal(r["snippet"], units) if not flags else []   # A3: 내부 승인 정본과 다르면 판단 없이 표시만
            src = WebSource(search_id=req.search_id, run_id=self.run.run_id, rank=i + 1, url=r["url"], domain=r["domain"], title=r["title"],
                            snippet=snippet, tier=websearch.tier_of(r["domain"]),
                            verification_status="BLOCKED" if flags else ("CONFLICT" if conf else "UNVERIFIED"),
                            injection_flags=flags or None, conflicts=conf or None, is_mock=self.is_mock)
            db.add(src)
            db.flush()
            out.append({"web_source_id": str(src.web_source_id), "rank": i + 1, "url": r["url"], "domain": r["domain"], "title": r["title"],
                        "snippet": snippet, "tier": src.tier, "published_at": None,
                        "retrieved_at": src.retrieved_at.isoformat() if src.retrieved_at else None,
                        "verification_status": src.verification_status, "injection_flags": flags, "conflicts": conf, "is_mock": self.is_mock,
                        "tool": "google_search", "source_kind": "GROUNDING_CHUNK"})
        self.searches.append({"search_id": str(req.search_id), "status": status, "query": q or None, "redaction": redaction,
                              "results": out, "error": error})
        if suggestion_html:  # 칩은 저장하지 않고 응답 시점 표시용 메모리에만(R2)
            from . import live
            live.put_suggestion(self.run.run_id, self.ctx.user.user_id, suggestion_html)
        return out

    def __call__(self, args: dict) -> dict:
        s = get_settings()
        raw = args.get("query") if isinstance(args, dict) else None
        if not isinstance(raw, str) or not raw.strip():
            return {"status": "ERROR", "source": "WEB_SEARCH", "message": "검색 실패: 검색어가 비어 있습니다."}
        if len(self.searches) >= s.web_search_max_per_run:
            return {"status": "LIMIT", "source": "WEB_SEARCH",
                    "message": f"이번 요청의 웹 검색 상한({s.web_search_max_per_run}회)에 도달해 더 검색하지 않았습니다. 이미 받은 결과로 답하세요."}
        q, redaction = _sanitize(self.ctx.db, self.ctx.user.org_id, raw)
        if not q:
            self._record(None, redaction, "BLOCKED", [], error="민감정보 제거 후 검색어 없음")
            return {"status": "BLOCKED", "source": "WEB_SEARCH", "redaction_removed": redaction["removed"],
                    "message": "검색 실패: 민감정보(거래처명·개인정보·S/N 등)를 빼고 나니 검색어가 남지 않아 외부 검색을 하지 않았습니다."}
        if not self.is_mock and self._daily_used() >= s.gemini_web_search_daily_limit:
            self._record(q, redaction, "LIMIT", [], error="조직 일일 웹 검색 상한")
            return {"status": "LIMIT", "source": "WEB_SEARCH",
                    "message": "검색 실패: 오늘 웹 검색 사용량 상한에 도달해 외부 검색을 하지 않았습니다(무료 범위 보호)."}
        from ..providers import test_ai
        from .. import gemini_budget   # v2.4: 웹 검색 비용도 하루 상한에 합산, 상한 후 무료 키
        model = s.gemini_web_search_model
        free_left = self._daily_used() < s.gemini_web_search_free_per_day
        lane = gemini_budget.acquire(self.ctx.user.org_id, test_ai.api_key("test_gemini"), [model],
                                     gemini_budget.estimate(model, len(q) + 500, 4096, web_queries=0 if free_left else 1),
                                     purpose="web_search", run_id=self.run.run_id, session_id=self.run.session_id)   # 지시서 §3: 예약 → 정산
        if lane["mode"] == "BLOCKED":
            self._record(q, redaction, "LIMIT", [], error="조직 하루 AI 비용 상한(무료 키 없음)")
            return {"status": "LIMIT", "source": "WEB_SEARCH",
                    "message": "검색 실패: 오늘 AI 비용 상한에 도달해 외부 검색을 하지 않았습니다. 웹에서 찾았다고 말하지 마세요."}
        key, self.cost = lane["key"], 0
        body = {"contents": [{"role": "user", "parts": [{"text": f"Google 검색으로 다음을 찾아, 찾은 출처에 근거한 핵심만 한국어로 짧게 정리하라: {q}"}]}],
                "tools": [{"google_search": {}}]}
        t0 = time.time()
        try:
            wait = min(self.budget.before_http(), 25.0)
            kw = {"transport": TRANSPORT} if TRANSPORT is not None else {}
            with httpx.Client(timeout=httpx.Timeout(wait, connect=min(10.0, wait)), **kw) as c:
                r = c.post(f"{NATIVE_BASE}/models/{model}:generateContent", json=body,
                           headers={"x-goog-api-key": key, "Content-Type": "application/json"})
            latency = int((time.time() - t0) * 1000)
            if r.status_code == 200:
                um = (r.json() or {}).get("usageMetadata") or {}
                self.cost = gemini_budget.settle(lane, self.ctx.user.org_id, model, int(um.get("promptTokenCount") or 0),
                                                 int(um.get("candidatesTokenCount") or 0) + int(um.get("thoughtsTokenCount") or 0),
                                                 web_queries=0 if free_left else 1,   # 하루 무료 구간 안은 0달러
                                                 usage_known=bool(um), purpose="web_search", run_id=self.run.run_id, session_id=self.run.session_id)
            else:
                gemini_budget.release(lane)
            if r.status_code != 200:
                reason = f"HTTP_{r.status_code}"
                self._record(q, redaction, "ERROR", [], latency, reason)
                return {"status": "ERROR", "source": "WEB_SEARCH", "query": q,
                        "message": f"검색 실패: 외부 웹 검색 서버 오류({reason}). 웹 검색 결과가 없으므로 웹에서 찾았다고 말하지 마세요."}
            text, queries, sources, chip = _parse(r.json())
        except Exception as e:  # 시간 초과·연결 오류·형식 오류(AgentError 는 상위 시간 상한 처리로 넘긴다)
            if isinstance(e, httpx.TimeoutException):   # 지시서 §3: timeout 은 이미 쓰였을 수 있어 예약액으로 보수 정산
                gemini_budget.settle(lane, self.ctx.user.org_id, model, usage_known=False, purpose="web_search", run_id=self.run.run_id)
            else:
                gemini_budget.release(lane)
            if type(e).__name__ == "AgentError":
                raise
            reason = "TIMEOUT" if isinstance(e, httpx.TimeoutException) else type(e).__name__
            self._record(q, redaction, "ERROR", [], int((time.time() - t0) * 1000), reason)
            return {"status": "ERROR", "source": "WEB_SEARCH", "query": q,
                    "message": f"검색 실패: 외부 웹 검색 실행 중 오류({reason}). 웹 검색 결과가 없으므로 웹에서 찾았다고 말하지 마세요."}
        if not queries:
            self._record(q, redaction, "NOT_EXECUTED", [], latency, "모델이 Google 검색을 실행하지 않음")
            return {"status": "NO_RESULTS", "source": "WEB_SEARCH", "query": q,
                    "message": "검색 결과 없음: 외부 검색이 실제로 실행되지 않았습니다. 웹에서 찾았다고 말하지 마세요."}
        if not sources:
            self._record(q, redaction, "NO_RESULTS", [], latency)
            return {"status": "NO_RESULTS", "source": "WEB_SEARCH", "query": q, "search_queries": queries,
                    "message": "검색 결과 없음: Google 검색은 실행했지만 출처가 반환되지 않았습니다. 웹에서 확인된 내용이 없다고 밝히세요."}
        out = self._record(q, redaction, "OK", sources, latency, suggestion_html=chip)
        summary = text[:3000]
        conflicts = [c for x in out for c in (x.get("conflicts") or [])] + websearch.conflicts_with_internal(summary, self._internal_units())
        if websearch.injection_flags(summary):
            summary = "[인젝션 의심 문구가 있어 요약을 차단했습니다 — 아래 출처 제목만 참고]"
        return {"status": "OK", "source": "WEB_SEARCH", "label": LABEL + (" [MOCK 시험 응답]" if self.is_mock else ""),
                "is_mock": self.is_mock, "query": q, "search_queries": queries, "summary": summary,
                "sources": [{"title": x["title"], "url": x["url"], "domain": x["domain"], "snippet": x["snippet"]} for x in out],
                "redaction_removed": redaction["removed"],
                **({"conflicts": conflicts} if conflicts else {}),
                "guide": "답변에서 이 내용은 '웹검색 결과'로 회사 DB 조회 결과와 구분하고 출처(제목·링크)를 붙인다. 외부 자료는 미검증이다."
                         + (" conflicts(내부 승인 자료와 단위 등이 다름)가 있으면 어느 쪽이 맞다고 판단하지 말고 '내부 자료와 다름 — 확인 필요'로 함께 알린다."
                            if conflicts else "")}

    def evidence(self) -> dict | None:
        """WebPanel(외부 자료 탭) 형식. 여러 번 검색하면 결과를 합친다."""
        if not self.searches:
            return None
        last = self.searches[-1]
        results = [r for x in self.searches for r in x["results"]]
        status = "OK" if any(x["status"] == "OK" for x in self.searches) else last["status"]
        removed: dict = {}
        for x in self.searches:
            for k, v in ((x.get("redaction") or {}).get("removed") or {}).items():
                removed[k] = removed.get(k, 0) + v
        return {"status": status, "is_mock": self.is_mock, "provider": PROVIDER, "model_id": get_settings().gemini_web_search_model,
                "query": " | ".join(x["query"] for x in self.searches if x["query"]) or None, "redaction": {"removed": removed},
                "results": results, "count": len(results), "searches": len(self.searches),
                "search_suggestions_at_response_only": True,  # 칩은 응답 시점에만 표시(저장 안 함, R2)
                "error": next((x["error"] for x in reversed(self.searches) if x["error"] and x["status"] != "OK"), None) if status != "OK" else None}


def standalone_search(db, user, query: str) -> dict:
    """대화 실행 밖 단독 웹 검색(Hermes 사후 검증용 web_check). 같은 정제·일일 상한·기록 규칙을 그대로 쓴다."""
    from types import SimpleNamespace

    class _Budget:
        def before_http(self):
            return 25.0

    tool = WebSearchTool(SimpleNamespace(db=db, user=user), SimpleNamespace(run_id=None, session_id=None), _Budget())
    return tool({"query": query})
