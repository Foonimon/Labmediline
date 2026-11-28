# Labmediline — 통합 AI 업무지원 시스템 MVP (1~4단계)

> 로컬 개발 전용 WIP. 실제 회사 데이터·유료 Claude API·실제 웹 검색·외부 배포를 사용하지 않습니다. 모든 AI 응답은 **DEMO(모의)**, 웹 검색은 **MOCK**, 사례 분석·검증은 **규칙·SQL 엔진(실제 처리)** 으로 표시됩니다.

- 인수인계 시작점: [`docs/handoff/00_인수인계_프롬프트.md`](docs/handoff/00_인수인계_프롬프트.md)
- 구현 현황·시연 순서: [`docs/handoff/04_구현현황_STATUS.md`](docs/handoff/04_구현현황_STATUS.md) · QA: [`docs/qa/QA_REPORT.md`](docs/qa/QA_REPORT.md)
- ERD [`docs/ERD.md`](docs/ERD.md) · API [`docs/API.md`](docs/API.md) · 화면 캡처 `docs/screenshots/` · UI 시안 `docs/ui-prototype/index.html`

## 구성
PostgreSQL 16 (Docker) · FastAPI + SQLAlchemy 2 + Alembic · 수입 worker(Tesseract kor+eng, poppler) · Next.js 15 + TypeScript · 비공개 원본 저장소(`storage/`, Git 제외) · 원본 투입 폴더 `data_import/0X_*`(Git 제외)

## 실행 (Linux/macOS, 검증됨)
```bash
cp .env.example .env                      # POSTGRES_PASSWORD, SECRET_KEY 입력 (openssl rand -hex 32)
docker compose up -d db
cd backend && uv venv -p 3.12 .venv && uv pip install -p .venv -r requirements.txt
.venv/bin/alembic upgrade head
.venv/bin/python -m scripts.seed --reset  # ⚠ 로컬 DB 를 초기화하고 합성 데이터로 다시 채웁니다
.venv/bin/uvicorn app.main:app --port 8000     # API  (http://127.0.0.1:8000/docs)
.venv/bin/python -m app.ingest.worker          # 업로드 처리 worker (다른 터미널)
cd ../frontend && npm ci && npm run dev        # 웹   (http://127.0.0.1:3000)
```
호스트 패키지: `tesseract-ocr tesseract-ocr-kor poppler-utils fonts-nanum`.
데모 계정(합성): `admin@demo.local` · `staff.a@demo.local` · `staff.b@demo.local` / `Demo!2026`

## Windows / Docker Desktop (미검증 — 이전 환경에서 이미지 빌드 네트워크 차단)
```bash
copy .env.example .env   # 값 입력
docker compose up -d --build
docker compose exec api python -m scripts.seed --reset
```
→ http://localhost:3000 . 중지: `docker compose stop` · ⚠ `docker compose down -v` 는 DB·원본 볼륨을 **삭제**합니다(초기화 금지 경고).

## Owner PC 실행 (Windows, 권장)
`deploy\local\start_local.ps1 -Build` → http://localhost:3000 (관리자 admin@demo.local · 기술부 staff.a@demo.local · 학술부 staff.b@demo.local / Demo!2026) · 종료 `deploy\local\stop_local.ps1` · 상세 `docs/qa/OWNER_DEMO_REPORT.md` §3

## 테스트·운영 도구
| 명령 (backend 기준) | 내용 |
|---|---|
| `.venv/bin/python -m pytest tests -q` | API·도메인·업무 연속성 QA 45건 |
| `node ../e2e/run_e2e.cjs` | 실제 브라우저 E2E 24건 + 캡처 (seed 직후 권장) |
| `.venv/bin/python -m scripts.release_gate` | **v2.2 §15 릴리스 차단 테스트 실측** → `docs/qa/release_gate.json` (API 실행 중, E2E 후 권장) |
| `.venv/bin/python -m scripts.qa_kill_recovery` | API 실제 강제 종료(kill -9) → 재기동 업무 복구 시험 |
| `../scripts/dev_up.sh` | (Linux) 컨테이너 재시작 후 DB·API·worker·웹 재기동(데이터 유지) |
| `.venv/bin/python -m scripts.eval_ocr` | 합성 정답셋 OCR·추출 정확도 |
| `.venv/bin/python -m scripts.backup_restore roundtrip` | DB 덤프 + 원본 manifest 백업 → 임시 DB 복원 대사 |
| `.venv/bin/python -m scripts.gen_docs` | ERD·API 문서 재생성 (OpenAPI 원본: `docs/openapi.json`) |
