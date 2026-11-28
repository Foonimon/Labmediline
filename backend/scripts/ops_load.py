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

from app import ops_bootstrap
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--org", default="운영")
    ap.add_argument("--master", required=True)
    ap.add_argument("--sales")
    a = ap.parse_args()
    email, pw = os.environ.get("OPS_ADMIN_EMAIL"), os.environ.get("OPS_ADMIN_PASSWORD")
    if not email or not pw:
        raise SystemExit("OPS_ADMIN_EMAIL·OPS_ADMIN_PASSWORD 환경변수가 필요합니다(비밀번호는 명령줄 인자로 넘기지 않음)")
    db = SessionLocal()
    org, admin = init(db, a.org, email, pw)
    admin_id = admin.user_id
    db.close()
    m = Path(a.master)
    s = Path(a.sales) if a.sales else None
    report = ops_bootstrap.run(admin_id, m.name, m.read_bytes(), s.name if s else None, s.read_bytes() if s else None, progress=lambda x: log(x))
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    sys.exit(main())
