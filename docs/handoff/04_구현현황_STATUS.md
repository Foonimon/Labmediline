# 구현 현황 (2026-11-27 기준, 브랜치 `wip/mvp-stage1-4`)

> 요구사항 단위 추적·PENDING 목록은 `08_REQUIREMENTS_TRACEABILITY.md` 가 기준이다.

> 판정: **PASS** = 실제 실행으로 확인 · **부분** = 일부 경로만 확인 · **BLOCKED** = 환경 제약으로 실행 불가 · **미구현** = 코드 없음.
> 모든 결과는 합성 데이터·로컬 환경 기준이며 운영 품질을 보장하지 않는다. 상세 근거: `docs/qa/QA_REPORT.md`.

## 0. 1~4단계 완료 판정 (2026-11-28, 기획서 v2.2 §15·§16 기준)
**1~4단계: 완료(합성 데이터·로컬 환경 기준).** 릴리스 차단 테스트 6개 항목 실측 PASS(`docs/qa/release_gate.json`), E2E 24/24, pytest 45/45(연속 2회), 실제 kill -9 복구 PASS.
예외·한계: Docker Compose 전체 스택·임시 터널은 **BLOCKED**(사용자 PC 필요). 실제 스캔본 전량 DB화는 자료 제공·회사 승인 전이라 **미수행**(수입 시스템·표본 테스트까지 완료 — v2.2 §02). 모의 AI 응답은 모두 DEMO 표시, 5~7단계는 `09_후속계획_5-7단계.md`.

> 2026-11-28 Owner 시연: `docs/qa/OWNER_DEMO_REPORT.md` (시연 16/16, 로컬 실행 `deploy/local/start_local.ps1` · 접속 http://localhost:3000)

### 2026-11-28 추가 (4단계 마무리·실자료 대비)
- 업무 기록 추출기 rules-1.1(질문 문장 제외·조치/결과 분리·세션 내 모델 언급으로 장비 연결), 품질 평가 문제 유형 필터(R-QUAL-04 구현).
- 부하 실측(`docs/qa/load_result.json`, 이 환경 1대): 동시 10명 10/10 완료 p95 1.81초, 목록 API p95 57ms, QC 2,000행 Excel 약 85초. 발견·수정: DB 연결 고갈, 파일 내 중복 검사 O(n²), Excel 처리 중 점유 미갱신.
- '거래처+장비 통합 Master' 수입 유형(MASTER_COMBINED), 원본 추가 열 보존(attributes, migration 0007), 년월 정규화, 시리얼 손상 의심(ENT-08). migration 0006(인덱스)·0007.
- 검증: pytest 50, E2E 25/25(2026-11-28), 시연 화면 `docs/screenshots/demo/16~18`.
- 실자료(2026-02-06 Master) 사전 점검은 클라우드 임시 DB 에서만 수행 후 삭제. 승인 가능 거래처 386·장비 785, 보류 986(설치처 미식별 762·S/N 없음 189·S/N 중복 143·손상 의심 4). 운영 DB 반영은 Owner PC 에서 수행·결정 필요.
- 매출명세서(건별): Owner 확인(2026-11-28) — 참고 자료이며 개발 요청 아님(수입 유형 개발 안 함). 일부 기간만 보낸 파일이라 합계 행 불일치는 무시.
- **Master 초안 정정(A10)**: 채팅에서 "○○ 장비 시리얼 잘못됐어, 실제는 △△야" → 정정 요청 카드(대상·항목·새 값 자동 채움, 직원 확인 후 제출) → 관리자 '정보 정정 요청' 화면에서 승인 시 정본 반영(이전 값 보존·STALE 차단). 거래처·장비 이력 화면에 초안 안내·정정 버튼. 미연결 보류 장비는 그대로 두고 장비 추가 요청·검수로 연결. pytest 53, E2E 25/25.
- **운영 모드·실자료 적재(A11)**: `docs/handoff/11_운영모드_실자료_적재.md`. 시연 DB 와 분리된 운영 DB 에 Master·매출명세 적재(장비 승인 1,224/1,771), 실제 거래처 채팅 시연. 업무 기록 rules-1.2(‘~해서 점검했어’ 증상/조치 분리, 리셋·재시작 조치어). 실자료형 장비명(‘분류, 모델’) 인식. 임시 외부 AI 시험(테스트 계정 전용). pytest 60.
- **Railway 배포 준비(A13)**: `docs/handoff/12_Railway_배포.md`. 원본 장비구분·장비명 불일치 표시(SRC-CAT, 119대)·CSV, 거래처 목록 검색 우선·묶음 SQL, 괄호·회사 표시 거래처명 별칭(동명 거래처는 되묻기), AI 시험 계정 기본 Gemini. QC·Cal 이미지(png/jpg) 업로드 → OCR 표 → DB(합성 이미지 6행 중 4행 정확, 오독 2행은 검증 차단). pytest 69.
- **직원 계정(A15)**: 관리자 '직원 계정' 화면(생성·임시 비밀번호 1회 표시·AI 허용·비활성화·재설정), '내 계정' 비밀번호 변경, 직원 채팅 장비 등록 요청→관리자 승인. migration 0010. pytest 71.
- **채팅 이어받기·첨부(A16)**: 탭 전환·세션 이동·인터넷 끊김 후에도 진행 중 답변 자동 이어받기, 채팅 📎·붙여넣기·끌어놓기 첨부 → OCR·검수 대기. 운영 자료 적재 일괄 반려·전량 승인 모드. pytest 73.
- API 키 구매 준비: `docs/handoff/10_API키_구매_준비.md`(PROPOSED). 키를 사도 실제 연동은 5단계 구현 전까지 동작하지 않음.

## 1. 단계별 판정
| 단계·영역 | 판정 | 근거 |
|---|---|---|
| 1단계 수입·OCR (해시 중복 차단·원본 보존·lease/체크포인트 재개·실패/재시도·대사) | PASS | E13~E16, pytest(재개·손상 PDF·중복·사용승인), OCR 85.6% |
| 2단계 PostgreSQL 정본 (후보→검증→승인→SQL 조회, 필터·총건수·페이지·원본 열람·타임라인) | PASS | E06·E09, pytest, 릴리스 게이트(QC 59/59 원본 일치·전체 순회 누락·중복 0). 2026-11-28 결함 수정: Excel 수입 QC·Cal 이 조회 화면·에이전트 도구에서 누락(내부 조인) |
| 3단계 원본 비교 검수·규칙 검증·관리자 평가 (bbox 뷰어·정정 새 버전·차단·관리자 점수 분리·재검증) | PASS | E15·E17, `test_numeric_mismatch_blocks_approval` |
| 4단계 로그인·개인 에이전트·세션·Staging·웹 UI | PASS | E01~E12, pytest(격리·복원·Staging→승인→세션 전달). UI 는 모바일 우선 재구성(ADR-030, `docs/screenshots/20_ui_*`) |
| A1·A2 데이터 통합·기준 데이터 우선 | PASS | seed 파이프라인, 통합 화면, pytest(미연결 보존·동명 병합 금지) |
| A3 웹 검색 (Mock·정제·출처 등급·인젝션·설정) | PASS(Mock) | pytest 2건, 실제 검색은 5단계. **웹 원문 열람(Web Fetch)은 Mock 도 없음(5단계 설계만)** |
| A4 업무 기록 구조화 (Staging·JSON Schema·미확인·수정·제출·전달) | PASS | E07·E08, pytest |
| A5 CBR (사례 구축·SQL 통계·규칙 순위·총괄 규칙 엔진·도구 로그·재시도·채팅/관리자 UI) | PASS(규칙 엔진) | E04, pytest 13건, 기대값 일치 |
| A6 품질 (SQL/RAG 분리·분류 사전 버전·객관 검증·문서 유효성·회귀 데이터셋) | PASS(부분) | 회귀 재실행·전후 비교·롤백 구현(2026-11-27). 동일 모델 에이전트 간 공통 오류 검증은 5단계 |
| **업무 연속성(A9)**: 영속 업무 큐·재시도·격리·재개 인계 검증 | PASS | pytest `test_continuity.py` 11건, **실제 kill -9 → 재기동 복구** `docs/qa/kill_recovery.json` |
| **맥락 자동 관리(A9)**: 사용량(MOCK 추정)·자동 압축·체크포인트·인계 검증·관련 맥락 복원 | PASS(모의 모델) | pytest, E22(브라우저 장시간 대화). 실제 토큰·AI 요약은 5단계 |
| **하네스 버전·회귀·롤백(A6·A9)** | PASS | pytest(잘못된 변경 차단·활성화·롤백) |
| **운영 모니터링 화면(A9)** | PASS | E21 |
| 모바일 업무 기록(좌측 상단 펼침·메뉴 우측 상단, Owner 결정) | PASS | E23 |
| 백업·복원 | PASS | `scripts.backup_restore roundtrip` (62 테이블, alembic 0005) |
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
# 에이전트 실행 업무 큐는 API 프로세스 안 job loop 가 처리(JOB_LOOP_IN_API=true 기본). 별도 실행: python -m app.jobs
cd ../frontend && npm ci && npm run dev            # 터미널 3 → http://127.0.0.1:3000
```
테스트: `cd backend && .venv/bin/python -m pytest tests -q`(73) · 강제 종료 복구: `python -m scripts.qa_kill_recovery` · E2E: `node e2e/run_e2e.cjs` (seed 직후 권장) · OCR 평가: `python -m scripts.eval_ocr` · 백업·복원: `python -m scripts.backup_restore roundtrip` · 문서 재생성: `python -m scripts.gen_docs`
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
2. (해결 2026-11-27) 에이전트 실행은 영속 업무 큐(ADR-032). 재시도 3회·lease 60초·타임아웃 300초는 제안값.
3. 총괄 분석은 에이전트 업무 안에서 실행(업무 단위 상태·체크포인트는 영속). 6단계에서 독립 비동기 업무로 분리.
4. 파일 내 중복 검사(DUP-03)·`excluded_counts` 는 후보 수에 비례해 느려짐 — 대량 자료 전 SQL 집계로 교체.
5. 매뉴얼 지침 추출은 문장 키워드 규칙(권장·금지·반드시·확인 후) — 실제 매뉴얼 형식에서 재검증 필요.
6. (해결) 회귀 재실행·롤백 구현. 한계: AGENT_RUN 의 SEC·WEB·RET 코드는 외부 상태 의존이라 기록값으로 비교.
11. 맥락 관리의 토큰 수는 모의 추정(MOCK). 모의 한도 12,000·압축 기준 75% 는 제안값. 실제 모델 한도·토큰 계수·AI 요약 품질은 5단계 전 미검증.
12. 개발 서버(uvicorn)는 자동 재시작이 없어 코드 수정 후 재기동해야 E2E 에 반영됨(이번 QA 중 실제로 혼동 발생).
13. pytest 와 개발 서버 job loop 가 같은 DB 를 쓰면 업무를 서로 가져갈 수 있음 — 관련 테스트는 이를 고려해 작성됨.
14. (2026-11-28) seed 직후 수입 worker 를 재기동한 직후의 첫 pytest 실행에서 1건 실패(44/45), 이어진 4회는 45/45 — 실패 테스트명 미기록. 재기동 직후 worker 와 업로드 테스트의 경합으로 추정(미확정). 재발 시 `pytest -q -rf` 로 이름 기록할 것.
15. Docker 실행에서 발견·수정: seed 의 저장소 구조 가정(`/backend` 경로), 원본 저장 볼륨(마운트 지점) 폴더째 삭제 — 사용자 PC 재실행 결과 대기.
7. `NEEDS_MORE`(보완 요청) 후 같은 버전 재검증 시 VERIFIED 로 돌아올 수 있음 — 상태 고정 여부 결정 필요.
8. E2E 는 seed 직후 기준(재실행 시 업로드 파일이 중복 차단되면 기존 문서로 진행하도록 처리됨).
9. 이 환경의 Playwright 는 한글 경로 `setInputFiles` 가 누락되어 버퍼로 전달함(앱 문제 아님).
10. OCR: 합성 스캔 기준 필드 85.6% — 단위·항목명 오인식은 자동 보정하지 않고 관리자 검수 대상.

## 6. 승인 경계 (변경 금지)
유료 Claude API·실제 웹 검색 금지(`ALLOW_PAID_API=false`, Mock 유지) · 실제 회사 자료 처리 금지(사용 승인 전) · 외부 배포 금지 · `data_import/` 원본 Git 금지 · 구독 계정 백엔드 중계 금지 · 기능별 중앙 에이전트 추가 금지 · 거래처 Master 는 고객사 등록 자료만.
