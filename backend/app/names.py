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


_MODEL_SEP = re.compile(r"[\s\-_./·]+")


def model_key(m: str | None) -> str:
    """장비 모델 비교 키(지시서 §8.3 — 의미 검색·지식 그래프·배정 추천 공통). 공백·하이픈·밑줄·점·슬래시만 무시하고
    글자·숫자는 그대로 비교: BS-360S = BS360S = 'bs 360s', BS-360S ≠ BS-360E."""
    return _MODEL_SEP.sub("", str(m or "").strip()).upper()[:100]


_HANGUL_WORD = re.compile(r"[가-힣]+")
_MODEL_PUNCT = re.compile(r"[,()\[\]{}:;|]")


def model_core_key(m: str | None) -> str:
    """분류명(생화학분석기·면역분석기 등 한글 장비 분류)·괄호·쉼표를 뺀 모델 코드 비교 키.
    '생화학분석기, BS-360S' = 'BS-360S' = 'bs 360s' → BS360S. 끝 글자가 다르면 다른 장비: BS360S ≠ BS360E."""
    s = _MODEL_PUNCT.sub(" ", _HANGUL_WORD.sub(" ", str(m or "")))
    return model_key(s)


def same_model(written: str | None, registered: str | None) -> bool:
    """원문 모델이 등록 모델과 같은 장비인지(검증 ENT-04 추론 일치). 원문에 분류명이 빠졌거나 띄어쓰기·하이픈만 다르면 같은 장비.
    모델 코드가 없으면(분류명만 적힘) 같다고 보지 않는다 — 추론할 근거가 없음."""
    w, r = model_core_key(written), model_core_key(registered)
    return bool(w) and w == r


INST = re.compile(r"(병원|의원|센터|클리닉|검진원|의료원|내과|외과|소아과|이비인후과|산부인과|정형외과)$")


def display_forms(name: str) -> list[str]:
    """채팅·검색에서 직원이 실제로 부를 이름 후보: 표시(연도 접두어·괄호 표시·밑줄 회사/용도 표시·끝 *)를 뗀 이름,
    재단·법인명 뒤에 병원명이 붙은 경우 마지막 병원명, 앞 영문 약칭을 뗀 병원명(JS노송병원 → 노송병원)."""
    s = re.sub(r"\*+$", "", str(name or "").strip()).strip()
    s = _TAG.sub("", _PREFIX.sub("", s)).strip()
    if "_" in s:  # '회사_○○병원'(앞 회사 표시) 또는 '○○병원_시약'(뒤 용도 표시): 기관명으로 끝나는 부분을 쓴다
        parts = [x.strip() for x in s.split("_") if x.strip()]
        inst = [x for x in parts if INST.search(x)]
        s = (inst[-1] if inst else parts[-1]) if parts else s
    out = [s] if s else []
    parts = s.split()
    if len(parts) >= 2 and INST.search(parts[-1]) and len(parts[-1]) >= 4:
        out.append(parts[-1])
    last = out[-1] if out else ""
    m = re.match(r"^[A-Za-z]{1,4}\s*([가-힣].+)$", last)
    if m and INST.search(m.group(1)) and len(m.group(1)) >= 4:
        out.append(m.group(1))
    return list(dict.fromkeys(out))
