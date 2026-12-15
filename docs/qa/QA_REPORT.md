# QA 결과 보고 (합성 데이터 기준, 2026-11-27)

> 모든 결과는 **합성 데이터·로컬 환경**에서 실제 PostgreSQL 16 · Tesseract 5.3.4 · FastAPI · Next.js 15 · Chromium 으로 실행한 것이다.
> 유한한 시험의 통과는 운영 환경의 무오류를 보장하지 않는다. 실제 회사 자료로는 아직 검증하지 않았다.

## 1. 요약
| 구분 | 결과 | 근거 파일 |
|---|---|---|
| 브라우저 E2E (실제 Chromium) | **25/25 PASS** (E21 모니터링·E22 장시간 대화·E23 모바일 업무 기록·E24 새로고침·재로그인 상태 유지·E25 근거 우측 고정·목록→팝업) | `docs/qa/e2e_result.json`, `docs/screenshots/*.png`, `e2e/run_e2e.cjs` |
| API·도메인 자동 테스트 (pytest) | **45/45 PASS** (연속 2회 실행, 멱등) |
| **v2.2 §15 릴리스 차단 테스트(실측)** | **6/6 PASS** + Docker BLOCKED | `docs/qa/release_gate.json`, `scripts/release_gate.py` | `docs/qa/pytest_result.txt`, `backend/tests/test_qa.py` |
| OCR 필드 정확도 (정답셋 12건) | 필드 **113/132 = 85.6%**, QC 셀 **101/120 = 84.2%** | `docs/qa/ocr_eval.json` |
| 백업·복원 | **PASS** — 55개 테이블 4,140행 일치, 원본 26개 해시 일치, 문서↔원본 누락 0 (최종 실행) | `backend/scripts/backup_restore.py roundtrip` |
| 프론트엔드 타입 검사·프로덕션 빌드 | PASS (15개 화면) | `npx tsc --noEmit`, `next build` |
| Docker Compose 이미지 빌드 | **BLOCKED** — 이 환경의 빌드 네트워크 DNS 불가 (Dockerfile 작성, 사용자 PC 검증 필요) | `docker compose build` 로그 |

## 2. 브라우저 E2E (E01~E20)
| ID | 시나리오 | 결과 |
|---|---|---|
| E01 | 미인증 접근 → 로그인 리다이렉트 | PASS |
| E02 | 잘못된 비밀번호 거부 | PASS |
| E03 | 대시보드 실제 DB 집계 표시 | PASS |
| E04 | “7180 장비 누수 … 타병원은 보통 어떻게 처리했어?” → 총괄 분석: 해결률 80% · 재발률 33.3% · 유사명 LX-7810 제외 · 금지 조치 표시 | PASS |
| E05 | 모의 응답에 DEMO 표시 | PASS |
| E06 | “A병원 DPH20-1001 QC…” → 병원·장비 자동 식별 + SQL 승인 이력·QC 자동 조회 | PASS |
| E07 | 업무 기록 구조화: 원문 근거 추출, 확정 원인 미확인 유지 | PASS |
| E08 | 업무 기록 직원 수정 → 제출 → Staging 후보 규칙 검증 | PASS |
| E09~E10 | QC 전체 조회(총건수·페이지) · 장애 분석 대시보드 | PASS |
| E11 | 직원B 가 직원A 세션 URL 직접 접근 → 내용 노출 없음 | PASS |
| E12 | 직원B 거래처 범위 제한(2곳) | PASS |
| E13~E15 | 관리자 웹 업로드 → worker 실제 OCR → 원본 비교 검수 → 승인 | PASS |
| E16 | 동일 파일 재등록 → 중복 차단 | PASS |
| E17~E18 | 품질 평가 목록·상세 · 설정(DEMO·MOCK·제안값) | PASS |
| E19 | 폰 폭 400px 가로 스크롤 없음 | PASS |
| E20 | 브라우저 콘솔 오류 0건 (의도된 401/403/404 제외) | PASS |

## 3. 자동 테스트 (pytest) — 요구사항 매핑
| 요구 | 테스트 |
|---|---|
| 인증·CSRF·세션 격리·재로그인 복원 | `test_unauthenticated_and_csrf`, `test_session_isolation_and_restore` |
| 비인가 조회(거래처 범위) | `test_customer_scope_denied`, `test_cbr_scope_respects_permissions` |
| 동일 요청 중복 실행 방지 | `test_duplicate_run_request_idempotent` |
| 자동 조회·EMPTY/AMBIGUOUS 구분 | `test_auto_retrieval_and_empty_vs_ambiguous` |
| 미승인 기록 공용 검색 제외·실패 보존 | `test_unapproved_not_in_public_search` |
| OCR 실패·임의 생성 금지 | `test_corrupt_pdf_failed_not_fabricated` |
| 동일 파일 재등록·사용 승인 확인 | `test_duplicate_upload_blocked`, `test_upload_requires_attestation` |
| 작업 중단 후 재개(체크포인트) | `test_worker_resume_after_interruption` |
| 잘못된 수치 → 승인 차단, 관리자 점수 우회 불가 | `test_numeric_mismatch_blocks_approval` |
| Master 우선·미연결 보존·동명 자동 병합 금지 | `test_master_first_unlinked_preserved`, `test_same_name_customer_not_auto_merged` |
| A5 유사 표현(누수·누액·Leak·액체 유출) 검색 | `test_symptom_expansion_variants` ×4 |
| A5 통계(반복 방문 병합·결과 확인 기준 해결률·관찰 기간 재발률·출처율) | `test_cbr_statistics_exact` |
| A5 비슷한 이름 다른 모델 제외 | `test_similar_model_excluded` |
| A5 복합 조치 효과 귀속 방지 | `test_combined_action_not_attributed` |
| A5 제조사 금지 조치 차단 · A6 구버전 지침 충돌 | `test_prohibited_action_blocked_and_old_manual_flagged` |
| A5 결과 미기재 → 미확인 · 후속 없음 → 재발 미확인 | `test_missing_outcome_is_unknown_and_no_followup_unknown` |
| A6 RAG Top-K 와 SQL 전체 집계 분리 · 표시 수치=원본 | `test_rag_topk_vs_sql_total` |
| A5 관련 자료 없음 → 근거 부족 | `test_cbr_no_evidence_questions` |
| A5 총괄 분석 실패 기록·재시도 | `test_orchestrator_failure_recorded_and_retry` |
| A5·A6 관리자 정정 = 원본 보존 + 이력 | `test_case_revision_preserves_original` |
| A3 웹 질의 민감정보 제거·인젝션 차단·공식 출처 우선 | `test_web_query_sanitized_and_injection_blocked` |
| A3 내부 DB 전용 설정 | `test_internal_only_setting_skips_web` |
| A4 Staging → 검증 → 승인 → 권한 있는 관련 세션 전달 · 승인 전 노출 0 | `test_work_record_staging_to_memory_delivery` |
| A6 실패 사례 회귀 데이터셋 등록 | `test_regression_registration` |
| A6 분류 사전 버전·충돌 방지 | `test_dictionary_versioning` |

## 4. CBR 합성 시나리오 기대값 대비 결과 (LX-7180 · 누수)
| 지표 | 기대 | 실제 |
|---|---|---|
| 관련 거래처 / 장비 | 5 / 5 | 5 / 5 |
| 고유 사례 / 방문 (반복 방문 2건 병합) | 6 / 8 | 6 / 8 |
| 해결·부분·미해결·미확인 | 4 · 1 · 0 · 1 | 4 · 1 · 0 · 1 |
| 해결률 (결과 확인 5건 기준) | 80% | 80% |
| 재발률 (관찰 90일 충족 3건) / 관찰 미충족 | 33.3% / 1 | 33.3% / 1 |
| 유사명 다른 모델(LX-7810) 제외 | 1 | 1 |
| 원본 출처 확보율 | 100% | 100% (8/8) |
| 금지 조치(접착제 밀봉) | 추천 제외 | 제외(✕) |
| 구버전 매뉴얼(피팅 조임 우선) | 담당자 확인 경고 | 경고 |
| 독립 검증(ID·날짜·권한·집계 재계산) | 통과 | 26/26 |

## 5. OCR 실패 예시 (정답셋 대비, 자동 보정하지 않고 검수 대상으로 남김)
- 단위: `mg/L` → `mo/L`, `uIU/mL` → `ulU/mL` (NUM-02 로 검출)
- 항목: `T4` → `14` (EXT-04), 시리얼: `AF6-2003` → `사6-2003` (ENT-02)
- 문장: `lot 변경` → `lot HS`, 저품질 스캔(블러·저대비): 병원명·모델 누락, 노이즈 스캔: 대부분 실패
- 확대 1.5배 전처리는 81.8% 로 더 낮아 미채택 (`ocr_eval_upscale1.5_rejected.json`)

## 6. 미검증·한계
- Docker Compose 전체 스택 기동은 이미지 빌드까지만 확인(아래 STATUS 참조). 브라우저 QA 는 로컬 프로세스(uvicorn·next dev·worker)로 수행.
- 부하(동시 10명)·성능 p95 측정 미실시. 실제 회사 자료·손글씨 비율 미측정.
- 의미 검색(pgvector)·Claude API·실제 웹 검색·총괄 Claude 자연어 분석은 범위 밖(5~6단계) — 모두 DEMO/MOCK/규칙 엔진으로 표시.

## 7. QA 중 발견·수정한 결함 (회귀 방지 테스트 포함)
| 결함 | 영향 | 조치 |
|---|---|---|
| OCR 결과 한글 띄어쓰기 분리("가 람 내 과") | 거래처·시리얼 오인식 연쇄 | tesseract txt+tsv 1회 실행 |
| 동시 OCR 시 tesseract 스레드 경합(180초 초과) | worker 정지 | `OMP_THREAD_LIMIT=1` |
| JSONB 제자리 수정 → 관리자 결정 미저장 | 동명 거래처 결정 유실 | deepcopy + flag_modified |
| 같은 트랜잭션 검증 사례 timestamp 동일 → 최신 판정 오류 | 차단 사유 오표시 | case_no 순 |
| 장비 이전 이력 무시 → 거래처 오인 오탐 | 정상 이력 차단 | 시점 기준 장비 위치 |
| 실행 이벤트 순번 중복 | 에이전트 실행 실패 | flush 후 순번 계산 |
| 웹 질의 정제가 모델명 숫자를 수치로 오인 | 웹 검색 불필요 차단 | 정규식 경계 |
| 세션 전환 시 이전 대화 잠시 표시 | 잘못된 근거 표시 | 즉시 초기화 |
| worker 가 DB 재시작 시 종료 | 업로드 미처리 | 예외 시 대기·재시도 |
| seed 와 상시 worker 경합 | 일부 문서 미승인 | 처리 중 문서 완료 대기 |


## 8. A9 PHASE 7 — 업무 연속성·맥락·장애 복구 (2026-11-27)
> 모의 모델 기준. 토큰 수는 문자 기반 추정(MOCK). "서버 강제 종료" 는 실제 프로세스 SIGKILL 로 1회, 나머지 장애는 테스트 내 모의(SimulatedCrash: 업무가 RUNNING·lease 보유로 남는 것이 실제 프로세스 사망과 같음).

| 구분 | 시나리오 | 결과 | 근거 |
|---|---|---|---|
| 7.1 | 컨텍스트 한도 강제 도달·자동 압축 | PASS | `test_compaction_same_session_preserves_numbers_and_originals` |
| 7.1 | 장시간 대화 유지·기존 채팅창에서 계속 | PASS | 같은 테스트 + E22(브라우저) |
| 7.1 | 원본 수치(12.5 mg/dL·10 mg/dL)·식별 정보 보존, 원문 미삭제, 확정/추정 분리 | PASS | 같은 테스트 |
| 7.1 | 새 세션에서 관련 업무 기억 복원 / 무관 맥락·타 직원 혼입 방지 | PASS | `test_new_session_restores_related_context_only` |
| 7.1 | 개인 메모리 관련성 필터 | PASS | `test_personal_memory_relevance_filter` |
| 7.1 | 실제 모델 토큰 계수·AI 요약 품질 | NOT TESTED | 5단계(유료 API 금지) |
| 7.2 | 여러 직원 동시 총괄 요청·업무별 컨텍스트 격리·결과 전달 대상 일치 | PASS | `test_orchestrator_concurrent_requests_isolated` |
| 7.2 | 진행 중 총괄 업무 인계(재개) | PASS(간접) | 총괄은 에이전트 업무 안에서 실행 → 업무 재개 시 완료 결과 재사용(코드) · 단독 시험 NOT TESTED |
| 7.2 | 공용 메모리 중복 갱신 방지 | PASS | 기존 `test_work_record_staging_to_memory_delivery` + (session,event) UNIQUE |
| 7.3 | **서버 강제 종료(실제 kill -9) → 재기동 복구** | PASS | `scripts.qa_kill_recovery` → `docs/qa/kill_recovery.json` (죽은 직후 RUNNING·응답 0, 재기동 후 1.7초 내 완료·응답 1) |
| 7.3 | DB 저장 직전 장애 → 롤백 후 재실행, 응답 1건 | PASS | `test_crash_before_final_commit_recovers_without_duplicates` |
| 7.3 | DB 저장 직후 장애 → 재실행 안 됨 | PASS | `test_crash_after_final_commit_not_reexecuted` |
| 7.3 | 업무 큐 중복 전달·중복 생성 | PASS | 위 테스트 + `test_duplicate_enqueue_is_single_job` |
| 7.3 | API 응답 중단 모의 → 제한 재시도 → 격리·관리자 검토 | PASS | `test_repeated_failure_quarantined_for_admin` |
| 7.3 | 권한 변경(세션 보관) 이후 재실행 차단 | PASS | `test_permission_change_blocks_resume` |
| 7.3 | 체크포인트 복구(웹 검색 결과 재사용) | PASS(코드)·단독 시험 NOT TESTED | 현재 Mock 웹 검색은 재사용 여부를 외부 비용으로 구분할 수 없음 |
| 7.4 | 하네스 변경·회귀·롤백 | PASS | `test_harness_change_requires_regression_and_rollback` |
| 7.4 | 기존 기능 회귀(로그인·격리·업로드·OCR·Master·검색·Staging·승인·CBR·평가·출처 분리·미승인 차단) | PASS | 기존 pytest 32 + E2E 20 재실행 |
| 운영 | 모니터링 화면(업무 큐·압축·검토 필요·MOCK 구분) | PASS | E21 |
| 운영 | Docker Compose 전체 스택·임시 터널 | BLOCKED | 이 환경 빌드 네트워크 제한 — 사용자 PC 필요 |

### QA 중 발견·수정한 결함 (A9)
| 결함 | 영향 | 조치 |
|---|---|---|
| 압축 요약이 최근 수치 20개만 담아 직원이 말한 원본 수치(12.5 mg/dL)가 시스템 응답 수치에 밀려 누락 | 모델에 전달되는 맥락에서 핵심 수치 유실 | 직원 원문 수치(단위 우선)를 모두 앞에 두고 시스템 수치는 개수만 표시 |
| 압축 후에도 사용률 167%(모의 한도 6,000) — 고정 비용(도구·근거·출력)이 한도에 근접, 체크포인트에 구조화 상태 전체 전송 | 실제 모델이면 호출 실패 | 모델에는 요약만 전송, 요약 길이 제한, 보존 개수 자동 축소, 초과 시 CTX-02, 모의 한도 12,000(migration 0005, PROPOSED) |
| 모니터링 사용량 표에 웹 검색용 MOCK 라벨 오표시 | 의미 혼동 | "MOCK 토큰 추정" 라벨로 교체 |
| 테스트와 개발 서버 job loop 가 같은 업무를 경쟁 점유 | 테스트 오판 | 재시도 대기 시간을 길게 두고 테스트에서만 만료 처리 |


## 9. v2.2 §15 릴리스 차단 테스트 실측 (2026-11-28, `scripts.release_gate`)
| 항목 | 합격 기준 | 실측 | 결과 |
|---|---|---|---|
| 원본 수입 | OCR·페이지 출처·실패/재시도, 중복 0, 등록 대사 100% | 등록 24건 상태 합계 24/24, 동일 해시 0, 출처 없는 OCR 페이지 0, 사유 없는 실패 0 | PASS |
| DB 정본 | 수치·단위·날짜 일치 100%, 전체 조회 누락·중복 0, EMPTY 표시 | QC 59/59 원본(Excel 셀·스캔 OCR 텍스트+후보 행) 일치, API 표시값 59/59, 서비스리포트·QC·Cal 전 페이지 순회 누락 0·중복 0, EMPTY 표시 | PASS |
| 검증 평가 | 차단 사례 저장 차단, 정정·재검증 이력, 승인 전 공용 노출 0 | 차단 사유 있는 승인 0, 미승인 정본 노출 0, 실패·보완 후보 보존 | PASS |
| 개인 에이전트 | 직원 2+관리자, 세션 생성·복원·검색, 교차 접근 0, 필수 검색 정답셋 누락 0 | 타 직원 세션 404·목록 미노출, 정답셋 10건 누락 0(`tests/data/retrieval_answer_set.json`) | PASS |
| 웹 시연 | 대시보드→수입→검수→검색→채팅→평가, 새로고침·재실행 후 상태 유지 | E2E 24/24(E24: 메시지 3→3→3, 검증 번호 유지) | PASS |
| 복원/보안 | 백업 복원 해시·건수 대사, 키·고객 데이터 유출 0, 모의 응답 DEMO 표시 | 62 테이블 행 수 일치·원본 해시 일치, Git 금지 파일 0·비밀값 패턴 0, DEMO 미표시 0, 유료 API 실행 0 | PASS |
| Docker Compose 전체 스택 | — | 작업 환경 빌드 제한·컨테이너 재시작 | BLOCKED |

### 게이트 실측으로 발견·수정한 결함
| 결함 | 영향 | 조치 |
|---|---|---|
| QC·Cal 조회 API(`/api/qc`·`/api/cal`)와 에이전트 도구(`get_qc_history`·`get_cal_history`)가 서비스리포트와 **내부 조인** → Excel 로 수입한 QC 51건·Cal 5건이 화면·에이전트 근거에서 누락(QC 59건 중 8건만 표시) | §15 "전체 조회 누락 0" 위반, A1·A2 수입 데이터가 업무 대화에 쓰이지 않음 | 외부 조인 + 출처(시트·행) 표시, CSV 내보내기 보정. 게이트 재측정 59/59 |
| 제출한 업무 기록의 검증 결과(VF 번호·상태)가 제출 응답에만 있어 새로고침·재로그인 후 사라짐 | §15 "새로고침 후 상태 유지" 위반 | 업무 기록 조회 응답에 최신 검증 결과 포함(E24) |
| 재개 테스트가 수기로 만든 '중단 전 완료 페이지'에 OCR 엔진 출처 누락 | 게이트 출처 검사 오탐(테스트 데이터) | 테스트를 worker 와 같은 출처 필드로 수정 |

### 2026-11-28 Owner 화면 확인 중 발견·수정
| 결함 | 영향 | 조치 |
|---|---|---|
| 데스크톱에서 '근거·출처 보기'를 누르면 모바일용 배경 막이 레이아웃 칸을 차지해 근거 패널이 채팅 아래로 밀려남 | 우측 패널 레이아웃 깨짐(Owner PC 화면에서 확인) | 배경 막을 레이아웃 흐름에서 제외, 992px 이상 우측 고정. E25 로 재발 방지 |

## 2026-11-29 A18/A19 — 개인 에이전트 및 실제 웹 검색
F09 후보: 이전 격리 단위 시험 19 PASS, 실제 로컬 전체 checkout에 원본 SHA256 확인 후 git apply --check/apply/diff --check/py_compile PASS. 이는 PostgreSQL 통합/독립 QA가 아니다. 기존 QA 기록은 당시 결과로 보존, 최신 HEAD의 전체 검증으로 간주 금지.
A19 §12 신규 필수 QA는 추적표 §5 및 개발 정본 §17.8로 등록, 전부 NOT_TESTED. 실제 Gemini/Maps 호출 0건, 발생 과금 0. 무료 등급과 Paid Tier 포함량 분리. 운영 데이터·DB·배포 변경 없음.

### F09 실제 로컬 PostgreSQL 통합 (2026-11-29)
- 격리 Windows worktree, PostgreSQL 16.16 신규 클러스터, DB/사용자/포트/data_directory 확인 후 합성 데이터만 사용. 운영 Docker·DB·원본·환경변수 미사용.
- alembic 0001~0012 PASS. 실제 저장소 단위 19개 및 PostgreSQL/API 통합 3개 = 22 passed, 1 warning in 1.76s, exit 0. 경고: Starlette TestClient의 httpx 사용 deprecated.
- 테스트 파일: backend/tests/test_f09_regression_gate.py, backend/tests/test_f09_postgres_gate.py. 통합: 빈 데이터셋 차단, 양측 누락 실패, 실제 CBR-05 재실행 및 savepoint 롤백, 신규 사례 후 재검증, 활성화/롤백, 과거 HAL-02 미재현 차단.
- 증적: 별도 runtime의 f09-postgres-test.log, migration.log, run_qa.py. 전체 기존 회귀/E2E/독립 QA NOT_TESTED. OCR/Poppler Windows 실행환경 미확보.
- 잔존: SEC/WEB/RET 실제 재실행, 과거 원문 미보존, 자연어 기대 의미/근거 검증, 원본 데이터 변경에 대한 snapshot fingerprint, 동시 활성화 경쟁 및 F05/F06/F07 연계. 게이트 통과는 전체 품질 보증이 아님.

- frontend/app/monitor/page.tsx: 비통과 사유 및 빈 데이터셋 표시 개선, npm ci --ignore-scripts 및 tsc --noEmit PASS. 브라우저 E2E NOT_TESTED.

### H01 대상 회귀 (2026-11-29, 격리 실 PostgreSQL + fixture)
- 수정 전 test_h01_s014.py::test_s014 FAIL (최초 요청이 task 상태에서 유실), h01-before.log. 수정 후 test_s014 PASS(1.97초).
- H01 4개 + F09 22개 = 26 passed, 1 warning in 8.07s, exit 0 (h01-f09-regression.log). 합성 거래처 6개 후보→5개, 부족 2개, 없음 0개, 도구 장애 실패, stale/권한 밖 선택, 미지원 거리, 유사 모델 토큰 제외. 실제 사용자의 거래처/실제 외부 모델은 사용하지 않음.
- S-014를 필수 회귀 테스트 파일로 등록. 기존 런타임 하네스 활성화 게이트에 이 전체 시나리오의 증적 연결은 PENDING. 기존 전체 pytest·브라우저·독립 QA NOT_TESTED.

## F06 대상 검증 (2026-11-29, Owner 미검수)
- f06-before.log: 2 FAIL(극단적 ratio overflow로 정상 실패 전이 불가, pending 훼손에도 모델 호출).
- f06-after.log: 2 PASS; f06-h01-f09.log: 29 PASS.
- f06-final.log: 28 PASS / 2 FAIL(F09 실제 PG replay). 원인: symptom_codes 전역 PK + 조직별 기본 사전 자동 seed. 실제 격리 DB의 직전 합성 테스트가 만든 seed/history 각 8개만 제거, F06 총괄 테스트 사전은 unique/rollback으로 분리. 제품 사전 구조는 아직 수정하지 않음.
- f06-final-rerun.log: 30 PASS / 1 Starlette TestClient deprecation warning, 13.46초, exit 0. F09 22, H01 4, F06 4. F06 정상/반복 압축 실제 gateway 입력, 원문 수치/출처/업무 ID, 원문 변조 차단, 과한도/업무 상태 훼손 차단 및 QUARANTINED, 총괄 결과 변조 차단.
- 실 PostgreSQL 16.16, fixture/mock, 유료/외부 호출 없음. 전체 회귀·브라우저·실모델·독립 QA 미실행. 증적은 C:/Users/USER/Labmediline-qa-runtime 로그.

## F05/N01 대상 검증 (2026-11-29, Owner 미검수)
- f05-before.log: 3 FAIL(장비별 수치 바꿔치기, 과거 맥락 수치, 검증 전 스트림).
- f05-first-rerun.log: 33 PASS, f05-combined.log: 35 PASS. f05-sql.log 및 f05-sql-rerun.log: 추가 테스트 fixture 필수 name 누락 및 수정 스크립트 quoting 오류, 둘 다 수정; f05-sql-final.log: F05 6 PASS.
- f05-final-combined.log: 36 PASS / 1 Starlette TestClient deprecation warning, 16.39초, exit 0. QC Claim 거래처/장비/SN/항목/값/단위/날짜/Lot/Level/기록·원본 ID 및 승인 상태 불일치, 일반 예시, live buffer 노출 차단, 실제 PostgreSQL 조회/권한 시험. 합성 DB에서만 실행.
- 미실행: 전체 기존 회귀, E2E, 독립 검수, 실제 API. F05 완전한 LLM Claim/전체 의미 검증 아님. 검증 전 본문 스트리밍 보류는 임시 안전 조치이며 진행 상태 SSE 유지.

## A21 / N10 대상 검증
- n10-before.log: 1 FAIL (실 PostgreSQL UniqueViolation, LEAK 전역 PK).
- 0013 두 격리 DB 적용 성공. n10-after.log 1 PASS, 0.12초. 서로 다른 조직의 동일 코드 및 동의어 분리, SEED 이력 확인.
- full-seed-first.log: MASTER_COMBINED folder None으로 실패. seed.py skip 수정 후 full-seed-ocr.log: 합성 시드 완료. 외부 유료 API/운영 미사용. full QA 결과 별도 기록.

## A21 / F06 자동 복구
- f06-recovery-before.log: 1 FAIL (일시적 인계 오류가 영구 격리로 종료).
- f06-recovery-after.log: 6 PASS (F06 5 + N10 1), 7.90초 exit 0. 1회 재구성 성공 시 기존 run/session/task ID 및 원문 보존, INVALID→VALID/RECOVERY, 모델 1회, 응답 1개 및 같은 세션 후속 요청; 기존 영구 오류 차단 시험 모두 유지.

## A21 전체 백엔드 회귀 / F05 Cal 및 통계
- 최초 전체 실행(a21-full-backend-first.log): 100 PASS / 15 FAIL, 211.57초, exit 1. 원인: 정상 조회/복구의 fixture 과한도, 복합 모델명 인식, 수입 Worker 미기동, 오래된 개인 메모리/모델 fallback 시험 계약 및 원본 fixture 경로, 승인 정본 편집 시험 조건.
- a21-context-budget-rerun.log: 위 실제 코드 회귀 8개 수정 후 8 PASS. fixture 전용으로 실제 사용하는 근거를 투영하고 쓰지 않는 도구 스키마 제거(전체 SQL 근거 및 원문 DB는 그대로). 복합 모델 토큰 경계 수정. 실제 외부 provider에는 이 투영 미적용.
- a21-f05-cal-stats.log: QC 포함 9 PASS. Cal 원본 행/승인/권한 및 CBR 해결률·재발률 구조화 Claim, 검증된 문장 렌더링. 실제 독립 SQL 분모·분자·비율 대조 및 Cal 권한 시험 추가.
- 시험 수정 공개: 개인 메모리는 기존 /api/memories를 직접 사용(기억해 명령은 기존 공용 특이사항), Gemini mock clock으로 기존 재시도와 fallback streaming/POST 순서를 검증, SCANS는 설정된 fixture 경로, 수치 변조는 승인 정본 대신 동일 OCR 내용의 고유 합성 업로드에 대해 NUM-01/409/점수 우회 불가 검증. 시험 제거 없음, 제품 권한/승인 정책 변경 없음.
- 신규 labmediline_qa_full2, 별도 full2-* 디렉터리; 0001~0013 새 설치 및 합성 시드 성공. 포터블 Tesseract 5.5.3 kor+eng, Poppler, 실제 수입 Worker. 최신 전체 실행 a21-full-backend-second.log: **119 PASS / 0 FAIL**, 1 Starlette deprecation warning, 51.89초, exit 0. F05 신규 4개 포함. 첫 실패 로그 보존. 개발 커밋 543f5a0 및 4dbaed1.
- 잔존: F05 임의 자연어 의미/모델 생성 Claim 계약 및 전 유형, F06 실제 provider 직렬화에서 _slim 및 문자열 절단으로 검증 후 근거 손실 가능(실호출 미실시), F07~F12/N01~N10 잔여·동시성·백업복구·독립검수·E2E 미완료. 119 PASS는 위 범위만. 유료/실외부 API 0, 운영 DB/파일 변경 0, 푸시·배포 0. 로그 위치: C:/Users/USER/Labmediline-qa-runtime. 다음 실행 기준: 이번 QA 문서 커밋의 실제 HEAD.

## A22 / Provider wire 및 Claim 보강
- 기존 기준 31aa8c1, 119/119 PASS 보존. f06-wire-before.log: 2 FAIL (실제 MockTransport 수신 Gemini JSON 절단 및 Anthropic str(dict) 계약). f06-wire-after.log: 2 PASS. f06-wire-source-final.log: 9 PASS (MockTransport bytes 및 수신 JSON 전체 비교, transient mutation rebuild, persistent/unknown/budget block, fallback 개별 예산, Anthropic 계약 mock 수신, 실제 FastAPI/PG 동일 업무 read-only 재조회 및 재검증). 실제 외부 호출 0.
- 0014 ModelSpec 로컬 제안 예산, UTF8 byte conservative estimate 및 출력 예약; 공급자 공식 tokenizer/context 검증 아님. 데이터/도구/승인/원문 보존 실패 시 차단. 기존 관련성/원문 체크포인트 구조 재사용, 필수 결과 자체가 과대할 때 조용히 삭제하지 않고 격리; 자동 분할 조회는 후속 Planner.
- a22-f05-typed.log: 43 PASS (F05/F09/F06 대상); 신규 F05 5개. 구조화 Claim exact source, 장비/외부 인용/원인 가설/정상 기술 설명, malformed claim 차단. 외부 인용 fixture의 is_mock=False는 가상 구조 시험일 뿐 실제 검색 수행 아님. legacy PASS는 자동 차단 결과, claim_status는 별도.
- a22-n10-populated-upgrade.log: 0012 populated → 0013 PASS, 기존 7개 테이블 전체 row JSON 비교, 두 history join 동일, FK 정의 동일, 새 조직 동일 코드 분리, unsafe downgrade 실패 및 0013/데이터 보존. 기존 failure_cases.symptom_code/history.code는 사전의 직접 FK가 아니라 org+code 논리 참조; 신규 FK 강제하지 않음. 전용 DB labmediline_qa_n10_upgrade; script backend/scripts/qa_n10_upgrade.py.
- 전체 a22-full-backend.log: 새 labmediline_qa_full3, 0001~0014 및 합성 seed, 실제 Worker/OCR, **133 PASS / 0 FAIL**, 1 Starlette deprecation warning, 33.66초, exit 0. tsc --noEmit exit 0. 실모델, 실제 외부 웹/지도, 브라우저 E2E, 독립 QA NOT_TESTED.
- 시험 변경 근거(독립 검수용 정확 diff 별첨):
  - A21 test_continuity: 기억해 명령은 공용 특이사항 정책으로 변경되어 기존 개인 메모리 API를 사용, 선택/제외 양쪽 검증 및 메모리 비활성 정리.
  - A21 test_ops_data: 실제 기존 fallback 정책의 primary 반복/stream→plain 경로 검증. 고정 10초 assert는 각 재시도 남은 예산과 fallback 20초 검증으로 변경, primary 재시도 6회 또는 timeout 1회 및 fallback ID/순서 검증; 제품 fallback 정책 완화 없음.
  - A21 test_qa: SCANS를 실제 seed 설정 경로로 변경; 승인 정본은 NOT_EDITABLE이므로 독립 미승인 합성 업로드에서 NUM-01 차단/409/점수 우회 불가 유지; SQL 해결/재발 분모·분자 변조 검증 추가.
  - A21/A22 H01 test: 격리 DB allowlist에 전용 QA DB 이름만 추가. A22 test_ops_data: httpx json= 대신 content= 검증된 bytes를 수신 후 JSON decode; 기존 순서·timeout·reasoning 조건 유지.
  - 원본 기대값의 차이와 근거를 공개. 독립 검수 완료로 표시하지 않음.
- 로그는 C:/Users/USER/Labmediline-qa-runtime. 운영/유료/실외부 API/푸시/배포 없음.

### A22 Planner 대상 회귀
- log: a22-planner-target.log; pytest tests/test_llm_planner.py -q --tb=short; 9 passed, 1 기존 Starlette warning, 7.77s.
- 실제 API + 격리 PG; 모델 결정만 scripted fixture. 두 순차 도구 실행, 첫 결과에서 모델명 취득 후 두 번째 조회, 요청 3/결과 2 및 실제 ID 검증, ToolCall 기록/실무 업무 미생성.
- 허위 참조, 미등록 SQL 도구, 접근 금지 거래처, 추가 인자, 잘못된 JSON 형식, 중복 호출, 빈 결과, 모델 응답 직후 권한 검사 실패 검증.
- 독립 QA 아님. 실모델 의도 추론 또는 실제 웹/지도/외부 API 실행 아님. 기존 H01 test의 DB whitelist에 full4 합성 DB만 추가.

- Planner 통합 후 새 full4 격리 PG(0001~0014 migration), 합성 seed/OCR/전용 worker 기반 전체 backend 142/142 PASS (40.22초, exit 0, 기존 Starlette warning 1). log a22-planner-full-backend.log. 실제 공급자 및 브라우저/독립 QA 아님.


## A23 Gemini Planner Native HTTP 경로

- 공식 자료 확인(2026-11-29 KST): https://ai.google.dev/gemini-api/docs/pricing.md (무료 텍스트 추론 지원 모델과 기능별 비용 구분); https://ai.google.dev/gemini-api/docs/models/gemini-3.6-flash 및 https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite (입력 1,048,576/출력 65,536); 3.8 Flash 정확한 한도는 models.get 실조회 필요. https://ai.google.dev/api/models, https://ai.google.dev/api/tokens (generateContentRequest 전체 countTokens), https://ai.google.dev/gemini-api/docs/billing, https://ai.google.dev/gemini-api/terms (무료 서비스 데이터 이용/의료 조언·임상·규제 의료기기 사용 제한), https://ai.google.dev/gemini-api/docs/structured-output. 공개 가격표는 사용자 프로젝트의 무료 상태 증명 아님.
- a23-native-final-target-v2.log: 17 PASS, 1 기존 Starlette warning, 5.01초, exit 0. 실제 MockTransport의 모델 사양/토큰계수/생성 요청 비교 및 12K 이상 원문 보존, 타임아웃 후 추가 호출 차단, 무권한/예산/위변조/응답/증거 오류 차단, 실제 FastAPI/격리 PG 다단계 도구 및 완료 전 장애·재획득·재전송 차단. 공급자 응답은 scripted mock, 실제 Gemini 의미 판단 증거 아님.
- 기존 DEMO 및 F06 관련 18 PASS(초기 보강), 31 PASS(중간 결합); 최종 전체 QA 결과 별도 아래. tsc --noEmit / compileall exit 0. 브라우저 및 독립 QA NOT_TESTED.
- 실모델 실행 스크립트 backend/scripts/qa_gemini_planner_live.py 작성, compile만 검증. 고정 합성 시나리오, 전용 신규 빈 QA DB, 별도 키/검증 증거 필요. proof는 수동 확인 기록이며 자동 Cloud Billing 증명 아님. 키/증거는 repo 외부, 키를 채팅/로그에 남기지 않음. 현재 무료 계정 상태 미확인으로 미실행, 실제 HTTP 0, 유료 0. Google Search/Maps grounding 미실행.
- 기존 테스트 조건 변경: H01 격리 DB allowlist에 full5만 추가. 실제 기대값 변경 없음. 정확 diff 별첨. 테스트 통과가 독립 QA/실제 의미 검증/운영 안전 보증 아님.
- 기존 H01 결정론적 명시 경로 및 승인/쓰기 경로 유지. 일반 Planner 복합 완료 및 외부 경로 F07/F10 확장, 자동 재개 대신 검토 격리, 실제 모델 별 응답 계약 검증 잔여. 운영 데이터 변경·GitHub 푸시·Railway 배포 0.

- A23 최종 전체 백엔드: a23-full-backend.log, 신규 격리 labmediline_qa_full5, 0001~0014 migration 및 합성 seed/전용 Worker/OCR, 159 PASS / 0 FAIL, 기존 Starlette 경고 1, 44.73초, exit 0. 기존 142 + 신규 17. 실제 외부 모델 NOT_TESTED (무료 조건 BLOCKED), 독립 QA 미실행.


## A25 복구 대상 검증
- HEAD 0428d75, 기존 dirty 8 + untracked 8 스냅샷 보존. A24 recovery bundle의 backend 3/UI 3 파일 원본 SHA256 일치, 미존재 파일만 생성.
- a25-target-first.log: 25 PASS / 0 FAIL, 5.50초, 기존 warning 1, exit 0. 기존 f09 격리 PG에서 실제 API/DB 및 MockTransport, 일정 계약 9개 포함. 실제 외부 API 0.
- a25-migration.log: 새 full6 격리 PG, migration 0001~0014, 합성 seed 3454행/67개 기존 테이블(버전 테이블 제외), 0014→0015. 전체 행 내용 정렬 SHA256 동일; 신규 테이블 5개 비어 있음. 증거 a25-migration-before.json/a25-migration-after.json. 이전 full5 worker 중복 기동 없음.
- a25-tsc.log: tsc --noEmit --incremental false exit 0. 브라우저 미검증.
- 범용 일정 runtime, 실제 재시작, 전체 QA 후속. 팀 권한 PROPOSED. 실제 외부 시험 BLOCKED, 운영 데이터/유료/푸시/배포 0.


## A25 일정·예약·전체 통합 검증
- a25-fence-target.log: 기존 f09 대상 DB의 기본 demo 계정 인증 실패로 continuity 10개 setup ERROR, 나머지 21 PASS. 기존 기대값 변경 없음. 인증 실패한 시험은 새 full6 전체에서 재검증.
- a25-schedule-api.log / v2: 4 PASS / 1 FAIL (변경 직후 취소 후속 요청 fingerprint 불일치). UTC 정규화/DB refresh 후 v3 5 PASS. 기대값 완화 없음.
- a25-integrated-target.log: 50 PASS, 20.63초, exit 0. 실제 FastAPI/PG, Gemini MockTransport, 날짜별 업무 상태, 조회-확정-변경/취소, 권한 회수, 타 고객 접근 차단, stale same-worker attempt, 브리핑 복구(별도 OS 프로세스, 커밋 전/후 장애 주입 및 lease 만료 모의), QC/Cal/직원기록 원본 참조.
- a25-full-backend.log: **192 PASS / 0 FAIL**, 66.80초, 기존 Starlette warning 1. full6 신규 PG, 0014 기존 합성 3454행 보존 검증 후 0015, 별도 OCR worker. 기존 159 + 신규 33. 기존 H01 QA DB allowlist에 full6만 추가, 기대값 변경 없음.
- a25-frontend-build.log: tsc --noEmit --incremental false 및 Next.js 15.1.12 build exit 0. 신규 /personal-agent, /practical-team 포함. 브라우저 별도.
- 이전 full5 OCR Worker 무처리/무대기 확인 후 해당 격리 프로세스만 종료, full6 별도 OCR Worker 실행. 실제 외부 모델/유료/API/운영 데이터 변경/푸시/배포 0.
- 신규 구현은 사용자 자기 업무 범위 및 결정론적 DB 브리핑. 실제 실모델/grounding 차단, 팀 권한 PROPOSED. 전체 F07/F10 종결이나 독립 QA 아님.

## A25 신규 기능 브라우저 검증 (합성 UI25 DB)
- 신규 DB `labmediline_qa_ui25` 0001~0015 적용 및 합성 기본 계정 seed. API 127.0.0.1:58006 / Next 127.0.0.1:53006, 실제 Chrome headless 및 Playwright 1.64.1(기존 npm 캐시 오프라인 설치). 실제 외부 모델/유료/Grounding 호출 없음. 브라우저 외부 URL 요청 차단.
- 초기 실행 UI01~03 PASS, UI04 상태 선택기 exact label 탐색 timeout 1건. `a25-browser-initial.cjs` / `a25-browser-initial-result.json` 보존. 앱 수정 없이 기존 합성 업무의 OPEN 상태와 실제 task_id를 재확인하고 상세 편집 영역의 select를 지정하여 UI04부터 재개.
- 재개 실행 UI04~10 7 PASS, 39.17초, exit 0. `a25-browser-resume.cjs` / `a25-browser-resume-result.json` 보존. 두 실행에 걸쳐 10개 고유 항목 최종 PASS, 최초 단일 실행은 FAIL로 보존. 상태 변경/권한/기대값 완화 없음. 개인 에이전트/업무현황 동일 task_id, 이전 데이터 현황 보존, 로그아웃 중 서버 브리핑 실제 생성 및 읽음 처리, 모바일 390px 가로 overflow 없음, 관리자 자동 권한 확대 없음, uncaught page errors 및 HTTP 5xx 0.
- 오전 8시 기준은 테스트 날짜의 08:00 이후 opt-in, 당일 지연 생성 실제 확인. 정확히 08:00 벽시계 장기 운영은 NOT_TESTED; 이전 별도 프로세스 장애 주입과 lease 만료 모의 복구 시험과 구별.
- 전체 기존 브라우저 E2E suite/독립 QA/실운영/실모델은 미검증. 결과는 신규 범위 브라우저 시험에 한함. 원본 스크린샷 및 로그는 격리 runtime/browser-qa-a25 보존.
- full6 OCR worker와 UI25 API/Next만 PID·부모·루프백 포트 확인 후 종료. 시작 전부터 가동 중인 격리 QA PostgreSQL(PID 18500, pgdata-f09) 유지, 종료 후 다른 DB client 0 확인. 운영 서비스/DB/볼륨 변경 없음.

## A26 개발 이력 보존 preflight
- 실제 git ls-remote: 원격에는 wip/mvp-stage1-4(09363bf72ec852e00dcee184290161b54db509fe)만 존재. origin 저장소 이름 일치. GitHub API private/default wip/mvp-stage1-4 확인. dev/agent-stabilization 충돌 없음, 아직 미생성.
- Railway production overview: API/web/Postgres Online 확인. 서비스별 source branch, 자동 배포/PR 환경, GitHub Actions 실행 설정, Webhooks/Apps 및 외부 자동 배포 전체는 확인하지 못함. 기준 및 A25 tip에 .github/workflows 없음, 신규 16개 커밋 경로 변경 없음. 파일 부재/기본 브랜치만으로 안전 증명 불가. 최초 Push BLOCKED.
- a26-preflight-scan.log (격리 runtime): 기존 remote..A25 tip 신규 Git blob 200개 / 4,174,099 bytes, 신규 binary 0, 금지 경로 0, 7개 credential pattern 지표 0. A25 tip 추적 blob 355개 / 54,008,966 bytes 중 binary 96개는 내용 미검사. 텍스트 지표 2개는 docker-compose.yml 29/50줄의 환경변수 참조 비밀번호 및 로컬 compose host 확인, 실제 값 출력 없음. 금지 추적 경로 0. 개인정보/원본 여부에 대한 내용 감사 전수 완료 아님. 패턴 검사만으로 비밀 없음 보장 불가.
- .gitignore 추가: env 변형/키/덤프/로그/캐시. git check-ignore 8개 금지 예시 일치, .env.example 허용 확인. 문서 및 ignore만 변경; 앱 코드/DB/빌드/외부 API 변경 없음, 전체 pytest 재실행 NOT_TESTED. 이전 A25 192/192 시험 기준과 구분. 로컬 커밋 후 원격 branch 생성/Push 안 함.


## A27 직접 일정 변경
- 실제 Git 시작 f49fd60eb7b6c4cf80c1ae3ea21a6e3455cc28c5, 원격 09363bf72ec852e00dcee184290161b54db509fe, dev ref 없음.
- a27-direct-before.log: 2 FAIL, 1 PASS. 동일 날짜 원본+목표 자연어 식별 실패, 충돌 이유 누락. 합성 데이터, 기존 API/PG fixture.
- a27-direct-final.log: 9 PASS, 11.67초, 기존 warning 1, exit 0. 신규 3 + 기존 6. 날짜 외 필드/ID 보존, 중복 없음, 전후 audit, 모호/권한/충돌 차단. 기존 기대값 변경 없음.
- 직접 경로 문법 한정, 기존 조회 후 확정 유지. legacy 기간/소요 불명확 시 같은 날짜 보수적 충돌. calendar 조직 잠금은 기존 API/채팅 쓰기 경로에 적용; 다른 경로 및 동시성 전체 미검증. 최적화·실모델·전체 QA 미완료. 운영/유료/Push 0.


## A27 0016 / 방문 추천 1차 QA
- a27-opt-first.log: 18 PASS, 21.82초, exit 0. 신규 A27 6 + A25 일정 6 + 개인 6. 합성 노송병원 원문과 승인 메모리, 2026-11-30 시작, A 12/3 오후, B 11/30 오후 및 대체 12/1 오전, 보호 약속/기한, 원문 비활성, 범위, 새 규칙 기존 일정 재검토, 브리핑 payload. 실제 일정 자동 변경 없음. 이동/소요 미확인 후보 표시.
- a27-migration.log: full7 0001~0015 및 합성 seed, 0015→0016. 기존 72테이블 3454행 정렬 내용 SHA256 전부 동일. 신규 visit_constraints/event_planning 비어 있음. 증거 a27-migration-before/after.json.
- a27-full-backend.log: 198 PASS / 0 FAIL, 68.68초, 기존 Starlette 경고 1, exit 0. 신규 full7 별도 OCR worker. 기존 192+신규6. 기존 시험 변경 H01 isolation allowlist full7만 추가, 기대값 변경 없음. tsc --noEmit --incremental false / Next build exit 0. A27 browser/실모델/독립 QA NOT_TESTED/BLOCKED.
- 실제 외부 API, 유료, 운영 DB 변경, Push, 배포 0. 기존 QA PostgreSQL 보존. 추천 구조는 제한된 반일/CONTACT 기준이며 범용 자연어, 실제 거리, 원자 다중 변경, 이벤트 dedupe, 팀장 권한, 전체 F/N 종결 아님.


## A27 복수 변경 / 경로 검토 최종 QA
- a27-batch-first.log: 3 PASS, 3.09초. 실제 API/PG, preview 읽기, explicit confirm, 타 계정/재적용/충돌 차단, 두 번째 변경 감사 시점 장애 주입 후 전체 롤백, 기존 일정 ID/업무/감사 이력 보존.
- a27-batch-route.log: 5 PASS, 5.07초. 추가 지역/연락 구분, Mock HTTP DRIVE 2400초 vs 여유1800초 충돌, 직선거리 대체 금지, 작업 겹침 검증. 실제 외부 경로 미호출. API 기본 provider 없음.
- a27-full8-backend.log: 203 PASS / 0 FAIL, 71.73초, 기존 Starlette warning 1, exit 0. 새 격리 full8, 0001~0016 migration/합성 seed, 별도 OCR worker. 기존192+신규11. H01 allowlist full7/full8 추가만, 기존 기대값 변경 없음. 이전 full7 198 PASS 및 동일 UI tsc/build PASS. 신규 브라우저/독립 QA 미실행.
- A26 staged 신규 변경 6개 텍스트 파일 검사: 주요 비밀키 pattern 및 금지 경로 0. 실제 키/환경 파일/운영 자료/토큰/로그 커밋 없음. 전체 보안 감사 완료 아님. 운영/외부 호출/유료/Push/배포 0.
- 정확한 방문 시작·종료, B안 신규 방문 포함 재배치, 지속 이벤트 dedupe/선호/개인 기억/실제 거리/팀장·범용 LLM/기존 F/N은 미완료. 복수 경로는 명시 CONTACT만 검증. 프로덕션 적용 아님.


## A28 배포 preflight / A27 추가 로컬 브라우저 검증
- 시작 SHA d4035eae6e056bacbcec4a6f4d4e5440588cda5b, 원격 09363bf72ec852e00dcee184290161b54db509fe, 20 commits/102 files; 원격 ancestor PASS. A26 격리 제한은 A28 데모 한정 SUPERSEDED.
- A27 미검증 browser: 별도 synthetic labmediline_qa_ui28, 0001~0016, API 127.0.0.1:58007/Next 127.0.0.1:53007, Chrome/Playwright. B01~09 전체 PASS, 45.66초, exit 0. 기존 로그인/거래처/메뉴, 직접 날짜 변경 ID/시각/메모, 대시보드, 방문 제약 승인과 A안 비자동, 개인 이슈, 서버 브리핑, 모바일, SELF_ONLY, 5xx/uncaught 0. 스케줄러 합성 DB 00:00 trigger 시험이며 실제 08시 벽시계 장기 운영/실사이트 아님. 신규 앱 변경 없음, 이전 203 backend/tsc/build 재사용. 증적 JSON/재현 스크립트(합성 비밀번호 외부화) 보존. 실제 원본 script/screenshots/log는 격리 runtime.
- 누적 Git objects scan: 255 신규 blob/5,560,112 bytes, 신규 binary/금지 경로/주요 비밀키 패턴 0. 과거 실제 거래처 사례 문구 29 hit(여러 blob 중복), 현재 tip 4회, 03 문서. 원본 history Push BLOCKED; 식별정보 제거 배포 후보 준비. 전체 개인정보 감사 보장 아님.
- 실제 Railway overview API/Web/PG Online, volume 2. 공개 웹 GET /api/health status/db ok, version 0.4.0-mvp. 실제 deploy SHA/DB revision/백업·복원/env/source 미확인. Railway 연결 필요. 합성 누적 백업·복원 실행 도구 요청 차단, 미실행. 실제 DB backup/restore/upgrade/remote Push/deploy/실웹 신규 기능 NOT_TESTED/BLOCKED. 운영 data/권한/credentials 변경, 유료 호출 0.


### A28 비식별 release candidate 검증
- 원본 4eef3bf 및 기존 20개 개발 커밋 유지. local/demo-release-a28-v2 candidate 58151d7d0dad4b1cb3a2b2febabca5ddb3cac90c의 유일 parent는 기존 실제 원격 09363bf. 원본 및 v1 history를 merge하지 않음. v1의 기존 시험계정 이메일 예시 지표를 수정한 v2. Backend tree f04468da0ca4bb680c84e53416f23713766d6d49 및 frontend tree 3554175341a4fd54ed48a426d2745d0cd09eb5cb는 A27 검증 코드와 동일.
- a28-release-v2-history-scan.json: 신규 전송 106 blob/1,380,970 bytes, pattern hits/forbidden paths/new binaries 0. 원본 식별 문구 및 문서 내 시험계정 주소를 합성/placeholder 처리. 기존 repository 전체 개인정보 감사 보장 아님. 실DB backup/restore 및 actual deployed SHA/source/revision 미확인. Push/deploy 미실행.
- 합성 browser 시험 API/Next loopback 58007/53007 PID identity 확인 후 종료 및 listener 없음 확인. 격리 DB 보존. 실제 Railway DB/credentials/계정/권한/볼륨 변경 없음.


## A29 EventPlanning 대시보드 통합 QA
- a29-planning-first.log: 25 PASS/1 FAIL, 37.79초. 새 test_create_other_assignee_planning_is_rolled_back fixture에서 agent ID를 user ID로 사용해 FK violation. 실제 admin user ID를 org/role로 조회하도록 신규 fixture만 수정, 기대값/기존 테스트 의미 변경 없음.
- a29-planning-final.log: 26/26 PASS, 37.49초, exit0. 신규3개+관련 기존23개. atomic 생성/실패 rollback, unknown legacy, 본인만 metadata 접근, 기존 수정 최신 updated_at, task linkage/장비/기한/우선순위, 기존 기대값 유지. H01 격리 DB allowlist full9만 추가.
- tsc --noEmit --incremental false 및 Next.js production build PASS (30.68초 통합 실행). 실제 Chrome UI28 synthetic, P01~05 PASS 5.38초 exit0. 실제 폼 생성/연결 task 표시/계획 수정/업무 OPEN 유지/모바일 새 편집 영역/5xx 및 pageerror0. 전체 대시보드 모바일 재설계 검증 아님. 스크린샷 runtime에 보존, 실사이트 아님.
- 실제 Railway direct service/deploy 조회: API/Web SUCCESS old SHA, DB/volume backup 도구 disabled, PG TCP proxies 없음; actual backup/revision/restore 미실행. PG18 official docs cross-major. 별도 failed project metrics runtime CPU/MEM0, 빌드 비용 미확인, no changes. 최초 후보 그대로 보존. 유료/실외부/운영 변경/Push 0.


- a29-full9-backend.log: 전체 206/206 PASS, 127.21초, 1 existing Starlette warning, exit 0. Isolated fresh labmediline_qa_full9, 0001~0016, synthetic fixture seed, dedicated QA worker. 기존203+신규3, H01 allowlist 추가 외 기존 기대값 변경 없음.


### A29 release and access evidence
Release successor 2d20d876510b96e4eeaef802dcee4e4f0db08c96 parent A28 candidate 58151d7; source c7bb8f6, backend tree 9cb788e6b552c68fe0de5ca9e6ab73105f5922dc, frontend tree 2e96af3d8b244d98439eb62c3266f619573db9b2. a29-release-history-scan.json: all 126 new blobs/1,844,243 bytes, 0 defined indicators/forbidden paths/binaries. This is pattern scan, not absolute PII proof. Local isolated CLI 5.77.0 installed, auth required, no cloud config changes. Install warnings: deprecated dependencies; not a full CLI security audit. Actual PostgreSQL18 backup/restore and API volume backup remain BLOCKED. QA API/Next listeners stopped and worker shutdown requested after two isolated DBs pending count 0. No real DB/volume change, paid API, push or deployment.


### A29 CLI 인증 후속 및 PG18 복구 검증
Owner CLI 인증 완료, 실제 whoami exit0. Railway SSH는 로컬 키 없음 오류, 등록 personal SSH key 목록도 0. CLI API 원본 volume read 접근도 차단. 신규 SSH credential 등록은 기존 계정 보안 상태 변경이므로 별도 명시 승인 전 미수행; 기존 key/DB password/환경/공개 TCP/요금제 변경 없음. 실제 Railway DB revision/backup/restore 및 원본 volume 보호 gate BLOCKED 유지.
공식 EDB PG18.7 ZIP SHA256 publisher match ead0bbc27fb678fa24dcf86b738981323042abd073c744103bf7f3aed23f9a33. 별도 loopback 127.0.0.1:55440 pgdata18-a29, 기존 PG16과 분리, PostgreSQL/pg_dump/pg_restore/psql 18.7 실제 확인. 합성 최소 복원 2 tables/4 rows/1 FK PASS. 기존 배포 Git 09363bf의 0012 스키마/합성 seed → pg_dump/pg_restore exact snapshot → 최신 0013~0016 증분 시험 PASS: 기존 67 tables, 3450 rows, 167 FKs 보존, 4 신규 model_specs 추가, 7 신규 빈 tables. 기존 rows는 hash, model_specs 기존 row subset, FK definitions 비교. 첫 seed 시 기존 0012 seed의 folder=None 버그 FAIL; seed module에서 folder가 있는 유형만 일시 필터링 후 기존 DB가 빈 상태임을 확인하여 resume PASS, 원본 Git code/기대값 변경 없음. 이 시험은 합성만이며 실제 DB 보존 증명 아님. PG18 정상 종료, synthetic dump/DB 및 log는 runtime에 보존. 실제 운영 변경/Push/배포/유료 호출 0. A28 first release 58151d7 및 A29 candidate 2d20d87 유지.
실행 증적: a29-pg18-prepare.log (exit0), a29-pg18-cumulative.log (seed fail), a29-pg18-cumulative-resume.log (exit0 32.58초), a29-pg18-upgrade-result.json. 기존 A29 206 backend, 5 Chrome 유지.


## A30 실제 PostgreSQL 18 백업/복원 및 Railway 첫 배포 QA
- SSH 개인 공개키 등록/read-only PG/API SSH 성공. 초기 Set-Acl 권한 문제 및 하위 디렉터리 CLI 키 인식 문제 해결: 기존 dedicated key 이동, icacls current user only 보호 확인 후 공개키 등록. 기존 다른 키 덮어쓰기 없음. Key purpose/scope/date/fingerprint/revoke local protected evidence.
- 실제 DB0012→pg_dump/pg_restore PG18.7, volume tar 및 before/after file SHA256 비교. 실제 DB snapshot stable before/after backup and immediately prepush; pending job/document0. Initial local restore wrapper stalled on pg_ctl inherited pipe; exact isolated cluster stopped, resumed with private file logging; exit0 restore/migration/data/FK verification PASS, normal shutdown. Original credentials/ACL/ownership recreation not tested. Actual records and hashes/dump/volume archive kept only protected local.
- A30 prepush security scan 126 outgoing blobs, defined indicators/forbidden paths/binaries0, app tree identical to A29 validated source c7bb8f6. FF Push actual remote 2d20d876510b96e4eeaef802dcee4e4f0db08c96, API and Web actual SUCCESS same SHA. Actual Railway DB0016, existing row fingerprints and FK definitions and volume file hashes preserved after deploy before live UI reads.
- Existing real HTTPS health ok/db ok. Existing authenticated Chrome session confirmed via /api/auth/session and new chat nav; actual customers/devices first-page reads, personal agent, task overview SELF_ONLY, dashboard planning inputs, records, recommendation read-only REVIEW_REQUIRED/auto_applied=false. A30 fresh password login not performed: unsafe credential-handling request blocked; no credential extraction. Live synthetic calendar mutation NOT_TESTED (browser read-only), no real company work changes. Prior local backend206, Chrome9+5, tsc/build remain valid exact code. Live API deploy logs66/Web deploy logs9, exception patterns0, Web HTTP128 5xx0; API HTTP log stream empty. Not a claim of exhaustive production error absence. Existing personal scheduler disabled, fixture/mock, designated test account config unchanged; actual external model/map/paid0.
- Separate enchanting-success same SHA FAILED; no config changed. Actual backup local data only, local protected evidence manifest a30-deployment-private-evidence.json. Actual release independent QA pending; continued A21~A29 outstanding items.


## A31 first slice QA
- a31-phase1-first.log: existing38/38 PASS, 27.53s. a31-owner-qa-first.log: 13 new PASS, 13.59s (scripted DEMO + native Gemini MockTransport; no external API). OQA01 prior restricted SELF failure reproduced; scripted model chooses actual registered dept/roster and fresh SQL. OQA02 all shared accessible; OQA03/05 historical query scope survives intervening general turn; OQA04 model clarification/other/forged/stale guards, not full batch implementation; OQA06 scripted customer/member/create/other guard. Five preemptive route texts (notes/master/create/same-model/CBR) reach mocked HTTP before any legacy write/retrieval. Test labels not evidence of actual language intelligence.
- a31-full10-backend.log: fresh isolated full10, worker, 219/219 PASS, 106.14s, exit0; existing 206+13. Existing expectation changes: none; H01 isolated allowlist full10 only. TypeScript noEmit and Next build exit0.
- Actual Chrome first run failed obsolete placeholder selector after synthetic event creation; retry uses #q and actual send button, same synthetic ID (no product weakening). a31-browser-result.json: 5/5, actual reloaded session history, pending no mutation, click confirms same event/time, stale approval blocked, pageerror/HTTP5xx zero. QA fixture adapter is scripted, no external traffic; scripts retained for audit. Browser QA runs only on synthetic loopback.
- Actual Railway flags-only SSH: LLM_PLANNER_GEMINI_ENABLED false, LLM_PLANNER_DEMO_ENABLED false, TEST_AI_ENABLED true (existing), ALLOW_PAID_API false, PERSONAL_AGENT_SCHEDULER_ENABLED false. No cloud setting changes. Live inference NOT_TESTED/BLOCKED; actual OQA natural language success not established. Existing backend final read renderer is deterministic, not full model final prose. Existing direct offline route remains; no production activation of new plan mode.


### A31 first slice actual demo deployment
Source checkpoint 487e4e2a1ac9845345399edacae56d8b438c49bc; non-identifying release b9a33becb14552a2e0a398cfd66911968077842b (parent actual remote 2d20d87). 24 outgoing blobs/653838 bytes, specified sensitive patterns/forbidden paths/binary0, app tree equality. FF push verified remote. API (배포 ID 생략) and Web (배포 ID 생략) SUCCESS same SHA. No new migration; actual revision0016. Fresh actual DB18 backup/restore exact and no-op head migration PASS (74 tables,89094 rows,195 FK); volume archive predeploy 10 files manifest equality PASS; prepush data stable and pending zero. Postdeploy full fingerprint equality FAIL due to changed six dynamic tables (agent_runs +1, audit_logs +2, chat_sessions +1, messages +2, run_events +3, work_jobs +1). Other table fingerprints and all FK definitions unchanged. This is consistent with concurrent chat activity, but individual old dynamic row preservation not established. Follow-up per-row comparison request safety-blocked; postdeploy volume equality not reached. Do not report full postdeploy preservation PASS. No rollback or production DB/volume mutation by this work. Fresh backup protected local; no secrets/records in Git. Existing health ok/db ok; live authenticated Chrome chat view/nav present, no new live message sent; new feature live inference and live write NOT_TESTED. API deploy log56/Web9, exception patterns0, Web HTTP79/5xx0, API HTTP stream empty. Duplicate enchanting-success new SHA FAILED, config unchanged. Actual Planner flags false, existing trial enabled, paid/scheduler false. No model activation or external calls. QA local worker/UI stopped, isolated DBs retained. Next continue local batch, typed business tools/claims and durable general context; reconcile postdeploy integrity before next release; team/Dot remain. No independent QA claimed.


## A32 first local slice QA
- a32-populated-upgrade.log: isolated full10 PostgreSQL populated migration 0016→0017, old 74 tables/12,130 rows/195 FK unchanged; new registration table; no actual Railway migration.
- a32-targeted-final.log: 5/5 PASS (4.87s). Actual XLSX QC+Cal ingestion and staff registration, idempotency, legacy approval rejected, direct records list and excluded approved views/CBR; invalid unit/tampered normalized value/other uploader scope denied; actual chat-source SR candidate registration (not full UI flow); explicitly typed upload auto-registers valid Cal and preserves bad QC; AUTO direct upload rejected. Initial test failures: lowercase synthetic serial and normalization equivalence, missing import, unflushed candidate selection; corrected and rerun. No independent AI/external calls. Existing tests unchanged except isolated DB allowlist full11.
- a32-full11-backend.log: fresh isolated full11 with worker, 224/224 PASS (96.24s), 1 dependency deprecation warning, exit0. TypeScript noEmit and Next build exit0 (a32-frontend-build.log).
- Browser script prepared, execution request blocked by safety check, no A32 Chrome result; do not claim PASS. A32 original Cal PNG/OCR/ambiguous customer continuation not tested. Independent review worker, notification, correction, recovery/permission revoke and all downstream consumers still require QA. Queue stays PENDING_AI/NOT_RUN.
- A31 postdeploy integrity still NOT_VERIFIED, actual Railway 0016, remote b9a33becb14552a2e0a398cfd66911968077842b; no A32 actual migration/push/deploy or real data change. Need authorized preservation verification + fresh actual PG18 backup/restore/0017 compatibility/volume check + non-identifying release candidate. No independent QA claim.

## A33 QA 기준점 및 실행 상태 (2026-11-29)

A33 코드 구현은 기준점에서 시작되지 않았다. 아래 A33 시험은 계획 상태이며 실제 실행 PASS가 아니다. 상세 시나리오 ID는 docs/handoff/A33_REQUIREMENTS_MAP.md의 §20 QA matrix를 기준으로 한다.

- A33 Owner 원문 SHA-256: a0db64335a28dfdf81dbf33c293bda307d58b5b795a4e1d6d68c9405e351cf79; 보호된 로컬 원문만 사용.
- 기존 A32 증거: 신규 backend 5/5 PASS, 전체 backend 224/224 PASS, TypeScript 및 Next.js Build PASS.
- A32 migration 0017: populated isolated QA DB에서만 PASS; Railway DB revision 0016.
- A32 Chrome E2E: BLOCKED. A32 브라우저 PASS로 보고하지 않는다.
- 총괄 AI 실제 독립 검수: NOT_RUN. 검수 큐는 PENDING_AI/NOT_RUN 상태이며 Mock을 실제 검수 완료로 표시하지 않는다.
- 실제 Gemini Planner: NOT_RUN/BLOCKED. Mock/DEMO 시험은 실제 자연어 업무 수행 증거가 아니다.
- A31 postdeploy row-level preservation: NOT_VERIFIED. API 원본 볼륨 postdeploy 검증: NOT_TESTED.

A33 신규 QA는 다음 영역으로 계획한다.
- CBR/근거: 자연어 장애 인식, 정확 모델·거래처 식별, 검색 우선순위, 미검수 자료의 참고/확정 판단 분리, 실제 서비스리포트 원본 팝업 및 ACL.
- UI: 자동 스크롤, 수동 스크롤 pause, 최신 위치 이동, 패널 resize, 사용자별 레이아웃 및 모바일.
- 권한/Master/메모리: 직원 직접 신규 등록, 중복·조직 격리, 기존 Master 보호, 팀장/ADMIN 분리, 공용 메모리 승인 및 권한 회수.
- QC/Cal Lot: Control/Calibrator/Reagent 제품·Lot 구분, 원본 위치 및 OCR 근거, 다중 물질 연결.
- 검수/팀/Dot: read-only 독립 검수, queue dedupe/restart/retry, 팀 일정/업무 상태, 이벤트 중복 방지 및 재시작 복구.
- 통합/배포: A21~A32 기존 회귀, F05~F12/N01~N10 잔여, 실제 DB/볼륨 보존, 비식별 release 검사, 실웹 및 Owner QA.

모든 결과는 Mock, DEMO, 실제 모델, 로컬 DB, 실제 브라우저, GitHub, Railway, Owner 검증을 구분하여 기록한다. 미실행은 NOT_TESTED/BLOCKED로 남긴다.

## A33 WP01/WP02 정적 감사 QA 결과 (2026-11-29)

- 검사 유형: 정적 소스코드/권한 경로/Tool Registry/Planner/Worker/테스트 커버리지 및 Railway 서비스 메타데이터 read-only 검토.
- 결과: 구현 결함 및 미완료 경로 확인. 이 작업은 코드 수정이나 실행 시험이 아니므로 PASS/FAIL 시험 개수에 포함하지 않는다.
- 실제 실행한 신규 테스트: 0. A32 기존 보고 증거 224/224 backend, 신규 A32 5/5, TypeScript/Next Build PASS는 그대로 유지한다.
- 확인된 미완료: native Tool Calling, AI read-result final response, Planner cross-session persistent context, CBR/Web Planner tools, semantic retrieval, A32 reviewer worker, status-aware reference-only search, employee original evidence preview, PNG/PDF direct-registration E2E.
- A31 production row-level data preservation NOT_VERIFIED, API volume postdeploy manifest/hash NOT_TESTED. Production DB query 및 mutation 0.


## A33-T01 QA — native protocol (code 92f54e27b0155dbf205b1da7b4b50682f1a72160)
- 이전 기준점 224/224 PASS. 첫 targeted a33-t01-targeted-first.log: 35 PASS/6 FAIL, 현재 run 자체 checkpoint hash 변경으로 native round2 차단. 수정 후 a33-t01-targeted-second.log 신규24 PASS(15.93s). 추가 오류·권한·budget·proposal·checkpoint 검증 후 a33-t01-targeted-final.log 49/49 PASS(23.38s, 신규32+기존17).
- a33-t01-full12-seed.log: 새 격리 PostgreSQL full12 migration 0001~0017 + synthetic seed PASS. a33-t01-full12-backend.log: 256/256 PASS (103.90s, exit0, Starlette httpx TestClient deprecation warning1). 실제 Worker 종료, DB 보존. 기존 시험 기대값 완화 없음; 기존 test_h01_s014는 정확한 full12 QA DB allowlist 추가만.
| Owner QA ID | 결과 및 실제 증거 |
|---|---|
| T01-01 | PASS native declaration 17개, functionCall/metadata 및 원본 digest |
| T01-02 | PASS 실제 격리 DB list_devices와 SQL 결과 functionResponse |
| T01-03 | PASS 첫 반환 모델 값을 다음 search_devices_org args에 사용; 실제 고객 ID/행 수 비교, 마지막 DONE ref |
| T01-04 | PASS 동일 이름 복수 호출, provider ID present/absent, part position/local ref, 원본 signature/순서 |
| T01-05 | PASS unknown tool/execute_sql 차단; malformed envelope/duplicate id/서명 누락/호출 상한 |
| T01-06 | PASS invalid UUID/unknown arg/forbidden customer, 실제 scope 검증 |
| T01-07 | PASS 위조 approval token 및 미등록 apply 차단, 정상 일정 제안 DB 미변경/PENDING_USER |
| T01-08 | PASS normalized duplicate and provider duplicate; final commit fault 후 lease reclaim QUARANTINED, HTTP/ToolCall 재실행 없음 |
| T01-09 | PASS Mock HTTP timeout, account revoke, 첫 실제 tool 직후 customer scope revoke → 두번째 미실행/결과 제거, tool error audit 및 후속 HTTP 차단 |
| T01-10 | PASS schema/signature/result/base wire tamper 차단, count 후 mutation 차단, countTokens/generate 동일 canonical bytes, transcript 포함 token limit |
| T01-11 | PASS JSON_PLANNER 유지, GEMINI_NATIVE에서 CALL JSON 거부; native live hard blocked |
| T01-12 | PASS 256/256 전체 백엔드 |
모든 native 모델 응답은 합성 MockTransport 스크립트; 실제 한국어 모델 추론 PASS 아님. Gemini REST 공개 문서의 functionDeclarations/parametersJsonSchema 참고(https://ai.google.dev/api/generate-content); 실제 model-specific schema acceptance/response metadata/실제 quota는 미검증. 현재 protocol은 native call + 기존 DONE/CLARIFY JSON 종료 계약이며 최종 자연어 응답 고도화는 범위 제외. 원본 call Part와 opaque thoughtSignature를 로컬 checkpoint에서 보존하고 공개 UI에는 raw thought/args 미노출. Native 실패는 fail closed(후속 모델에 오류를 재질문하지 않음). 데이터 보존/배포 gate 및 A33 모든 기타 미완료 유지. 외부 API/실제 회사 자료/운영 DB/Push/Railway 미실행. 로컬 신규 기능의 UI/브라우저 미실행(이번 범위 제외). Git diff check 및 지정 민감정보 패턴 검사 PASS; 실제 외부 독립 감사 미실행.


## A33-T02 QA (2026-11-29, Claude Code 클라우드 세션, 격리 PostgreSQL 18 합성 DB)
- 기준선: T01 상태 전체 256/256 PASS(188.92s) 재현.
- T02 WIP 최초 실행: 시험 수집 오류 3건(test_a31_ai_first, test_a33_t01_native, test_llm_planner) — Decision.final_response 이름 가림 결함. 수정 후 256/256 PASS(190.95s).
- 신규 T02-01~20: 21/21 PASS(31.00s). 시나리오: 검증 사실 통과 / 최종 응답 누락·스키마 오류 대체(제한 모드 표시, 도구 재실행 없음) / 미존재 ID·값 바꿔치기·문장 값 불일치·근거 없는 숫자 차단 / 승인 서비스리포트 사실 VERIFIED / 인과 단정·재발 없음 단정 차단 / 한정 추론+미확인 필드 통과 / 동일 레코드 비교 차단 / 거래처 간 비교 통과·같은 거래처 오서술 차단 / 같은 거래처를 다른 거래처로 서술 차단 / 결과 없음 제한 설명 필수 / 잘린 결과 PARTIAL 제한 설명 필수 / 서비스리포트만: 식별 실행 허용·인용 불가 / 회사 DB만: 첨부 도구·일반 기술 설명 차단 / 웹 검색만·출처 충돌 도구 미실행 / 분류표 완전성·미분류 도구 차단.
- 전체 백엔드: 277/277 PASS(223.11s, exit 0).
- 미실행: 실제 Gemini(무료 등급 데이터 약관 결정 전 BLOCKED), 브라우저 E2E, 운영 DB, 배포. 모든 Planner 응답은 fixture 스크립트이며 실제 한국어 모델 추론 PASS 아님.

## 통합 지시서 PHASE 1 QA (2026-12-16, Claude Code 클라우드 세션, 격리 PostgreSQL 18 합성 DB)
- 환경: 운영 DB 접속 없음, 모델·임베딩·웹 검색은 MockTransport/fixture(MOCK — 실제 Gemini 호출 아님).
- 백엔드 전체 회귀: `66b1ddc` 588 passed + 1 날짜 의존 실패(+31일이 토요일 → 브리핑 주말 제외, 시험 수정) → `fa6e6ed` **594 passed**.
- §9 추가분 대상 시험: `test_assignment.py`·`test_owner_20261207.py`·`test_team_week.py`·`test_hermes_autonomy.py` 20 passed. (배포 전 전체 회귀 재실행 — 결과는 아래 줄)
- 프런트엔드: next 15.5.29 + postcss 8.5.34 → `npm audit` 0건, `tsc --noEmit`·`next build` 통과.
- 브라우저(로컬 Chromium, `next start` 운영 빌드): `e2e/rec09_pages.cjs` 21/21 PASS(관리자·직원 화면, 메뉴 권한), v2.4 화면(그래프 두 손가락 확대·끌기, 의미 검색 패널, 팀 주간 직원/관리자 보기, 선제 안내) PASS, 그래프 화면 PASS(404 1건 `demo-status.png` 는 선택 이미지 — 없으면 안 보이는 기존 설계).
- `e2e/run_e2e.cjs` E04 는 R1(규칙 엔진 채팅 제거) 이전 CBR 채팅 시나리오를 기대 — 현재 구조와 맞지 않는 오래된 시험(이번 변경과 무관, 결과 파일은 갱신하지 않음). 재작성 필요 항목으로 남김.
