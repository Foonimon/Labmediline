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


def verify(text: str, evidence: dict, extra_allowed: set | None = None) -> dict:
    nums, codes = _evidence_tokens(evidence)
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

        if (bad_codes or bad_nums) and flag("verifier.block_unknown_numbers"):
            unknown_codes |= bad_codes
            unknown_nums |= bad_nums
            blocked.append(sent.strip())
            out_lines.append("[검증 차단: 근거 없는 수치/기록 ID가 포함된 문장] ")
        else:
            out_lines.append(sent)
    return {"version": VERIFIER_VERSION, "status": "WARN" if blocked else "PASS", "blocked_sentences": blocked,
            "unknown_numbers": sorted(unknown_nums), "unknown_citations": sorted(unknown_codes), "text": "".join(out_lines)}
