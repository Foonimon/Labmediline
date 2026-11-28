"""설치 장비 원본 일관성 점검 (Owner 2026-11-28 지적: 제조사·장비명 매칭 의심).

2026-02-06 Master RAW DATA 실측: 1,770행 중 275행(84개 병원)에서 '장비구분'과 '장비명' 분류어가 서로 맞지 않음
(예: 장비구분=원심분리기·제조사=DLAB 인데 장비명=뇨화학분석기). S/N 은 장비명과 맞는 경우가 많아(예: A1Care ↔ A1C… S/N)
장비구분·제조사 열이 어긋난 것으로 추정 — 자동 수정하지 않고 '원본 확인 필요'로 표시만 한다(정본 변경은 정정 요청·승인으로).

판정: 조직 전체에서 장비구분별로 가장 많이 쓰인 장비명 분류어(쉼표 앞)를 기대값으로 보고, 다르면 불일치.
(PROPOSED — 소수 사례만 있는 장비구분은 기대값이 불안정하므로 3건 미만이면 판정하지 않음)
"""
import collections

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Device

MIN_SUPPORT = 3


def model_class(model: str | None) -> str:
    return (model or "").split(",")[0].strip()


def expected_map(db: Session, org_id) -> dict[str, str]:
    pairs = collections.Counter()
    for model, attrs in db.execute(select(Device.model, Device.attributes).where(Device.org_id == org_id)):
        cat = str((attrs or {}).get("category") or "").strip()
        if cat:
            pairs[(cat, model_class(model))] += 1
    best: dict[str, tuple[str, int]] = {}
    for (cat, cls), n in pairs.items():
        if cat not in best or n > best[cat][1]:
            best[cat] = (cls, n)
    return {cat: cls for cat, (cls, n) in best.items() if n >= MIN_SUPPORT}


def check(device: Device, emap: dict[str, str]) -> dict | None:
    cat = str((device.attributes or {}).get("category") or "").strip()
    exp = emap.get(cat)
    if not cat or not exp or exp == model_class(device.model):
        return None
    return {"code": "SRC-CAT", "message": f"원본 장비구분 '{cat}'과 장비명 분류 '{model_class(device.model)}'이 맞지 않음 — 제조사·장비구분 열 확인 필요",
            "category": cat, "expected_class": exp}
