# QA 결과 보고 (합성 데이터 기준, 2026-11-27)

> 모든 결과는 **합성 데이터·로컬 환경**에서 실제 PostgreSQL 16 · Tesseract 5.3.4 · FastAPI · Next.js 15 · Chromium 으로 실행한 것이다.
> 유한한 시험의 통과는 운영 환경의 무오류를 보장하지 않는다. 실제 회사 자료로는 아직 검증하지 않았다.

## 1. 요약
| 구분 | 결과 | 근거 파일 |
|---|---|---|
| 브라우저 E2E (실제 Chromium) | **20/20 PASS** | `docs/qa/e2e_result.json`, `docs/screenshots/*.png`, `e2e/run_e2e.cjs` |
| API·도메인 자동 테스트 (pytest) | **32/32 PASS** (연속 2회 실행, 멱등) | `docs/qa/pytest_result.txt`, `backend/tests/test_qa.py` |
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
