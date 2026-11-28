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


def run(admin_id, master_name: str, master_bytes: bytes, sales_name: str | None = None, sales_bytes: bytes | None = None, progress=None,
        force_all: bool = False) -> dict:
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
        if res["outcome"] == "DUPLICATE":
            import uuid as _u

            live = db.scalar(select(func.count()).select_from(RecordCandidate).where(RecordCandidate.document_id == _u.UUID(doc_id),
                                                                                    RecordCandidate.status != "REJECTED", RecordCandidate.status != "SUPERSEDED"))
            if not live:
                raise ValueError("이미 올렸다가 전부 반려한 같은 파일입니다 — 수정한 파일(예: 업로드용 정리본)을 올리세요")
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
        if force_all:
            step("전량 승인 모드 — 보류 장비 보완·승인")
            report["전량 승인 모드"] = force_finalize(db, admin, doc_id)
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


def start_background(admin_id, master_name, master_bytes, sales_name=None, sales_bytes=None, force_all: bool = False) -> bool:
    with _state_lock:
        if STATE.get("status") == "RUNNING":
            return False
        STATE.clear()
        STATE.update(status="RUNNING", step="시작", started_at=datetime.now(timezone.utc).isoformat(), master=master_name, sales=sales_name, force_all=force_all)

    def prog(s):
        STATE["step"] = s

    def work():
        try:
            rep = run(admin_id, master_name, master_bytes, sales_name, sales_bytes, progress=prog, force_all=force_all)
            STATE.update(status="DONE", step="완료", report=rep, finished_at=datetime.now(timezone.utc).isoformat())
        except Exception as e:  # 실패는 그대로 표시(성공으로 표시 금지)
            STATE.update(status="FAILED", error=f"{type(e).__name__}: {str(e)[:300]}", trace=traceback.format_exc()[-1500:],
                         finished_at=datetime.now(timezone.utc).isoformat())

    threading.Thread(target=work, name="ops-load", daemon=True).start()
    return True


# ---------------------------------------------------------------- 전량 승인 모드 (Owner 2026-11-28 A16: "누락된 정보가 있어도 바로 승인")
PENDING = ("VERIFIED", "NEEDS_INPUT", "FAILED", "VALIDATING")


def force_finalize(db, admin, doc_id) -> dict:
    """보류된 장비 후보를 규칙으로 보완해 승인한다. 보완 내용은 정정 기록(새 후보 버전)·장비 속성(ops_forced)·감사 로그에 남긴다.
    - 설치처 미식별: 장비 시트 병원명과 정확히 같은(정규화) 거래처가 있으면 연결, 없으면 그 병원명으로 거래처 등록(고객사 자료의 병원명, '병원리스트 미등록·확인 필요')
    - S/N 없음: 'NOSN-문서번호-행' 임시 번호
    - S/N 중복: 같은 병원·같은 S/N 의 승인 장비가 이미 있으면 같은 장비로 보고 건너뜀(반려 사유 기록), 아니면 'S/N#2' 처럼 접미사(원본 S/N 보존)
    - 모델명 없음: '미상(원본 누락)'
    - 그 밖의 차단(S/N 손상 의심 등): 값은 원본 그대로 두고 관리자 일괄 승인(사유 기록)
    """
    import uuid as _uuid

    from . import candidates as svc
    from . import integration as integ
    from .names import normalize_name

    out = collections.Counter()
    doc = db.get(Document, _uuid.UUID(str(doc_id)))
    by_norm = collections.defaultdict(set)
    for c in db.scalars(select(Customer).where(Customer.org_id == admin.org_id)):
        by_norm[normalize_name(c.canonical_name)].add(c.customer_id)
    for a in db.scalars(select(CustomerAlias).where(CustomerAlias.org_id == admin.org_id)):
        by_norm[normalize_name(a.alias)].add(a.customer_id)
    used_serials = {s for s in db.scalars(select(Device.serial_no).where(Device.org_id == admin.org_id))}
    cands = db.scalars(select(RecordCandidate).where(RecordCandidate.document_id == doc.document_id, RecordCandidate.record_type == "EQUIPMENT",
                                                     RecordCandidate.status.in_(("NEEDS_INPUT", "FAILED"))).order_by(RecordCandidate.row_no)).all()
    for cand in cands:
        v = integ.norm_values(db, cand)
        notes, edits = [], {}
        cust_id = cand.customer_id
        raw_h = (v.get("customer_name") or "").strip()
        if not cust_id:
            if not raw_h:
                out["설치처 이름 없음(보류 유지)"] += 1
                continue
            hits = by_norm.get(normalize_name(raw_h), set())
            if len(hits) == 1:
                cust_id = next(iter(hits))
                notes.append("설치처 표기로 기존 거래처 연결")
            else:
                c = Customer(org_id=admin.org_id, canonical_name=raw_h, region="",
                             attributes={"source": "장비 시트 병원명(병원리스트 미등록)", "check_flag": "확인 필요", "ops_forced": True})
                db.add(c)
                db.flush()
                db.add(CustomerAlias(org_id=admin.org_id, customer_id=c.customer_id, alias=raw_h, normalized=norm_key(raw_h)))
                by_norm[normalize_name(raw_h)] = {c.customer_id}
                cust_id = c.customer_id
                out["거래처 신규 등록(장비 시트 병원명)"] += 1
                notes.append("병원리스트 미등록 병원 — 장비 시트 병원명으로 거래처 등록")
        serial = (v.get("serial_no") or "").strip()
        if not serial:
            serial = f"NOSN-{doc.doc_no:04d}-{cand.row_no}"
            edits["serial_no"] = {"value": serial}
            notes.append("S/N 없음 → 임시 번호")
            out["S/N 임시 번호"] += 1
        elif serial in used_serials:
            same = db.scalar(select(Device).where(Device.org_id == admin.org_id, Device.serial_no == serial, Device.customer_id == cust_id))
            if same:
                svc.reject(db, cand, user=admin, reason=f"전량 승인 모드: 같은 병원·같은 S/N 장비가 이미 정본에 있음(EQ-{same.device_code:06d})")
                out["기존 정본과 동일 — 건너뜀"] += 1
                continue
            k = 2
            while f"{serial}#{k}" in used_serials:
                k += 1
            edits["serial_no"] = {"value": f"{serial}#{k}"}
            notes.append(f"S/N 중복 → '{serial}#{k}'(원본 {serial})")
            out["S/N 중복 접미사"] += 1
            serial = f"{serial}#{k}"
        if not (v.get("model") or "").strip():
            edits["model"] = {"value": "미상(원본 누락)"}
            notes.append("모델명 없음")
        new = svc.revise(db, cand, user=admin, field_edits=edits, row_edits=[], reason="운영 적재 전량 승인(Owner 지시): " + "; ".join(notes or ["차단 항목 관리자 승인"]),
                         customer_id=str(cust_id))
        db.flush()
        if new.status == "VERIFIED":
            try:
                svc.approve(db, new.candidate_id, user=admin)
                out["보완 후 정상 승인"] += 1
            except svc.CandidateError:
                new.status = "NEEDS_INPUT"
        if new.status != "APPROVED":
            case = svc.latest_case(db, new)
            codes = sorted({i.code for i in db.scalars(select(FailureItem).where(FailureItem.case_id == case.case_id))}) if case else []
            res = integ.approve_record(db, new, admin)
            new.status = "APPROVED"
            audit(db, org_id=admin.org_id, actor_id=admin.user_id, action="candidate.force_approve", target_type="equipment", target_id=new.candidate_id,
                  detail={"codes": codes, "notes": notes, "device_id": res.get("device_id")})
            out["차단 항목 관리자 일괄 승인"] += 1
            notes.append("검증 차단 " + ",".join(codes) + " 상태로 승인")
        dev = db.get(Device, new.device_id) if new.device_id else None
        if dev is not None:
            dev.attributes = {**(dev.attributes or {}), "ops_forced": notes, **({"raw_serial": v.get("serial_no")} if edits.get("serial_no") else {})}
        used_serials.add(serial)
        db.commit()
    integ.refresh_document_status(db, doc.document_id)
    db.commit()
    return dict(out)


def reject_pending(db, admin, document_id=None, reason: str = "") -> dict:
    """미승인 후보 일괄 반려(정본·원본은 건드리지 않음). document_id 가 없으면 조직 전체."""
    import uuid as _uuid

    from . import candidates as svc

    q = select(RecordCandidate).where(RecordCandidate.org_id == admin.org_id, RecordCandidate.status.in_(PENDING))
    if document_id:
        q = q.where(RecordCandidate.document_id == _uuid.UUID(str(document_id)))
    n = 0
    for cand in db.scalars(q).all():
        svc.reject(db, cand, user=admin, reason=reason or "관리자 일괄 반려")
        n += 1
    db.commit()
    return {"rejected": n}
