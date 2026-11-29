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
