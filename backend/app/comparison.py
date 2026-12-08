"""장비 비교검사(Owner 2026-12-08): 업로드 시트(타 기관 결과 vs 원내 결과)를 열 매핑대로 구조화해 저장.

- 데이터 통합 관리의 열 매핑 화면(record_type=COMPARISON)에서 '매핑 저장·재적용'을 누르면 이 모듈이 시트를 읽는다.
- 한 시트에 검체(환자)가 여러 명이면 머리글이 다시 나오거나 '…님' 줄이 나올 때마다 새 검체로 나눈다.
- **환자 이름·나이 등 개인정보는 저장하지 않는다.** 검체는 '검체 1, 2…' 순번으로만 구분한다.
- 같은 시트를 다시 적용하면 이전 묶음은 VOID(보존) 처리하고 새로 만든다(이력 유지).
- 숫자·참고치를 해석해 차이(원내−외부)·차이율·참고치 안 여부를 계산한다. 해석할 수 없는 값은 원문만 남긴다(지어내지 않음).
"""
import re
from decimal import Decimal, InvalidOperation

from sqlalchemy import select

from .audit import audit
from .models import ComparisonResult, ComparisonStudy

NUM = re.compile(r"[-+]?\d+(?:[.,]\d+)?")
PERSON = re.compile(r"(님\s*$|님\s*\(|^\s*\S+\s*\(\d{1,3}\)\s*님?)")
TITLE_HINT = re.compile(r"(비교|결과\s*비교|비교\s*검사)")


def num(v) -> Decimal | None:
    if v is None:
        return None
    s = str(v).strip().replace(",", "")
    if not re.fullmatch(r"[-+]?\d+(?:\.\d+)?", s):
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def parse_range(raw) -> tuple[Decimal | None, Decimal | None]:
    """'6.60 ~ 8.30' / '≤40' / '<40' / '≥10' / '>10' → (하한, 상한). 모르면 (None, None)."""
    if raw is None:
        return None, None
    s = str(raw).replace(",", "").strip()
    nums = [Decimal(x) for x in NUM.findall(s)]
    if re.search(r"[~\-–]", s) and len(nums) == 2 and not s.startswith("-"):
        return nums[0], nums[1]
    if nums and re.match(r"^\s*(≤|<=|<|이하)", s) or (nums and s.endswith("이하")):
        return None, nums[0]
    if nums and re.match(r"^\s*(≥|>=|>|이상)", s) or (nums and s.endswith("이상")):
        return nums[0], None
    return None, None


def _in(v, lo, hi):
    if v is None or (lo is None and hi is None):
        return None
    return (lo is None or v >= lo) and (hi is None or v <= hi)


def _cell(cells, i):
    if i is None or i >= len(cells):
        return None
    v = cells[i]
    v = None if v is None else str(v).strip()
    return v or None


def import_sheet(db, doc, mapping, rows, user) -> int:
    """매핑된 시트 → comparison_studies(검체별) + comparison_results(항목별). 반환: 저장한 결과 행 수."""
    m = mapping.mapping or {}
    hdr_texts = {str(h).strip() for h in (mapping.headers or []) if h}
    for old in db.scalars(select(ComparisonStudy).where(ComparisonStudy.document_id == doc.document_id,
                                                       ComparisonStudy.sheet_name == mapping.sheet_name, ComparisonStudy.status == "ACTIVE")):
        old.status = "VOID"   # 재적용: 이전 묶음 보존, 새로 만든다
    title = None
    from .models import SourceRow
    for pre in db.scalars(select(SourceRow).where(SourceRow.document_id == doc.document_id, SourceRow.sheet_name == mapping.sheet_name,
                                                  SourceRow.row_no <= (mapping.header_row or 0)).order_by(SourceRow.row_no)):
        t = [str(c).strip() for c in (pre.cells or []) if c not in (None, "")]
        if len(t) == 1 and TITLE_HINT.search(t[0]) and not PERSON.search(t[0]):
            title = t[0][:300]   # 머리글 위 시트 제목(환자 줄은 건너뜀)
            break
    studies, n = [], 0
    cur = None
    instrument = None
    sample_no = 0

    def new_study():
        nonlocal sample_no, cur
        sample_no += 1
        cur = ComparisonStudy(org_id=doc.org_id, document_id=doc.document_id, mapping_id=mapping.mapping_id, sheet_name=mapping.sheet_name,
                              sample_no=sample_no, sample_label=f"검체 {sample_no}", title=title, external_lab=external_lab,
                              created_by=user.user_id if user else None)
        db.add(cur)
        db.flush()
        studies.append(cur)
        cur._seq = 0  # noqa: SLF001

    ext_hdr = (mapping.headers or [None] * 0)
    external_lab = None
    ei = m.get("external_value")
    if ei is not None and ei < len(ext_hdr) and ext_hdr[ei]:
        external_lab = re.sub(r"\s*결과\s*$", "", str(ext_hdr[ei])).strip() or None   # '이원결과' → '이원'
    for r in rows:
        cells = r.cells or []
        texts = [str(c).strip() for c in cells if c not in (None, "")]
        if not texts:
            continue
        joined = " ".join(texts)
        if set(texts) & hdr_texts and len(set(texts) & hdr_texts) >= 2:   # 머리글이 다시 나오면 다음 검체
            cur = None
            continue
        if len(texts) == 1 and PERSON.search(texts[0]):                   # '홍길동(14)님' → 새 검체(이름은 저장 안 함)
            cur = None
            continue
        if len(texts) == 1 and TITLE_HINT.search(texts[0]):               # 시트 제목
            title = texts[0][:300]
            continue
        analyte = _cell(cells, m.get("analyte"))
        ext_raw, int_raw = _cell(cells, m.get("external_value")), _cell(cells, m.get("internal_value"))
        if not analyte or (ext_raw is None and int_raw is None):
            continue
        inst = _cell(cells, m.get("instrument"))
        if inst:
            instrument = inst   # 병합 셀: 위 값 이어 쓰기
        if cur is None:
            new_study()
        if instrument and not cur.instrument:
            cur.instrument = instrument[:200]
        ref = _cell(cells, m.get("reference_range"))
        lo, hi = parse_range(ref)
        ev, iv = num(ext_raw), num(int_raw)
        diff = (iv - ev) if ev is not None and iv is not None else None
        pct = (diff / ev * 100).quantize(Decimal("0.01")) if diff is not None and ev not in (None, 0) else None
        cur._seq += 1  # noqa: SLF001
        db.add(ComparisonResult(study_id=cur.study_id, org_id=doc.org_id, seq=cur._seq, source_row=r.row_no, instrument=instrument,
                                analyte=analyte[:200], hl_flag=_cell(cells, m.get("hl_flag")), dp_flag=_cell(cells, m.get("dp_flag")),
                                external_raw=(ext_raw or None) and ext_raw[:60], external_value=ev,
                                internal_raw=(int_raw or None) and int_raw[:60], internal_value=iv,
                                unit=(_cell(cells, m.get("unit")) or None) and _cell(cells, m.get("unit"))[:40],
                                reference_raw=(ref or None) and ref[:80], reference_low=lo, reference_high=hi,
                                diff=diff, diff_pct=pct, external_in_range=_in(ev, lo, hi), internal_in_range=_in(iv, lo, hi)))
        n += 1
    db.flush()
    audit(db, org_id=doc.org_id, actor_id=user.user_id if user else None, action="comparison.import", target_type="document",
          target_id=doc.document_id, detail={"sheet": mapping.sheet_name, "studies": len(studies), "results": n})
    return n


def study_dict(db, s: ComparisonStudy, with_results=False) -> dict:
    from .models import Customer, Device, Document
    c = db.get(Customer, s.customer_id) if s.customer_id else None
    d = db.get(Device, s.device_id) if s.device_id else None
    doc = db.get(Document, s.document_id) if s.document_id else None
    out = {"study_id": str(s.study_id), "sample_label": s.sample_label, "title": s.title, "external_lab": s.external_lab,
           "instrument": s.instrument, "customer_id": str(s.customer_id) if s.customer_id else None, "customer": c.canonical_name if c else None,
           "device_id": str(s.device_id) if s.device_id else None, "device": f"{d.model} {d.serial_no}" if d else None,
           "study_date": s.study_date.isoformat() if s.study_date else None, "status": s.status,
           "document": {"document_id": str(doc.document_id), "filename": doc.filename} if doc else None, "sheet": s.sheet_name,
           "created_at": s.created_at.isoformat()}
    if with_results:
        rows = db.scalars(select(ComparisonResult).where(ComparisonResult.study_id == s.study_id).order_by(ComparisonResult.seq)).all()
        f = lambda v: str(v.normalize()) if v is not None else None  # noqa: E731
        out["results"] = [{"seq": r.seq, "analyte": r.analyte, "hl": r.hl_flag, "dp": r.dp_flag, "external": r.external_raw, "internal": r.internal_raw,
                           "unit": r.unit, "reference": r.reference_raw, "diff": f(r.diff), "diff_pct": f(r.diff_pct),
                           "external_in_range": r.external_in_range, "internal_in_range": r.internal_in_range, "source_row": r.source_row}
                          for r in rows]
    return out
