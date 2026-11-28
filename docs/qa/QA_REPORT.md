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
