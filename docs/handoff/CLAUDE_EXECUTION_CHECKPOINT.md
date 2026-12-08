# Claude Code 실행 체크포인트 (2026-11-30~)

> 세션 압축·종료 후 재개 시 이 파일 → `A33_EXECUTION_CHECKPOINT.md` → `08_REQUIREMENTS_TRACEABILITY.md` 순으로 읽는다.
> **2026-12-08 SR 35장 OCR 재분석 — 미완료(WIP 보존):** 서브에이전트 2개가 계정 사용량 한도(5시간, UTC 05:40 초기화)로 도중 중단. 부분 작업은 `docs/handoff/wip/2026-12-08_sr_diagnostics_WIP.patch`(진단 화면: API·시험, 프런트 미작성)·`2026-12-08_sr_reprocess_WIP.patch`(재처리: config·ocr 강화 일부·합성 시트 생성기, 엔드포인트·UI·시험 미작성)로 보존. **미검증·미배포.** 재개: 패치를 새 worktree 에 적용(`git apply`) 후 원래 지시(진단 읽기 전용 화면 / 운영 서버 안 OCR 재처리·검증 통과분 즉시 등록, 외부 AI 금지)대로 완성 → 전체 회귀 → 배포 → Owner 가 '입력 필요 SR 전체 OCR 재분석' 1회 실행.
> **2026-12-08 재개 후 배포:** SR 즉시 사내 DB·관리자/팀장 수정·대화 DB 저장·SR PDF·메일(보내는 메일·받는 메일·참조 5)·캘린더 미정 끌어 놓기(전 직원)·Hermes 끊김 안내 — 병합 전체 회귀 369 passed. 배포 후 관리자 `POST /api/reports/direct/sync` 1회 필요. 메일은 SMTP 변수 설정 대기. REC-07 완료(운영 스케줄러 활성화). 다음 REC-08(화면 연결: 검색형 선택 컴포넌트·활동 공동 수행자 표시 등).
> **감사 복구(인터뷰 18) 진행: `RECOVERY_WORK_LIST.md` 하단 '감사 복구 진행' 표가 재개 위치 기준(REC-01~06 완료 → REC-07 다음: 08:00 자동 브리핑 AF-08(인터뷰 17). Owner 12-08 추가 요청 4건 진행 중: 캘린더 미정 드래그·SR PDF/메일·대화 DB 저장·검수 대기 SR 즉시 등록+관리자/팀장 수정).**
> **2026-12-07 현재 상태는 `04_구현현황_STATUS.md` 상단 '현재 상태(2026-12-07)'와 `RECOVERY_WORK_LIST.md` 가 기준이다.** 아래 §1~§6 은 2026-11-30~12-02 기록이다.
> 이 파일은 비식별 요약이다. Owner 원문(A33 원문, 2026-11-30 최종 개발지시 원문)을 대체하지 않는다.

## 1. 인계 기준
- 개발 담당: Codex/ChatGPT → Claude Code (Owner 2026-11-30 지시: "Labmediline Claude 최종 개발지시" — 원문은 Owner 보관, 저장소에는 요약만).
- 정본 브랜치 `wip/mvp-stage1-4` HEAD `ebe56c81362b2b05b9f84977a7248beba1e08ffb` = 세션 시작 시 작업 브랜치 HEAD (작업 트리 clean).
- 작업 브랜치: 클라우드 세션 지정 `claude/affectionate-thompson-s8tf4x`. `wip/mvp-stage1-4` 로의 Push(=Railway 자동 배포)는 Owner 확인 후 fast-forward 로만 수행한다.
- 시험 환경: 클라우드 컨테이너 격리 PostgreSQL 18.7(Docker, 127.0.0.1:55439, DB `labmediline_qa_full12`, 재시작 정책 없음), 합성 seed, MODEL_PROVIDER=fixture, ALLOW_PAID_API=false, WEB_SEARCH_PROVIDER=mock, Gemini 플래그 off. 운영 DB·Railway 접속 없음. 비밀값은 세션 환경변수로만 주입.
- 주의: 기존 시험 픽스처는 DB 이름 allowlist(`labmediline_qa_f09`, `labmediline_qa_full~full12`)를 강제한다. 다른 이름이면 H01/A33 계열 시험이 실패한다.

## 2. 상태 판정 (2026-11-30 Claude 재확인)
판정 어휘: IMPLEMENTED / MOCK_PASS / LOCAL_PASS / DEPLOYED / LIVE_PASS / OWNER_ACCEPTED / PARTIAL / BLOCKED / NOT_TESTED.

| 항목 | 판정 | 근거·한계 |
|---|---|---|
| A33-T01 Native Tool Calling | IMPLEMENTED · MOCK_PASS · LOCAL_PASS(이번 세션 전체 시험 포함) · DEPLOYED(코드만, 실호출 차단) | 실제 Gemini Native 호출 `NATIVE_LIVE_BLOCKED`. LIVE_PASS 아님 |
| A33-T02 근거 기반 최종 응답 | IMPLEMENTED · MOCK_PASS · LOCAL_PASS | 실제 모델의 claims/segments 준수율 NOT_TESTED. 의미 검증은 구조화 필드 결속 수준(자연어 함의 증명 아님) |
| Codex 후속(하네스 근거 채팅·장비 모델 맥락·일정 쓰기/알림/원복) | IMPLEMENTED · LOCAL_PASS | Railway 배포 SHA·운영 DB revision·실제 Gemini 응답 시간 미확인(이 세션은 Railway 접근 없음) → DEPLOYED/LIVE_PASS 미판정 |
| Owner 실사이트 검수 | 전 항목 OWNER_ACCEPTED 없음 | |
| T03~T16 | 정의 원문 미확보 | 저장소 문서에 A33-T03~T16 정의가 없다(T01/T02만 존재). 번호를 추측해 만들지 않는다. 잔여 업무는 WP01~WP10 및 기존 요구사항 ID로 추적한다. Owner가 T03~T16 목록을 제공하면 매핑한다. |

## 3. 신규 클라이언트 요구 (2026-11-30) — 요구사항 ID 등록
기존 ID 충돌 검사: `A34`, `R-ACT`, `R-KPI` 접두사 사용 이력 없음 → 아래 ID로 등록(08 추적표 하단 참조).
- A34-ACT-01~06 공통 업무 기록 흐름(보고→추출→질문→표→직원 승인→서버 재검증→저장→연결→집계)
- A34-DATA-01~04 공통 활동 데이터 모델·기존 자료 source inventory 대사
- A34-KPI-01~05 활동 SQL 집계·부서별 KPI 후보(가중치/목표/평가 산식 PROPOSED)
- A34-ORCH-01~03 총괄 AI A(독립 검수)/B(KPI 분석)/C(Owner 요청형 변경, OWNER-INTENT-A33-ORCH-01 보존, 활성화 금지)

## 4. 진행 로그
### C01 — WP01 권한 회수 후 과거 채팅 근거 재노출 차단 (A33 §4.5 / R-AI31-03 / A33-EVID-03 관련)
- 결함(재현): 규칙·제한 모드 경로 답변의 `content_blocks`에는 거래처/장비 행이 저장되는데, `historical_visible` 은 LLM 계획·일정 블록만 검사 → 거래처 권한 회수 후에도 `/api/sessions/{id}/messages`·`/api/v1/agent/runs/{id}` 가 이전 답변(거래처명·장비·S/N)을 그대로 재노출.
- 수정: 답변 블록 전체를 순회해 `customer_id`/`customer_ids`/`customer_options` 참조를 수집, 하나라도 현재 권한 밖이면 `scope_revoked` 로 대체(경로 무관 공통). 메시지 목록은 권한 범위를 요청당 1회 계산. 빈 scope(=조직 전체) 의미 변경 없음. 사용자 본인 질문 원문은 유지.
- 1차 수정은 거부된 호출의 요청 인수(args)에 남은 권한 밖 ID까지 차단해 기존 시험 3건(T01 거부 호출·LLM planner 거부) 실패 → 요청 전용 키(args/arguments/rejected_calls)는 반환 데이터가 아니므로 검사 제외로 보정(성공 호출은 결과 행에 같은 ID가 있어 여전히 검사).
- 시험: `tests/test_wp01_scope_history.py` 2건(회수 시 차단 / 무관 거래처 회수 시 유지). 수정 전 1 FAIL(재현) → 수정 후 2/2 PASS.
- 전체: 새 seed + 수입 worker 기동 상태에서 backend **311/311 PASS**(208s, 기존 309 + 신규 2), frontend tsc·next build PASS, git diff --check PASS.
- 참고(기존 결함, 미수정): `test_continuity::test_harness_change_requires_regression_and_rollback` 은 같은 DB에서 전체 시험을 반복하면 NOT_REPRODUCIBLE 로 실패(변경 전 코드도 동일) → 시험 격리 문제. 전체 시험은 새 seed 직후 1회 실행 기준. 수입 worker(`python -m app.ingest.worker`) 미기동 시 업로드 대기 시험 5건 실패.

### C02 — WP01 거래처 전환 시 업무 상태 소실 수정 (A33 §3.2 / R-AI31-03)
- 결함(재현): planner 가 거래처 전환·후보 선택 시 세션 맥락을 `{"customer_id"}`로 통째로 교체 → 진행 중 task·일정 확인 대기(pending_calendar)·직전 모델(last_models)·모델 언급이 사라짐. 특이사항 기록(runtime) 경로도 동일.
- 수정: 식별 키(customer_id/device_id/chosen)만 초기화하는 `planner._switch_customer`. 시험 `tests/test_wp01_context_persist.py` 2건(수정 전 2 FAIL → 2/2 PASS).
- 원문 확인: Owner가 2026-11-30 A33 원문 제공 — SHA-256 a0db6433…cf79, 53,988 bytes, 기록값과 일치. 저장소 미포함(세션 보호 사본만).
- Owner 결정 기록: ADR-A33-ROLE-STAFF-01(관리자·팀장 전용 구역 외 전 기능 직원 허용).

### C07 — 채팅 자동 스크롤 (A33 §9 / A33-UI-01~03)
- 전송 즉시 사용자 말풍선 표시(서버 응답 대기 전)·하단 이동, 전송 중/실패 표시(실패 시 입력창에 원문 복원), 응답·도구 진행 갱신 시 하단 추적, 사용자가 위로 읽는 중이면 자동 이동 정지 + '↓ 새 메시지' 버튼, 세션 열기/전환은 강제 하단, 직접 전송 시 하단 복귀.
- 추가 결함 수정: 진행 단계 표시가 이전 실행들의 단계까지 누적(새 실행 추적 시 초기화 누락) → 실행마다 초기화.
- 검증: `e2e/a33_chat_scroll.cjs` 로컬 Chromium PC(1366×800)·모바일(390×780) 전 항목 PASS(전송 직후 하단 거리 ≤24px, 읽는 중 scrollTop 유지, 버튼 표시·이동, 이전 실행 진행 줄 0). tsc·next build PASS. 실제 Railway 사이트 검증은 배포 후 Owner.
- 전체 백엔드(C01+C02 포함, 새 seed): 313/313 PASS.

### C03~C05 — CBR 도구·사례 순번 영속·원본 팝업 (A33 §4~§6)
- C03 `search_failure_cases`(app/harness/cbr_tools.py): 기존 FailureCase·증상 코드 사전·SQL 재사용. 단계 동일 거래처→타 거래처 동일 모델→동일 모델 다른 증상→관련 모델(유사명, 동일 모델로 합치지 않음), 상위 단계로 limit 이 차면 확대하지 않음·확대 시 scope_expanded 표시. 모델 동일 판정은 기존 model_identity(승인 별칭·7180(E+ID 동일·71800 구분) 재사용, 장비 연결 당시 모델로 폐기·교체 장비 포함. stats=전체 조건 집계(Top-K 아님), 서비스 완료≠해결 확인, 재발 미관찰=미확인, 기록 없는 원인·부품=미확인, 승인 사례만(직원 직접 등록 참고 경로는 미구현). 증상 코드는 AI가 사전에서 선택(정규식 추가 없음), 사전 밖 코드는 버림.
- C04 사례 순번 영속: Planner 실행 종료 시 세션 `case_state`(rank·report_id·거래처/장비 ID만, 본문 미저장). 다음 실행 계약에 현재 권한으로 다시 거른 목록 제공(hidden_by_scope). `get_service_report(report_id)` 단건 조회는 매 호출 조직·거래처 권한·승인 여부 재확인, 원본 파일 없으면 '미등록' 안내.
- 계약 예산: 도구 2종 추가로 DEMO 모델 창(12,000) 초과(PLAN_CONTEXT_BUDGET, A31 시험 3건 실패) → JSON 계획 계약의 도구 스키마만 압축(title·None 기본값 제거, Optional→type 배열). 도구 수·인수는 그대로, Native 선언은 원형 유지. T01 도구 개수 단언 19→21 갱신(의도된 도구 추가).
- C05 원본 팝업(frontend/components/ReportPopup.tsx): 채팅·근거 패널·사례 분석의 서비스리포트 링크를 페이지 이동 대신 모달로. 매 클릭 /api/reports/{id} 재호출(서버 ACL), AI 요약과 DB 원문 구분, 미확인 표시, 원본 파일 있으면 SourceViewer, 없으면 '원본 파일 미등록', 연속 열람, 닫아도 입력·스크롤 유지. 근거 패널에 AI 사례 검색 결과 카드(단계·조치·교체 부품·해결/재발 라벨·SQL 전체 건수) 추가.
- 시험: `tests/test_c03_cbr_tool.py` 8건(도구 5 + Planner 통합 2 + 순번 영속·재로그인·권한 회수 1). 관련 계열 105/105. `e2e/a33_report_popup.cjs` PC·모바일 PASS(팝업 8개 버튼, 페이지 이동 링크 0, 입력·스크롤 보존, 연속 열람).
- 한계: 실제 Gemini가 장애 문장에서 이 도구를 스스로 호출하는 비율은 NOT_TESTED(모의 스크립트). 의미 기반(벡터) 유사 증상 검색은 없음 — 증상 코드 사전 + AI 코드 선택.

### C06 — 서비스리포트 실태 감사 스크립트 (A33 §8)
- `python -m scripts.audit_service_reports [--json out.json]`: READ ONLY 트랜잭션, 조직별 단계 수량만(원본 유형별·후보 상태별·저장·승인 정본·직원 직접 등록·검수 상태·거래처/장비/원본 연결·검색 가능·CBR 사례·제외 사유). 행 내용·파일명·계정 미출력(`tests/test_c06_audit.py`).
- 합성 결과: 원본 30, SR 후보 38(승인 18·입력 필요 13·실패 2·대체 5), 저장 18, CBR 사례 13, 일상 점검·미분류로 CBR 제외 3.
- 운영 Railway DB 실행은 이 세션에 접근 권한이 없어 BLOCKED → Owner가 Railway 셸에서 위 명령 실행 후 JSON 공유 요청(수량만 포함).
- 전체 백엔드(새 seed): 322/322 PASS(C06 시험 포함 시). tsc·build PASS.

### C08 — 패널 크기 조절 (A33 §10)
- `components/Layout.tsx`: 좌측 메뉴 너비·우측 패널 너비·입력창 높이 드래그 핸들(키보드 화살표·더블클릭 기본값), 메뉴/패널 접기, '기본 배치' 복원. CSS 변수(--side-w/--rpanel-w/--composer-h), 사용자 ID별 브라우저 저장(저장 불가 시 기본 배치로 동작). PC(≥992px)만, 모바일은 기존 반응형.
- 결함 수정 중 발견: 메뉴 overflow:hidden 으로 경계 밖 핸들이 잘려 클릭 불가 → 안쪽 배치.
- 검증 `e2e/a33_layout_resize.cjs`: 드래그 정확 반영, 새로고침 유지, 접기, 초기화, 모바일 핸들 0·가로 스크롤 없음. 스크롤 E2E 회귀 PASS. 백엔드 코드 변경 없음(직전 322 PASS 유지). f0cbeb4 production 배포 SUCCESS(secure-consideration). `enchanting-success` Railway 환경은 생성 이후 33회 전부 실패하는 기존 문제.

### C09 — 거래처·장비 검색형 선택 (A33 §15)
- API `/api/lookup/customers`(이름·별칭·지역, 권한 범위, 최대 50, 동명 표시), `/api/lookup/devices`(제조사·모델·종류·S/N, 선택 거래처 우선, 과거 장비 상태 표시). 기존 `/api/customers`·`/api/devices` 는 다른 화면용으로 유지.
- `components/Pickers.tsx` CustomerPicker/DevicePicker(키보드·마우스·초기화, 거래처 변경 시 장비 초기화). SR/QC/Cal 화면에 적용 — 전체 목록 요청 0건. 다른 화면(일정 등록·업무 기록·직접 등록) 적용은 잔여.
- 결함 수정: 새 검색어 입력 직후 이전 결과가 남아 Enter 가 옛 항목을 선택하던 문제.
- 시험: `tests/test_c09_lookup.py` 3건, backend 325/325(새 seed), `e2e/a33_pickers.cjs` PC·모바일 PASS.

### 0018 설계안 제출
- `docs/design/0018_SCHEMA_PROPOSAL.md`(PROPOSED): 팀장 역할 이력, 공용 메모리 승인 열, 물질·Lot, A34 공통 활동. Owner 확인·백업 확보 전 구현·배포 금지. 그동안 migration 없는 태스크(C10, C15, C16 일부) 진행.

### C10 — 첨부 → 동명 거래처 선택 → 최초 분석 복귀 (A33 §2.2/§19, A33-ATT-02)
- 계획 시험 `test_a33_attachment_context_resume` 를 `tests/test_c10_attachment_resume.py` 로 구현: Cal PNG 첨부 → 동명 거래처 되묻기 → 선택 → 같은 task_id·원 요청·같은 첨부 근거로 재개 확인.
- 발견·수정 결함 2건(A33 §19 회귀 사례 그대로): ① DEMO/제한 모드 답변이 첨부를 무시하고 장비 목록만 답함 → 첨부 처리 상태를 장비 목록보다 먼저 표시(OCR 값은 확정 기록 아님 안내) ② `3100 (S/N …)` 처럼 숫자형 모델명 장비 줄을 근거 없는 수치로 오차단 → 검증기 모델 표기 문맥에 `(S/N` 추가(A33 §4.4).
- 한계: AI Planner 경로의 첨부 우선 판단은 실제 모델 NOT_TESTED. PDF/Excel 첨부 동일 시나리오 잔여.

### O1 — Owner 2026-11-30 실사이트 요청 5종
- 일정 등록 결함(A33 §19 '도구가 있는데 등록 불가 답변'): '오늘 내 일정에 A, B, C 등록해줘' 가 의도 인식 실패 → 일반 대화로 넘어가 Gemini 가 등록 불가라고 답함. 수정: 의도 인식에 '일정에 … 등록' 형태 추가, '내 일정' → 본인 담당, 한 문장 복수 거래처는 거래처마다 1건(동명·권한 밖·미확인은 미등록·사유 표시, 메시지 표식으로 재시도 중복 차단). 운영에서 AI-first(LLM_PLANNER_*) 가 꺼져 있어 제한 모드 경로였음 — AI 경로는 '일정' 포함 시 일정 도구 사용.
- 대화 삭제: DELETE /api/sessions/{id} — 목록·조회·이어쓰기에서 제거, 진행 중 실행 취소, 감사 기록. 메시지·첨부 원본은 등록 업무 자료의 출처라 물리 삭제하지 않음(settings.deleted_at, migration 없음).
- 좌측 메뉴 목록 독립 스크롤, '대시보드' → '캘린더'(경로 /dashboard 유지, 안내 문구 포함).
- 업무 현황: 팀원별 한 줄 × D-1/D-day/D+1(KST, 날짜 이동·부서 필터·완료/미완료/타인 변경 표시), 캘린더와 같은 /api/team/events(권한 범위). 담당자 미지정 행 별도. 개인 실무 업무는 본인 것만.
- 시험: tests/test_owner_multi_schedule.py 3건, e2e/owner_20261130_requests.cjs PASS(다른 시간대 브라우저에서도 KST 날짜).

### C16 — 방문 전 자료 준비 (A33 §6.2 / A33-DOT-02·04)
- `app/harness/visit_prep.py`: prepare(거래처, 날짜) — 장비·최근 SR 3건·장비별 최근 QC/Cal 일자·직원 기록 특이사항(승인 전 참고)·본인 미완료 업무·해결 확인 안 된 과거 장애·타 거래처 동일 모델 사례(search_failure_cases 재사용)·사실 기반 체크리스트. 섹션별 OK/EMPTY 로 실제 조회 여부 표시, 방문 소요·이동 시간은 미확인 고지.
- AI 도구 `prepare_visit`(day 기본=내일 KST, 본인 VISIT 일정 또는 지정 거래처). Registry 22개, JSON 계약 예산 이내(도구 합계 약 4.4k 토큰).
- 08시 브리핑 방문 항목에 체크리스트·타 거래처 사례·미완료 업무 추가, 열람 시 현재 권한 범위로 재필터. 개인 에이전트 화면·채팅 근거 패널 표시.
- 시험 `tests/test_c16_visit_prep.py` 3건(도구·권한·빈 일정 / 브리핑 / Planner 경로).
- [중요] 운영은 AI-first(LLM_PLANNER_GEMINI_ENABLED·LIVE_ENABLED)가 꺼진 제한 모드로 보임(Owner 캡처 배지). 이 경우 CBR·방문 준비 AI 도구는 채팅에서 쓰이지 않고 브리핑·규칙 경로만 동작 → Owner 판단 필요.

### D1 — 직접 대화형 에이전트(일반 AI 채팅 + 회사 DB 도구) · Claude 연결 직전 (ADR-OWNER-20261130-DIRECT-CHAT)
- `app/harness/direct_agent.py`: 짧은 시스템 지침 + 세션 대화 이력(12턴) + 도구 정의만 보내고, 모델이 필요할 때 회사 DB 도구 호출(최대 6왕복). Gemini=OpenAI 호환 함수 호출(기존 무료 키·모델 체인, 429/5xx 시 다음 모델), Claude=공식 SDK(anthropic 2.14) tool use + 서버 web_search_20260209 + refusal fallback.
- runtime: 외부 모델이면 direct 먼저. **D1-F1(2026-11-30)**: 실패 시 규칙 엔진 대체 답 없음 — "[AI 응답 실패] 사유" + DIRECT_AGENT_FAILED·run FAILED. 전체 50초·호출 전 lease 갱신·사용자 재확인.
- **D1-F2**: 직접 경로 Gemini 모델 고정 `CHAT_AGENT_GEMINI_MODELS=gemini-3.5-flash-lite,gemini-flash-lite-latest`(Sonnet 전환 전까지), 호출 1회 20초 상한·초과/429/5xx 시 다음 모델, 호출별 모델·상태·ms 로그/agent_usage.calls.
- **D1-F3**: Owner 지시로 직접 경로 답변 검증기 제거(verification NOT_RUN) — 실제 S/N 을 근거 없음으로 차단한 오탐 확인. 사실 검증은 향후 총괄 AI 오케스트레이터 하네스. planner 롤백 경로 검증기는 유지.
- **D1-F4(2026-12-01) 속도**: Gemini 스트리밍(답변 실시간 표시, 도구 호출 조각·thought signature 보존), 도구 결과에서 내부 필드·빈 값 제거, 독립 조회 동시 호출 지시. 실측 S1 4.2→2.6초, S2 1.7~2.2초. 대기 배지 '응답 준비 중'.
- **D1-F5 화면 하네스 정리**: AI 대화 메시지는 'AI · 모델 · 회사 DB 조회 n회'만 표시(제한 모드·AI-first·검색 경로·검증 표기 없음). AI 계정 첨부는 강제 분류·등록 카드 대신 파일 칩, 처리는 AI 판단.
- **D1-F6 첨부 맥락**: 대화 이력에 첨부 포함, get_session_attachments 가 OCR 원문(로컬 tesseract) 제공·처리 중이면 최대 12초 대기, 사진만 보내도 '첨부한 파일 확인해줘'로 AI 실행, 직접 경로에서 초안·등록 제안 카드 부착. 실제 Gemini: 신규 장비→'S/N 캡처 보낼게'→사진 → S/N 읽어 초안 재생성 확인.
- **D1-F7(2026-12-01) 전 직원 AI**: `CHAT_AI_ALL_STAFF=true`(기본) — 활성 직원 모두 AI 대화. direct 모드에서 fixture/미지정 요청은 첫 AI 모델로, AI 없으면 'AI 미연결' 실패 안내(규칙 엔진 응답 없음). 채팅 모델 선택은 Gemini·Claude 구분(`/api/auth/me` ai_models, 미연결은 사유와 비활성). 개인 에이전트 화면도 AI. 첨부 이미지 미리보기(`/api/sessions/{sid}/attachments/{doc}/preview`, 본인 세션·소유 확인).
- **D1-F8(2026-12-01) 일정 실제 등록 보장**: 운영에서 AI 가 도구 없이 '등록 완료'라고 답한 결함. 원인 ① 다인원 요청은 정규식으로 일괄 미리보기 분류 후 status OK 반환(AI 가 완료로 오해) ② 원문 정규식 대조(SCHEDULE_TEXT_NOT_IN_REQUEST 등)가 AI 해석을 거부 ③ 완료 주장 확인 없음. 조치: direct 모드는 일정 쓰기 도구 항상 제공·여러 건 바로 등록(완료·휴가만 확인, 미반영은 AWAITING_CONFIRMATION 상태+확정 버튼), 원문 정규식 해석 대조 해제(권한·거래처 범위·과거 날짜·중복·fingerprint 유지, planner 경로는 기존 유지), 성공한 쓰기 도구 없이 완료 주장 시 모델에 1회 되돌림(답 대신 작성 없음), 화면 '캘린더 실제 반영 n건'·되돌리기. 실제 Gemini: 2건 요청 → apply_schedule OK·반영 2건.
- **R2(2026-12-01)**: AI 대화 첨부(이미지·PDF)는 `CHAT_FILE` — OCR 만, 등록 후보·검수 대기 자동 생성 없음(Excel·명시 유형은 기존). AI 도구 `classify_attachment`(사용자가 업무 자료로 등록하려 할 때 유형 처리), `submit_master_change`(카드 '등록하기'와 같은 처리: 신규는 중복 검사 후 바로 등록, 정정은 관리자 승인 요청). 완료 주장 검사: '등록 완료'는 apply_schedule/submit_master_change OK 가 있어야 함(초안만으로는 불가).
- **R4**: 429 시 모든 모델 소진 후 RetryInfo/Retry-After(≤20초, 예산 안) 대기 후 1회 재시도, 화면에 대기 안내. 운영 실측(2026-12-01 00:53 KST): 모델 호출 0.7~1.4초, DB 도구 4~32ms, 429 없음.
- **R1(2026-12-01) 규칙 엔진·planner 제거**: execute_run 은 (재개 인계 검증 → 명시 일정 확정 → AI 직접 에이전트 | AI 미연결 안내)만. 삭제: llm_planner·live_harness·final_response·gemini_plan, runtime 레거시 경로(1349→약 390줄), 수동 Claude 교환(manual-result API·화면), 일정 원문 정규식 해석(_original_request_matches 등), CHAT_AGENT_MODE 분기. 레거시 전용 기능은 AI 도구로 이관: save_customer_note('기억해'), update_work_record(업무 기록 Staging). 남긴 모듈(다른 화면 사용): orchestrator(장애 분석), versions/verifier(하네스 버전 회귀), schedule_runtime(일정 API), websearch(상태 표시), planner(식별 보조 함수).
  시험: 351→190. 레거시 엔진 자체를 검증하던 시험 161건 삭제(planner·final_response·규칙 답변·정규식 일정·레거시 맥락 압축·규칙 업무기록 추출). 보안·복구 불변식은 direct(Mock Gemini)로 전환 유지: 권한 회수 후 과거 답변 숨김(WP01), 커밋 직전/직후 장애 복구·중복 없음, 하네스 장애 재시도 후 격리, 세션 격리, 권한 밖 거래처 차단, 초안 도구 정본 무변경, CBR 순번 영속, 방문 준비. 실제 Gemini: '기억해' 저장·업무 보고→Staging 반영 확인.
- **R3(2026-12-01) Claude Sonnet 연결 준비**: Claude 경로를 SDK `beta.messages.stream`(text_stream·get_final_message)으로 전환해 실시간 표시, 호출별 계측, 완료 주장 확인 동일 적용. 요청: claude-sonnet-5-5, effort low, web_search_20260209(max_uses 3), server-side fallbacks "default"(beta server-side-fallback-2026-07-01), refusal·pause_turn 처리(공식 문서 대조). Mock SSE 시험 통과, 실제 호출 0회. **활성화는 Owner**: Railway 에 ANTHROPIC_API_KEY(비밀)·ANTHROPIC_CHAT_ENABLED=true·ALLOW_PAID_API=true 설정 → 채팅 모델 선택에 Claude 활성(전 직원).
- **C11·C13·C14 / migration 0018(2026-12-01, 세션 브랜치만 — 운영 미배포)**: `0018_roles_materials_activities`(추가형, 다운그레이드 데이터 보호, QA DB 왕복 확인). C11 실무 팀장(`user_practice_roles`, 관리자가 정확한 계정 지정·해제, 담당 부서 범위)·공용 메모 승인(신규 PROPOSED=작성자만 보임 → 팀장/관리자 승인 시 공유, 본인 승인 불가, 기존 LEGACY_ACTIVE 유지). C13 `materials`·`record_materials` + AI 도구 `link_record_material`(같은 물질 재사용, 범위 확인). C14 `work_activities`(+revisions·links) + AI 도구 `record_activity`(DRAFT, 말한 값만, 시간 둘 다 있을 때만 소요시간 계산) → 직원 확인(CONFIRMED, 관리자 사전 승인 없음, 확인≠검수). 화면: '업무 활동'(내 활동·팀 활동·메모 승인·팀장 지정), 채팅 활동 카드. 시험 193 PASS, 실제 Gemini 방문 보고 → 활동 초안 확인.
  **배포 조건**: Owner 가 Railway Postgres 백업 확보 후 wip/mvp-stage1-4 Push 승인. 미결(PROPOSED): 부서 목록·부서별 활동 유형/필수값, 실제 팀장 계정, KPI 산식(C17).
- **0018 운영 적용(2026-12-01)**: Owner "백업할 것 없음, 바로 배포" 지시로 def01f1 배포 — Railway 로그 `Running upgrade 0017 -> 0018` 후 정상 기동 확인.
- **C17 KPI(A34-KPI-01~03)**: `app/kpi.py` + `GET /api/activities/kpi`(일/주/월/분기/년, mine|team|org) + AI 읽기 도구 `get_activity_kpi` + 업무 활동 화면 집계표. 확정만 집계, 시간은 기록된 건만(분모 공개), 미확인·검수 대기 커버리지, 정의 공개. 가중치·목표·점수·순위 없음(A34-KPI-04 PROPOSED 유지).
- **C15 팀장 범위(A33-TEAM)**: `/api/practical/team` — 실무 팀장에게 담당 부서 팀원별 미완료 업무 제목·상태·기한만(메모·대화 제외, 권한 밖 거래처명 숨김). 관리자 열람은 기존 정책대로 미허용.
- **C18 독립 검수(A33-REV, A34-ORCH-01)**: `app/reviewer.py` — 확정 활동을 원문 대화와 대조(Gemini, JSON 판정), review_status(PENDING_AI→REVIEWED|FLAGGED)와 감사 기록만 변경(업무 기록 무변경, 검수 중 변경 시 결과 폐기), 작업 큐 AI_REVIEW 재사용, 이상 목록 `/api/activities/review/flagged`(팀장·관리자). **기본 꺼짐 `AI_REVIEW_ENABLED=false`**(A32: Owner 활성화 전 대기) — 직접 등록(record_registrations) 검수는 다음 단계.
- **C16 Dot 개인 비서(A33-DOT-01/02/05)**: `app/harness/dot.py`(요청 시 DB 계산, LLM 폴링 없음) — 진행 중·다음 할 일(기한 지남→오늘 기한→긴급→기한순)·오늘 방문 준비(prepare_visit 동일 조회)·이벤트 알림(기한·긴급·신규 배정·메모 승인/반려·활동 초안·미읽음 브리핑)·메모리. 화면 'Dot 개인 비서'로 재배치(상태→대화·알림|브리핑·준비·진행·다음·승인→메모리·실행 이력·설정). 자동 변경 없음. AI_REVIEW 는 Owner 지시로 보류(꺼짐 유지).
- **C16 에이전트 개편(Owner 2026-12-01 "Dot 개인비서 → 에이전트")**: 경로 `/personal-agent` 유지, 메뉴·제목 '에이전트'. 가운데 내부 업무 AI 대화(빠른 요청: 일일보고·주간보고·메모·오늘 할 일 정리 — 입력창 채움만), 오른쪽 내 캘린더(오늘~7일)·팀장 지시사항·TO DO(기한 지남 강조), 기존 알림·방문 준비·설정·브리핑은 아래 접힘. 대화 세션은 `chat_sessions.settings.purpose=INTERNAL_PERSONAL`(기존 JSON, migration 없음) → direct 에이전트 시스템 지침에 '보고는 get_my_activities·get_practical_tasks·get_schedule 결과만, 없으면 없다고' 추가. 신규 읽기 도구 `get_my_activities`(본인 활동, 초안 포함·취소 제외, 최대 62일). 지시사항은 지시 구분 필드가 없어 **작성자(created_by) ≠ 본인**인 배정 업무·일정으로 파생(관리자/실무 팀장/동료 표시). 말풍선은 `components/ChatBubble.tsx` 로 분리해 /chat 과 공유. 시험 `tests/test_c16_agent_workspace.py` 4건.
- **RV-01 통합 감사(2026-12-01)**: `docs/qa/RV01_AUDIT_REPORT.md`. GitHub·Railway `4d39eba` 일치, 운영 0018 은 로그 근거(직접 조회 불가), 운영 Postgres 백업 0건·일정 없음. 결함 D1~D3(P0: 활동 중복·저장 후 실패 시 결과 미표시), D4~D5(P1: 중복 파일·Excel 첨부 열람 불가), D6(레거시 잔여) — 재현 시험 `tests/test_rv01_audit.py`(xfail strict), 수정 안 함. 신규 Owner 요구(구조화 기억·Raw 3개월·평가 이벤트 저장소) 차이 조사만.
- **SR-PIPE 설계(2026-12-01, 설계만)**: `docs/design/SR_PIPELINE_DESIGN.md` — 서비스 리포트 구조화·적재 17개 산출물(감사·정책 충돌 C1~C6·재사용/신규 판단·데이터 사전·ERD·0020 DDL 초안(미실행)·OCR JSON Schema·매핑 규칙·Pipeline A/B·중복/버전/롤백·Raw 3개월·시험 T1~T17·비용·선후행·태스크 T0~T9·Owner 결정 8건). 운영 스키마·migration·실적재 없음. 첨부 3종(원본 PDF 35쪽·Gemini OCR 보고서·service_reports_editable.pptx) 미업로드 → UNKNOWN, T0 착수 조건.
- **SR-PIPE v2(2026-12-01, Owner 독립 검수 반영, 설계만)**: 작업 구분 `mark`(CHECKED/UNCHECKED/UNREADABLE)+status 로 Schema·DB 일치, 영속 report_id ↔ 처리 버전 candidate ↔ 출처 앵커(sha256:쪽) 분리, 현 코드 정본 중복 경로 D-1~D-5 근거·해소안(앵커 고유·target_report_id 개정·service_report_revisions), PPT field_ref·도형 이름 계약, A32 직접 등록+PENDING_AI 유지, QC/Cal 기존 테이블 재사용, migration 번호 미정(M-SR). Raw 는 전사 공통 `docs/design/RAW_DATA_RETENTION_DESIGN.md`(RQ-02, 업무 증빙 원본 보류, 삭제·활성화 없음)로 분리. 검증: JSON Schema Draft 2020-12 검사·체크박스 규칙 표본, DDL 은 격리 QA DB 트랜잭션 실행 후 ROLLBACK(0019 유지). 업무 데이터 정밀화 트랙 편입, 콜=A34, 기억·Raw=전사 공통, 평가=RQ-03 연계만.
- **SR-PIPE v2.1(2026-12-01, 2차 검수 반영·격리 QA 재현, 설계만)**: `backend/tests/test_sr_dup_repro.py` 10건(9 PASS + R2 xfail strict). 재현: 같은 원본 쪽 재처리에서 날짜가 달리 판독되면 정본 2건(R2, 현재 재처리 API 없음 → 잠재 결함). 안전 확인: 반복 승인 멱등·동시 승인(조직 advisory lock)·재스캔 DUP-01·Excel 재적용. v2 의 D-4 판단 정정(SR DUP-01 존재). 추가 발견 D-6: 워커가 SR PDF 전체를 후보 1건으로 추출. 설계 보완: 출처 종류별 식별자 계약(§4.1·Schema), 첨부 없는 자연어 보고, Backfill·기존 중복 조사(SQL 초안 QA 실행)·충돌 규칙, 트랜잭션 안전성, 소비처 최신성(CBR 은 값 복사 → 개정 표시 필요), T0 비식별 요약(§20). Raw: 3개월=달력 기준(90일 아님), 기억 참조는 보호 사유 아님, 복원 후 재만료 필수. T0 실자료(PPT 추출기·정답표 xlsx)는 scratchpad 에만. 전체 시험 220 PASS·1 xfail.
- **Owner 결정(2026-12-01 저녁)**: 35쪽 정답표는 Owner 가 12-02 검수 / 두 번째 판독은 Gemini 무료 우선이나 실행 보류 / 운영 DB 는 railway ssh + 읽기 전용 역할(`docs/design/PROD_READONLY_ACCESS.md`, QA 검증 완료, 운영 미접속) / Backfill 충돌=담당 팀장 / 개정 시 CBR·QC/Cal=표시만 / Raw=달력 3개월 연장 없음 / 업무 증빙 원본=3개월(법무 확인 권고). 대기: 운영 ssh 첫 접속·역할 생성 승인.
- **[책갈피1 — Owner 보류 2026-12-02] SR 전산화본 35쪽 DB 적재**: 기능은 배포됨(18c1e94, 관리자 메뉴 "SR 전산화본 가져오기"). 재개 시 Owner 가 원본 PDF+`service_reports_editable.pptx` 업로드, 검토·승인자=지정 차장 선택 → 쪽별 검수 후보 생성, 판독불명 원문 유지, 검토자 에이전트 탭 "SR 검수 대기"·지시 업무. 적재 후 읽기 전용 조회로 건수 확인. 남은 후속: Gemini 비전 신규 판독(Pipeline B), R2 재처리 중복 결함, D-6 쪽 분할(워커).
- **Owner 확정 결정 OD-01~10 반영(2026-12-03)**: `docs/handoff/OWNER_APPROVED_PLAN_2026-12-03.md`, ADR-OWNER-20261203-OD, 추적표 OD 절. 실측: GitHub wip=Railway api/web/hermes `f193cef`, 세션 `e8ac0bf`, 운영 DB revision 0019(읽기 전용 조회), SR·QC·Cal 0건, web_sources 0(운영 웹검색 실행 증거 아직 없음), Hermes /health 200. 다음: P1-T1 R2 정본 중복 수정(격리), P1 토큰 기준선·백업/복구 설계.
- **진행 중 작업(재개용)**: C11·C13·C14(0018, 세션 브랜치만, 백업 확인 전 wip Push 금지). 재개 알림 04:50 KST 예약됨.
- **다음 로드맵(Owner 2026-12-01 제시)**: R1 규칙 엔진·planner 코드 제거(시험 재작성) → R2 첨부 자동 분류·후보 생성을 AI 판단으로 이관 → R3 Claude Sonnet 연결(유료 API 승인 필요) → R4 운영 호출 지표 확인·429 대응 → C11/C13/C14 0018 묶음(백업 후) → C15 팀장 일정 관제 → C17 KPI → C18 총괄 AI 검수 → C16 Dot 화면.
- 실제 Gemini flash-lite(합성 격리 DB) `scripts/qa_live_direct_agent.py`: S1 A1c→당화혈색소 DPH20 4.2초, S2 3턴 맥락 유지 1.5~2.8초, S5 권한 밖 DENIED 1.5초, 규칙 엔진 답 0건. S3·S4 는 무료 분당 한도 429 → 실패 안내만(재시험 필요). 실행 경로 배지 'AI 직접 응답 · 회사 DB 조회 n회 · 초'. 근거 패널 'AI가 조회한 회사 DB'.
- resolve_customer 줄임말·부분 이름 후보(Owner 사례 '윤건호내과'형), list_devices 에 분류·제조사(‘a1c 장비’ 추론용).
- 설정: CHAT_AGENT_MODE(direct|planner), ANTHROPIC_CHAT_ENABLED/MODEL/EFFORT/USERS, ANTHROPIC_WEB_SEARCH_MAX_USES. (CLAUDE_* 이름은 개발 도구 환경변수와 충돌해 사용하지 않음)
- 시험 `tests/test_direct_agent.py` 8건(시간 상한·모델 시간 초과 시 다음 모델 추가, 전체 343 PASS; Gemini 도구 루프·일반 지식, 권한 거부, 모델 장애 폴백, Claude 비활성 숨김, Claude tool loop·web_search 정의, 줄임말 해석). 기존 planner 시험은 테스트 환경 CHAT_AGENT_MODE=planner 로 유지.

## 5. A33 원문 기준 실행 태스크 큐 (C-번호 = Claude 실행 단위, 요구 ID는 기존 WP/A33 ID 사용)
A33 원문에도 T03~T16 번호는 없다(원문은 §0~§26·PHASE 1~6). 아래 C-번호로 실행하고 각 행을 기존 요구 ID에 연결한다.
migration 이 필요한 항목은 한 번의 0018 묶음으로 모아 Owner 백업 확인 후 배포한다. migration 없는 항목은 검증 즉시 배포.

| C | PHASE/WP | 내용 | 요구 ID | migration |
|---|---|---|---|---|
| C01 | P1/WP01 | 권한 회수 후 과거 답변 재노출 차단 | R-AI31-03, A33-EVID-03 | 없음 · DONE |
| C02 | P1/WP01 | 거래처 전환 시 업무 상태 보존 | R-AI31-03, A33-CBR-08 | 없음 · DONE |
| C03 | P2/WP03 | CBR 사례 검색을 AI Planner 도구로 등록(동일 거래처→타 거래처 동일 모델→유사 증상→관련 모델, 범위 확대 표시, SQL 전체 통계 분리, 서비스 완료≠해결, 검수 상태 표시) | A33-CBR-01~07, A33-AI-03 | 없음 · DONE(MOCK/LOCAL) |
| C04 | P2/WP03 | 사례 순번·실제 report_id 영속(“두 번째 사례”), 재접속 복원 | A33-CBR-08, A33-EVID-01 | 없음 · DONE(MOCK/LOCAL) |
| C05 | P2/WP03 | 채팅 내 서비스리포트 원본 팝업(모달, 클릭마다 서버 ACL, 모바일, 닫아도 위치·입력 유지) | A33-EVID-01~03 | 없음 · DONE(LOCAL 브라우저) |
| C06 | P2/WP03 | 서비스리포트 데이터 실태 감사 스크립트(읽기 전용, 단계별 수량) | A33-AUDIT-01~02, A34-DATA-03 | 없음 · DONE(합성 DB, 운영 실행은 Owner) |
| C07 | P3/WP04 | 채팅 자동 스크롤(전송 즉시·스트리밍 추적·위로 읽는 중 정지·새 메시지 버튼) | A33-UI-01~03 | 없음 · DONE(LOCAL 브라우저) |
| C08 | P3/WP04 | 패널 가로/세로 크기 조절·저장·초기화·접기 | A33-LAYOUT-01~03 | 없음 · DONE(LOCAL 브라우저) |
| C09 | P3 | 거래처·장비 서버 검색 자동완성 컴포넌트(SR/QC/Cal 화면 재사용) | A33 §15 | 없음 · DONE(SR/QC/Cal 화면) |
| C10 | P1/WP02 | 첨부 OCR 후 동일 업무 복원·동명 거래처 선택 후 최초 분석 복귀 | A33-ATT-01~03 | 없음 · DONE(제한 모드 경로) |
| C11 | P4/WP05 | 역할 3구역 분류(ADR-A33-ROLE-STAFF-01) + TEAM_LEAD 역할 + 공용 메모리 팀장 승인 | A33-ROLE-01~05, A33-MEM-01~02 | 0018 |
| C12 | P4/WP05 | 직원 신규 거래처·장비 직접 등록(중복 검사, 기존 Master 보호) | A33-MASTER-01, A33-ROLE-04 | 확인 필요 |
| C13 | P3/WP06 | QC·Cal·Reagent 물질 제품명/Lot 분리 저장 | A33-QCLOT-01~06 | 0018 |
| C14 | 12월/A34 | 공통 활동(Activity) 스키마 확정안 → 0018 → 기술·학술·영업 자연어 보고→표→승인→저장 | A34-ACT, A34-DATA | 0018 |
| C15 | P5/WP07 | 팀장 일정 관제(직원 행 × 날짜 축) | A33-TEAM-01~05 | 없음 예상 |
| C16 | P5/WP08 | 에이전트(구 Dot 개인 비서) 화면·방문 전 자료 준비 | A33-DOT-01~05 | 없음 · 방문 전 준비 DONE(MOCK/LOCAL), 에이전트 화면 개편 DONE(LOCAL 브라우저·Mock Gemini, 실제 모델 미시험) |
| C17 | 12월/A34 | 활동 KPI SQL 집계·권한별 대시보드 | A34-KPI-01~03 | 미정 |
| C18 | P2/WP09 | 총괄 AI 독립 검수(읽기 전용, PENDING_AI 표시) | A33-REV-01~05, A34-ORCH-01 | 확인 필요 |
| BLOCKED | P1/WP10 | A31 운영 행 단위 보존 검증·API 볼륨 검증·운영 DB revision 확인 | A33-DATA-01~02 | Railway 접근 없음 — Owner |

## 6. 다음 단독 태스크 (2026-11-30 세션 종료 시점)
- 배포 이력(production=secure-consideration, 모두 SUCCESS): c60ed62(C01·C02·C07) → f0cbeb4(C03~C06) → 7fb1ea9(C08) → 1052656(C09·0018 설계안) → c4fd85c(C10). 운영 DB migration 변경 없음(0017 유지 가정 — 이 세션은 Railway DB 접근 없음).
- Owner 대기: ① 0018 설계안 확인·Railway 백업 ② 운영에서 `python -m scripts.audit_service_reports` 실행 결과(수량만) ③ 실제 팀장 계정 지정 ④ `enchanting-success` Railway 환경(생성 이후 전부 실패) 정리 여부.
- 다음(migration 없이 가능): C15 팀원별 일정 관제 화면(직원 행 × 날짜, 역할 게이트는 0018 전까지 ADMIN 한정 표시 — 팀장 권한 부여 금지), C16 개인 에이전트 방문 전 자료 준비(search_failure_cases 재사용), C09 검색형 선택을 일정 등록·업무 기록·직접 등록 화면에 확대, 직원 직접 등록 자료의 '참고' 사례 검색(A33-CBR-07).
- 0018 승인 후: C11 팀장 역할·공용 메모리 승인 → C13 물질 Lot → C14 A34 공통 활동(기술·학술·영업 자연어 보고→표→승인→저장) → C17 KPI 집계.
