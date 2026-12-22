"""직접 대화 답변 사실 검증(지시서 §6, 2026-12-16) — AI 답을 고쳐 쓰지 않고, 회사 DB 주장만 실제 도구 결과와 대조한다.

- 대조 대상(회사 DB 주장): 기록 번호(SR-·DOC-·CS-·CUS-·EQ-·MC-·VF-·NOSN-), 'N건/N대' 같은 집계 수, 등록·변경 완료 주장.
- 근거: 이번 실행의 도구 결과 전체 + 이전 대화(직원·AI 가 이미 말한 번호는 지어낸 것이 아님).
- 근거 없는 기록 번호 → 모델에게 한 번 되돌려 확인/삭제 요청(FACT_CHECK). 그래도 남으면 verification FAIL + 화면 경고.
- 집계 수 불일치는 경고(WARN)만 — 일반 설명·추론 문장까지 규칙으로 막지 않는다(기존 규칙 엔진 채팅으로 되돌리지 않음).
- 답의 출처 유형을 구분해 기록: COMPANY_DB · MANUFACTURER · STAFF_REPORT · WEB · TOOL_ACTION · INFERENCE · GENERAL.
"""
from __future__ import annotations

import json
import re

ID_RE = re.compile(r"(?<![A-Za-z0-9])(SR|DOC|CS|CUS|EQ|MC|VF|NOSN)-(\d{3,6})(?![0-9])")
COUNT_RE = re.compile(r"(?<![\d.,])(\d{1,3}(?:,\d{3})+|\d+)\s*(건|대)(?!상|응|표|비|학|강|략|한)")
INFER_RE = re.compile(r"(추정|가능성|것\s*같|일\s*수\s*있|로\s*보입니다|의심)")
MANUAL_TOOLS = {"search_manuals", "read_manual_page", "show_source_pages"}
STAFF_TOOLS = {"search_shared_knowledge", "search_consultations", "get_my_questions"}
FACT_CHECK = ("[서버 확인] 방금 답에 나온 기록 번호 {ids} 는 이번 대화에서 실제로 조회한 결과에 없습니다. "
              "필요하면 도구로 조회해 확인하고, 확인되지 않는 번호는 빼거나 '확인 필요'라고 사실대로 답하세요.")


def ids_in(text: str) -> set[str]:
    return {f"{p}-{n}" for p, n in ID_RE.findall(text or "")}


def _hay(trace: list, context: str) -> str:
    return json.dumps([t.get("result") for t in trace], ensure_ascii=False, default=str) + "\n" + (context or "")


def _numbers(trace: list) -> set[int]:
    out: set[int] = set()

    def walk(v):
        if isinstance(v, bool):
            return
        if isinstance(v, int):
            out.add(v)
        elif isinstance(v, float) and v.is_integer():
            out.add(int(v))
        elif isinstance(v, str):
            out.update(int(x.replace(",", "")) for x in re.findall(r"\d{1,3}(?:,\d{3})+|\d+", v)[:50])
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            out.add(len(v))
            for x in v:
                walk(x)
    for t in trace:
        walk(t.get("result"))
    return out


def unbacked_ids(answer: str, trace: list, context: str = "") -> list[str]:
    hay = _hay(trace, context)
    return sorted(i for i in ids_in(answer) if i not in hay)


def context_text(msgs: list) -> str:
    """이전 대화(이번 답 이전) 문자열 — 직원·AI 가 이미 말한 번호는 근거로 본다."""
    out = []
    for m in msgs or []:
        c = m.get("content")
        out.append(c if isinstance(c, str) else json.dumps(c, ensure_ascii=False, default=str))
    return "\n".join(out)


def check(answer: str, trace: list, context: str = "", web_sources: list | None = None, write_claim: bool = False) -> dict:
    db_tools = [t for t in trace if t.get("tool") not in ("web_search", "web_check")
                and (t.get("result") or {}).get("status") in ("OK", "EMPTY", "NEEDS_CONFIRMATION")]
    used = {t.get("tool") for t in db_tools}
    bad_ids = unbacked_ids(answer, trace, context)
    nums = _numbers(trace) if db_tools else set()
    counts = sorted({int(n.replace(",", "")) for n, _u in COUNT_RE.findall(answer or "")})
    bad_counts = [n for n in counts if db_tools and n not in nums and n > 1]
    types = []
    if used - MANUAL_TOOLS - STAFF_TOOLS:
        types.append("COMPANY_DB")
    if used & MANUAL_TOOLS:
        types.append("MANUFACTURER")
    if used & STAFF_TOOLS:
        types.append("STAFF_REPORT")
    if web_sources or any(t.get("tool") in ("web_search", "web_check") for t in trace):
        types.append("WEB")
    from .direct_agent import WRITE_TOOLS
    if any(t.get("tool") in WRITE_TOOLS and (t.get("result") or {}).get("status") == "OK" for t in trace):
        types.append("TOOL_ACTION")
    if INFER_RE.search(answer or ""):
        types.append("INFERENCE")
    types.append("GENERAL")
    claims = bool(ids_in(answer) or (counts and db_tools))
    if bad_ids or write_claim:
        status = "FAIL"
    elif bad_counts:
        status = "WARN"
    elif claims:
        status = "PASS"
    else:
        status = "NO_DB_CLAIMS"
    return {"status": status, "mode": "DIRECT_AGENT_FACTCHECK", "source_types": types,
            "checked": {"record_ids": sorted(ids_in(answer)), "counts": counts, "db_tools": sorted(used)},
            "unbacked_ids": bad_ids, "unbacked_counts": bad_counts, "unbacked_write_claim": bool(write_claim),
            "note": "회사 DB 주장(기록 번호·건수·완료 주장)만 이번 조회 결과와 대조 — 일반 설명·추론은 대조 대상 아님"}
