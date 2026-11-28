"""운영 DB 초기화 + 고객사 실자료 적재 (합성 데이터 없음).

사용 (운영 DB 를 가리키는 DATABASE_URL 로 실행):
  OPS_ADMIN_EMAIL=… OPS_ADMIN_PASSWORD=… python -m scripts.ops_load --org "회사명" --master <통합 Master.xlsx> [--sales <매출명세.xlsx>]

순서 (Owner 승인 절차와 동일한 서비스 함수 사용, 감사 로그 기록):
  1) 조직·관리자 계정·개인 에이전트 생성(이미 있으면 재사용). 합성 시연 계정(@demo.local)이 있는 DB 는 거부.
  2) 통합 Master 업로드 → 시트별 판별·검증 → 검증 통과 거래처 승인
  3) 장비 시트의 설치처 표기를 거래처명 정규화(app.names, 정확 일치만) 로 별칭 등록 → 장비 재검증 → 검증 통과 장비 승인
     설치처 미식별·S/N 없음·중복 등은 보류(검수 대기)로 남김 — Owner 결정(2026-11-28): 미연결은 그대로 두고 이후 정정 요청으로 추가·수정
  4) 매출명세 참고 적재(sales_lines)
  5) 집계만 출력(거래처명·S/N 등 실제 값은 출력하지 않음)
재실행 안전: 같은 파일은 해시 중복으로 다시 등록되지 않고, 매출 행도 (파일 해시, 행) 기준으로 건너뛴다.
"""
import argparse
import collections
import json
import os
import sys
from pathlib import Path

import openpyxl
from sqlalchemy import func, select

from app import sales_import
from app.db import SessionLocal
from app.ingest import worker
from app.models import (
    Agent,
    Customer,
    CustomerAlias,
    Device,
    Document,
    EquipmentModel,
    FailureItem,
    Org,
    RecordCandidate,
    SalesLine,
    User,
    ValidationCase,
)
from app.names import normalize_name
from app.config import get_settings
from app.ingest.extract import norm_key
from app.security import hash_password

NAME_HEADERS = ("병원명", "설치처", "거래처명", "설치 병원")
SERIAL_HEADERS = ("S/N", "시리얼", "일련번호", "SN")


def log(*a):
    print("[ops]", *a, flush=True)


def init(db, org_name: str, email: str, password: str):
    if db.scalar(select(func.count()).select_from(User).where(User.email.like("%@demo.local"))):
        raise SystemExit("합성 시연 계정이 있는 DB 입니다. 운영 DB(별도 데이터베이스)를 지정하세요 — 실자료와 합성 데이터 혼합 금지")
    org = db.scalar(select(Org))
    if not org:
        org = Org(name=org_name)
        db.add(org)
        db.flush()
        log("조직 생성")
    admin = db.scalar(select(User).where(User.email == email))
    if not admin:
        if len(password) < 10:
            raise SystemExit("OPS_ADMIN_PASSWORD 는 10자 이상")
        admin = User(org_id=org.org_id, email=email, name=os.environ.get("OPS_ADMIN_NAME", "관리자"), role="ADMIN",
                     department=os.environ.get("OPS_ADMIN_DEPT", "관리"), password_hash=hash_password(password))
        db.add(admin)
        db.flush()
        db.add(Agent(user_id=admin.user_id, org_id=org.org_id, policy_version=get_settings().policy_version))
        log("관리자 계정·개인 에이전트 생성")
    db.commit()
    return org, admin


def client(email, password):
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    c.post("/api/auth/login", json={"email": email, "password": password}).raise_for_status()
    c.headers.update({"X-Requested-With": "labmediline"})
    return c


def drain_worker():
    while True:
        db = SessionLocal()
        try:
            jid = worker.claim(db)
            busy = db.scalar(select(func.count()).select_from(Document).where(Document.status.in_(["QUEUED", "PROCESSING"])))
        finally:
            db.close()
        if jid:
            worker.process(jid)
        elif not busy:
            return
        else:
            import time

            time.sleep(0.5)


def equipment_site_names(path: Path) -> set[str]:
    """장비 시트(설치처+S/N 헤더)의 설치처 표기 원문 집합."""
    names = set()
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True, max_row=ws.max_row))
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
    """'2022나우_○○병원', '○○의원*' 처럼 표시가 붙은 거래처명은 표시를 뗀 이름도 별칭으로 등록(다른 거래처와 겹치지 않을 때만)."""
    custs = list(db.scalars(select(Customer).where(Customer.org_id == org_id)))
    by_norm = collections.Counter(normalize_name(c.canonical_name) for c in custs)
    taken = {a.normalized for a in db.scalars(select(CustomerAlias).where(CustomerAlias.org_id == org_id))}
    n = 0
    for c in custs:
        import re as _re

        plain = _re.sub(r"\*+$", "", _re.sub(r"^\d{4}[^_]{0,6}_", "", c.canonical_name.strip())).strip()
        k = norm_key(plain)
        if plain and plain != c.canonical_name and by_norm[normalize_name(c.canonical_name)] == 1 and k not in taken:
            db.add(CustomerAlias(org_id=org_id, customer_id=c.customer_id, alias=plain, normalized=k))
            taken.add(k)
            n += 1
    db.commit()
    return n


def holds(db) -> dict:
    codes = collections.Counter()
    for cand in db.scalars(select(RecordCandidate).where(RecordCandidate.status.in_(("NEEDS_INPUT", "FAILED")))):
        lc = db.scalar(select(ValidationCase).where(ValidationCase.candidate_id == cand.candidate_id).order_by(ValidationCase.case_no.desc()).limit(1))
        blocking = {i.code for i in db.scalars(select(FailureItem).where(FailureItem.case_id == lc.case_id, FailureItem.severity != "MINOR"))} if lc else set()
        for code in blocking:
            codes[f"{cand.record_type}:{code}"] += 1
    return dict(codes.most_common())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--org", default="운영")
    ap.add_argument("--master", required=True)
    ap.add_argument("--sales")
    a = ap.parse_args()
    email, pw = os.environ.get("OPS_ADMIN_EMAIL"), os.environ.get("OPS_ADMIN_PASSWORD")
    if not email or not pw:
        raise SystemExit("OPS_ADMIN_EMAIL·OPS_ADMIN_PASSWORD 환경변수가 필요합니다(비밀번호는 명령줄 인자로 넘기지 않음)")
    master = Path(a.master)
    db = SessionLocal()
    org, admin = init(db, a.org, email, pw)
    c = client(email, pw)
    report = {}
    r = c.post("/api/imports", data={"data_type": "MASTER_COMBINED", "attested": "true", "batch_name": "고객사 Master (운영 적재)"},
               files=[("files", (master.name, master.read_bytes(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))])
    r.raise_for_status()
    res = (r.json().get("results") or r.json().get("items"))[0]
    doc_id = res.get("document_id") or res.get("existing_document_id")
    log("Master 업로드:", res.get("outcome"))
    drain_worker()
    d = c.get(f"/api/integration/files/{doc_id}").json()
    report["시트 판별"] = [{"시트": i, "행": x["rows"], "유형": x["current"]["record_type"], "상태": x["current"]["status"]} for i, x in enumerate(d["sheets"], 1)]
    a1 = c.post(f"/api/integration/files/{doc_id}/approve-verified").json()
    report["1차 승인(거래처)"] = {"승인": a1["approved"], "차단": len(a1["blocked"])}
    report["설치처 별칭(정규화 정확 일치)"] = register_aliases(db, org.org_id, equipment_site_names(master))
    report["표시 뗀 거래처명 별칭"] = display_aliases(db, org.org_id)
    c.post(f"/api/integration/files/{doc_id}/revalidate")
    a2 = c.post(f"/api/integration/files/{doc_id}/approve-verified").json()
    report["2차 승인(장비)"] = {"승인": a2["approved"], "차단": len(a2["blocked"])}
    if a.sales:
        report["매출명세 적재"] = sales_import.import_file(db, org.org_id, Path(a.sales))
    db.expire_all()
    report["정본"] = {"거래처": db.scalar(select(func.count()).select_from(Customer)),
                    "장비": db.scalar(select(func.count()).select_from(Device)),
                    "장비 보유 거래처": db.scalar(select(func.count(func.distinct(Device.customer_id)))),
                    "표준 장비 모델": db.scalar(select(func.count()).select_from(EquipmentModel)),
                    "매출 행": db.scalar(select(func.count()).select_from(SalesLine)),
                    "매출 연결 거래처": db.scalar(select(func.count(func.distinct(SalesLine.customer_id))))}
    report["보류(검수 대기) 사유 — 차단 코드별 건수"] = holds(db)
    print(json.dumps(report, ensure_ascii=False, indent=1))
    db.close()


if __name__ == "__main__":
    sys.exit(main())
