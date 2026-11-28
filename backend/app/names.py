"""거래처명 정규화 규칙 (PROPOSED, Owner 2026-02-06 Master·매출명세 실자료 기준).

같은 거래처로 '정확히' 볼 수 있는 표기 차이만 제거한다. 글자 유사도에 의한 병합은 하지 않는다(A2/A7).
- 공백 제거
- 끝의 '*' 표시 제거 (예: '○○의원*')
- 앞의 '연도(4자리)+짧은 표시+_' 접두어 제거 (예: '2022나우_○○병원')
"""
import re

_PREFIX = re.compile(r"^\d{4}[^_]{0,6}_")


def normalize_name(s: str | None) -> str:
    s = str(s or "").strip()
    s = re.sub(r"\*+$", "", s).strip()
    s = _PREFIX.sub("", s)
    return re.sub(r"\s+", "", s).lower()
