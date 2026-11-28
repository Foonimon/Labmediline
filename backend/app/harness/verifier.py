"""응답 검증기 (verifier-0.1.0): 모델/수동 응답의 수치·기록 ID 를 실제 조회 결과(evidence)와 대조.
근거 없는 수치·가짜 인용이 포함된 문장은 차단 표시한다."""
import json
import re

VERIFIER_VERSION = "verifier-0.1.0"
CODE_RE = re.compile(r"\b(?:SR|DOC|VF)-\d{2,}\b")
NUM_RE = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w.])")


def _evidence_tokens(evidence: dict) -> tuple[set, set]:
    blob = json.dumps(evidence, ensure_ascii=False)
    nums = set(NUM_RE.findall(blob))
    for t in re.findall(r"\d+(?:\.\d+)?", blob):
        nums.add(t)
    return nums, set(CODE_RE.findall(blob))


def entity_tokens(evidence: dict) -> set[str]:
    """회사 고유 대상(거래처명·장비 모델·S/N) 표기 — 이 표기가 들어간 문장의 근거 없는 수치는 회사 사실 주장으로 보고 차단."""
    toks = set()
    ctx = evidence.get("context") or {}
    for k in ("customer_name",):
        if ctx.get(k):
            toks.add(str(ctx[k]).split(" (")[0])
    for d in ((evidence.get("profile") or {}).get("records") or []):
        toks.add(str(d.get("serial_no") or ""))
        toks.add(str(d.get("model") or "").split(",")[-1].strip())
    for k in ("service_history", "consultations", "similar_cases"):
        for r in ((evidence.get(k) or {}).get("records") or []):
            toks.add(str(r.get("customer_name") or ""))
    return {t for t in toks if len(t) >= 3}


def verify(text: str, evidence: dict, extra_allowed: set | None = None, conversational: bool = False) -> dict:
    """conversational=True(외부 AI 대화형): 거래처·장비 표기가 있는 문장(회사 사실 주장)의 근거 없는 수치·가짜 기록 코드만 차단하고,
    일반 지식 문장의 수치는 남기되 '근거 DB 밖 수치'로 기록만 한다."""
    nums, codes = _evidence_tokens(evidence)
    ents = entity_tokens(evidence) if conversational else set()
    noted: set = set()
    nums |= extra_allowed or set()
    blocked, unknown_nums, unknown_codes = [], set(), set()
    out_lines = []
    for sent in re.split(r"(?<=[.!?。\n])", text):
        if not sent.strip():
            out_lines.append(sent)
            continue
        bad_codes = {c for c in CODE_RE.findall(sent) if c not in codes}
        bad_nums = {n for n in NUM_RE.findall(re.sub(CODE_RE, "", sent)) if n not in nums and n.lstrip("-") not in nums}
        from .versions import flag

        company_claim = (not conversational) or bad_codes or any(e in sent for e in ents) or re.search(r"(대|건|곳|개)\b|거래처|장비|S/N|시리얼|이력", sent)
        if bad_nums and not bad_codes and conversational and not company_claim:
            noted |= bad_nums
            out_lines.append(sent)
            continue
        if (bad_codes or bad_nums) and flag("verifier.block_unknown_numbers"):
            unknown_codes |= bad_codes
            unknown_nums |= bad_nums
            blocked.append(sent.strip())
            out_lines.append("[검증 차단: 근거 없는 수치/기록 ID가 포함된 문장] ")
        else:
            out_lines.append(sent)
    return {"version": VERIFIER_VERSION, "status": "WARN" if blocked else "PASS", "blocked_sentences": blocked,
            "unknown_numbers": sorted(unknown_nums), "unknown_citations": sorted(unknown_codes), "text": "".join(out_lines),
            "general_numbers": sorted(noted), "mode": "conversational" if conversational else "strict"}
