# 복구 작업 목록 (RECOVERY_WORK_LIST) — 전수 감사 결과

- 작성 2026-12-04(전수 감사, HEAD `1b29267`). **2026-12-07 Owner 결정(ADR-OWNER-20261207) 반영 상태는 아래 '진행 현황'.** 우선순위: P0(권한·데이터 안전) > P1(Owner 필수 회귀·핵심 업무 흐름) > P2(기능 누락) > P3(정리).
- 이미 구현된 기능은 다시 만들지 않는다(각 항목의 "재사용"에 기존 코드 명시). 근거·판정 상세: `docs/qa/DEVELOPMENT_INTERRUPTION_AUDIT.md`, `REQUIREMENTS_COMPLETENESS_MATRIX.md`, `REGRESSION_COVERAGE_AUDIT.md`.

## 진행 현황 (2026-12-07, LOCAL_PASS — 전체 304 PASS)
| ID | 상태 |
|---|---|
| AF-01 | SUPERSEDED — 전 직원 전체 거래처 권한(결정 1) |
| AF-02 | LOCAL_PASS — 이력 전체·개인/공용 기억 주입·확인 거래처 이어짐·Hermes 위임 |
| AF-03 | LOCAL_PASS — REC-02 원문 15개 조건 대응·업무 완료 상태(§2.7). 실제 모델 판단은 미시험 |
| AF-04 | LOCAL_PASS — 절단 제거 |
| AF-09 | LOCAL_PASS — (ADR-OWNER-20261207-C) 웹검색 답변만 Hermes 비동기 이중 검수 + 웹 자료 사내 DB 반영 전 Hermes 검수. 내부 DB 답변 자동 검증은 `HERMES_VERIFY_DB_ANSWERS` 로만 |
| AF-13 | 재정의 — 직원 승인 저장(서버 승인 확인) → Hermes 검수 통과분만 반영(LOCAL_PASS, REC-01 보강) |
| 나머지(AF-05~08·10·12·14~21) | 대기(P2·P3 보류 범위 포함) |

## P0 — 권한·데이터 안전
### AF-01 권한 회수 후 과거 답변이 AI 모델로 재전송
- 요구: F10/N02, R-AI31-03, A33-EVID-03, C01, ADR-OWNER-20261130-DIRECT-CHAT("유지: 권한 회수 후 과거 답변 재노출 차단")
- 코드: `backend/app/harness/direct_agent.py:140` `history()` — 과거 assistant 메시지를 권한 검사 없이 그대로 전송. 화면·API 는 `schedule_runtime.historical_visible()`(`api/sessions.py:90`)로 숨김
- 관련 커밋: `421b6db`(직접 에이전트), `b6248f8`(R1)
- 중단 근거: R1 커밋 메시지는 "권한 회수 후 답변 숨김 direct 로 전환 유지" — 시험(`test_ai_answer_hidden_after_scope_revoked`)은 API 노출만 확인, 모델 전송 경로는 미검사
- 현재 상태: **REGRESSION — 감사 중 격리 DB 재현**(API 표시=False, 모델 전송=True, 트랜잭션 롤백으로 데이터 무변경)
- 영향: 거래처 담당 해제·권한 축소 뒤에도 같은 세션에서 해당 거래처 정보가 AI 입력으로 들어가 새 답변에 다시 나올 수 있음
- 복구: `history()` 에서 assistant 메시지마다 `historical_visible()` 적용(불가 시 "권한 변경으로 생략" 표지), 첨부 표지도 소유 검사 재사용
- 완료 시험: 권한 회수 → 다음 실행의 모델 요청 본문(MockTransport 수신값)에 해당 내용 없음 / 다른 거래처 권한 변경 시 유지

### AF-13 웹검색(그라운딩) 내용의 공용 데이터·타 제공자 유입
- 요구: P1-T9 R3·R4(ADR-OWNER-20261203-B 4), Gemini API 약관(그라운딩 결과 질문자만·분석/학습 금지)
- 코드: `harness/work_tools.py` `save_customer_note`·`update_work_record`·`record_activity`(같은 실행에서 web_search 결과를 받은 뒤 저장 가능), `direct_agent.history()`(세션 중 Gemini→Claude 전환 시 그라운딩 답변을 다른 제공자에 전송)
- 관련 커밋: `146eb10`(R3·R4 — 화면·검수·Hermes 출구만 차단)
- 현재 상태: PARTIAL — 공용 쓰기 도구·제공자 전환 경로 미차단
- 영향: 웹 결과가 공용 특이사항으로 저장되면 다른 직원에게 노출, 다른 모델 제공자로 재전송
- 복구: 같은 실행에서 web_search 가 OK 였으면 공용 쓰기 도구에 "웹 근거 포함 여부" 확인 필수(웹 내용 저장 금지 또는 출처만), history() 의 그라운딩 답변은 제공자가 바뀌면 표지로
- 완료 시험: 웹검색 후 save_customer_note 시 웹 문구 저장 거부 / 제공자 전환 실행의 요청 본문에 그라운딩 본문 없음

## P1 — Owner 필수 회귀·핵심 흐름 (R1 전환 후 대체 미완)
### AF-02 장기 맥락·개인 기억·공용 메모리 전달이 AI 경로에서 끊김
- 요구: R-CHAT-05, R-CTX-01/02/03/07, R-REC-01(공용 메모리 전달), A9 §3, A33-AI-03/WP01, R-ARCH-02(개인 메모리)
- 코드: `harness/context.py`(`prepare`·`restore_related`·`select_memories` 호출자 0), `direct_agent.py:140`(최근 12턴·턴당 4,000자만), `runtime.py:368`(inbox 전달 처리 — 직접 경로 retrieval 에 inbox 없음), `memory_delivery.py`(전달은 생성)
- 관련 커밋: `b6248f8`(R1)
- 중단 근거: Owner 지시(11-30 15:25 "물리적 하네스 치워라") 중 R1 진행 → 사용량 한도 중단 후 재개·커밋. 맥락·기억 대체 경로 미구현, 관련 시험 6건 삭제(`REGRESSION_COVERAGE_AUDIT` §3-C)
- 현재 상태: **REGRESSION / INTERRUPTED**
- 영향: "기억해" 로 저장한 개인 메모·승인된 공용 메모리가 AI 답변에 쓰이지 않음, 긴 대화 앞부분 유실, 한도 초과 시 제공자 오류로만 실패
- 복구(재사용): 기존 `select_memories`(관련성 필터)·`session_inbox` 를 직접 에이전트 system/이력 앞에 붙이는 얇은 연결 + 기억 조회 도구(읽기) / 긴 세션은 기존 checkpoint 요약 재사용. RQ-01 구조화 기억(설계 `RQ01_AI_MEMORY_DESIGN.md`)과 순서 결정 필요
- 완료 시험: 개인 메모 관련성 필터(관련만 포함), 승인 메모리 → 다음 실행 요청에 포함·전달 표시, 13턴 이상 세션에서 앞 업무 ID 유지, 한도 초과 시 모델 호출 전 차단

### AF-03 S-014 필수 회귀·업무 완료 검증 소실
- 요구: A18 §2.6~2.8 원문 "S-014 는 모델·하네스 변경 시 반드시 재실행하는 필수 회귀", §2.7 Task Completion Verification, H01
- 코드: `tests/test_h01_s014.py`(남은 시험 1건: 모델 토큰), `harness/h01.py`(`lookup` 호출자 0), 직접 경로 완료 판정 없음(`direct_agent.unbacked_write_claim` 은 쓰기 허위 보고만)
- 관련 커밋: `b6248f8`(시험 3건 삭제)
- 현재 상태: **REGRESSION**
- 영향: 동일 장비 병원 검색·교체 후 최신 모델 기준 검색·검색 미실행 완료 표시 같은 Owner 실사례가 다시 생겨도 감지 못함
- 복구: S-014 시나리오를 직접 에이전트 기준 시험으로 재작성(MockTransport 로 모델 도구 호출 순서 고정 + 실 DB: 동명 선택→교체 승인→`search_devices_org` 최신 모델 5곳, 5곳 미만·없음·미승인 변경 차단) + 요청 조건 대비 실행 도구 기록의 완료 상태 표시(완료/부분/검색 없음/미실행)
- 완료 시험: S-014 2.8 목록 10항목

### AF-09 사실·수치 근거 검증과 하네스 회귀의 대체 미구현
- 요구: F05·R-F05-01/02·A33-CBR-06·A33-EVID-01, R-QUAL-02/R-HAR-01, Owner 11-30 15:08 "검증기는 총괄 AI 오케스트레이터 하네스로"
- 코드: `runtime.py:175` `VERIFIER_REMOVED_OWNER_20261130`, `harness/versions.py`(AGENT_RUN 재현은 verifier 기록 필요 → 직접 실행은 재현 불가), 시스템 프롬프트·도구 묶음 버전 관리 없음
- 중단 근거: 검증기 수정 작업 도중 Owner 지시로 제거(I-04), 대체 "총괄 AI 하네스" 미착수
- 현재 상태: INTERRUPTED
- 영향: 회사 사실 답변의 근거 없는 수치·기록 ID·인과 단정 자동 차단 없음, 프롬프트·도구 변경의 회귀·롤백 기준 없음
- 복구 선택지(Owner 결정): ① Hermes 사후 검수(OD-02/03 경로)로 AI 답변 표본 검증 ② 프롬프트·도구 버전(HarnessVersion 재사용)+S-014 등 고정 시나리오 회귀 ③ 경량 사실 검증 재도입
- 완료 시험: 선택안별 — 예: 프롬프트 버전 변경 시 회귀 미통과면 활성 차단

### AF-04 도구 결과 6,000자 절단의 무결성
- 요구: A33-CBR-05(잘린 결과는 PARTIAL+제한 설명), F06 전송 무결성
- 코드: `direct_agent.py:174` `_compact()` — 문자열 절단 후 `…"}` 덧붙임(유효 JSON 아님), 절단 위치 뒤 필드(전체 건수·다음 페이지) 유실 가능
- 관련 커밋: `421b6db`·`7ce738c`
- 현재 상태: PARTIAL
- 복구: 레코드 단위로 줄이고 `total_count`·`truncated:true`·`returned` 를 항상 앞에 유지하는 구조 절단
- 완료 시험: 큰 결과(300행)에서 모델 입력 JSON 파싱 가능·total_count 유지·truncated 표시

## P2 — 기능 누락
| ID | 요구 | 코드·근거 | 현재 | 복구(재사용) | 완료 시험 |
|---|---|---|---|---|---|
| AF-05 | R-MAP-01 지도·거리, R-WEB-REAL-01 URL Context·Web Fetch | `harness/distance.py`(시험만), 채팅·API 미연결 / Web Fetch 없음 | MISSING(연결) | 기존 `rank_candidates`+`search_devices_org` 를 읽기 도구로 노출(직선 거리, Routes 는 유료 승인 후) / Gemini `url_context` 검토(무료·약관 확인 후) | 동일 모델 전체 후보→거리 상위 5, 위치 없음 표시 |
| AF-06 | A33-CBR-07 직접 등록·검수 대기 자료 참고 검색 | `direct_records.trusted()`(검수 상태 무관 전부 제외), 소비처 cbr·integration·records·personal·tools | MISSING | 검수 상태별 필터 분리(확정 근거=기존 trusted, 참고=REGISTERED 중 이상 아님) + 결과에 "검수 대기" 표시 | 참고 검색에 나오고 통계·해결률엔 안 들어감 |
| AF-07 | 공동 담당·공동 수행·활동↔업무 ID | `work_activities.co_performer_ids`·`incident_ref_*` 사용 0, `record_activity` 입력에 없음 | MISSING | 입력·저장·KPI 반영(공동 수행 중복 집계 규칙 Owner 결정) | 공동 수행 활동 1건이 각 직원 조회에 보이고 KPI 중복 없음 |
| AF-08 | 08:00 브리핑·업무 이벤트·재시작 복구 | `harness/personal.py` 기본 꺼짐(운영 값 미확인) | **CONDITIONALLY APPROVED — 인터뷰 17 옵션 1**, 검증·활성화 미확인 | 격리 검증 통과 후 서버 스케줄러 활성화 허용, 직원별 기본 OFF 유지 | 직원·KST 날짜별 1건, 권한 회수·재시작·실패 복구·중복 시험, 운영 실제 생성 확인 |
| AF-10 | 검색형 거래처·장비 선택 전 화면 | `components/Pickers.tsx` 사용 3곳 | PARTIAL | records·review·direct-records·activities·캘린더에 같은 컴포넌트 | e2e `a33_pickers` 확장 |
| AF-14 | 정본 개정 시 CBR·공용 메모리 최신성 | `candidates._revise_report` — `cbr.rebuild_device`·MemoryVersion 갱신 없음, QC/Cal `not_resynced`, 개정 표시는 리포트 rev 만 | PARTIAL | 개정 시 `cbr.rebuild_device` 호출·메모리 새 버전, QC/Cal 화면 "정본 개정됨" 표시(사람 재확인은 Owner 결정 유지) | 개정 후 CBR 사례 조치 값 갱신 |
| AF-18 | 일정 추천·제안의 AI 채팅 사용 | Registry에는 있으나 `READ_TOOLS` 미포함 | **DECIDED — 인터뷰 16 옵션 1**(추천+제안 모두 연결), 구현 대기 | `get_schedule_recommendation`·`propose_schedule`을 직접 채팅에 노출하되 제안은 명시적 확정 전 쓰기 금지 | 조회·제안·확정 전 무변경·확정 직전 권한/충돌/만료 재검증 |
| AF-20 | A34-KPI-02 콜 접수→배정→처리→해결, A34-ORCH-02 경영진 보고 | 코드 없음 | MISSING | P3 범위(OWNER_APPROVED_PLAN) — 데이터 모델 Owner 확정 후 | — |
| AF-21 | 소실 시험의 업무 흐름(A33-ATT-02 첨부 복귀, 조회 오류≠없음, Master 정정 stale·권한) | 시험 소실 | NOT_TESTED | 직접 에이전트 기준 시험 재작성 | 각 1건 |
| — | A33-QCLOT-06 Lot 전후 비교, A33-TEAM-04 담당자 추천, OD-08 팀장 지정 메뉴, RQ-01/RQ-03, P2-REST | 미구현 | MISSING | 기존 로드맵 P2~P4 | — |

## P3 — 정리·문서
| ID | 내용 | 복구 |
|---|---|---|
| AF-12 | 주 E2E `run_e2e.cjs`·`a33_report_popup` 이 R1 이전 기대값(DEMO·규칙 엔진) — 격리 환경에서 E04 중단 | 외부 AI 응답을 모의하는 E2E 모드(서버 MockTransport) 또는 화면 단위 시험으로 재작성 |
| AF-15 | 레거시 배지·`RuleBadge`·`verifier`(F09 재현 전용)·`h01`·맥락 압축 코드 잔존 | AF-02/03/09 결정 후 사용·삭제 확정 |
| AF-16 | 정본 문서 지연: 08 추적표 OD 행·A33 map 상태가 C/P 작업 이전 값, 04 STATUS 최신 미반영 | 이 감사 매트릭스 기준으로 갱신 |
| AF-17 | 불안정 시험 `test_attachment_in_history_and_ocr_text_readable`(무작위 S/N O/0 오독) | OCR 혼동 문자 제외한 S/N 생성 |
| AF-19 | graphify 상시 최신화(Owner 11-30) 중단 | 감사에서 HEAD 로 갱신 — 이후 커밋 단위 갱신 규칙 유지 |

## 권장 실행 순서(Owner 결정 후)
1. AF-01(P0, 작은 수정·시험) → AF-13
2. AF-03 S-014 회귀 재작성(현재 동작 측정 — 실패하면 그대로 결함 목록에 추가)
3. AF-02 기억·맥락 연결(RQ-01 와 범위 결정 필요) · AF-04
4. AF-09 대체 방식 결정(Hermes 사후 검수 vs 버전 회귀 vs 경량 검증)
5. AF-06·AF-14·AF-10·AF-05·AF-07 · E2E 재작성(AF-12)
6. 문서 동기화(AF-16)

## Owner 결정 상태
- AF-02 — **결정됨(인터뷰 12 옵션 1):** 기존 개인 기억과 승인된 공용 메모리를 먼저 연결하고 이후 RQ-01 구조화 기억을 개발. 구현·시험 상태는 별도 추적.
- AF-09 — **결정됨(인터뷰 14 옵션 3):** 경량 서버 측 사실 근거 검증 게이트 방향 채택. 해당 인터뷰는 설계 방향 결정이며 코드 수정·시험 승인으로 확대 해석하지 않는다.
- AF-07 — **결정됨(인터뷰 15 옵션 1):** 실제 공동 수행 참여자 각자 개인 실적 1건, 팀 전체는 고유 활동 ID당 1건. 구현·시험 상태는 별도 추적.
- AF-18 — **결정됨(인터뷰 16 옵션 1):** 일정 추천·제안 도구 모두 직접 AI 채팅에 연결. 실제 일정 변경은 사용자 명시적 확정과 서버 재검증 필수. 구현·시험 상태는 별도 추적.
- AF-08 — **조건부 승인(인터뷰 17 옵션 1, 2026-12-07):** 격리 시험 통과 후 서버 스케줄러 운영 활성화까지 허용. 직원별 opt-in 기본 OFF 유지. 검증 실패 시 활성화하지 않음. 다른 운영 변경은 승인 범위 밖.

## 감사 복구 진행 (인터뷰 18, `docs/qa/RECOVERY_IMPLEMENTATION_REPORT.md`)
| REC | 대상 | 상태 | 다음 재개 위치 |
|---|---|---|---|
| REC-01 | AF-01·AF-13 권한·웹 데이터 보호 | IMPLEMENTED · LOCAL_PASS (결함 4건 수정 + 보강 1건) | 완료 — 운영 배포 후 Owner 확인 |
| REC-02 | AF-03 S-014 원문 §2.8 15개 조건(인터뷰 13 '10개'는 오기) | IMPLEMENTED · LOCAL_PASS — 15/15 대응, 교체 짝 미승인 반영 결함 수정, §2.7 업무 완료 상태 추가 | 완료 — 다음 REC-03 |
| REC-03 | AF-02·AF-04·AF-09 기억·맥락·도구 결과 | IMPLEMENTED · LOCAL_PASS — 결함 2건 수정(페이지·근거 ID 삭제, 저장 근거 잘림으로 권한 검사 누락) + 누락 1건(새 세션 업무 복원) + 위임 범위 보강 | 완료 — 다음 REC-04 |
| REC-04 | AF-06·AF-14·AF-21 업무 데이터·CBR | IMPLEMENTED · LOCAL_PASS — 누락 1(검수 대기 참고 검색), 결함 1(개정 시 CBR·공용 기억 갱신 없음), 소실 시험 3종 복구 | 완료 — 다음 REC-05 |
| REC-05 | AF-07 공동 수행·업무 연결·KPI(인터뷰 15) | IMPLEMENTED · LOCAL_PASS — migration 없이 기존 칸 사용, 개인 각 1건·팀 고유 1건·정정 이력·장애 사건 단위 | 완료 — 화면은 REC-08, 다음 REC-06 |
| REC-06 | AF-18 일정 추천·제안 채팅 연결(인터뷰 16), AF-05 지도 | AF-18 IMPLEMENTED · LOCAL_PASS / AF-05 BLOCKED(거래처 좌표 없음) · 채팅 왕복·시간 상한 제거(Owner 12-08) | 다음 REC-07 |
| REC-07 | AF-08 08:00 자동 브리핑(인터뷰 17) | 격리 검증 12/12 PASS → 운영 스케줄러 활성화(직원별 기본 OFF 유지) | 직원 활성 후 실사이트 생성 확인 · 다음 REC-08 |
| REC-08 | AF-07 화면·AF-10·AF-14 화면 연결 | IMPLEMENTED · LOCAL_PASS — 업무 활동 카드 공동 수행자 표시·정정(주담당자·관리자, 동료 검색 `/api/lookup/staff` 이름·부서만), QC 목록 '개정됨'·리포트 상세 QC/Cal 재확인 안내(정본 개정 시 자동 재동기화 없음 유지). AF-10: 거래처 직접 입력 선택 칸 잔존 없음(records 는 검색 화면) | 완료 |
| REC-09 | AF-12·AF-16·AF-17·AF-19 | IMPLEMENTED · LOCAL_PASS — 화면 단위 E2E `e2e/rec09_pages.cjs`(관리자 13·직원 5 화면 + 권한 3건, 21/21, 외부 AI 호출 없음), 불안정 시험 OCR 혼동 문자 접어 비교, graphify 로컬 AST 갱신, 문서 동기화. 레거시 `run_e2e.cjs`(R1 이전 기대값)는 보존·대체 / AF-15 레거시 코드 삭제는 결정 대기 | 완료 |
