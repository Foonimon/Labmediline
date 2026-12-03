# 회귀·시험 범위 감사 (REGRESSION_COVERAGE_AUDIT)

- 감사 2026-12-04, HEAD `1b29267`. 격리 PostgreSQL 18 QA DB(합성 seed), 실제 외부 모델·운영 DB 쓰기·유료 API 없음.

## 1. 실행 결과 (이번 감사에서 실제 실행)
| 시험 | 결과 | 비고 |
|---|---|---|
| 백엔드 전체 pytest | **291 PASS / 1 FAIL**(122초) | 실패 `test_direct_agent.py::test_attachment_in_history_and_ocr_text_readable` — 단독 재실행 3/3 PASS. 원인: 시험이 만드는 무작위 S/N 의 `0`↔`O` OCR 오독(`SNRTN9XF` vs `SNRTN9OXF`) → **불안정 시험(AF-17)**. 직전 회차(2026-12-03)는 292/292 |
| 브라우저 E2E `run_e2e.cjs` | **4/5 — E04 에서 중단**(사례 분석 패널 `.rank` 대기 시간 초과) | 2026-11-28 작성 후 미갱신. R1 이후 채팅은 외부 AI 필요 — 격리 환경(fixture)에서는 답변 없음 → **E2E 가 현재 구조와 불일치(AF-12)** |
| `a33_layout_resize`·`a33_sidebar_split`·`a33_pickers`·`a33_chat_scroll` | PASS(기대 항목 모두 true, 가로 스크롤 없음) | 화면 단위 시험 |
| `a33_report_popup` | 실패(채팅 답변의 사례 클릭 대기 시간 초과) | AI 답변 필요 — 격리 환경 한계 |
| `owner_20261130_requests` | 대부분 true, `multi_schedule_answer:false` | 채팅 일정 등록은 AI 필요 — 격리 환경 한계 |
| tsc·next build | 이번 감사 직전(2026-12-03, `8703a89`) PASS — 이후 프런트 변경 없음 | |

## 2. 시험 수 추이와 삭제 이력
| 시점 | 시험 함수 수 |
|---|---|
| R1 직전(`b6248f8^`) | 296 |
| R1(`b6248f8`, 2026-11-30 "규칙 엔진·planner 응답 경로 제거") | 176 (**-120**) |
| 현재(`1b29267`) | 275 함수(매개변수화 포함 실행 292) |

R1 한 커밋에서 시험 파일 11개 삭제, 19개 수정. 삭제·변경 전 이름 기준 **순 소실 시험 124개**(현재 같은 이름 없음). 나머지 R1 이후 커밋은 시험을 줄이지 않았다(추가만).

## 3. 순 소실 시험 124개 분류
| 분류 | 개수 | 대표 시험 | 판정 |
|---|---|---|---|
| A. 폐기된 구현 자체의 시험(planner·native Tool Calling·T02 최종응답 계약·gemini_plan·live harness·test_ai fallback·규칙 엔진 답변) | 약 85 | `test_t01_*`(18), `test_t02_*`(20), `test_gemini_plan`(10), `test_llm_planner`(5), `test_a31_ai_first`, `test_a33_live_*` | 정당한 삭제(ADR-OWNER-20261130-DIRECT-CHAT·R1). 단 그 안의 안전 불변식은 C 로 |
| B. 같은 불변식이 다른 이름으로 대체됨 | 약 15 | `test_legacy_answer_hidden_after_scope_revoked`→`test_ai_answer_hidden_after_scope_revoked`, 일정 쓰기 가드→`test_a33_schedule_mutations`(타 담당·확정 1회·권한 회수), 일정 계약→`test_schedule_contract_isolated`(stale·revoked·가짜 ID), 웹 정제·인젝션→`test_gemini_web_search`, 사례 순번→`test_direct_agent_persists_case_order_for_followups`, 세션 격리·권한 밖→`test_qa`(유지), 장애 복구→`test_continuity`(유지) | 대체 확인 |
| **C. 유효한 안전·업무 요구인데 대체 시험 없음** | **약 24** | 아래 표 | **결함(AF-xx)** |

### C. 대체 시험이 없는 유효 요구
| 소실 시험 | 지켜야 할 요구 | 현재 상태 | 발견 |
|---|---|---|---|
| `test_s014`, `test_s014_less_than_limit_and_no_match_and_failure`, `test_s014_distance_unavailable_and_stale_choice` | **Owner 원문 A18 §2.6~2.8: "S-014 는 모델·하네스 변경 시 반드시 재실행하는 필수 회귀"** | 삭제, 대체 없음. `h01.lookup` 호출자 0 | AF-03 |
| `test_personal_memory_relevance_filter`, `test_new_session_restores_related_context_only` | R-CHAT-05·R-CTX-03 관련 기억·관련 맥락만 복원 | AI 경로가 개인 기억·맥락 복원을 아예 쓰지 않음 | AF-02 |
| `test_work_record_staging_to_memory_delivery` | R-REC-01 승인 → 공용 메모리 → 세션 전달 | 전달(`session_inbox`)은 만들지만 AI 경로가 읽지 않음, 시험 0 | AF-02 |
| `test_compaction_same_session_preserves_numbers_and_originals`, `test_f06_over_limit_never_calls_model`, `test_f06_corrupt_pending_handoff_never_calls_model`, `test_f06_positive_repeated_compaction_preserves_model_payload`, `test_f06_transient_handoff_recovers_same_run` | R-CTX-02/07·F06 장기 대화 압축·한도 초과 시 모델 호출 금지 | AI 경로는 최근 12턴(턴당 4,000자)만 보내고 토큰 한도 확인 없음 | AF-02 |
| `test_t02_16_truncated_result_partial`, `test_t02_15_no_results_requires_limitation` | A33-CBR-05 잘린 결과는 PARTIAL+제한 설명 | `_compact()` 6,000자 단순 절단, 잘림 표시는 문자열뿐, 뒤쪽 필드(전체 건수 등) 유실 가능 | AF-04 |
| `test_t02_04~07`(허위 ID·값 바꿔치기·근거 없는 수치), `test_t02_09/10`(인과 단정·재발 없음 단정), `test_f05_unverified_stream_not_exposed` | F05·A33-CBR-06·A33-EVID-01 사실·수치 근거 검증 | Owner 지시로 검증기 제거, "총괄 AI 하네스로 이관" 대체 미구현 | AF-09(I-04) |
| `test_harness_change_requires_regression_and_rollback`(continuity) | R-HAR-01 하네스 변경 = 회귀·롤백 | `test_f09_*` 는 남았으나 대상이 후보 검증·CBR 뿐 — AI 채팅 경로(프롬프트·도구 묶음)는 버전·회귀 대상 아님 | AF-09 |
| `test_cal_attachment_choice_returns_to_original_analysis` | A33-ATT-02 동명 거래처 선택 후 원래 첨부 업무 복귀 | 직접 에이전트 이력으로만 의존, 전용 시험 없음 | AF-21 |
| `test_retrieval_error_distinct_from_empty` | 조회 오류 ≠ 결과 없음 | 도구 결과 status 로 구분되나 AI 응답 수준 시험 없음 | AF-21 |
| `test_orchestrator_concurrent_requests_isolated` | 총괄 요청 동시 격리 | 총괄 분석은 관리자 API 로만 남음(`request_analysis` 호출자 0) | 낮음 |
| `test_chat_correction_flow_create_update_stale_and_permissions` | Master 정정 stale·권한 | 초안 카드 시험만(`test_master_change_draft_card_attached`), stale·권한 대체 미확인 | AF-21 |

## 4. skip / xfail / Mock 의존
| 항목 | 내용 |
|---|---|
| skip | `test_backup.py` — PostgreSQL 18 도구가 없으면 전체 skip(운영 이미지·이번 감사 환경에는 있음) |
| xfail | 0(과거 RV-01·R2 재현 xfail 은 수정과 함께 PASS 로 전환, 문서 주석만 남음) |
| Mock 의존 | 외부 모델·웹검색 시험 전부 `httpx.MockTransport`: `test_direct_agent`, `test_gemini_web_search`, `test_grounding_guard`, `test_grounding_distance`, `test_f06_wire_payload`, `test_a27_route`, `test_0018_practice`, `test_rv01_audit` + `direct_mock.py`. **실제 모델 추론 품질·도구 선택 정확도는 시험되지 않음**(MOCK_PASS 와 LIVE 구분 필요) |
| 기대값 변경(이번 감사 기간 직전, Owner 결정 근거 있음) | P1-T9 칩 시험(저장→비저장, ADR-OWNER-20261203-B 2), 2년 삭제 시험→3개월 미리보기(B 3), Hermes 도구 목록 집합 확장, ops 조회 집합 확장 — 모두 기준 완화 아님(결정 반영·항목 추가) |
| A33 기대값 SUPERSEDED | `test_c12_direct_master` 의 기존 A15 "신규도 승인" 3곳 — A33 §12 결정 근거 기록됨 |

## 5. 결론
- 현재 시험은 "같은 경로가 계속 같은 결과를 내는지"는 넓게 지키지만(292개), **R1 전환으로 사라진 장기 맥락·기억·S-014·사실 검증·결과 잘림 계약에 대한 시험은 대체되지 않았다.**
- 브라우저 E2E 주 시험(`run_e2e.cjs`)은 R1 이후 구조와 맞지 않아 사실상 실행 불가 — 갱신 필요.
- 불안정 시험 1건(OCR 무작위 S/N).
