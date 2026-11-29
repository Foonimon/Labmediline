"""합성 데모 데이터 시드 (로컬 개발 전용, 실제 회사 데이터 아님).

1) 조직·계정(관리자 1, 직원 2)·개인 에이전트·장비 모델 표준(기준 데이터 사전)
2) 합성 Excel/PDF/스캔을 data_import/0X_* 폴더에 복사 (기존 파일은 덮어쓰지 않음)
3) Owner 승인 순서대로 실제 파이프라인 실행: 폴더 등록 → worker(OCR/파싱) → 규칙 검증 → 검증 통과분 관리자 승인
   (승인은 seed 관리자 계정으로 동일 서비스 함수를 호출, 감사 로그에 남음). 실패·모호 사례는 검수 대기로 남긴다.
사용: python -m scripts.seed [--reset]   (--reset 은 로컬 DB 스키마를 비우고 다시 만든다 — 로컬 전용)
"""
import shutil
import sys

from sqlalchemy import select, text

from app import candidates as svc
from app import integration as integ
from app.config import BACKEND_DIR, REPO_DIR, get_settings
from app.datatypes import DATA_TYPES
from app.db import SessionLocal, engine
from app.ingest import worker
from app.models import Agent, Customer, EquipmentModel, ImportBatch, Org, RecordCandidate, User, UserCustomerScope
from app.security import hash_password
from scripts import gen_integration, gen_synthetic
from scripts.fixture_data import DEMO_PASSWORD, ORG_NAME, USERS

FIX = get_settings().fixtures_dir
LIVE_DEMO_FILE = "SR-2026-012_가람_DPH20_재발.png"  # 브라우저 시연에서 직접 업로드할 파일 (폴더에 넣지 않음)


def log(*a):
    print("[seed]", *a, flush=True)


def reset():
    s = get_settings()
    if "127.0.0.1" not in s.db_url() and "@db:" not in s.db_url() and "localhost" not in s.db_url():
        raise SystemExit("로컬 DB 가 아닌 것으로 보여 --reset 을 거부합니다")
    with engine.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    import subprocess

    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True, cwd=BACKEND_DIR)  # 저장소 구조와 무관(컨테이너 /app)
    store = s.storage_dir
    if store.exists():
        # 폴더 자체가 Docker 볼륨(마운트 지점)일 수 있으므로 폴더는 두고 내용만 비운다
        for p in store.rglob("*"):
            if p.is_file():
                p.chmod(0o640)
        for child in store.iterdir():
            if child.is_dir() and not child.is_symlink():
                shutil.rmtree(child)
            else:
                child.unlink()


def base(db):
    org = db.scalar(select(Org))
    if org:
        return org, db.scalar(select(User).where(User.role == "ADMIN"))
    org = Org(name=ORG_NAME)
    db.add(org)
    db.flush()
    s = get_settings()
    admin = None
    for email, name, role, dept, _ in USERS:
        u = User(org_id=org.org_id, email=email, name=name, role=role, department=dept, password_hash=hash_password(DEMO_PASSWORD))
        db.add(u)
        db.flush()
        db.add(Agent(user_id=u.user_id, org_id=org.org_id, policy_version=s.policy_version))
        admin = admin or (u if role == "ADMIN" else None)
    for manu, std, syn in [("(합성) 제조사A", "DPH20", ["DPH-20", "DPH 20", "dph20"]), ("(합성) 제조사B", "AFIAS-6", ["AFIAS6", "AFIAS 6", "afias-6"]),
                           ("(합성) 제조사C", "LX-7180", ["LX7180", "LX 7180", "7180"]), ("(합성) 제조사C", "LX-7810", ["LX7810", "LX 7810", "7810"])]:
        db.add(EquipmentModel(org_id=org.org_id, manufacturer=manu, standard_name=std, synonyms=syn))
    db.commit()
    log("org/users/agents/equipment_models 생성")
    return org, admin


def copy_to_data_import(refresh_synthetic: bool = False):
    """합성 fixture 를 data_import 에 복사. 기존 파일은 덮어쓰지 않는다.
    refresh_synthetic(--reset): 같은 이름의 '합성 fixture' 파일만 최신본으로 교체(로그 기록). 그 외 파일(실제 자료 등)은 절대 건드리지 않음."""
    di = get_settings().data_import_dir
    copied = replaced = 0
    for dt, meta in DATA_TYPES.items():
        if not meta["folder"]:  # upload-only MASTER_COMBINED has no import folder
            continue
        dst = di / meta["folder"]
        dst.mkdir(parents=True, exist_ok=True)
        srcs = list((FIX / "integration" / meta["folder"]).glob("*")) if (FIX / "integration" / meta["folder"]).exists() else []
        if dt == "SERVICE_REPORT":
            srcs += [p for p in (FIX / "scans").glob("*") if p.name != LIVE_DEMO_FILE]
        for src in srcs:
            target = dst / src.name
            if not target.exists():
                shutil.copyfile(src, target)
                copied += 1
            elif refresh_synthetic and target.read_bytes() != src.read_bytes():
                shutil.copyfile(src, target)
                replaced += 1
                log(f"  합성 fixture 최신본으로 교체: {target.relative_to(di.parent)}")
    log(f"data_import 폴더에 합성 파일 {copied}건 복사, 합성본 갱신 {replaced}건 (그 외 파일 수정·삭제 없음)")


def folder_register(db, admin, data_type):
    from app.api.imports import finish_batch, register_file

    p = get_settings().data_import_dir / DATA_TYPES[data_type]["folder"]
    files = [f for f in sorted(p.iterdir()) if f.is_file() and not f.name.startswith(".")]
    batch = ImportBatch(org_id=admin.org_id, name=f"[폴더] data_import/{p.name} (seed)", created_by=admin.user_id)
    db.add(batch)
    db.flush()
    res = [register_file(db, admin, batch, f.name, f.read_bytes(), data_type, origin="FOLDER", origin_path=f"data_import/{p.name}/{f.name}") for f in files]
    out = finish_batch(db, admin, batch, res, attested=True)
    log(f"{data_type}: 제출 {len(res)} / 등록 {sum(r['outcome'] == 'REGISTERED' for r in res)} / 중복 {sum(r['outcome'] == 'DUPLICATE' for r in res)}")
    return out


def run_worker():
    """대기열이 빌 때까지 처리. 별도로 실행 중인 worker 가 가져간 문서(PROCESSING)도 끝날 때까지 기다린다(승인 단계와의 경합 방지)."""
    import time

    from sqlalchemy import func

    from app.models import Document

    while True:
        db = SessionLocal()
        try:
            doc_id = worker.claim(db)
            busy = db.scalar(select(func.count()).select_from(Document).where(Document.status.in_(["QUEUED", "PROCESSING"])))
        finally:
            db.close()
        if doc_id:
            worker.process(doc_id)
        elif busy:
            time.sleep(0.5)
        else:
            return


def approve_verified(db, admin, record_types):
    ids = list(db.scalars(select(RecordCandidate.candidate_id).where(RecordCandidate.status == "VERIFIED", RecordCandidate.record_type.in_(record_types))
                          .order_by(RecordCandidate.created_at, RecordCandidate.row_no)))
    ok = blocked = 0
    for cid in ids:
        sp = db.begin_nested()
        try:
            svc.approve(db, cid, user=admin)
            sp.commit()
            ok += 1
        except svc.CandidateError:
            sp.rollback()
            svc.record_block(db, cid, admin)
            blocked += 1
    db.commit()
    log(f"승인 {record_types}: {ok}건, 승인 직전 재검증 차단 {blocked}건")


def revalidate(db, admin, record_types):
    for c in db.scalars(select(RecordCandidate).where(RecordCandidate.record_type.in_(record_types), RecordCandidate.status.not_in(integ.FINAL))).all():
        svc.validate(db, c, actor_id=admin.user_id)
    db.commit()


def main():
    if "--reset" in sys.argv:
        reset()
        log("로컬 DB 스키마 초기화 완료")
    gen_synthetic.main()
    gen_integration.main()
    copy_to_data_import(refresh_synthetic="--reset" in sys.argv)
    db = SessionLocal()
    org, admin = base(db)
    # 직원B 거래처 접근 범위 (기준 데이터 승인 후 설정)
    # 01 거래처 master
    folder_register(db, admin, "CUSTOMER")
    run_worker()
    approve_verified(db, admin, ["CUSTOMER"])
    # 동명(지역 상이) 거래처: 관리자가 각각 '신규 확정' 결정 (자동 병합 금지 정책 시연) — 나래병원 강남/수원
    # '가람내과의원(서울 서초)' 는 관리자 검토 시연용으로 남겨 둔다.
    for c in db.scalars(select(RecordCandidate).where(RecordCandidate.record_type == "CUSTOMER", RecordCandidate.status == "NEEDS_INPUT")).all():
        v = integ.norm_values(db, c)
        if not (v.get("name") == "가람내과의원" and v.get("region") == "서울 서초") and v.get("region"):
            svc.revise(db, c, user=admin, field_edits={}, row_edits=[], reason="동명 병원이나 지역이 다른 별개 거래처로 관리자 확인 (seed)", decision={"action": "CREATE_NEW"})
            db.commit()
    approve_verified(db, admin, ["CUSTOMER"])
    for email, _, _, _, scope in USERS:
        if scope:
            u = db.scalar(select(User).where(User.email == email))
            for name in scope:
                c = db.scalar(select(Customer).where(Customer.canonical_name == name))
                if c and not db.get(UserCustomerScope, (u.user_id, c.customer_id)):
                    db.add(UserCustomerScope(user_id=u.user_id, customer_id=c.customer_id))
    db.commit()
    # 02 장비 master (+ 이전 이력: 장비 승인 후 재검증해야 연결됨)
    folder_register(db, admin, "EQUIPMENT")
    run_worker()
    approve_verified(db, admin, ["EQUIPMENT"])
    # 파일 내 시리얼 중복(DUP-03): 관리자가 잘못된 행(미르병원 DPH20-1001)을 반려하고 정상 행을 재검증·승인
    for c in db.scalars(select(RecordCandidate).where(RecordCandidate.record_type == "EQUIPMENT", RecordCandidate.status == "NEEDS_INPUT")).all():
        v = integ.norm_values(db, c)
        if v.get("serial_no") == "DPH20-1001" and v.get("customer_name") == "미르병원":
            svc.reject(db, c, user=admin, reason="동일 시리얼이 가람내과의원 장비로 확인됨 — 중복 행 반려 (seed)")
    db.commit()
    revalidate(db, admin, ["EQUIPMENT"])
    approve_verified(db, admin, ["EQUIPMENT"])
    revalidate(db, admin, ["EQUIPMENT_EVENT"])
    approve_verified(db, admin, ["EQUIPMENT_EVENT"])
    # 03 서비스리포트 (스캔 OCR + Excel)
    folder_register(db, admin, "SERVICE_REPORT")
    run_worker()
    approve_verified(db, admin, ["SERVICE_REPORT"])
    # 04 QC/Cal, 05 상담, 06 매뉴얼
    for dt, rts in [("QC_CAL", ["QC", "CAL"]), ("CONSULTATION", ["CONSULTATION"]), ("MANUAL", ["MANUAL"])]:
        folder_register(db, admin, dt)
        run_worker()
        approve_verified(db, admin, rts)
    ov = integ.overview(db, org.org_id)
    log(f"요약: 거래처 {ov['customers']} / 장비 {ov['devices']} / 서비스리포트 {ov['service_reports']} / 연결률 {ov['link_rate']}% / "
        f"미연결 {ov['unlinked']} / 검증 실패 {ov['validation_failed']} / 승인 대기 {ov['pending_approval']}")
    db.close()
    log(f"완료. 데모 계정: {', '.join(u[0] for u in USERS)} / 비밀번호: {DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
