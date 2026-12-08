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

## REC-02 — S-014 필수 회귀 (AF-03) · 2026-12-07

원문: `docs/handoff/03_Owner_추가요구사항_원문.md` A18 §2.6(정상 동작 기준)·§2.7(업무 완료 검증)·§2.8(필수 회귀).
**원문 §2.8 조건은 15개**다(인터뷰 13 기록의 '10개'는 요약 오기 — 원문 기준으로 15개 전부 대응). 시험 파일 `backend/tests/test_s014_regression.py`.
모델 판단은 MockTransport(도구 호출 순서 고정)이며 실제 Gemini 추론 품질은 미검증(LIVE 아님). 데이터 경로·권한·승인·업무 상태는 격리 PG18 실측.

| # | 원문 §2.8 조건 | 시험 | 결과 |
|---|---|---|---|
| T01 | 이미 선택한 거래처의 후속 질문 | `test_t01_t12_t13_…` (확정 거래처 ID 가 다음 대화 모델 입력에) · 기존 `test_owner_20261207::test_s014_…` | PASS |
| T02 | 거래처 후보 선택 후 원래 질문 자동 재개 | `test_t14_…_t02_…` (선택 답 차례에 원래 질문·후보 질문이 모델 입력에) | PASS(서버 전달 보장, 모델 재개는 모의) |
| T03 | 모델명을 생략한 동일 장비 검색 | `test_t05_…` (모델명 없는 요청 → 장비 조회 결과의 현재 모델로 검색) | PASS(모의 도구 순서) |
| T04 | 장비 교체 승인 후 최신 모델 검색 | `test_t05_…` (관리자 승인 후 현재 장비 = 신규 모델, 그 모델로 검색) | PASS |
| T05 | 미승인 변경의 확정 정보 사용 차단 | `test_t05_…` — **결함 발견·수정**: 교체 짝 신규 장비가 직원 직접 등록으로 즉시 반영되어 승인 전 신·구 장비가 모두 현재 장비였음 → `master_changes.replace_partner` 로 교체 짝 신규 장비는 관리자 승인 대기(채팅·화면 제출 모두) | PASS |
| T06 | 현재 장비와 이전 장비 구분 | `test_t05_…` (승인 후 이전 장비는 ACTIVE 아님) · 기존 `test_owner_20261207::test_s014_…` | PASS |
| T07 | 동일 장비 보유 병원 최대 5곳 | `test_t07_t09_t10_…` (전체 후보 7곳 계산 후 5곳 표시, total_count 7) | PASS |
| T08 | 검색 결과 5곳 미만 | `test_t08_…` (2곳만 반환, 업무 상태 완료 + '요청 5, 실제 2') | PASS |
| T09 | 유사 모델 및 다른 모델 제외 | `test_t07_t09_t10_…` (AU4800 ≠ AU480) | PASS |
| T10 | 동일 병원 중복 처리 | `test_t07_t09_t10_…` (같은 거래처 1행·장비 2대, 동명 다른 거래처 ID 는 임의 병합 안 함) | PASS |
| T11 | 다른 직원이 변경한 최신 정본 반영 | `test_t05_…` (staff.b 요청·관리자 승인 → staff.a 검색에 반영) | PASS |
| T12 | 새로고침 이후 업무 상태 복원 | `test_t01_t12_t13_…` (새 로그인 후 메시지의 업무 상태·세션 확정 거래처·task 상태) | PASS |
| T13 | 불필요한 재질문 방지 | `test_t01_t12_t13_…` (확정 거래처 + '되묻지 말고' 지침 전달, 되물으면 '확인 필요'로 표시) | PASS(지침·표시, 모델 준수는 LIVE 미검증) |
| T14 | 실제 모호한 상황에서의 적절한 되묻기 | `test_t14_…` (동명 2곳 → AMBIGUOUS, 업무 상태 '확인 필요') | PASS |
| T15 | 검색 미실행 응답의 업무 완료 PASS 차단 | `test_t15_…`, `test_t01_t12_t13_…` | PASS |

§2.7 업무 완료 검증: `harness/task_status.py`(신규) — 실행한 도구 기록·결과 건수로 완료/부분 완료/확인 필요/승인 대기/검색 결과 없음/실행 실패/조회 미실행 판정(사실 검증과 분리, 답변 본문 불변). 답변 `content_blocks.task_status`·세션 task 상태에 저장, 채팅 배지 '업무 상태: …'.
판정: IMPLEMENTED · LOCAL_PASS(백엔드 전체 318 passed, 재seed 후) · tsc·next build 통과. LIVE(실제 Gemini) 미검증.

## REC-03 — 기억·맥락·도구 결과 (AF-02, AF-04, AF-09) · 2026-12-07

| 점검 항목 | 결과 | 조치 | 시험(`tests/test_rec03_context.py` 외) |
|---|---|---|---|
| 개인·공용 기억의 실제 모델 입력 연결 | 정상(개인 기억 전부·세션 전달 공용 기억 → 시스템 지침, 전달 처리) | — | `test_owner_20261207::test_memories_…`, `test_new_session_gets_personal_memory_and_recent_work` |
| 새 세션·장기 대화에서 관련 업무 복원 | **누락: 새 세션은 이전 대화 맥락이 전혀 없음** | `recent_work_context` — 이 직원의 최근 다른 대화 20개(제목·날짜·확인 거래처·업무 상태)를 시스템 지침에. 본인 세션·미보관만, 권한 밖 거래처 제외, 내용은 ask_hermes | `test_recent_work_index_own_sessions_only_and_scope_filtered`, `test_new_session_…` |
| 복수 업무·거래처 전환 중 맥락 | 정상(최근 전환이 앞, 중복 없음, 최대 20) | — | `test_customer_switching_keeps_recent_first_and_cap` |
| 첨부 맥락·권한 경계 | 정상(첨부는 현재 본인 세션만, 이력에 첨부 표지) | — | 기존 `test_direct_agent` |
| Hermes 위임 성공·실패·타임아웃·중복 | 중복=작업 1건(메시지 키), 일시 장애=큐 재시도, 꺼짐 등=실패 안내 메시지, 작업 제한 시간 > Hermes 제한 시간. **보강: 위임 처리 중 Hermes 가 그 직원의 일반 대화(업무 흔적 없는 세션)도 찾을 수 있게** — 본인·미보관 세션만, 개인 기억 제외 | `_work_session_ids` 위임 범위 | `test_delegation_idempotent_and_failure_states`, `test_hermes_tools::…delegation` |
| 300행 이상 도구 결과 | **결함: 모델에 줄 때 다음 페이지(next_cursor)·근거 ID(source_ids)·조회 조건(scope)을 지움** | 최상위 trace_id 만 제거, 나머지 보존 | `test_tool_result_keeps_page_info_ids_and_total_for_300_rows` |
| 모델 입력 한도 초과 | 결과 1건이 한도를 넘으면 모델 호출 실패 위험(숨은 손실 아님이나 실패) | `chat_agent_tool_result_max_chars`(300,000자)를 넘을 때만 앞 기록부터 담고 `truncated_for_model_limit`·보낸 건수·전체 건수·다음 페이지 안내 명시(유효 JSON). 대화 이력은 기존대로 오래된 것부터 생략·안내. 고정 12턴·6,000자 절단 재도입 없음 | `test_over_model_limit_truncation_is_explicit_and_valid_json` |
| 저장 근거 잘림과 권한 회수 검사 | **결함: 답변 근거는 앞 20건만 저장되어 21번째 이후 거래처는 REC-01 재노출 검사에서 빠짐** | 잘라도 전체 기록의 거래처 ID(`evidence_customer_ids`) 보존, 검사에 사용 | `test_stored_evidence_keeps_all_customer_ids_for_revocation_check` |
| 사실·수치 근거 검증 경로·표시 | ADR-OWNER-20261207-C 그대로(웹 답변 Hermes 비동기 이중 검수 배지, DB 답변은 설정으로만). 업무 완료 상태는 REC-02 | — | `test_owner_20261207::test_only_web_answers_…` |

판정: IMPLEMENTED · LOCAL_PASS(백엔드 전체 325 passed, 재seed 후) · tsc·next build 통과. LIVE(실제 Gemini·Hermes) 미검증.
RQ-01 구조화 기억(데이터 모델 변경)은 이번 복구 범위 밖 — 기존 로드맵에서 추적.

## REC-04 — 업무 데이터·CBR (AF-06, AF-14, AF-21) · 2026-12-07

| 항목 | 결과 | 조치 | 시험(`tests/test_rec04_records.py`) |
|---|---|---|---|
| AF-06 직원 직접 등록·검수 대기 자료 참고 검색 | **누락: 독립 검수 전 직접 등록 자료는 어떤 검색에도 안 나옴** | `search_service_history` 가 확정 정본(records·total_count)과 별도로 `pending_reference`(‘검수 대기 — 확정 근거 아님’ 표시, 독립 검수 REVIEW_REQUIRED 제외)를 돌려줌. 확정 건수·통계·CBR 해결률·리포트 화면 건수에는 넣지 않음. 참고 자료만 있으면 업무 상태 '검색 결과 없음 · 검수 대기 참고 자료만' | `test_af06_pending_direct_report_is_reference_not_confirmed`, `test_s014_regression::test_t15_…` |
| AF-14 정본 개정 시 CBR·공용 기억 최신성 | **결함: 개정 승인 시 CBR 파생 사례·공용 기억이 개정 전 내용 그대로** | `_revise_report` 에서 이전·새 장비 CBR 재생성(파생 사례, 사람 정정 이력은 기존 anchor 로 보존), 공용 기억 새 버전 추가(이전 버전 보존), `search_shared_knowledge` 는 대상별 최신 버전만 | `test_af14_revision_rebuilds_cbr_and_versions_shared_memory` |
| AF-14 QC/Cal 정본 | 자동 수정하지 않음(Owner 결정 유지) | QC/Cal 조회 결과에 연결 리포트 개정 표시(`report_revised`·안내)만 추가 | `test_af14_qc_cal_values_not_auto_changed_only_marked` |
| AF-21 첨부 분석 복귀(A33-ATT-02) | 정상(첨부 표지·원래 요청·후보 질문이 선택 차례 모델 입력에) | — | `test_af21_attachment_analysis_resumes_original_request` |
| AF-21 조회 오류 ≠ 결과 없음 | 정상(권한 거부 → '실행 실패', 결과 0건 → '검색 결과 없음') | — | `test_af21_lookup_error_distinct_from_no_result` |
| AF-21 Master 정정 최신성·권한 | 정상(요청 후 정본 변경 → 승인 409 STALE·정본 불변, 직원 승인 403, 권한 밖 초안 거부) | — | `test_af21_master_change_stale_and_permission` |

참고(시험 중 확인): 장비에 승인 대기 Master 정정 요청이 있으면 그 장비의 새 서비스리포트 후보는 기본 검증에서 보류된다(기존 동작, 정상). 시험이 공용 seed 장비에 대기 요청을 남기면 다른 시험이 실패하므로 REC-04 시험은 전용 합성 장비를 쓰고 끝에 반려한다.
판정: IMPLEMENTED · LOCAL_PASS(백엔드 전체 331 passed, 재seed 후) · tsc·next build 통과.

## REC-05 — 공동 수행·업무 연결·KPI (AF-07, 인터뷰 15 옵션 1) · 2026-12-07

migration 없음 — 0018 의 기존 칸(`work_activities.co_performer_ids`·`incident_ref_*`, `work_activity_links`)을 처음으로 사용.

| 요구(인터뷰 15·REC-05) | 구현 | 시험(`tests/test_rec05_activities.py`) |
|---|---|---|
| 참여자 전원 개인 실적 1건 | `record_activity.co_performer_user_ids` → `{user_id,name,department}` 스냅샷 저장. KPI mine·by_performer 는 주담당·공동 수행 각 1건(`as_co_performer` 구분) | `test_two_and_three_person_…` (2인·3인) |
| 팀·전사는 고유 activity_id 1건 | 비개인 집계는 활동 단위 그대로, `totals.participant_credits`(개인 합계)와 `totals.confirmed`(고유) 함께 공개 + 정의 문구 | 같은 시험(고유 2건 / 개인 합계 5) |
| 주담당·공동 수행·참여 이력 보존 | `PUT /api/activities/{id}/participants`(주담당·관리자) — 새 버전·revision 에 이전 참여자 보존·감사(`work_activity.participants`, Hermes DB 변경 보고 포함). 같은 내용 재요청은 버전 증가 없음 | `test_participant_correction_…` |
| 공동 수행자 중복 등록 방지 | 중복 검사 대상을 '참여 중인 활동'으로 확대(공동 수행자가 같은 활동 재등록 → DUPLICATE_SUSPECT), 같은 사람 중복·주담당 자기 지정 제거, 타 조직·비활성 계정 거부 | `test_retry_and_co_performer_duplicate_…` |
| 활동 ↔ 콜·일정·실무·SR 연결 | `links`(CONSULT·EVENT·TASK·REPORT·SALE, 존재·조직 확인) → `work_activity_links` | `test_links_and_incident_…` |
| 방문 활동과 장애 사건 집계 단위 분리 | `incident_ref_type/id`(SR·장애 사례·상담·실무). KPI `totals.incidents`(고유 사건)·`activities_with_incident` | 같은 시험(방문 2건 = 사건 1건) |
| NULL 처리시간 0 환산 금지 | 기록된 건만 합산, `with_duration` 분모, 없으면 `null` | 2인 원격(시간 미기록) |
| 부서 변경 | 팀 범위 = 기록 당시 부서(주담당 또는 공동 수행자 스냅샷) | `test_department_snapshot_…` |
| 공동 수행자 열람 | 활동 목록(mine)·상세·`get_my_activities`(my_role 주담당/공동 수행)에 포함, 팀장 범위도 공동 수행자 부서 포함 | 2인·3인 시험 |

미승인(만들지 않음): KPI 가중치·목표·평가 점수·순위, 기존 활동 소급 변경·전량 재집계. AF-20 콜 처리 흐름·경영진 보고는 P3 데이터 모델 승인 전이라 이번 범위 밖.
화면: 활동 상세의 공동 수행자 표시·정정 화면은 REC-08(화면 연결)에서 — 현재는 AI 채팅 기록과 API 로 사용.
판정: IMPLEMENTED · LOCAL_PASS(백엔드 전체 336 passed, 재seed 후) · tsc·next build 통과.

## REC-06 — 일정 추천·제안 채팅 연결 (AF-18, 인터뷰 16) + 채팅 왕복 제한 해제 · 2026-12-08

| 항목 | 구현 | 시험 |
|---|---|---|
| 일정 추천 조회 | `get_schedule_recommendation` 직접 채팅 노출 | `test_rec06_schedule_chat::test_recommendation_and_proposal_tools_exposed` |
| 등록·변경·취소 제안 + 기존안/변경안 비교 | `propose_schedule` 노출(쓰기 없음, before/after, 10분 만료) · 업무 상태 '승인 대기' | `…proposal_not_applied_until_user_confirms…` |
| AI 자발적 제안은 확정 전 변경 금지 | 같은 답변에서 제안 후 `apply_schedule` → 서버가 거부(PROPOSAL_AWAITS_USER), 다음 사용자 메시지에서만 적용 | 같은 시험(확정 전 일정 0건, 확정 후 1건) |
| 명시적 요청 정책 유지 | 사용자가 직접 요청한 등록은 기존 Owner 정책(바로 등록, 완료·휴가만 확인)대로 apply_schedule | 기존 시험 |
| 확정 직전 재검증 | apply_schedule 의 권한·충돌·지문·방문 조건 검증 재사용 + 만료된 제안 적용 거부(PROPOSAL_EXPIRED) | `…expired_proposal_cannot_be_applied` |
| 중복 확정·재시도 방지 | 같은 대화에서 이미 적용한 같은 일정 변경은 다시 적용 안 함(SCHEDULE_ALREADY_APPLIED), 같은 실행 내 재시도는 기존 1회 제한 | 같은 시험(두 번 확정해도 1건) |
| AF-05 지도·거리 | **BLOCKED** — DB 에 거래처 좌표가 없음(위도·경도 칸·출처 없음). 직선 거리 모듈은 있으나 좌표 확보(주소→좌표 변환은 유료·약관 검토 필요)와 저장 칸(migration) 결정 필요. Web Fetch·URL Context 는 Gemini 그라운딩과 같은 약관 범위라 Owner 결정 후 | — |

Owner 2026-12-08 "채팅세션 제한없이"(캡처: AGENT_MAX_ROUNDS 실패): 도구 왕복 상한(6)·전체 응답 시간 상한(50초) 제거(0=무제한). 안전장치: 같은 도구·같은 인수는 다시 실행하지 않고 이전 결과 + 안내를 돌려주고, 반복만 2번 연속이면 도구 없이 답변을 받는다(실패로 끝내지 않음). 설정으로 상한을 다시 두면 상한 도달 시에도 실패 대신 확인한 범위로 답한다. 모델 1회 호출 시간 상한·작업 lease 갱신은 유지, 작업 큐 비정상 정지 감지는 1시간. 시험 `tests/test_agent_unlimited_rounds.py`.
판정: IMPLEMENTED · LOCAL_PASS(백엔드 전체 343 passed, 재seed 후) · tsc·next build 통과.

## REC-07 — 08:00 자동 브리핑 (AF-08, 인터뷰 17 옵션 1) · 2026-12-08

| 인터뷰 17 선행 조건 | 근거(코드) | 시험 |
|---|---|---|
| 한국 시간 08:00 기준 | `personal.slot`·`enqueue_due` KST 변환, 예약 시각 전에는 작업 없음 | `test_rec07_briefing::test_kst_boundary_…`(KST 07:59 없음 / 08:00=전날 UTC 23:00 → 해당 KST 날짜 1건) |
| 직원별·날짜별 중복 방지 | 고유 작업 키 `personal-briefing:{agent}:{date}` + ON CONFLICT, 결과 테이블 하루 1건 제약 | 같은 시험(반복 예약 1건), `test_parallel_schedulers_…`(동시 4개 1건), 기존 생성 시험 |
| 재시작·일시 장애 후 복구 | 작업 큐 lease·재시도, 최종 커밋 전후 장애 주입 | 기존 `test_worker_process_restart_…`(별도 프로세스 2회 장애 후 1건) |
| 권한 회수·비활성 계정 제외 | 실행 시 계정·설정·권한 범위 재확인, 생성 중 범위 바뀌면 건너뜀 | 기존 `test_queued_account_disable`, 열람 시 현재 권한으로 다시 거름(기존 생성 시험) |
| 직원별 설정 준수(기본 OFF) | `ensure_setting` 기본 briefing_enabled=False, 켠 직원만 | `test_kst_boundary_…`(켜기 전 0건) |
| Hermes 예약과 중복 방지 | 브리핑은 서버 작업 큐만 생성, Hermes 도구에 브리핑 생성 경로 없음 | `test_hermes_has_no_briefing_scheduler_path` |
| 지난 날짜 허위 소급 생성 금지 | 어제 작업은 SKIPPED_STALE_DAY, 예약 시각 변경은 SKIPPED_SCHEDULE_CHANGED | `test_past_day_not_backfilled_…` |
| 운영 스위치 | 끄면 예약·실행 모두 중지 | `test_global_switch_off_…` |

결과: 격리 검증 12/12 PASS → 인터뷰 17 승인 범위대로 운영 `PERSONAL_AGENT_SCHEDULER_ENABLED=true` 설정(작업 큐는 API 안에서 동작, `JOB_LOOP_IN_API` 기본 true). 직원별 설정은 일괄 변경하지 않음(기본 OFF, 직원이 에이전트 화면 '예약·설정'에서 켬). 모델 호출 없는 DB 결정론 브리핑.
운영 확인: 브리핑을 켠 직원이 있어야 실제 생성된다 — 직원이 켠 다음 날 08:00 이후 생성·표시·중복 여부를 Owner 실사이트에서 확인.

## Owner 2026-12-08 SR 35장 — 진단·OCR 재분석 (서브에이전트 2, 병합)
- `/sr-diagnostics`(관리자 읽기 전용): 원본별 후보 수·다건 원인(쪽 분할·문서 전체+쪽별 중첩·반려 후 재처리·해시만 다른 재스캔)·보완 필요 사유·필수 누락 분포. 시험 6.
- `/sr-reprocess`(관리자): 운영 서버 안 강화 OCR(400dpi·방향/기울기 보정·전처리 2×psm 2 중 최선, 외부 AI 없음) → 같은 계보 새 버전, 검증 통과·정본 없음이면 실행 관리자 명의로 즉시 등록, 승인 정본은 개정 검수 대기, 누락은 입력 필요 유지. 영속 작업 큐·재시도 중복 없음. 시험 11. 합성 스캔 측정: 저대비·거꾸로·거꾸로+기울기 복원, 7°+저대비 미복원.
- 병합 전체 회귀 391 passed, tsc·next build 통과. 실제 SR 정확도(특히 수기)는 운영 1회 실행 결과로 판단.
