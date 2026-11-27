# 구현 현황 (2026-11-27 기준, 브랜치 `wip/mvp-stage1-4`)

> 판정 기준: **PASS** = 실제 실행으로 확인 · **부분** = 일부 경로만 확인 · **미검증** = 코드만 있고 실행 확인 없음 · **미구현** = 코드 없음.
> 이 문서는 사실만 적는다. "완료"라고 적힌 것도 운영 품질을 보장하지 않는다(합성 데이터 기준).

## 1. 한눈에 보기

| 영역 | 상태 | 근거 |
|---|---|---|
| PostgreSQL 16 (Docker) + Alembic migration | PASS | 0001(초기 스키마) + 0002(CBR) · 테이블 53개 · 0001 upgrade/downgrade 왕복 확인 |
| 스캔 수입·OCR(1단계) | PASS(합성) | Tesseract 5.3.4 kor+eng, PDF 텍스트 레이어 우선, SHA-256 중복 차단(사본 1건 DUPLICATE), 손상 PDF → FAILED |
| OCR 필드 정확도 | 측정됨 | 정답셋 12건: 필드 113/132 = **85.6%**, QC 셀 101/120 = **84.2%** (`docs/qa/ocr_eval_upscale1.0.json`). 확대 1.5배는 81.8%로 더 낮아 미채택 |
| 서비스리포트 서식 추출·후보·규칙 검증·승인(2~3단계) | PASS(합성) | seed 파이프라인에서 승인/차단 동작, 차단 사유가 validation_cases 에 보존 |
| 데이터 통합 관리(A1·A2) 백엔드 | PASS(합성) | xlsx/xls/PDF표/PDF라벨 파싱, 열 매핑 자동 제안, 행 단위 후보, master 우선 연결, 동명 자동 병합 금지(DUP-02 → 관리자 결정), 장비 이전 이력 시점 반영 |
| 로그인·세션·개인 에이전트 실행(4단계) API | PASS(스모크) | 로그인 → 세션 → `POST /api/v1/agent/runs` → 식별·필수 SQL 조회 → DEMO 응답 → 업무 기록 Staging 갱신 확인 |
| 웹 검색(A3) | 부분 | MockSearchProvider·민감정보 정제·출처 등급·인젝션 차단 동작 확인(블로그 출처 BLOCKED). 모순 탐지·관리자 화면 미확인 |
| 업무 기록 구조화(A4) 백엔드 | 부분 | Staging 테이블·JSON Schema·규칙 추출기·직원 수정 API·제출→후보 생성 코드 존재. 추출 갱신만 실행 확인, 제출→승인→세션 전달 E2E 미검증 |
| CBR·사례 분석(A5) | **스키마만** | `failure_cases/case_visits/case_actions/symptom_codes/action_guidelines/cbr_settings/orchestrator_requests/tool_calls/case_revisions` 테이블 + `service_reports` 출처 열(0002). **사례 빌더·통계 엔진·랭킹·도구·UI 미구현** |
| 검색 완전성·품질 개선(A6) | **미구현** | 분류 사전 버전·문서 유효성·회귀 데이터셋·하네스 변경 비교 미구현 (A5 스키마 일부가 기반) |
| Next.js 웹 프론트엔드 | **미구현** | `frontend/` 폴더 없음. `docker-compose.yml` 의 `web` 서비스는 현재 빌드 불가 |
| UI 설계 시안 | 완료(시안) | `docs/ui-prototype/index.html` — 정적 HTML, 합성 예시, 실제 기능 아님 |
| 자동 테스트(pytest)·E2E(Playwright)·백업복원 | **미구현** | 스모크/seed/OCR 평가만 수동 실행 |
| README·DECISIONS·ERD·API 문서 | 일부 | 이 handoff 폴더가 현재 정본. OpenAPI 는 서버 `/docs` 로 자동 생성(60 paths) |
| backend Dockerfile | 미검증 | 작성만 함, 이미지 빌드 미실행 |

## 2. 실행 방법 (로컬, 검증된 경로)

```bash
cp .env.example .env   # POSTGRES_PASSWORD, SECRET_KEY 채우기 (openssl rand -hex 32)
docker compose up -d db
cd backend && uv venv -p 3.12 .venv && uv pip install -p .venv -r requirements.txt
# 시스템 패키지(호스트에서 실행 시): tesseract-ocr tesseract-ocr-kor poppler-utils fonts-nanum
.venv/bin/alembic upgrade head
.venv/bin/python -m scripts.seed --reset      # 합성 데이터 전체 파이프라인 (약 1분, 로컬 DB 초기화)
.venv/bin/uvicorn app.main:app --port 8000     # API: http://127.0.0.1:8000/docs
.venv/bin/python -m app.ingest.worker          # 업로드 처리 worker (별도 터미널)
.venv/bin/python -m scripts.eval_ocr           # OCR 정확도 평가
```
데모 계정(합성): `admin@demo.local` / `staff.a@demo.local` / `staff.b@demo.local`(거래처 범위 제한) · 비밀번호 `Demo!2026`
변경 요청은 쿠키 + 헤더 `X-Requested-With: labmediline` 필요(CSRF 방어).

## 3. 현재 seed 결과 (합성, 2026-11-27 실행)
거래처 6 · 장비 10 · 승인 서비스리포트 4 · QC 56 · Cal 6 · 상담 5 · 매뉴얼 1 · 원본 문서 20 · 후보 106 · 검증 사례 201 · 이력 연결률 89.0% · 미연결 9 · 검증 실패 22.
의도적으로 남긴 검수 사례: 가람내과의원(서울 서초) 동명 DUP-02, 한빛의원 지역 누락, 미등록 모델 XQ-900, 미등록 거래처 한결의원, 이전 거래처 불일치 이벤트, 단위 오류·설치일 이전·기존 QC 모순, 동명 병원 상담, 저품질/노이즈 스캔, 손상 PDF.
※ 스캔 서비스리포트 다수가 OCR 오인식(mg/L→"mo/L", T4→"14", 시리얼 오인식)으로 검수 대기 — 정상 동작이며 관리자 정정 시연 대상.

## 4. 코드 지도 (backend/app)
| 경로 | 역할 |
|---|---|
| `models.py` | 전체 스키마(정본·수입·후보·검증·세션·통합·웹검색·Staging·CBR) |
| `ingest/ocr.py` `extract.py` `tabular.py` `worker.py` `storage.py` | OCR·서식 추출·Excel/PDF 표·lease worker·저장소 인터페이스(Local/Supabase 스텁) |
| `candidates.py` | 후보 생성·재식별·검증·정정(새 버전)·승인 게이트·차단 보존 |
| `integration.py` `datatypes.py` | 데이터 통합(매핑·엄격 식별·유형별 규칙·유형별 승인·통계) |
| `identify.py` | 거래처/장비 식별, 장비 이전 시점 반영 |
| `validation/rules.py` `scoring.py` | 규칙 엔진(rules-0.1.0), 점수(score-0.1.0-proposal) |
| `harness/` | planner·tools·verifier·runtime·websearch·work_records·drafts |
| `providers/` | Gateway·Fixture(DEMO)·Manual·Anthropic(차단 스텁) |
| `memory_delivery.py` | 승인 지식 → 권한 있는 세션 inbox 전달(MVP 동기) |
| `api/*.py` `main.py` | REST API 60개 경로 |
| `scripts/` | 합성 fixture 생성(gen_synthetic, gen_integration), seed, eval_ocr |

## 5. 알려진 문제·미확인 사항 (다음 작업자가 먼저 볼 것)
1. **CBR(A5) 로직 전체 미구현** — 스키마만 있음. 사례 빌더(승인 SR → failure_cases/visits/actions), 반복 방문 병합, 해결/재발 판정, SQL 통계, 규칙 랭킹, SOP 지침 추출, 오케스트레이터 요청·재시도, 도구 10종, 채팅/관리자 UI, LX-7180 누수 합성 데이터가 필요.
2. **프론트엔드 전무** — 시안(`docs/ui-prototype`)을 기준으로 Next.js 구현 필요.
3. 채팅 스모크에서 DPH20-1001 의 90일 QC 가 3건만 조회됨 — Excel QC 행 승인 여부/기간 필터 확인 필요(버그 가능성).
4. `record_findings` 의 파일 내 중복 검사(DUP-03)는 후보 수 제곱 비용 — 대량 파일 전 SQL 집계로 교체 필요.
5. 에이전트 실행은 FastAPI BackgroundTasks(프로세스 내) — 재시작 시 FAILED(SYS-INTERRUPTED) 처리만 됨. durable queue 는 후속(ADR-005).
6. `NEEDS_MORE`(보완 요청) 후 같은 버전을 재검증하면 VERIFIED 로 돌아올 수 있음 — 보완 요청 상태 고정 여부 결정 필요.
7. 매핑 재적용·관리자 결정 UI 가 없어 현재는 API/seed 로만 수행 가능.
8. 업무 기록 제출 시 '확인 제출' 메시지를 대화에 남기는 방식(원본 보존용) — UX 확인 필요.
9. migration 0001 은 개발 중 여러 번 재생성됨(배포 이력 없음). 이후 변경은 반드시 0003 부터 증분 migration 으로.

## 6. 승인 경계 (변경 금지)
유료 Claude API·실제 웹 검색 호출 금지(ALLOW_PAID_API=false, Mock 유지) · 실제 회사 자료 처리 금지(사용 승인 확인 전) · 외부 배포 금지 · `data_import/` 원본 Git 업로드 금지 · 구독 계정을 백엔드로 중계 금지 · 기능별 중앙 에이전트 추가 금지.
