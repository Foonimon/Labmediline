# Codex 인수인계 (2026-11-29, 이전 작업자: Claude Code 클라우드 세션)

이 문서는 저장소 안의 인수인계 요약이다. 정본 우선순위·상세는 CLAUDE.md/AGENTS.md → docs/handoff/04_구현현황_STATUS.md → 08_REQUIREMENTS_TRACEABILITY.md → A33_REQUIREMENTS_MAP.md → A33_EXECUTION_CHECKPOINT.md → 05_DECISIONS.md 순으로 읽는다.

## 개발·배포 방식 (ADR-A33-DEPLOY, Owner 확정)
- 브랜치 `wip/mvp-stage1-4` 에서 직접 개발 → 시험 통과 → 일반 Push(fast-forward, force 금지) → Railway 자동 배포 → Owner 실사이트 QA → 피드백 반영.
- 예전 로컬 PC worktree(`local/f09-stabilization-*`)·비식별 release 후보 방식은 폐기.
- Push 전: 추가된 줄 민감정보 검사(실직원·실거래처명, 키, 내부 경로, Railway 배포 ID), 전체 백엔드 pytest·tsc·next build 통과.
- migration 이 포함된 Push 는 Owner 사전 확인(Railway 무료 등급은 백업 생성 불가, 운영 DB 외부 접속 꺼짐).

## 현재 운영 상태
- 운영 DB revision 0017 적용 예정/적용(A32). 0017 은 추가형.
- Railway api 변수: LLM_PLANNER_GEMINI_ENABLED=true, LLM_PLANNER_LIVE_ENABLED=true (Owner 설정 완료) → 외부 AI 시험 허용 계정의 'Google Gemini' 채팅은 실제 Gemini AI-first(JSON 계획 방식)로 동작. 실패 시 '[제한 모드 · AI-first 실행 실패(사유)]' 표시 후 기존 대화로 응답. Native(T01) 실호출은 코드에서 차단.
- 운영 데이터를 무료 Gemini 로 보내는 위험은 Owner 가 수용(ADR-A33-LIVE-01). 유료 API·결제 변경은 여전히 금지.

## 최근 완료
- A33-T01 Native Tool Calling(모의 시험), A33-T02 근거 기반 AI 최종 응답(claims/segments 검증, 출처 범위 분류표, 제한 모드 표시).
- 운영 AI-first 실행 경로(Owner 승인 근거 OWNER_DEPLOY_APPROVAL).
- AI 쓰기 도구 2종: draft_master_change, propose_record_registration (초안/제안만, 사람 확인 후 반영).

## 다음 작업 후보 (Owner 우선순위 확인 후)
1. Owner 실사이트 QA 피드백 처리(제한 모드 사유별 개선).
2. 거래처 특이사항('기억해')·신규 거래처 직접 등록 도구, 대화 내용만으로 QC·Cal·서비스리포트 후보 만들기(첨부 없이).
3. WP01 영속 업무 맥락 일반화, WP03 서비스리포트 CBR·원본 근거 팝업, WP04 채팅 스크롤/레이아웃, WP05 팀장 역할·공용 메모리 승인, WP06 QC·Cal Lot, WP07 팀장 일정 관제, WP08 Dot 개인 비서, WP09 총괄 AI 검수, WP10 회귀·데이터 보호.
4. OWNER-INTENT-A33-ORCH-01(총괄 AI 를 통한 Owner DB 수정 요청) — 미구현, 구현 시 05_DECISIONS 조건 준수.


## 2026-11-29 22시 실측(실제 Gemini, 합성 DB — Claude 세션) — Codex 최우선 과제
- 운영 첫 QA 실패 원인: gemini-3.8-flash 503(혼잡)·429(무료 할당량 초과) → AI-first 실패 후 규칙 엔진이 '표시 없이' 답함. 수정: 모든 대체 경로에 '[제한 모드 · AI-first 실행 실패(사유)]' + 화면 배지, 503/429 시 3.6-flash → 3.5-flash-lite 자동 전환(LLM_PLANNER_LIVE_FALLBACK), 운영 경로 thinkingLevel=low, HTTP 읽기 대기 10초 고정 해제, 계획 시간 55초, 서버 형식 보정(참조 누락·CALL 여분 필드, format_normalized 기록), 빈 결과의 결과 필드 인용 허용.
- 남은 핵심 문제(실측): gemini-3.6-flash(low)도 계획 1회 왕복 10~50초 → 2~3회 왕복 시 TIME_BUDGET 초과가 잦음. 3.5-flash-lite 는 1~3초로 빠르나 계획 형식 오류가 잦음(보정으로 일부 해결).
  권장 순서: ① planner_contract 축소(도구 스키마·calendar_state·current_state 중복 제거, 매 라운드 GET models·countTokens 캐시) ② 라운드 수 줄이기(첫 라운드에 필요한 조회를 2개까지 한 번에) ③ 작업 lease(60초) 연장 또는 계획 중 lease 갱신 후 LIVE_SECONDS 상향 ④ 그래도 느리면 운영 기본 모델을 3.5-flash-lite 로 두고 형식 보정 강화.
- 재현 방법: 격리 DB + JOB_LOOP_IN_API=true + LLM_PLANNER_GEMINI_ENABLED/LIVE_ENABLED=true + TEST_AI_ENABLED=true + TEST_AI_USERS=staff.a@demo.local + TEST_AI_GEMINI_API_KEY(키는 Owner 제공, 커밋 금지)로 /api/v1/agent/runs 에 provider=test_gemini 요청. 샌드박스에 HTTPS 프록시가 있으면 gemini_plan 클라이언트(trust_env=False)가 연결 못 함(PLAN_NETWORK_REMOTE_UNKNOWN) — 시험 스크립트에서만 trust_env/CA 패치.
- 로그인 안내 팝업(components/LoginNotice.tsx): 이미지 파일 frontend/public/demo-status.png 가 아직 없음(Owner 가 이미지 제공 예정). 파일이 없으면 팝업이 뜨지 않음.


## ★ 최우선 설계 과제 — 하네스 결합형 실행 구조 (Owner 2026-11-29 22:40 지시 요지)
Owner 원문 요지: "규칙 엔진은 다 AI 에이전트를 만들기 위한 하네스인데 규칙 엔진과 AI 가 따로 논다. Sonnet 이 규칙 엔진에 근거해서 움직이듯 Gemini 도 규칙 엔진에 근거해서 응답해야 한다. 지금은 서로 분리되어 있다. Gemini 응답이 너무 느리다."

문제(현재): 'AI-first 계획 루프(매 왕복 대형 계약 재전송, 2~3 왕복, 무료 Gemini 10~50초/회)' 또는 '실패 시 규칙 엔진 단독 응답'의 양자택일. 일정 처리기(schedule_runtime.handle)·특이사항·정정 등은 Gemini 를 거치지 않고 규칙 엔진이 최종 답을 낸다.

목표 구조:
1. 하네스 선처리(결정적·빠름): 권한, 거래처/장비/직원 식별(identify·planner), 날짜·기간·범위 해석(schedule_runtime 파서), 직전 대화 맥락(calendar_state·task·entities) 복원, 질문 유형별 필수 조회 실행(기존 tools 함수). 결과를 'harness_context'(식별 결과·조회 결과 ref·모호점·해석 근거)로 구성. 최종 답은 만들지 않는다.
2. AI 판단·응답 1회: Gemini 에 harness_context + 대화 + 짧은 도구 목록을 보내 판단·답 작성. 하네스 해석이 틀렸거나 부족할 때만 추가 도구 요청(최대 1 라운드). 응답은 T02 final_response 계약(또는 대화형 + verifier).
3. 하네스 후처리: final_response 검증(T02), 쓰기는 draft_master_change/propose_schedule/propose_record_registration 카드, 감사 기록. 검증 실패 시 하네스 조회 결과를 [제한 모드]로 표시.
- 규칙 엔진은 '해석 초안·근거·안전장치'이며 최종 판단자가 아니다(A33 §3 AI-first 와 정합: AI 가 하네스 결과를 보고 판단·수정).
- 인사·일반 질문은 하네스 조회 없이 Gemini 1회(현 GENERAL 경로) — 계획 루프에 넣지 말 것(캡처: 'gemini 대답해봐'가 REQUIRED_READ_NOT_COMPLETED 로 실패).
- 성능 목표: 일반 업무 질문 1 Gemini 호출, 3.6-flash 약 10초 / 3.5-flash-lite 2~3초. 매 라운드 GET models·countTokens 반복 제거(캐시), 계약에서 미사용 도구 스키마 제외.
- 재사용: llm_planner.run_loop(rule_plan·initial 인자가 이미 존재 — A31 에서 의도적으로 비워 둔 것을 하네스 결과로 채우는 방향), test_ai 대화 경로, schedule_runtime 파서(최종 응답 생성부만 분리), final_response 검증기.
- 완료 기준: 캡처 시나리오(다음주 전체 직원 일정 → '삼성탑내과와 신우내과는 누구 스케줄?' 같은 후속)에서 Gemini 가 직전 결과를 근거로 담당자를 답하고, 실행 경로 배지가 'Gemini(하네스 근거)'로 표시되며, 평균 응답 15초 이내(3.6-flash).
- 임시 운영: 느리면 Owner 가 LLM_PLANNER_LIVE_ENABLED=false 로 기존 Gemini 대화 경로(빠름) 사용 가능 — 단 일정 처리기는 여전히 Gemini 미경유.


### ★ 추가(Owner 2026-11-29 22:50): 일정 조회·등록도 Gemini 가 규칙을 파악해 직접 수행
Owner 원문 요지: "일정 조회 등록들도 gemini 가 자체적으로 규칙엔진의 룰을 파악해서 직접 해야 하는데."
- schedule_runtime.handle 이 자연어를 해석해 최종 답을 내는 경로를 AI 경로에서 제거한다. 날짜·기간·범위·부서·담당자 해석은 Gemini 가 하고 get_schedule / 일정 등록 도구를 직접 호출한다.
- 규칙(주 시작=월요일·KST, '다음주'=다음 월~일, VISIT 는 당일·거래처 필수, 유형 VISIT/CONTACT/ETC, 담당자는 team_members ID, 본인/팀/부서 범위, 권한 밖 일정 비노출)은 도구 설명·planner 계약의 짧은 규칙 요약으로 Gemini 에 제공한다. 기존 파서는 '해석 힌트'로만 제공 가능(최종 판단은 Gemini).
- 하네스는 도구 실행 시 검증만 하고 위반 사유를 Gemini 에 반환 → Gemini 가 재질문/수정(최대 1 라운드).
- 등록 정책(PROPOSED, Owner 확인 대기): 본인 신규 일정은 Gemini 가 바로 저장(확인 단계 없음, 답변에 등록 결과·되돌리기 제공 — 과거 Owner 지시 '일정 잡아달라면 대시보드에 바로 공유'와 일치). 타인 일정 변경·취소·일괄 변경은 기존 확인 절차 유지(A33 §18.2).
- 완료 기준: '다음주 전체 직원 일정 알려줘' → '그 두 일정은 누구 담당이야?' → '다음주 수요일 ○○병원 방문 잡아줘(담당 ○○)' 3문장을 Gemini 가 직전 맥락을 유지하며 처리하고, 배지가 'Gemini(하네스 근거)'.


### ★ 추가(Owner 2026-11-29 23시): 타인 일정 변경 허용 + 변경 대상자 개인 에이전트 알림
Owner 원문 요지: "다른 사람 일정을 gemini 가 바꾸게 되면 그 변동된 사람은 개인 에이전트로부터 알람을 받게끔 설계할 거야."
- 결정(대체 범위): A33 §18.2 의 '타인 일정 재배치·배정은 사전 승인' 중 일정 등록·변경·취소에 한해, Gemini 가 요청자 지시로 바로 실행하고 사후 알림으로 대체. 권한(같은 조직·조회 가능 범위)·충돌·유효성 검증은 하네스가 유지. 외부 연락·업무 데이터(장비·QC 등) 변경은 기존 정책 유지.
- 필수 동반 기능:
  1. 알림: 변경된 일정의 담당자(요청자 본인 제외)에게 개인 에이전트 알림 생성 — 누가(요청자), 무엇을(이전→이후 날짜·시간·담당·거래처), 언제, 원래 요청 문장, '되돌리기 요청'·'확인' 버튼. 기존 개인 에이전트 알림/브리핑 구조(R-PA, A33-DOT) 재사용, 중복 알림 방지(event_id+변경 버전 키).
  2. 이력·되돌리기: 변경 전 값 보존(감사 기록 + 일정 변경 이력), 요청자·담당자·팀장이 되돌리기 가능.
  3. 표시: 대시보드·팀장 관제에 '타인이 변경함' 표시(변경자·시각).
  4. 안전장치: 한 요청에서 여러 사람 일정을 바꾸는 일괄 변경은 변경 목록 미리보기 후 1회 확인(오해석 대량 변경 방지 — PROPOSED, Owner 확인 시 제거 가능). 완료 일정(DONE)·휴가(LEAVE)는 변경 전 확인.
- 완료 기준: 직원 A 가 'B 의 내일 방문을 모레로 옮겨줘' → Gemini 가 바로 변경 → B 의 개인 에이전트에 알림(이전/이후 값·요청자·되돌리기) → 대시보드에 변경자 표시 → B 가 되돌리기 시 원복.


### ★ 완료 기준 시나리오 2 — 장비 모델 맥락 유지(Owner 실사이트 실패 사례, 2026-11-29 22:50)
Owner 평가: "이렇게 컨텍스트가 안 이어져서 어떻게 판매해." (기존 Gemini 대화 경로, AI-first 미실행)
실패 대화(같은 세션):
1) 'hitachi 7180에 대해서 웹 검색 후 나한테 보고해' → 웹 검색 MOCK, 일반 지식 답변(실제 검색 아님 표시 필요).
2) '우리 거래처 병원엔 몇 개나 있어?' → 7180 맥락 유실, 전체 장비 집계(429곳/1,756대)로 오답.
3) '아니 맥락상 7180 얘기를 하고 있잖아' → 조회 없음, '확인되지 않아요' + 검증기가 7180 을 '근거 없는 수치'로 차단.
4) '장비 모델명이 7180이야 db에서 찾아서 갯수 대답하라고' → 동일 실패.
원인: ① 기존 경로는 문장별 정규식이 조회를 결정(‘갯수’ 미인식, 직전 모델 미승계) — Gemini 는 받은 근거만 다듬음 ② verifier 가 사용자 발화·DB 모델명 속 숫자(7180)를 수치 주장으로 차단(A33 §4.4 '7180 측정값 오인 금지' 미해결) ③ 장비 model 칸이 원본 표기('생화학분석기, 7180(E+ID' 등)라 모델 키 정규화·별칭 필요 ④ 웹 검색 provider=mock.
완료 기준: 같은 4문장에서 2)부터 Gemini 가 직전 모델(7180)을 이어받아 search_devices_org(또는 신규 count 도구)로 실제 보유 거래처 수·대수를 SQL 근거로 답하고, 3)·4) 같은 재질문 없이 해결. 7180 이 모델명으로 쓰인 문장은 차단되지 않음. 모델 매칭은 '7180' 과 '7180(E+ID' 등은 같은 모델로, '71800' 등 부분 일치는 다른 모델로 구분(A33-CBR-02). 웹 검색은 실제 연결 전까지 'MOCK — 실제 웹 검색 아님'을 답변 본문 첫 줄에 명시.

## 2026-11-30 하네스 근거 채팅·일정 변경 인수인계

- 운영에서 허용된 Gemini JSON 경로에 장비 모델과 일정 맥락을 연결했다. 장비 수량 질문은 직전 모델을 이어받아 조회하고, 일정 후속 질문은 직전 조회의 기간·범위를 현재 권한으로 다시 확인한다. 조회 근거를 검증한 답변에 `Gemini(하네스 근거)`를 표시한다.
- 전체 장비 집계는 표시 가능한 행 수와 별도로 계산한다. 조회 시 `7180`과 원본의 `7180(E+ID` 표기를 함께 처리하고 `71800`은 별도로 취급한다. 장비 정본 정규화 및 별칭 추가는 Owner 승인 과제로 남는다. 모의 웹 검색은 답변 첫 줄에 구분한다.
- Gemini 일정 도구는 등록·변경·취소를 요청 문장, 현재 권한과 충돌 조건에 대조한다. 여러 담당자의 일괄 변경과 보호 일정은 미리보기를 확인한 뒤 적용한다. 영향받은 직원의 개인 에이전트에 전후 기록과 원복 버튼을 제공한다. 요청자도 채팅 영수증에서 되돌릴 수 있다.
- Owner 실사이트 QA는 위 두 시나리오를 각각 같은 대화에서 실행한다. 일정 변경 후 담당자 계정에서 알림과 원복을 확인한다. 실제 Gemini 응답 시간·Railway 기동 상태는 Owner 검수에서 확인해야 한다.
- 합성 PostgreSQL 18에서 최종 백엔드 309개 시험, 프런트엔드 타입 검사와 빌드가 통과했다. 팀장 전용 화면과 팀장 원복 권한은 역할 정책 결정 후 이어간다.
