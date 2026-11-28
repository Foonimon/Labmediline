"""거래처명 정규화 규칙 (PROPOSED, Owner 2026-02-06 Master·매출명세 실자료 기준).

같은 거래처로 '정확히' 볼 수 있는 표기 차이만 제거한다. 글자 유사도에 의한 병합은 하지 않는다(A2/A7).
- 공백 제거
- 끝의 '*' 표시 제거 (예: '○○의원*')
- 앞의 '연도(4자리)+짧은 표시+_' 접두어 제거 (예: '2022나우_○○병원')
- 앞의 괄호 표시 제거 (예: '(서진)○○병원', '(의)○○의료재단 ○○병원') — Owner 2026-11-28 실자료
"""
import re

_PREFIX = re.compile(r"^\d{4}[^_]{0,6}_")
_TAG = re.compile(r"^[(（][^)）]{1,6}[)）]\s*")


def normalize_name(s: str | None) -> str:
    s = str(s or "").strip()
    s = re.sub(r"\*+$", "", s).strip()
    s = _PREFIX.sub("", s)
    s = _TAG.sub("", s)
    return re.sub(r"\s+", "", s).lower()


def display_forms(name: str) -> list[str]:
    """채팅·검색에서 직원이 실제로 부를 이름 후보: 표시(연도 접두어·괄호 표시·밑줄 앞 회사 표시·끝 *)를 뗀 이름,
    재단·법인명 뒤에 병원명이 붙은 경우 마지막 병원명(…병원/의원/센터/클리닉)."""
    s = re.sub(r"\*+$", "", str(name or "").strip()).strip()
    s = _TAG.sub("", _PREFIX.sub("", s)).strip()
    if "_" in s:  # '서진메디칼_지씨쎌_○○병원' 처럼 회사·계약 표시가 밑줄로 앞에 붙은 경우 마지막 부분
        s = s.rsplit("_", 1)[1].strip() or s
    out = [s] if s else []
    parts = s.split()
    if len(parts) >= 2 and re.search(r"(병원|의원|센터|클리닉|검진원)$", parts[-1]) and len(parts[-1]) >= 4:
        out.append(parts[-1])
    return out
