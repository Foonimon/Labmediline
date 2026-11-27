# 구현 현황 (2026-11-27 기준, 브랜치 `wip/mvp-stage1-4`)

> 요구사항 단위 추적·PENDING 목록은 `08_REQUIREMENTS_TRACEABILITY.md` 가 기준이다.

> 판정: **PASS** = 실제 실행으로 확인 · **부분** = 일부 경로만 확인 · **BLOCKED** = 환경 제약으로 실행 불가 · **미구현** = 코드 없음.
> 모든 결과는 합성 데이터·로컬 환경 기준이며 운영 품질을 보장하지 않는다. 상세 근거: `docs/qa/QA_REPORT.md`.

## 1. 단계별 판정
| 단계·영역 | 판정 | 근거 |
|---|---|---|
| 1단계 수입·OCR (해시 중복 차단·원본 보존·lease/체크포인트 재개·실패/재시도·대사) | PASS | E13~E16, pytest(재개·손상 PDF·중복·사용승인), OCR 85.6% |
| 2단계 PostgreSQL 정본 (후보→검증→승인→SQL 조회, 필터·총건수·페이지·원본 열람·타임라인) | PASS | E06·E09, pytest |
| 3단계 원본 비교 검수·규칙 검증·관리자 평가 (bbox 뷰어·정정 새 버전·차단·관리자 점수 분리·재검증) | PASS | E15·E17, `test_numeric_mismatch_blocks_approval` |
| 4단계 로그인·개인 에이전트·세션·Staging·웹 UI | PASS | E01~E12, pytest(격리·복원·Staging→승인→세션 전달). UI 는 모바일 우선 재구성(ADR-030, `docs/screenshots/20_ui_*`) |
| A1·A2 데이터 통합·기준 데이터 우선 | PASS | seed 파이프라인, 통합 화면, pytest(미연결 보존·동명 병합 금지) |
| A3 웹 검색 (Mock·정제·출처 등급·인젝션·설정) | PASS(Mock) | pytest 2건, 실제 검색은 5단계. **웹 원문 열람(Web Fetch)은 Mock 도 없음(5단계 설계만)** |
| A4 업무 기록 구조화 (Staging·JSON Schema·미확인·수정·제출·전달) | PASS | E07·E08, pytest |
| A5 CBR (사례 구축·SQL 통계·규칙 순위·총괄 규칙 엔진·도구 로그·재시도·채팅/관리자 UI) | PASS(규칙 엔진) | E04, pytest 13건, 기대값 일치 |
| A6 품질 (SQL/RAG 분리·분류 사전 버전·객관 검증·문서 유효성·회귀 데이터셋) | 부분 | 구조·API·UI·테스트 구현. **회귀 데이터셋 자동 재실행·하네스 변경 전후 비교 실행기 미구현** |
| 백업·복원 | PASS | `scripts.backup_restore roundtrip` |
| 임시 공개 검수(터널) | 부분 | 공개 모드·비밀번호 교체·실패 제한·프로덕션 빌드 PASS. 터널·Docker 기동은 사용자 PC 필요 → `07_임시공개_검수절차.md` |
| Docker Compose 전체 스택 | **BLOCKED** | 이 환경의 docker build 네트워크가 DNS 불가 — 사용자 PC(Docker Desktop)에서 확인 필요 |
| 5단계 Claude API·실제 웹 검색 / 6단계 총괄 Claude / 7단계 음성 | 미구현(설계·인터페이스만) | 승인 범위 밖 |

## 2. 실행 방법 (검증된 로컬 경로)
```bash
cp .env.example .env            # POSTGRES_PASSWORD, SECRET_KEY(openssl rand -hex 32) 입력
docker compose up -d db
cd backend && uv venv -p 3.12 .venv && uv pip install -p .venv -r requirements.txt
# 호스트 패키지: tesseract-ocr tesseract-ocr-kor poppler-utils fonts-nanum
.venv/bin/alembic upgrade head
.venv/bin/python -m scripts.seed --reset           # ⚠ 로컬 DB 초기화 + 합성 데이터 전체 파이프라인(약 1분)
.venv/bin/uvicorn app.main:app --port 8000         # 터미널 1 (API, /docs)
.venv/bin/python -m app.ingest.worker              # 터미널 2 (업로드 처리 worker)
cd ../frontend && npm ci && npm run dev            # 터미널 3 → http://127.0.0.1:3000
```
테스트: `cd backend && .venv/bin/python -m pytest tests -q` · E2E: `node e2e/run_e2e.cjs` (seed 직후 권장) · OCR 평가: `python -m scripts.eval_ocr` · 백업·복원: `python -m scripts.backup_restore roundtrip` · 문서 재생성: `python -m scripts.gen_docs`
데모 계정(합성): `admin@demo.local` / `staff.a@demo.local` / `staff.b@demo.local`(가람·다온만 접근) · 비밀번호 `Demo!2026`

## 3. 시연 순서 (약 10분)
1. 직원A 로그인 → 업무 현황(실제 집계)
2. AI 채팅 → “7180 장비 누수 문제가 반복되는데 타병원은 보통 어떻게 처리했어?” → 사례 분석 탭(통계·순위·금지 조치·한계·원본 행 링크)
3. 새 대화 → “A병원 DPH20-1001 QC가 또 이상하대. 시약 교체했고 정상이라고 연락 받았어.” → 근거·출처(SQL) / 업무 기록(Staging, 미확인) → 발생 일시 입력 → 제출(규칙 검증)
4. 직원B 로그인 → 직원A 세션 접근 불가·거래처 범위 확인
5. 관리자 → 데이터 통합(단계·파일별 통계·열 매핑) → 스캔 업로드(사용 승인 체크) → 원본 비교 검수(bbox·필드·검증 결과) → 승인 → 동일 파일 재업로드(중복 차단)
6. 품질 평가(후보·실행·분석 사례, 규칙/AI 미실행/관리자 점수) → 장애 분석 → 설정(분류 사전·기술자료 유효성·제안값)

## 4. 코드 지도
| 경로 | 역할 |
|---|---|
| `backend/app/models.py` · `alembic/versions/0001~0003` | 스키마 55 테이블 (ERD: `docs/ERD.md`) |
| `backend/app/ingest/` | OCR·서식 추출·Excel/PDF 표·worker·저장소 인터페이스 |
| `backend/app/candidates.py` · `integration.py` · `datatypes.py` · `identify.py` | 후보·검증·정정·승인, 데이터 통합, 식별(시점 기준 장비 위치) |
| `backend/app/validation/` | 규칙(rules-0.1.0)·점수(score-0.1.0-proposal) |
| `backend/app/cbr.py` · `harness/orchestrator.py` | CBR 엔진·총괄(규칙·SQL) 제한 도구 10종 |
| `backend/app/harness/` | planner·tools·runtime·verifier·websearch·work_records |
| `backend/app/providers/` | Gateway·Fixture(DEMO)·Manual·Anthropic(차단) |
| `backend/app/api/` · `main.py` | REST 69 경로 (`docs/API.md`) |
| `frontend/app/*` · `components/*` | Next.js 화면 15개 |
| `backend/tests/` · `e2e/` · `backend/scripts/` | pytest·브라우저 E2E·시드·fixture 생성·평가·백업·문서 생성 |

## 5. 알려진 문제·제약 (다음 작업자가 먼저 볼 것)
1. Docker Compose 전체 실행 미검증(BLOCKED). `frontend/Dockerfile`·`backend/Dockerfile` 작성됨 — 사용자 PC 에서 `docker compose up --build` 확인 필요.
2. 에이전트 실행은 FastAPI BackgroundTasks(프로세스 내). 재시작 시 FAILED(SYS-INTERRUPTED) 처리만 됨 → durable queue 는 후속.
3. 총괄 분석은 요청 실행 안에서 동기 처리(MVP). 6단계에서 비동기 worker + SSE 알림으로 분리.
4. 파일 내 중복 검사(DUP-03)·`excluded_counts` 는 후보 수에 비례해 느려짐 — 대량 자료 전 SQL 집계로 교체.
5. 매뉴얼 지침 추출은 문장 키워드 규칙(권장·금지·반드시·확인 후) — 실제 매뉴얼 형식에서 재검증 필요.
6. A6: 회귀 데이터셋은 등록·보관만. 하네스·사전·정책 변경 전후 자동 재실행·비교·롤백 실행기는 미구현(구조만).
7. `NEEDS_MORE`(보완 요청) 후 같은 버전 재검증 시 VERIFIED 로 돌아올 수 있음 — 상태 고정 여부 결정 필요.
8. E2E 는 seed 직후 기준(재실행 시 업로드 파일이 중복 차단되면 기존 문서로 진행하도록 처리됨).
9. 이 환경의 Playwright 는 한글 경로 `setInputFiles` 가 누락되어 버퍼로 전달함(앱 문제 아님).
10. OCR: 합성 스캔 기준 필드 85.6% — 단위·항목명 오인식은 자동 보정하지 않고 관리자 검수 대상.

## 6. 승인 경계 (변경 금지)
유료 Claude API·실제 웹 검색 금지(`ALLOW_PAID_API=false`, Mock 유지) · 실제 회사 자료 처리 금지(사용 승인 전) · 외부 배포 금지 · `data_import/` 원본 Git 금지 · 구독 계정 백엔드 중계 금지 · 기능별 중앙 에이전트 추가 금지 · 거래처 Master 는 고객사 등록 자료만.
