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
| **하네스 버전·회귀·롤백(A6·A9·A18 F09)** | 부분 수정 / 대상 통합 PASS | 과거 PASS 판정 오류 재현; 격리 후보 19/19 단위 시험, 실제 로컬 worktree 패치 적용·문법 검사 성공. 실제 DB 대상 통합 3/3 PASS, 전체 QA 미완료 |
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
데모 계정(합성): `admin@demo.local` / `staff.a@demo.local` / `staff.b@demo.local`(가람·다온만 접근) · 비밀번호 `[격리 합성 seed 비밀번호]`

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
6. F09 미완료. 기록값 비교/빈 데이터셋/양쪽 오류 미검출/예외의 허위 PASS를 격리 후보에서 수정, 로컬 패치 적용. 실제 재현 불가능 과거 기록은 게이트 차단. 대상 PostgreSQL 통합 3/3 및 단위 19/19 PASS. 전체 회귀·독립 QA 필요. F06 대상 인계 검증/초과 차단 시험 PASS(아래 §9); 전체 QA 및 권한/복구 추가 검증 잔존.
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
유료 Claude API 및 승인 없는 과금/운영 활성/배포 금지. A19: 기존 지정 Gemini 시험 계정의 무료 공개정보 실제 검색만 예외 허용(확인 전 MOCK 또는 UNAVAILABLE); 개발 QA는 합성 데이터·격리 DB·외부 호출 없는 fixture 기본. 실제 회사 자료·원본·자격 증명 커밋 금지, 구독 계정 중계/기능별 중앙 에이전트 금지, F01~F04 유지.

## 7. 2026-11-29 A18/A19 개발 체크포인트 — Owner 미검수
- 원격/감사 기준 09363bf72ec852e00dcee184290161b54db509fe, 기존 로컬 브랜치 HEAD 1976c1ac7e100042020f5ac38e039796013d2699 보존. 별도 C:/Users/USER/Labmediline-qa-f09, local/f09-stabilization-20261129. 기존 .env/.env.ops 및 운영 원본 미복사.
- F09 패치 SHA256 4d92d8f11edd9d7e7d1ba7fe0688da6a415b6a198184b68ab142a6a6dbceb350, 실제 git apply --check/apply/diff --check/py_compile 성공. 실 PostgreSQL 16.16 격리 DB(127.0.0.1:55439, labmediline_qa_f09) 마이그레이션 0001~0012 PASS. F09 단위 19/19·실 DB/API 3/3 PASS(22/22, 1.76s). 전체 회귀·독립 QA는 미완료. Docker 중지, 자동 재시작 위험으로 기동하지 않음.
- A19 신규 기능 승인/요구 등록만 완료, 실제 구현 PENDING. 공식 7단계 유지, 기존 안정화 우선. 메모리 H01/F06 다음 우선순위.
- 실제 웹: 기존 websearch.py는 mock/미구현 anthropic 분기, test_ai.py는 OpenAI 호환 채팅만. 실검색 없음. 3.8/3.6 무료 등급 Grounding 미지원에 따라 실호출 미실행; 별도 무료 가능 모델·Native 어댑터 검토 필요. 운영 활성/과금 없음.
- 신규 Owner 원문 A18 보존, A19 및 A20 채팅 표시 원문 전체 전사(바이트 대조 미실행). 과거 A17 이후 승인 원문 미확보 기능 UNKNOWN 유지.

## 8. A20 / H01 체크포인트
- A19 실제 개발 승인 재확인, A20 ADR-052~054 및 요구사항 추적표 §6. F01~F04/운영 경계 유지.
- H01 S-014 합성 거래처·장비 실제 PostgreSQL/API 재현: 수정 전 선택 후 최초 요청/업무 ID 유실 조건 FAIL, 수정 후 대상 테스트 PASS. 사용자 선택 복원, stale choice 검증, 최신 승인 ACTIVE 장비/정확한 모델·등록 별칭, 전체 후보 후 제한, 중복 거래처 ID 제거, 미승인 변경 배제, 검색 실패와 결과 없음 구분, 명확한 조회 전용 서비스 기록 미생성, 실제 거리 미지원은 미완료 표시.
- F09+H01 대상 26/26 PASS(8.07초). H01 전체 완료 아님: 일반 LLM 의도/다단계, 기존 회귀/독립 QA, 실제 Gemini, 장비 상태 정책 및 미확인 S/N 검토, mandatory gate 연계 잔존.
- H01 현재 동일 모델 경로는 결정론적 안전 SQL 처리(LLM 아님). 기준 거래처별 용도 통합 정책 미확정 시 자동 병합 없음. 장비 교체 기본 DISPOSED 및 실제 S/N 입력 필수 정책 미변경; 카테고리는 기존 승인값의 수정 가능한 초안만 제시.

## 9. F06 부분 안정화 체크포인트 (Owner 미검수)
- 원문 참조 및 SHA-256, 업무/정정요청/큐/총괄 요청의 실제 상태 스냅샷, 구조화 모델 요청 비교, 반복 압축, 인계/한도 오류 시 모델 미호출 및 QUARANTINED(관리자 검토). 총괄 결과 전달 및 재사용 시 요청/대상 세션/권한/결과/단계 스냅샷 검증.
- F06 수정 전: 2건 실패(극단적 한도에서 NUMERIC ratio overflow로 정상 실패 상태 전이 불가; 인계 pending 훼손에도 gateway 호출). 수정 후 개인 경로 3건 및 총괄 결과 검증 1건 PASS. 결합 F09 22 + H01 4 + F06 4 = 30/30 (13.46초), 실제 PostgreSQL/API, fixture. 전체 73개 기존 및 E2E/실모델/독립 QA 미실행.
- 중간 28/30 실패: 기존 symptom_codes.code 전역 PK 및 조직별 자동 seed가 다중 합성 조직에서 충돌. 테스트는 해당 테스트의 합성 사전만 unique/rollback 방식으로 격리하고, 격리 DB에서 직전 F06 테스트의 합성 seed/history 각 8개만 제거. 기존 제품 스키마 수정 아님. 다중 조직 사전 충돌은 별도 신규 발견(N10 후보), 재현/정본 마이그레이션 검토 필요.
- F06 전체 완료 아님: 장기 압축 용량/실모델 토큰, 비압축/다중 세션/권한 변경, 재시도 체크포인트·동시성, F10 메모리/첨부 권한, 과거 체크포인트 호환, 일정/능동 업무 ID는 추가 검증. 압축 이력의 수치/텍스트는 과거 맥락이지 승인 사실 근거가 아님(F05).
- F05/N01 다음. 기존 운영 및 배포 변경 없음.

## 10. F05/N01 첫 수정 범위 (Owner 미검수)
- QC Claim 행 단위 결합: 측정 거래처 ID(보고서/후보 출처), 장비 ID/현재 Master 모델/SN, 항목, 수치, 단위, 날짜, Lot/Level, 승인 상태, 원본 및 기록 ID. claims.py의 전체 행 비교 및 결정론적 렌더링; 승인 출처 누락/불일치 보류. 조회 SQL의 조직 및 원본 거래처 접근 범위 검사.
- 기존 verifier에서 과거 맥락·미승인 OCR·초안·inbox·웹·컨텍스트 사용량을 회사 사실 숫자 근거에서 제외. 일부 명확한 QC 측정 문장은 완전한 행 일치 없이 보류. 일반 기술 예시는 허용. 미검증 delta 본문 미표시(진행 상태 SSE 유지), 최종 검증 응답만 전달.
- 대상 F05 6 PASS; F09 22 + H01 4 + F06 4 + F05 6 = 36/36, 16.39초, exit 0. 실제 PG/API 및 fixture, 단위 검증 병행. 실제 OCR/외부 모델/브라우저/전체 QA 아님.
- F05 PARTIAL: LLM 구조화 Claim 생산/전달 및 전체 자연어 의미 검증, Cal/통계·분모·해결률·재발률/모델번호 구별/외부 검색/미승인 OCR 전체 검증과 정상 설명 회귀 잔존. QC 측정 문장 탐지에 제한적 패턴 사용, 모든 표현을 검출하지 못함. 실제 provider 토큰/전송 내용·silent truncation 추가 검증 필요. 일반 문장 단위 검증 스트리밍은 미구현. F09 활성화 필수 시나리오 연결 잔존.
- PHASE 전체는 미완료. F07~F12 및 신규 결함, 실제 웹/지도·LLM 다단계, 개인 UI/08:00 능동 브리핑/일정·업무 추적 PENDING(개발 승인 유지).

## 11. A21 기준점
5d8bc9414e84a0bdebbe9fc53e9a910106bf90ff / 대상 36 PASS 보존. A21 원문 LF 해시 일치, ADR-055~058/추적표 §7. F06 잔여 자동 복구 및 F05 잔여 우선, 전체 백엔드 시험 수행 필요. N10 OPEN. 공통 업무·팀장 요구 신규 승인(세부 팀 권한 미확정).

### A21 / N10 및 전체 QA 환경
- N10 재현: 동일한 기본 증상 코드 LEAK를 두 조직에서 생성하면 pk_symptom_codes UniqueViolation. 0013 복합 PK(code, org_id), API 사전 변경·excluded_counts 조직 조건, 동시 초기화 insert on conflict 및 실제 삽입 행에만 이력 생성. 테스트 DB 2개에 증분 적용 성공; test_n10_dictionary 1 PASS. 데이터 행 삭제/업데이트 없이 제약 변경; 다중 조직 코드 충돌 후 downgrade는 명시적으로 차단. 동시 초기화 및 기존 행/백업 복원 전체 QA 추가 필요.
- 전체 회귀 전용 labmediline_qa_full (기존 테스트 인스턴스 127.0.0.1:55439, 별도 DB/storage/fixture), 0001~0013 upgrade 성공. seed.py의 MASTER_COMBINED 폴더 None 결함 수정. 공식 릴리스에서 포터블 Tesseract 5.5.3, Poppler 26.09.0, 7-Zip 추출 도구 확보; 관리자 상승/기존 PATH 변경 없음. 한글/영어/OSD 인식 언어 확인. 합성 seed 성공(거래처 8, 장비 17, SR 18). Windows 맑은고딕 fixture 및 최신 OCR 버전은 기존 Linux Nanum/Tesseract와 다르므로 정확도 회귀는 별도로 확인.
- 전체 pytest 실행 증적 a21-full-backend-first.log; 결과는 후속 QA 보고에 기록.

### A21 / F06 자동 복구
- 실제 API/PG에서 최초 1회만 구조화 pending 훼손을 주입한 시험이 기존 FAILED. 현재 1회 원문/현재 DB 재구성 및 독립 재검증; 현재 사용자/세션/Agent 버전/거래처 권한 집합 재확인, 동일 run/session/task 유지, 모델은 검증 성공 뒤 1회 호출, 다음 대화 계속. INVALID/VALID 및 RECOVERY 이벤트 보존.
- 대상 F06 5개 + N10 1개 PASS. 영구 훼손, 원문 무결성 실패, 한도 초과는 계속 차단/격리. 자동 재구성 1회는 기존 retry 상한 내 안전한 제안값; 장기 운영·실제 모델 계수/직렬화·권한 회수/복구 전체는 미완료. F06 PARTIAL.
- 전체 회귀는 별도 QA DB에서 실행 중 시작된 수입 worker 필요 조건 누락이 확인됨. 별도 DB 전용 worker로 남은 시험을 수행; 전체 결과 및 환경 원인 별도 기록.

## A21 후속 개발 체크포인트 — 2026-11-29
- 최신 구현 커밋: 543f5a0 (F05 Cal/SQL), 4dbaed1 (fixture context/모델 토큰 및 기존 시험 수정), e3a26ab (F06 일시 장애 자동 복구), 596f691 (N10 및 seed), 6cbf1e1 (A21 원문·정본).
- 전체 backend pytest 119/119 PASS, 51.89초, 격리 PG/실 API/Worker/OCR, fixture/mock 모델, 독립 QA 아님. 초기 100/115 및 실패 원인/시험 변경/재검증 QA_REPORT 참조.
- F05 PARTIAL: QC/Cal/해결률/재발률 구조화 근거 및 결정론적 렌더링 시험 성공. 범용 모델 Claim 출력과 자연어 전체 의미 검증 잔여.
- F06 PARTIAL: 동일 실행·세션의 원문 재구성 후 재검증/재개 및 1회 응답; 실제 외부 provider 전송 직전 JSON/메모리 절단 및 실제 token cap, 장기/권한 회수/동시성 검증 잔여.
- N10: 조직별 PK 증분 수정, 독립 사전 시험 및 0013 새 설치 PASS. 운영 미적용, downgrade 중복 충돌 금지, 백업/복구·동시 초기화 검증 잔여.
- 다음: F05 모델 Claim/자연어 및 F06 provider payload 무결성 보완 → 범용 LLM Planner/다단계 도구 실행·완료판정 → 실제 웹/지도 → 공통 실무 업무·개인·팀장. 기존 F07/F10/복구 결함은 능동 예약 검증 전 처리. Owner 세부 팀 권한 미확정, 운영/유료 미승인.
- A21 통합 개발은 진행 중이며 운영 승인/독립 QA/전체 E2E 완료 아님.

## A22 체크포인트
기준 31aa8c1 보존. F06-WIRE 등록·수정, 모델별 0014 로컬 추정 예산 및 final HTTP body seal, MockTransport/실 PG 재조회 9 PASS. F05 구조화 Claim/provenance 및 UI, 신규 5 PASS. N10 기존 데이터가 존재하는 0012→0013 upgrade/참조/충돌 downgrade 차단 PASS. 전체 backend 133/133, tsc PASS. 세부 차이와 로그 QA_REPORT 참조. F06/F05는 실제 모델·토크나이저 및 범용 의미/동시성 미검증으로 PARTIAL. R-AGENT-01 범용 Planner/다단계 실행 다음. 기존 A21 및 운영 제한 유지.

### A22 / R-AGENT-01 Planner 첫 실행 단위
DEMO opt-in 실제 API 실행 루프, registry read 도구, 실제 PG 결과 다음 결정에 전달, 조회 참조/상한/권한 검사, 부분·없음·실패 표시. 신규 대상 9/9 PASS(7.77초); 합성 fixture/scripted response, 외부 API 0. 기본 비활성. 일반 LLM 실추론·다중 완료 기준·기존 필수 조회와 통합·F07/F10 및 독립 QA는 잔존(PARTIAL). ADR-062 참조. ce96dc7의 F06/F05/N10 기준점 보존.

- Planner 통합 후 새 full4 격리 PG(0001~0014 migration), 합성 seed/OCR/전용 worker 기반 전체 backend 142/142 PASS (40.22초, exit 0, 기존 Starlette warning 1). log a22-planner-full-backend.log. 실제 공급자 및 브라우저/독립 QA 아님.


## A23 Gemini Planner 연동 (Owner 미검수)

- 실제 Native HTTP 요청 경로 구현, 기본 비활성. DEMO/모의 HTTP/실제 무료 시험 구분. 실제 외부 시험 BLOCKED: 정확한 프로젝트 및 결제 비활성 증거 미확인. 별도 합성 시험 스크립트 작성(실제 미실행).
- F06: 최종 JSON bytes 및 countTokens 대상 비교, 원본 업무/근거 검증, 모델 메타데이터/토큰 예산/응답 usage 확인. 실제 공급자 계약 아직 실측하지 않음.
- F07 관련 부분 보강: 신규 외부 Planner 경로 lease fencing, durable dispatch/progress, 제한 초과 후속 차단, 로컬 HTTP timeout, 불명확 요청 격리 및 재전송 금지. 전체 F07/F10 및 잔여 결함은 미완료.
- A21 다음 순서인 웹/지도·공통 실무·개인·08:00·팀장 화면은 실제 모델 연동 시험 이후. F07~F12/N01~N10 잔여 검토 및 수정 의무 유지. 운영 변경/유료/푸시/배포 없음.

- A23 최종 전체 백엔드: a23-full-backend.log, 신규 격리 labmediline_qa_full5, 0001~0014 migration 및 합성 seed/전용 Worker/OCR, 159 PASS / 0 FAIL, 기존 Starlette 경고 1, 44.73초, exit 0. 기존 142 + 신규 17. 실제 외부 모델 NOT_TESTED (무료 조건 BLOCKED), 독립 QA 미실행.


## A25 복구 체크포인트 (부분 검증)
A24 16개 수정/신규 파일 보존(격리 runtime a25-pre-recovery/manifest.json). 누락 6개 후보를 SHA-256 대조하여 복원, 기존 소스 덮어쓰기 없음. 25/25 대상 시험 PASS(웹/거리12, 일정 독립9, 개인/실무4); 0014→0015 기존 합성 데이터 67개 테이블 3454행 내용 해시 동일; 신규 5개 테이블 비어 있음. UI 3개·사이드바 연결 tsc exit 0. 기존 root 데이터 현황 보존. 전체 통합 및 예약 장애·채팅 일정 연동은 후속 미검증. 실모델/운영 활성화 BLOCKED.


## A25 일정·예약·통합 체크포인트
신규 일정 API 6개 시험(조회/변경/취소/동시 stale/권한/정확시간/동일 Worker attempt), 개인/실무 6개(실제 프로세스 분리 재시작, QC/Cal/직원기록 근거 포함). 대상 50/50 PASS, 기존 159 + 신규 33 전체 192/192 PASS, 새 full6 격리 DB/합성 seed, 66.80초, exit 0. Next build 및 TypeScript PASS. 팀장 타인 권한, 공동담당 및 전체 집계 미확정/잔여. 개인 업무 보고 자동 연동, 복합 Planner, H01 거리 UI, 실제 검색 모델/임상 정책 잔여. 브라우저 QA 별도. F07~F12/N01~N10 전체 종결 아님.

### A25 브라우저 후속 체크포인트
신규 Chrome 브라우저 10개 고유 항목 최종 PASS(초기 3 PASS/선택기 timeout, 재개 7 PASS; 단일 전체 PASS로 기록하지 않음). 로그아웃 상태 당일 08시 이후 예약 브리핑 생성 및 읽음, 공통 task_id 및 SELF_ONLY 검증. 실제 정각 장기 운영, 기존 E2E 전체, 독립 QA 미실행. 실모델 BLOCKED, 팀 권한 PROPOSED 유지. 신규 QA worker/API/Next 종료, 기존 격리 PostgreSQL만 유지. 상세 QA_REPORT 및 증거 JSON/CJS 참조.

## A26 — 개발 브랜치 정책 변경
Owner A26 조건부 Push 승인 반영. 기존 local/f09-stabilization-20261129 이력 유지. 원격 Foonimon/Labmediline private, default wip/mvp-stage1-4, 원격 HEAD 09363bf72ec852e00dcee184290161b54db509fe; dev/agent-stabilization 미존재(ls-remote 실제 확인). Railway production API/web Online 확인했으나 연결 브랜치/자동 배포 및 외부 Webhook/Apps 전수 확인 불가. Push BLOCKED, 로컬 체크포인트 지속. 이전 A25 기능 코드 기준 aee722f, backend 192/192, 신규 브라우저 10개 고유 항목 최종 PASS, 기존 전체 브라우저/실모델/독립 QA 미완료. 다음 개발 F07/F10 등 잔여 및 업무보고/복합 도구/거리 UI 연동. 실제 운영 활성화 금지.


## A27 시작 체크포인트
실제 로컬 HEAD f49fd60eb7b6c4cf80c1ae3ea21a6e3455cc28c5, 원격 wip/mvp-stage1-4 09363bf72ec852e00dcee184290161b54db509fe, dev/agent-stabilization 미생성. 원격 Push BLOCKED. A25 192/192는 이전 기준. A27 직접 일정 변경 재현 2 FAIL/1 PASS→수정 후 A25 일정 포함 9/9 PASS. 명시 source/target 분리, 동일 ID, 전후 audit, 권한/같은 날짜 충돌, 조직 calendar advisory lock. 전체 미실행, 실제 외부 미호출. 다음 승인 제약 및 추천, 나머지 A27/A21 유지.


## A27 방문 제약/추천 통합 체크포인트
- 0016 신규 2테이블, 기존 72테이블 3454행의 upgrade 전후 해시 일치. synthetic full7. A27 direct 기준 8573fecdf713bf579c04290452e1ababd467c55f.
- 노송병원 고정 2026-11-30 시작, 승인 오전 제한, 오후 3일 점유→A 12/3 오후; 저긴급/기한/명시 이동가능 CONTACT→B 11/30 오후, 대체 12/1 오전. 조건 미충족 B 없음, 실제 소요/도로 미확인 REVIEW_REQUIRED. 채팅/대시보드 규칙 검사, 승인 출처 검증, 개인 브리핑/화면에 재검토 연결. 자동 이동 없음.
- 대상 18/18 PASS, 전체 198/198 PASS(192+6, 68.68초), tsc/Next build PASS. 0016 데이터 보존 증거 docs/qa. 브라우저 신규 검증 NOT_TESTED, 실제 외부 BLOCKED, 운영 활성/Push BLOCKED.
- R-SCHED-A27-01~07 전체 완료 아님. 임의 자연어/담당자 변경/실제 이동 경로/복수 원자적 재배치/개인 메모리 구조화/알림 이벤트/팀장 권한/전체 F,N 잔여 유지.


## A27 복수 변경 및 이동 검토 체크포인트
이전 783e1df75cdd6e27e1516a611fc624604d8be8c9 보존. 신규 API batch preview/apply: 명시 본인 CONTACT 2~10개, 서명/현재 상태/업무 기한/권한/시간 겹침/확정 약속 검사, 단일 transaction. stale/무승인/타 계정/롤백/재적용 시험 3 PASS. 지역/동일 고객 그룹 및 CONTACT 분리, DRIVE Mock 40분 vs 여유 30분 충돌, 직선 대체 금지, 업무 겹침 2 PASS. 최종 전체 backend 203/203 PASS(71.73초), tsc/build 이전 동일 UI 기준 PASS. 신규 브라우저 미검증. 실제 외부 및 A26 Push BLOCKED. 실방문 B안 원자 적용, 범용 LLM, 승인 메모리/업무 이벤트 영속 알림, 실제 위치/경로, 팀장, 기존 F/N 잔여 유지.


## A28 배포 준비
실제 시작 local d4035eae6e056bacbcec4a6f4d4e5440588cda5b, remote 09363bf72ec852e00dcee184290161b54db509fe, 20 commits/102 files, clean, remote ancestor verified. Railway production dashboard API/Web/Postgres Online 및 두 volume 존재; 기존 배포 문서 wip/mvp-stage1-4 auto deploy, 실제 source/trigger/SHA/revision/backup/restore/variable gate 미확인. 기존 웹 공개 GET /api/health 실제 status ok/db ok/app version 0.4.0-mvp; SHA 아님.
A27 미검증 브라우저: 격리 UI28 9/9 PASS, 실제 Chrome, local API/Next, 합성 고객/일정, 브리핑 test trigger 00:00 (기본 08:00 실벽시계 아님), 외부 차단. 기존 203 backend/tsc/build 유지. 새 앱 변경 없음.
A28 신규 history 255 blobs/5,560,112 bytes, 신규 binary 0/금지 경로 0/주요 비밀키 지표 0. 거래처 예시 식별 문자열 29 hit(반복된 이전 blob 포함), docs/handoff/03 current tip 4 occurrences. 원본 local history 그대로 Push 금지. 실제 DB backup/restore gate BLOCKED: Railway 연결 app 미연결, CLI/인증 config 확인되지 않음. 독립 합성 누적 백업 시험 실행 도구 요청 차단, NOT_TESTED. 원격/배포/DB 변경 0. A28 승인 상태 유지, 배포만 차단. 신규 외부/팀장/일정/하네스 잔여 계속.


### A28 로컬 배포 후보 확정 (미배포)
원본 누적 개발 checkpoint 4eef3bff1f965493c3e45847e9e25e8b1a12e241 및 모든 기존 커밋 보존. 별도 Worktree C:/Users/USER/Labmediline-demo-release-a28, branch local/demo-release-a28-v2, candidate SHA 58151d7d0dad4b1cb3a2b2febabca5ddb3cac90c, parent 실제 remote 09363bf72ec852e00dcee184290161b54db509fe. 첫 candidate 0291ddf53dfe7a727fa7bf2513d2e01a6ab293a4는 문서 내 시험계정 이메일 예시 지표로 제외, local 보존. 원본 history 및 v1을 v2에 merge 금지. A27 검증 소스와 backend/frontend 트리 동일. 신규 전송 106 blob/1,380,970 bytes, 검사 대상 지표/금지경로/신규 binary 0. 전수 개인정보 보장 아님. 실제 Railway 상세 source/SHA/revision/backup/restore 접근 미확보 → Push 및 배포 BLOCKED. 재승인 필요 없음, 인증된 Railway 접근과 안전 검증 필요. UI28 서버 정상 종료, 기존 격리 PostgreSQL/시험 DB 보존. 실제 외부/운영 변경 없음.


## A29 실제 Railway 조회 및 독립 일정 UI
secure-consideration production API/Web source Foonimon/Labmediline wip/mvp-stage1-4, root /backend,/frontend, current deployed SHA 09363bf72ec852e00dcee184290161b54db509fe SUCCESS. PG18/PG 및 원본 API volume 각500MB, staged 없음. DB/volume backup 도구 응답: The database tools are not enabled for this account yet. PG TCP proxies 0, 인증된 로컬 Railway CLI 미확보. 실제 DB revision/백업/복원 BLOCKED; 기존 health/203 synthetic와 혼동 금지. PG16 pg_dump는 PG18 미지원, PG18 client/restore 권장. https://www.postgresql.org/docs/18/app-pgdump.html. enchanting-success 동일 repo/branch, 최근 5 FAILED, 최근24h CPU/MEM 0, 빌드 비용 미확인; 변경 없음.
EventPlanning 신규 일정 optional atomic 등록, 본인 전용 planning view/explicit PUT optimistic timestamp, 공통 task priority/due/id/device 읽기. 미입력/연결 없음 명시, 기존 업무 완료 처리 없음. 관련 26/26 PASS(최초25+1 fixture 오류, admin user ID로 수정), tsc/build PASS, Chrome 5/5 PASS. 전체 시험 별도 증적. A28 최초 release v2 58151d7 보존, 원본 DAG Push 금지. A27/A21/F/N 잔여 유지.


A29 final full regression: 206/206 PASS, 127.21초, isolated full9 fresh seed; code build PASS; Chrome P01~P05 PASS. A28 first release candidate preserved; new A29 source commit to be mapped separately. No deployment.


## A31 첫 검증 단위: AI-first routing + single calendar proposal
기존 source 049d438/actual release 2d20d87, actual DB0016. 현재 opt-in native Gemini Planner/DEMO Planner 선점 방지; 모든 텍스트가 활성 route에서 먼저 Planner에 도달하며 불가능한 기존 기능은 제한 경로 또는 명확한 미지원/확인, 임의 fallback 없음. 새로운 get_team_members/get_schedule_event/get_schedule_recommendation/propose_schedule + get_schedule dept filter 및 실제 담당/거래처 표시, 조회된 일정 refs와 과거 scope/기간을 run 기록에서 복원, current access 확인. 단일 CREATE/UPDATE/CANCEL proposal + explicit UI/user confirmation, actual transaction/audit/receipt, no model-supplied approval. Existing legacy remains available and labeled; 실제 Gemini flags off, TEST_AI_ENABLED true existing trial config, paid/scheduler false (actual SSH flags-only read). No changes to cloud settings/external call.
QA 38 existing focused, 13 new, total219/219 PASS (106.14s fresh isolated full10); tsc/build PASS; actual local Chrome5/5 PASS (scripted fixture). First Chrome failed obsolete selector; retry corrected actual chat controls and reused same synthetic record, expectations unchanged. Old offline OQA01 failure reproduced (SELF); fixed in model-selected structured path, production off means not yet real NLP fix. OQA04 multiple clarifies only, existing batch API not yet planner-linked. Remaining generic write/CBR/working context/state and final prose, team timeline, Dot proactive and F/N QA. Live external still BLOCKED; no claim inference. Source safe candidate/deployment separate.
