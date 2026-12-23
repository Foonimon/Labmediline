"""통합 AI 업무지원 시스템 MVP — FastAPI 진입점. OpenAPI: /docs, /openapi.json"""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .api import service_requests, calls, graph, questions, comparisons, knowledge, report_edit, report_pdf, direct_records, attachments, auth, candidates, cbr, imports, integration, master_changes, monitor, ops, ops_readonly, hermes, personal, sr_transcript, sr_diagnostics, practical, practice, asset_reconcile, quality, records, schedule_opt, sessions, team, users, oversight, manuals
from .api.common import Paging, row
from . import jobs
from .config import get_settings
from .db import engine, get_db
from .harness import gemini_web, runtime, websearch
from .ingest import ocr, storage
from .models import AuditLog, Document, User
from .providers import gateway
from .security import current_user, require_admin

APP_VERSION = "0.4.0-mvp"


@asynccontextmanager
async def lifespan(app: FastAPI):
    n = runtime.recover_interrupted()
    if n:
        print(f"[startup] 업무 큐 이전 실행 {n}건을 FAILED(SYS-INTERRUPTED) 처리", flush=True)
    if get_settings().job_loop_in_api:
        jobs.start_background_loop()  # 재시작 시 죽은 worker 의 업무를 즉시 회수하고 대기 업무를 처리
        print("[startup] job loop 시작 (영속 업무 큐 재개)", flush=True)
    try:  # 이전 실행이 남긴 임시·중간 파일 정리(실패해도 기동은 계속)
        res = storage.cleanup_stale(get_settings().storage_dir)
        if res["removed"]:
            print(f"[startup] 저장소 임시 파일 {res['removed']}개({res['freed_bytes'] // 1000}KB) 정리", flush=True)
    except Exception as e:  # noqa: BLE001
        print(f"[startup] 저장소 정리 건너뜀: {type(e).__name__}", flush=True)
    yield
    jobs._stop.set()
    from . import job_executor
    job_executor.shutdown()


app = FastAPI(title="통합 AI 업무지원 시스템 API (MVP 1~4단계)", version=APP_VERSION, lifespan=lifespan,
              description="모든 모델 응답은 Fixture(DEMO)/Manual 입니다. 실제 Claude API·웹 검색은 5단계 후속이며 비활성.")
@app.exception_handler(storage.StorageFullError)
async def _storage_full(_request, exc):
    """업로드·저장 중 공간 부족 → 500 대신 507(요청은 롤백되고 부분 파일은 남지 않는다)."""
    return JSONResponse(status_code=507, content={"detail": {"code": "STORAGE_FULL", "message": "저장 공간이 부족해 저장하지 못했습니다. 관리자에게 문의하세요(저장 볼륨 확장 필요)"}})


from .audit import HermesTagMiddleware  # noqa: E402  Owner 2026-12-15 D4: Hermes 변경 표시
app.add_middleware(HermesTagMiddleware)

for r in (service_requests, calls, graph, questions, comparisons, knowledge, report_edit, report_pdf, asset_reconcile, direct_records, attachments, auth, imports, integration, candidates, quality, records, sessions, cbr, monitor, master_changes, ops, ops_readonly, hermes, sr_transcript, sr_diagnostics, users, team, practical, personal, schedule_opt, practice, oversight, manuals):
    app.include_router(r.router)
app.include_router(monitor.hrouter)
app.include_router(ops_readonly.arouter)
from .api import sr_reprocess as _sr_reprocess_api  # noqa: E402  관리자 SR OCR 재분석(Owner 2026-12-08)
app.include_router(_sr_reprocess_api.router)


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("select 1"))
    return {"status": "ok", "db": "ok", "version": APP_VERSION}


@app.get("/api/settings/status")
def status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = get_settings()
    try:
        tver = ocr.tesseract_version()
    except Exception as e:  # OCR 엔진 부재 시 명시
        tver = f"UNAVAILABLE ({e})"
    pg = db.execute(text("show server_version")).scalar()
    queue = {k: n for k, n in db.execute(select(Document.status, func.count()).where(Document.org_id == user.org_id).group_by(Document.status))}
    return {"version": APP_VERSION, "model_gateway": gateway.status(), "policy_version": s.policy_version,
            "web_search": {"provider": websearch.get_provider().name, "is_mock": websearch.get_provider().is_mock, "policy_version": websearch.POLICY_VERSION,
                           "preferred_domains": websearch.PREFERRED_DOMAINS,
                           "note": "MOCK — 실제 웹 검색 미수행" if websearch.get_provider().is_mock else "UNAVAILABLE — 실제 검색 활성화 미승인",
                           # 직접 AI 채팅(Gemini) 실제 웹 검색: GEMINI_WEB_SEARCH_ENABLED + Gemini 키(값은 노출하지 않음)
                           "direct_agent_gemini": {k: v for k, v in gemini_web.availability("test_gemini", {}).items() if k != "requested"}},
            "ocr": {"engine": tver, "langs": s.ocr_langs, "dpi": s.ocr_dpi}, "postgres": pg, "storage_backend": storage.backend().name,
            "document_queue": queue, "phases": {"1-4": "MVP 구현", "5": "Claude API 실연동 (미연결)", "6": "총괄 오케스트레이터 자동화 (미연결)", "7": "실시간 음성 (후속 예정)"}}


@app.get("/api/admin/audit")
def audit_log(action: str | None = None, paging: Paging = Depends(), user: User = Depends(require_admin), db: Session = Depends(get_db)):
    base = select(AuditLog).where(AuditLog.org_id == user.org_id)
    if action:
        base = base.where(AuditLog.action.startswith(action))
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    items = []
    for a in db.scalars(base.order_by(AuditLog.audit_id.desc()).offset(paging.offset).limit(paging.page_size)):
        actor = db.get(User, a.actor_id) if a.actor_id else None
        items.append(row(a, "audit_id", "action", "target_type", "target_id", "status", "trace_id", "detail", "created_at") | {"actor": actor.name if actor else "system"})
    return paging.wrap(items, total)


@app.get("/api/admin/users")
def users(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    from .models import Customer, UserCustomerScope

    out = []
    for u in db.scalars(select(User).where(User.org_id == user.org_id).order_by(User.email)):
        scope = [db.get(Customer, s.customer_id).canonical_name for s in db.scalars(select(UserCustomerScope).where(UserCustomerScope.user_id == u.user_id))]
        out.append(row(u, "user_id", "email", "name", "role", "department", "active") | {"customer_scope": scope or "전체"})
    return {"items": out}
