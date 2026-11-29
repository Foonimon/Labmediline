# Labmediline 개발 지침

CLAUDE.md 및 docs/handoff/03_Owner_추가요구사항_원문.md의 최신 Owner 지시(A28 포함), docs/handoff/04_구현현황_STATUS.md, docs/handoff/08_REQUIREMENTS_TRACEABILITY.md를 우선 참조한다. Claude 전용 Hook 자동 실행을 가정하지 않는다. A26 브랜치 격리/자동 배포 금지 부분은 A28 데모 단계 SUPERSEDED. 검증된 논리 단위 Commit→전체 전송 이력 보안·실제 Railway 백업/복원·증분 migration 및 호환 확인→명시 Push→Railway/실웹 검증. 미입증 배포만 차단하고 로컬 개발 지속. 운영 데이터 보호, 비용·자격 증명·실직원 활성 제한 및 기존 A21~A27 범위 유지.


A29: 원본 private dev DAG를 release/remote에 merge하지 않는다. 비식별 release parent·source checkpoint·tree·SHA 대응과 전체 전송 이력 보안 검사를 유지한다. 실제 PG18 DB/원본 volume 보호 gate 미입증 시 배포만 BLOCKED.


A30: 최초 실제 demo release 2d20d87 (API/Web SUCCESS, actual DB0016). 다음 비식별 후보는 최신 실제 remote를 parent로, private dev DAG를 merge하지 않는다. 실제 DB/volume protected backup and verification, secret/PII scan, deployment read-back and real web QA 유지. Existing external/scheduler/roles constraints remain.


A31: activated model planner precedes natural-language rule paths; model may only use typed tools, no self-approval/SQL/authority bypass. Offline restricted clearly labeled. Preserve actual source, safety, pending and scope; do not claim Mock as real inference. Remaining A31/A21~A30 obligations retained.


## A32
QC/Cal/SR direct registration after basic validation; independent review is separate and pending until actual stage-6 gate. Do not autoapprove old staging, expand team permissions, send real company data externally or allow reviewer to mutate business records. Preserve A31 common attachment/context/registry tasks and remaining A21~A31 scope. See R-DATA32-01~06, decisions and QA report. Release only after actual preservation and migration gate; local commits retained, sanitized release DAG only.

## A33 — 모든 AI 개발세션 공통 기준

- A33 요구사항 분석·원문 보존·초기 매핑은 ChatGPT 개발세션에서 수행되었다. A33을 Claude 개발로 귀속하지 않는다.
- 먼저 docs/handoff/A33_EXECUTION_CHECKPOINT.md와 docs/handoff/A33_REQUIREMENTS_MAP.md를 읽고, 보호된 로컬 A33_OWNER_DIRECTIVE.md 원문 및 최신 Owner 지시를 우선한다.
- A33은 WP01~WP10의 10개 Work Package로 관리한다. 상세 ID·상태·시험 계획을 임의 재분류하거나 축약하지 않는다.
- A31/A32 결과 및 A21~A32/F05~F12/N01~N10 잔여 의무를 보존한다. 별도 기능별 AI 에이전트를 추가하지 않는다.
- Mock/DEMO/제한 모드/실제 모델, 로컬 DB/브라우저/GitHub/Railway/Owner 검증을 구분한다. 미실행은 PASS로 보고하지 않는다.
- A31 postdeploy row-level preservation NOT_VERIFIED, API 원본 볼륨 postdeploy NOT_TESTED, Railway DB 0016 및 migration 0017 격리 QA 상태를 유지한다. 실제 안전 gate 전 Push/배포 금지, 독립 로컬 개발은 계속한다.
- A33 원문 및 실제 회사 데이터·개인정보·비밀은 GitHub에 포함하지 않는다. private 개발 DAG를 원격에 직접 Push하지 않는다.


## A33 이후 개발·배포 방식 (Owner 2026-11-29 지시 — 아래 범위만 기존 정책 SUPERSEDED)
- 로컬 PC worktree(`local/f09-stabilization-*`)·비식별 release 후보 방식은 폐기. 개발은 이 저장소 `wip/mvp-stage1-4` 에서 직접 진행하고, 검증된 논리 단위마다 Commit→일반 Push(fast-forward)→Railway 자동 배포→Owner 실사이트 QA→피드백 반영.
- 유지: force push·이력 삭제 금지, Push 전 추가 줄 민감정보 검사(실명·실거래처·비밀·내부 경로·배포 ID), 실제 회사 자료/원문 미포함, 증분 migration 만, 전체 백엔드 시험+tsc+next build 통과 후 Push, Mock/DEMO/제한 모드/실제 모델 구분 보고, 유료 API·결제·자격 증명 변경 금지.
- migration 이 포함된 Push 는 Railway 기동 시 운영 DB 에 자동 적용되므로, Owner 가 Railway Postgres 백업을 먼저 확보한 뒤에만 Push 한다.
- 시험 환경: 클라우드 세션의 격리 PostgreSQL 18(합성 seed), 운영 DB 접속 없음.
