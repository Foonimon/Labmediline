"""규칙 점수 (score-0.1.0-proposal). 기획서 v2.2 §12 제안 배점.

100점 기준: 원본 일치 30, 검색 20, 맥락 15, 추출 15, 출처 10, 일관성 10.
적용 항목만 분모로 환산. N/A(적용 불가)와 NOT_RUN(미평가)을 구분한다.
중요 오류(CRITICAL)는 점수와 무관하게 차단한다.
"""
from decimal import ROUND_HALF_UP, Decimal

SCORING_VERSION = "score-0.1.0-proposal"
WEIGHTS = {"source_match": 30, "retrieval": 20, "context": 15, "extraction": 15, "provenance": 10, "consistency": 10}
LABELS = {"source_match": "원본 일치", "retrieval": "검색", "context": "맥락", "extraction": "추출", "provenance": "출처", "consistency": "일관성"}
CATEGORY_OF = {"WEB": "retrieval", "NUM": "source_match", "HAL": "source_match", "RET": "retrieval", "CTX": "context", "EXT": "extraction",
               "SRC": "provenance", "CON": "consistency", "ENT": "consistency", "DUP": "consistency", "SEC": "consistency", "SYS": "consistency"}
PENALTY = {"CRITICAL": 1.0, "MAJOR": 0.5, "MINOR": 0.1}
# 수입/대화 기록 후보 검증에는 검색·맥락 항목이 적용되지 않는다 (개인 에이전트 실행 평가 대상, 후속 6단계)
NOT_APPLICABLE = {"retrieval", "context"}


# 개인 에이전트 실행(AGENT_RUN) 평가: 추출·출처(후보 생성 단계)는 해당 없음, 검색·맥락·원본일치·일관성 적용
RUN_NOT_APPLICABLE = {"extraction", "provenance"}


def score(findings, not_applicable: set | None = None) -> dict:
    na = NOT_APPLICABLE if not_applicable is None else not_applicable
    breakdown = {}
    for cat, w in WEIGHTS.items():
        if cat in na:
            breakdown[cat] = {"label": LABELS[cat], "weight": w, "status": "N/A", "score": None}
            continue
        pen = 0.0
        for f in findings:
            if CATEGORY_OF.get(f.category) == cat:
                pen += PENALTY[f.severity]
        s = max(0.0, w * (1 - min(1.0, pen)))
        breakdown[cat] = {"label": LABELS[cat], "weight": w, "status": "SCORED", "score": round(s, 2)}
    applicable = [b for b in breakdown.values() if b["status"] == "SCORED"]
    denom = sum(b["weight"] for b in applicable)
    total = Decimal(str(sum(b["score"] for b in applicable) / denom * 100)).quantize(Decimal("0.01"), ROUND_HALF_UP) if denom else None
    critical = any(f.severity == "CRITICAL" for f in findings)
    blocking = critical or any(f.severity == "MAJOR" for f in findings)
    if critical:
        grade = "BLOCKED"
    elif total is None:
        grade = "N/A"
    elif total >= 90:
        grade = "REVIEWABLE"  # 90점 이상 검토 가능 (제안)
    elif total >= 70:
        grade = "NEEDS_FIX"  # 70~89 보완 (제안)
    else:
        grade = "FAIL"
    return {"total": total, "breakdown": breakdown, "grade": grade, "blocking": blocking, "critical": critical}
