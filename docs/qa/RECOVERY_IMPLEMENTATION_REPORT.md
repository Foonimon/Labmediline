# 감사 복구 구현 보고 (REC-01~09)

> 기준: Owner 인터뷰 18(전체 감사 복구 승인), ADR-OWNER-20261207-C(A: 단위별 Push·배포 유지, B: 웹 Gemini·Hermes 이중 검수, C: 자동 검수는 웹검색 답변만).
> 판정 어휘: IMPLEMENTED / MOCK_PASS / LOCAL_PASS / LIVE_PASS / DEPLOYED / OWNER_ACCEPTED / PARTIAL / BLOCKED / SUPERSEDED / UNKNOWN.
> 시험 환경: 클라우드 세션 격리 PostgreSQL 18(합성 seed), Gemini·Hermes 응답은 모의. 운영 DB 쓰기 없음.

## REC-01 — P0 권한·웹 데이터 보호 (AF-01, AF-13) · 2026-12-07

| 점검 항목 | 결과 | 조치 | 시험 |
|---|---|---|---|
| 전 직원 전체 거래처 접근의 조직 간 격리 | 정상(조직 필터) | — | `test_all_staff_access_keeps_org_isolation` |
| 비활성 계정 | 로그인·에이전트 실행은 기존 차단 확인. **결함: Hermes 위임 작업은 비활성 계정·남의 세션도 처리** | `execute_delegate` 에서 계정 활성·세션 소유 재확인, 아니면 Hermes 미전송 | `test_delegation_not_sent_for_inactive_staff_or_foreign_session` |
| 개인 기억 보호 | 정상(직원별 에이전트 기억만 모델 입력, 채팅 검수 대상 아님) | — | `test_personal_memory_is_per_staff` |
| 권한 축소 시 과거 대화·맥락 재노출 | **결함: 직접 에이전트 이력 전체 전달(12-07)로, 회수된 거래처 조회 결과에 근거한 이전 답변·확인 거래처 맥락이 외부 모델로 다시 전송** | `history(allowed)` — 권한 밖 거래처 조회 근거 답변은 생략 표지, `confirmed_context(allowed)` 필터 | `test_history_and_context_drop_answers_for_revoked_customers` |
| 다른 AI 제공자로 웹 자료 전송 | Hermes 는 B 로 허용. **보강: 세션이 Claude 채팅 모델로 바뀌면 이전 Gemini 그라운딩 답변을 보내지 않음** | `history(web_ok=provider != "claude")` | 같은 시험 |
| 미승인 웹 자료 공용 유입 | **결함: 저장 승인 여부를 모델 판단에만 의존**(바로 앞 답변의 저장 질문만 서버 확인) | `memory_tools.approved()` — 사용자 답이 명시적 승인이고 거절·취소 표현이 없어야 저장 | `test_approval_reply_must_be_explicit`, N3 시험(거절 답 → DENIED) |
| 검수 대기·통과·불일치 상태 구분 | 정상(대기=비활성/PENDING, 통과=반영, 불일치=REJECTED/미반영) | — | N3 시험 |
| 방문 준비의 메모 노출 | **결함: 남의 팀장 승인 대기 메모(Hermes 통과 웹 자료 포함)가 방문 준비에 표시** | `visit_prep` 를 `visible_notes_clause`(승인·기존 공용·본인 제안만)로 | `test_pending_and_others_unapproved_notes_hidden_in_visit_prep` |
| 향후 쓰기 도구 | 쓰기 도구 목록 고정 시험 — 추가 시 REC-01 검토 강제 | — | `test_write_tools_inventory_reviewed_for_rec01` |

판정: IMPLEMENTED · LOCAL_PASS(백엔드 전체 312 passed, 재seed 후) · tsc·next build 통과. 실제 Gemini·Hermes LIVE 미검증.

### 발견(다른 REC 로 이관)
- REC-09: 전체 시험을 재seed 없이 연속 실행하면 3~4건 실패(이전 실행의 합성 거래처·후보 누적 — `test_c09_lookup`, `test_qa::test_customer_scope_denied`, `test_release_gate` 2건). 시험 데이터 정리 또는 고유 토큰 기반 단언으로 결정론화 필요.
