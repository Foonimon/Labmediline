"""매출명세서(건별) Excel → sales_lines 참고 적재 (Owner 2026-11-28: 운영 DB 시연용으로 함께 적재).

- 참고 자료: 검증·승인 워크플로 없음. 업무 판단 정본은 승인된 거래처·장비·서비스 이력.
- 거래처 연결: Master 거래처명·별칭과 '정규화 후 정확 일치'만(유사 이름 자동 병합 금지). 정규화 규칙은 names.normalize_name 참고.
- 같은 파일(sha256)·같은 행은 다시 적재하지 않는다(재실행 안전). 합계 행 등 날짜 없는 행은 건너뛴다.
"""
import hashlib
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

import openpyxl
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Customer, CustomerAlias, SalesLine
from .names import normalize_name

HEADERS = {"매출일자": "sale_date", "명세일자": "statement_date", "거래처명": "customer_name_raw", "코드": "product_code", "제품명": "product_name",
           "규격": "spec", "수량": "quantity", "명세단가": "unit_price", "공급가액": "supply_amount", "세액": "tax_amount", "합계금액": "total_amount",
           "제조번호": "lot_no", "유효기한": "expiry", "상세비고": "detail_note", "명세비고": "note", "세금계산서": "tax_invoice"}
DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")


def _date(v):
    if isinstance(v, date):
        return v if not hasattr(v, "date") else v.date()
    m = DATE_RE.match(str(v or ""))
    return date(int(m[1]), int(m[2]), int(m[3])) if m else None


def _num(v):
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v).replace(",", ""))
    except InvalidOperation:
        return None


def category(row: dict) -> str:
    note = f"{row.get('note') or ''}{row.get('detail_note') or ''}"
    exp = str(row.get("expiry") or "")
    if "장비" in note:
        return "장비(비고)"
    if exp.startswith("999"):
        return "장비·부품 추정"
    if exp:
        return "시약·소모품"
    if "소모품" in note:
        return "소모품"
    if "임대" in note:
        return "임대료"
    return "미분류"


def name_index(db: Session, org_id) -> dict[str, list]:
    idx: dict[str, set] = {}
    for c in db.scalars(select(Customer).where(Customer.org_id == org_id)):
        idx.setdefault(normalize_name(c.canonical_name), set()).add(c.customer_id)
    for a in db.scalars(select(CustomerAlias).where(CustomerAlias.org_id == org_id)):
        idx.setdefault(normalize_name(a.alias), set()).add(a.customer_id)
    return {k: list(v) for k, v in idx.items()}


def import_file(db: Session, org_id, path: Path) -> dict:
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = ws.iter_rows(values_only=True)
    header = [str(h).strip() if h else "" for h in next(rows)]
    missing = [h for h in ("매출일자", "거래처명", "제품명") if h not in header]
    if missing:
        raise ValueError(f"매출명세 헤더 누락: {missing}")
    col = {HEADERS[h]: i for i, h in enumerate(header) if h in HEADERS}
    idx = name_index(db, org_id)
    done = {r for r in db.scalars(select(SalesLine.source_row).where(SalesLine.org_id == org_id, SalesLine.source_file_sha256 == sha))}
    stats = {"rows": 0, "inserted": 0, "skipped_existing": 0, "skipped_no_date": 0, "linked": 0, "unlinked": 0, "ambiguous": 0}
    for n, r in enumerate(rows, start=2):
        if not any(r):
            continue
        stats["rows"] += 1
        v = {k: r[i] if i < len(r) else None for k, i in col.items()}
        sd = _date(v.get("sale_date"))
        if not sd or not v.get("customer_name_raw"):
            stats["skipped_no_date"] += 1  # 합계 행 등
            continue
        if n in done:
            stats["skipped_existing"] += 1
            continue
        raw = str(v["customer_name_raw"]).strip()
        hits = idx.get(normalize_name(raw), [])
        cid = hits[0] if len(hits) == 1 else None
        stats["linked" if cid else "ambiguous" if len(hits) > 1 else "unlinked"] += 1
        rec = {k: (str(x).strip() if isinstance(x, str) else x) for k, x in v.items()}
        line = SalesLine(org_id=org_id, customer_id=cid, customer_name_raw=raw, sale_date=sd, statement_date=_date(rec.get("statement_date")),
                         product_code=str(rec["product_code"]) if rec.get("product_code") is not None else None,
                         product_name=rec.get("product_name"), spec=rec.get("spec"), quantity=_num(rec.get("quantity")),
                         unit_price=_num(rec.get("unit_price")), supply_amount=_num(rec.get("supply_amount")), tax_amount=_num(rec.get("tax_amount")),
                         total_amount=_num(rec.get("total_amount")), lot_no=str(rec["lot_no"]) if rec.get("lot_no") is not None else None,
                         expiry=str(rec["expiry"])[:20] if rec.get("expiry") is not None else None, detail_note=rec.get("detail_note"),
                         note=rec.get("note"), tax_invoice=rec.get("tax_invoice"), source_file_sha256=sha, source_row=n)
        line.category = category({"note": line.note, "detail_note": line.detail_note, "expiry": line.expiry})
        db.add(line)
        stats["inserted"] += 1
    db.commit()
    return stats


def relink(db: Session, org_id) -> int:
    """거래처 추가·별칭 등록 후 미연결 매출 행을 다시 연결(정확 일치만)."""
    idx = name_index(db, org_id)
    n = 0
    for line in db.scalars(select(SalesLine).where(SalesLine.org_id == org_id, SalesLine.customer_id.is_(None))):
        hits = idx.get(normalize_name(line.customer_name_raw), [])
        if len(hits) == 1:
            line.customer_id = hits[0]
            n += 1
    db.commit()
    return n
