# CHANGELOG (짧게 — 상세는 git log·06 기획서 변경 이력)

| 날짜 | 커밋 | 변경 |
|---|---|---|
| 2026-11-27 | 8be2b77~69e4732 | MVP 1~4단계 백엔드·프론트·데이터 통합·웹검색(Mock)·Staging·CBR·QA(pytest 32·E2E 20) |
| 2026-11-27 | 60c1eac·412ee33 | graphify 코드 지도, 루트 CLAUDE.md 재개 가이드, 이전 버전 기획서 참조 정리 |
| 2026-11-27 | 9bf66c8 | 모바일 우선·대화 중심 UI(ADR-030), 타 직원 세션 접근 시 오류 표시 |
| 2026-11-27 | b00d714 | 임시 공개 검수(터널·공개 모드·로그인 실패 제한, ADR-031), web 이미지 API 주소 빌드 고정 결함 수정, pytest 33 |
| 2026-11-27 | (이번) | PHASE 1 컨텍스트 유실 검증: Owner 원문 누락 10건+A9 복원(`03` A8·A9), 요구사항 추적표 `08`, 문서 역할 매핑 |
| 2026-11-27 | 6487631~ | A9 구현: 영속 업무 큐(0004)·맥락 관리·체크포인트·인계 검증·총괄 업무 상태·하네스 버전/회귀/롤백·운영 모니터링·실제 kill -9 복구 시험·기획서 v2.3·세션 Hook. pytest 43·E2E 22 |
| 2026-11-28 | (이번) | 1~4단계 완료 판정: §15 릴리스 게이트(6/6 PASS), 필수 검색 정답셋, 조회 오류 시험, E24, 결함 수정(Excel QC·Cal 조회 누락, 검증 결과 새로고침 소실), OpenAPI·5~7단계 계획 |

### F06 — 격리 로컬 개발, 2026-11-29
- 원문/구조화/모델 입력 인계 검증, 초과/훼손 시 모델 차단 및 관리자 격리, 총괄 결과 전달 검증. F09/H01/F06 대상 30/30 PASS. 전체 검증은 PENDING.

### F05/N01 — 격리 로컬 개발, 2026-11-29
- QC 구조화 Claim/결정론적 렌더링, 출처 승인/권한 조건, 과거 수치 근거 분리, 미검증 생성문 노출 차단. 결합 대상 36/36 PASS. F05 전체는 PARTIAL.

### A21 / N10
- 조직별 증상 분류 복합 기본키 및 동의어 조직 범위, 초기화 멱등성. 0013 migration. 합성 시드의 upload-only folder None 처리.

### A21 / F06 자동 복구
- 동일 실행에서 인계 검증 실패의 안전한 1회 재구성 및 재검증. 실패 원문/권한 무결성은 자동 신뢰하지 않음.

## 2026-11-29 A21 후속
- F06 동일 세션 자동 복구, fixture 근거 투영/과한도 회귀 수정 및 정확 모델 토큰.
- N10 조직별 증상 사전 PK 0013 및 합성 seed 병목 수정.
- F05 Cal Claim/해결률·재발률 독립 SQL 검증.
- 최초 전체 100/115 → 최신 전체 backend 119/119 PASS (격리 환경). 상세 시험 변경과 미완료 범위 QA_REPORT 참조.

## A22
- Gemini/Anthropic 계약 JSON 무결성 및 wire guard, 0014 ModelSpec 로컬 예산, 원본 재조회 복구.
- 구조화 Claim 장비/외부 인용, 출처 분류와 의미 검증 상태 UI.
- N10 populated migration QA, 기존 테스트 변경 diff 보존. 전체 133 PASS.


## A23 — Gemini Planner 연동

- Native Gemini 모델 사양, 토큰계수, 생성 요청 경로 및 exact wire 검증.
- 외부 Planner의 timeout, lease fence, dispatch/progress checkpoint, 불명확 요청 재전송 금지.
- 별도 무료/합성 시험 권한 및 DEMO/모의 HTTP/실제 시험 표시. 실모델 시험 BLOCKED, 운영 기본 비활성.
- A21 범위 및 기존 완료 결과 유지; 실제 검증 이후 후속 범위 진행.


## A24/A25 복구 단위
- 모의 Gemini 검색·지도 Provider, 공통 업무/개인 에이전트 및 0015, UI 연결. 대상 25/25 및 기존 합성 데이터 보존 확인.
- 실제 검색·팀 권한·예약 운영 활성화 차단; 전체 QA 및 일정 runtime 후속.


## A25 — 일정·예약 통합
- 일정 조회/확정 변경·취소, 정확 시간과 이전 결과 해시, 공유 일정 접근 범위 및 과거 응답 검사.
- 공통 업무 및 브리핑 근거/권한, queue attempt fencing, 프로세스 재개·중복 방지 검증.
- 전체 backend 192 PASS, frontend build PASS; 실제 외부/운영 차단, 팀 권한 PROPOSED.


## A27 — 명시 일정 변경 / 방문 규칙 추천 1차
- 기존 일정 ID 보존, 직접 날짜 변경, 원본 전후 감사 및 충돌 차단.
- 0016 원문-승인 방문 규칙/일정 계획 메타데이터, A/B 검토 후보, 개인 브리핑·UI 재검토.
- backend 198 PASS, tsc/build PASS; 실제 외부/Push 차단; 신규 browser/다중 적용/거리 등 잔여.


### A27 추가
복수 CONTACT 일정의 명시 승인 원자 변경 및 최신 검증, 지역 그룹/선택적 DRIVE 검토. backend 최종 203 PASS. 실제 외부/Push/운영 차단.


## A29 — EventPlanning dashboard
선택적 신규 일정 계획 조건 원자 저장, 기존 본인 일정의 계획 조건/연결 업무 읽기, 최신 timestamp 비교 편집, 실제 task 긴급도/기한/장비 재사용. 206 backend PASS, tsc/build PASS, 5 new Chrome PASS. 실DB 백업/복원 미검증으로 배포만 차단.


## A30 — First cumulative demo release
Personal SSH approved, actual PostgreSQL18 and source-volume backup/integrity/restore/0012→0016 validated; safe release 2d20d87 FF pushed, Railway API/Web SUCCESS, live data preservation and existing authenticated read-only UI verified. No feature code changes from A29. Remaining live mutation, real external/independent QA and A21~A29 scope pending.


## A31 first slice
Activated Planner before legacy dispatch, explicit restricted labels, model-selected roster/department/calendar detail/recommend/single proposal, prior query state from persistent run, server-only confirmation and fresh validation, UI confirmation. 219 backend + 5 Chrome, tsc/build. Real external blocked, remaining A31 and prior work tracked.
