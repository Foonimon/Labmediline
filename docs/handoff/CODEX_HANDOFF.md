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
