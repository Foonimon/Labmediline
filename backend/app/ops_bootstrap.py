"""운영 자료 일괄 적재 (Owner 2026-11-28) — 고객사 Master(거래처+장비 통합) + 매출명세(참고).

CLI(scripts.ops_load)와 관리자 웹 화면(POST /api/ops/load, Railway 배포용)이 같은 함수를 쓴다.
순서(Owner 승인 절차와 같은 서비스 함수, 감사 로그 기록):
  1) Master 원본 등록 → 처리(시트별 판별·검증) → 검증 통과 거래처 승인
  2) 장비 시트 설치처 표기를 거래처명 정규화(app.names, 정확 일치만)로 별칭 등록, 표시 뗀 거래처명 별칭 → 장비 재검증 → 검증 통과 승인
     설치처 미식별·S/N 없음·중복 등은 보류(검수 대기) — Owner 결정: 미연결은 그대로 두고 이후 정정 요청으로 추가·수정
  3) 매출명세 참고 적재(sales_lines)
결과는 집계만 반환한다(거래처명·S/N 등 실제 값 없음). 같은 파일 재적재는 해시 중복·(파일, 행) 기준으로 건너뛴다.
"""
import collections
import io
import re
import tempfile
import threading
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

import openpyxl
from sqlalchemy import func, select

from . import sales_import
from .audit import audit
from .db import SessionLocal
from .ingest.extract import norm_key
from .models import (
    Customer,
    CustomerAlias,
    Device,
    Document,
    EquipmentModel,
    FailureItem,
    ImportBatch,
    RecordCandidate,
    SalesLine,
    User,
    ValidationCase,
)
from .names import normalize_name

NAME_HEADERS = ("병원명", "설치처", "거래처명", "설치 병원", "설치 거래처명")
SERIAL_HEADERS = ("S/N", "시리얼", "일련번호", "SN", "시리얼번호")


def equipment_site_names(data: bytes) -> set[str]:
    """장비 시트(설치처+S/N 헤더)의 설치처 표기 원문 집합."""
    names = set()
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        for hi, r in enumerate(rows[:10]):
            h = [str(x).strip() if x else "" for x in r]
            ni = next((i for i, x in enumerate(h) if x in NAME_HEADERS), None)
            if ni is not None and any(x in SERIAL_HEADERS for x in h):
                names |= {str(x[ni]).strip() for x in rows[hi + 1:] if ni < len(x) and x[ni]}
                break
    return names


def register_aliases(db, org_id, raw_names: set[str]) -> dict:
    """정규화 후 정확히 한 거래처와 일치하는 표기만 별칭으로 등록(유사 이름 병합 없음)."""
    idx = collections.defaultdict(set)
    for c in db.scalars(select(Customer).where(Customer.org_id == org_id)):
        idx[normalize_name(c.canonical_name)].add(c.customer_id)
    have = {(a.customer_id, a.normalized) for a in db.scalars(select(CustomerAlias).where(CustomerAlias.org_id == org_id))}
    added = already = none = multi = 0
    for raw in raw_names:
        hits = idx.get(normalize_name(raw), set())
        if len(hits) != 1:
            none += not hits
            multi += len(hits) > 1
            continue
        cid = next(iter(hits))
        if (cid, norm_key(raw)) in have:
            already += 1
            continue
        db.add(CustomerAlias(org_id=org_id, customer_id=cid, alias=raw, normalized=norm_key(raw)))
        have.add((cid, norm_key(raw)))
        added += 1
    db.commit()
    return {"설치처 표기": len(raw_names), "별칭 신규 등록": added, "이미 일치": already, "Master 에 없음(미연결 유지)": none, "복수 일치(미연결 유지)": multi}


def display_aliases(db, org_id) -> int:
    """'2022나우_○○병원', '(서진)○○병원', '회사_○○병원', '○○재단 ○○병원*' 처럼 표시·법인명이 붙은 거래처명은 직원이 부르는 이름도 별칭으로 등록.
    같은 이름이 여러 거래처에 해당하면 모두에 등록한다 → 채팅은 '어느 거래처인가요?'로 되묻는다(병합 없음).
    Excel·매출 자동 연결은 복수 일치 시 연결하지 않으므로 이 별칭으로 잘못 연결되지 않는다."""
    from .names import display_forms

    custs = list(db.scalars(select(Customer).where(Customer.org_id == org_id)))
    owners = collections.defaultdict(set)
    for c in custs:
        owners[norm_key(c.canonical_name)].add(c.customer_id)
        for f in display_forms(c.canonical_name):
            owners[norm_key(f)].add(c.customer_id)
    taken = {(a.customer_id, a.normalized) for a in db.scalars(select(CustomerAlias).where(CustomerAlias.org_id == org_id))}
    n = 0
    for c in custs:
        for f in display_forms(c.canonical_name):
            k = norm_key(f)
            if f and f != c.canonical_name and len(k) >= 3 and (c.customer_id, k) not in taken:
                db.add(CustomerAlias(org_id=org_id, customer_id=c.customer_id, alias=f, normalized=k))
                taken.add((c.customer_id, k))
                n += 1
    db.commit()
    return n


def holds(db, org_id) -> dict:
    codes = collections.Counter()
    for cand in db.scalars(select(RecordCandidate).where(RecordCandidate.org_id == org_id, RecordCandidate.status.in_(("NEEDS_INPUT", "FAILED")))):
        lc = db.scalar(select(ValidationCase).where(ValidationCase.candidate_id == cand.candidate_id).order_by(ValidationCase.case_no.desc()).limit(1))
        blocking = {i.code for i in db.scalars(select(FailureItem).where(FailureItem.case_id == lc.case_id, FailureItem.severity != "MINOR"))} if lc else set()
        for code in blocking:
            codes[f"{cand.record_type}:{code}"] += 1
    return dict(codes.most_common())


def _drain(doc_id, timeout_s: int = 3600):
    """이 문서 처리가 끝날 때까지 직접 처리(별도 worker 가 가져가도 완료까지 대기)."""
    from .ingest import worker

    t0 = time.time()
    while time.time() - t0 < timeout_s:
        db = SessionLocal()
        try:
            st = db.scalar(select(Document.status).where(Document.document_id == doc_id))
            jid = worker.claim(db) if st in ("QUEUED",) else None
        finally:
            db.close()
        if st not in ("QUEUED", "PROCESSING"):
            return st
        if jid:
            worker.process(jid)
        else:
            time.sleep(1)
    raise TimeoutError("Master 처리 시간 초과")


def run(admin_id, master_name: str, master_bytes: bytes, sales_name: str | None = None, sales_bytes: bytes | None = None, progress=None) -> dict:
    from .api import integration as integ_api
    from .api.imports import finish_batch, register_file

    step = progress or (lambda s: None)
    db = SessionLocal()
    try:
        admin = db.get(User, admin_id)
        org_id = admin.org_id
        report: dict = {}
        step("Master 원본 등록")
        batch = ImportBatch(org_id=org_id, name="고객사 Master (운영 적재)", created_by=admin.user_id)
        db.add(batch)
        db.flush()
        res = register_file(db, admin, batch, master_name, master_bytes, "MASTER_COMBINED")
        finish_batch(db, admin, batch, [res], attested=True)
        db.commit()
        if res["outcome"] == "REJECTED":
            raise ValueError(f"Master 파일 거부: {res.get('detail')}")
        doc_id = res["document_id"]
        report["Master 등록"] = "신규" if res["outcome"] == "REGISTERED" else "이미 등록된 파일(재사용)"
        step("Master 처리(시트 판별·검증) — 수 분 소요")
        import uuid as _uuid

        _drain(_uuid.UUID(doc_id))
        step("거래처 승인")
        a1 = integ_api.approve_verified(doc_id, user=admin, db=db)
        report["1차 승인(거래처)"] = {"승인": a1["approved"], "차단": len(a1["blocked"])}
        step("설치처 별칭 등록(정규화 정확 일치)")
        report["설치처 별칭(정규화 정확 일치)"] = register_aliases(db, org_id, equipment_site_names(master_bytes))
        report["표시 뗀 거래처명 별칭"] = display_aliases(db, org_id)
        step("장비 재검증·승인")
        integ_api.revalidate_file(doc_id, user=admin, db=db)
        a2 = integ_api.approve_verified(doc_id, user=admin, db=db)
        report["2차 승인(장비)"] = {"승인": a2["approved"], "차단": len(a2["blocked"])}
        if sales_bytes:
            step("매출명세 참고 적재")
            with tempfile.TemporaryDirectory() as td:
                p = Path(td) / (Path(sales_name or "sales.xlsx").name)
                p.write_bytes(sales_bytes)
                report["매출명세 적재"] = sales_import.import_file(db, org_id, p)
            report["매출명세 재연결"] = sales_import.relink(db, org_id)
        db.expire_all()
        report["정본"] = {"거래처": db.scalar(select(func.count()).select_from(Customer).where(Customer.org_id == org_id)),
                        "장비": db.scalar(select(func.count()).select_from(Device).where(Device.org_id == org_id)),
                        "장비 보유 거래처": db.scalar(select(func.count(func.distinct(Device.customer_id))).where(Device.org_id == org_id)),
                        "표준 장비 모델": db.scalar(select(func.count()).select_from(EquipmentModel).where(EquipmentModel.org_id == org_id)),
                        "매출 행": db.scalar(select(func.count()).select_from(SalesLine).where(SalesLine.org_id == org_id)),
                        "매출 연결 거래처": db.scalar(select(func.count(func.distinct(SalesLine.customer_id))).where(SalesLine.org_id == org_id))}
        report["보류(검수 대기) 사유 — 차단 코드별 건수"] = holds(db, org_id)
        audit(db, org_id=org_id, actor_id=admin.user_id, action="ops.load", target_type="document", target_id=doc_id, detail=report)
        db.commit()
        return report
    finally:
        db.close()


# ---------------------------------------------------------------- 웹 실행용 상태(단일 프로세스, 재시작 시 다시 실행해도 안전)
_state_lock = threading.Lock()
STATE: dict = {"status": "IDLE"}


def start_background(admin_id, master_name, master_bytes, sales_name=None, sales_bytes=None) -> bool:
    with _state_lock:
        if STATE.get("status") == "RUNNING":
            return False
        STATE.clear()
        STATE.update(status="RUNNING", step="시작", started_at=datetime.now(timezone.utc).isoformat(), master=master_name, sales=sales_name)

    def prog(s):
        STATE["step"] = s

    def work():
        try:
            rep = run(admin_id, master_name, master_bytes, sales_name, sales_bytes, progress=prog)
            STATE.update(status="DONE", step="완료", report=rep, finished_at=datetime.now(timezone.utc).isoformat())
        except Exception as e:  # 실패는 그대로 표시(성공으로 표시 금지)
            STATE.update(status="FAILED", error=f"{type(e).__name__}: {str(e)[:300]}", trace=traceback.format_exc()[-1500:],
                         finished_at=datetime.now(timezone.utc).isoformat())

    threading.Thread(target=work, name="ops-load", daemon=True).start()
    return True
