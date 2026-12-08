"""업무 완료 상태 (A18 §2.7 Task Completion Verification, 인터뷰 13 · REC-02).

사실 정확성 검증과 분리된 '요청을 실제로 수행했는가' 판정. 모델 답변 문장이 아니라 이번 실행에서 서버가 실제로 실행한 도구 기록과
결과 건수로만 정한다(결정론, 외부 호출 없음). 사실 검증기를 되살리는 것이 아니며 답변 본문은 바꾸지 않는다.

상태: COMPLETED 완료 · PARTIAL 부분 완료 · NEEDS_CONFIRMATION 확인 필요 · PENDING_APPROVAL 승인 대기 ·
      NO_RESULTS 검색 결과 없음 · FAILED 실행 실패 · NOT_EXECUTED 조회 미실행 · None(일반 대화, 표시 없음)
- 검색을 하지 않고 되물은 답변은 NEEDS_CONFIRMATION(조회 미실행) — 사실 오류가 없어도 완료로 표시하지 않는다.
- 실제 검색했으나 결과 0건(NO_RESULTS)과 검색 미실행(NOT_EXECUTED/NEEDS_CONFIRMATION)을 구분한다.
- 요청 수량(예: 5곳)보다 결과가 적으면 실제 결과만 준 것으로 완료 + 'requested/returned' 기록(원문 §2.6).
"""
import re

LABEL = {"COMPLETED": "완료", "PARTIAL": "부분 완료", "NEEDS_CONFIRMATION": "확인 필요", "PENDING_APPROVAL": "승인 대기",
         "NO_RESULTS": "검색 결과 없음", "FAILED": "실행 실패", "NOT_EXECUTED": "조회 미실행"}
APPROVAL_TOOLS = {"draft_master_change", "save_customer_note", "save_web_finding", "propose_record_registration", "propose_schedule"}
NON_TASK_TOOLS = {"save_personal_memory", "ask_hermes", "web_search"}
_OK, _EMPTY, _FAIL = {"OK"}, {"EMPTY", "NO_MATCH", "NOT_FOUND"}, {"ERROR", "DENIED", "FAILED", "TIMEOUT"}
_REQUEST = re.compile(r"(알려|찾아|검색|조회|목록|보여|뽑아|확인해|몇\s*(곳|군데|대|개|건|명)|어디|누구|있어\?|있나)")
_COUNT = re.compile(r"(\d{1,3})\s*(곳|군데|개|대|건|명|군데만|곳만)")


def _asks_back(answer: str) -> bool:
    tail = (answer or "").strip()[-160:]
    return "?" in tail or bool(re.search(r"(할까요|인가요|맞나요|맞습니까|어느\s*\S+\s*(인가요|말씀)|선택해|알려\s*주세요|확인해\s*주세요)", tail))


def _total(t: dict) -> int | None:
    r = t.get("result") if isinstance(t.get("result"), dict) else {}
    for k in ("total_count", "total"):
        if isinstance(r.get(k), int):
            return r[k]
    recs = r.get("records")
    return len(recs) if isinstance(recs, list) else None


def classify(trace: list, answer: str, user_text: str) -> dict | None:
    tools = [t for t in (trace or []) if t.get("tool") not in NON_TASK_TOOLS]
    asked = _asks_back(answer)
    requested = _COUNT.search(user_text or "")
    req_n = int(requested.group(1)) if requested else None
    base = {"tools": [t.get("tool") for t in tools], "requested": req_n}
    if not tools:
        if asked:
            return base | {"state": "NEEDS_CONFIRMATION", "note": "조회 미실행 — 사용자 확인을 물음"}
        if _REQUEST.search(user_text or ""):
            return base | {"state": "NOT_EXECUTED", "note": "요청에 대한 회사 DB 조회를 실행하지 않음"}
        return None
    st = [str(t.get("status") or (t.get("result") or {}).get("status") or "").upper() for t in tools]
    if any(t.get("tool") in APPROVAL_TOOLS and s in _OK for t, s in zip(tools, st)) or "AWAITING_CONFIRMATION" in st or any(
            t.get("tool") == "submit_master_change" and s in _OK and "승인 대기" in str(t.get("result")) for t, s in zip(tools, st)):
        return base | {"state": "PENDING_APPROVAL", "note": "제안·요청 생성 — 승인 후 반영"}
    if any(s == "AMBIGUOUS" for s in st) and asked:
        return base | {"state": "NEEDS_CONFIRMATION", "note": "후보가 여러 개라 선택 필요"}
    ok = [t for t, s in zip(tools, st) if s in _OK]
    if not ok:
        if all(s in _EMPTY or s == "PENDING_ONLY" for s in st):
            note = "확정 결과 0건 — 검수 대기 참고 자료만 있음" if "PENDING_ONLY" in st else "조회 실행, 결과 0건"
            return base | {"state": "NO_RESULTS", "note": note}
        if any(s in _FAIL for s in st):
            return base | {"state": "FAILED", "note": "조회 실패·권한 거부"}
        return base | {"state": "NEEDS_CONFIRMATION", "note": "조회 결과 확인 필요"}
    last = _total(ok[-1])
    out = base | {"returned": last}
    if any(s in _FAIL for s in st):
        return out | {"state": "PARTIAL", "note": "일부 조회 실패"}
    if asked and req_n and (last or 0) > 0:
        return out | {"state": "NEEDS_CONFIRMATION", "note": "결과가 있는데 다시 물음"}
    note = f"요청 {req_n}, 실제 {last}" if req_n and last is not None and last < req_n else ""
    return out | {"state": "COMPLETED", "note": note}
