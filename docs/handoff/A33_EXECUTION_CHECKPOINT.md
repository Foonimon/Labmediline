# A33 영속 실행 체크포인트

## 기준점
- 기준일: 2026-11-29 KST
- Repository: Foonimon/Labmediline
- Worktree: C:\Users\USER\Labmediline-qa-f09
- Branch: local/f09-stabilization-20261129
- Baseline HEAD: 684b9b61a2b12b99f077bae9fee59251d697098c
- 시작 시 Worktree clean
- Remote wip/mvp-stage1-4 / Railway API·Web SHA: b9a33becb14552a2e0a398cfd66911968077842b
- Actual Railway DB revision: 0016; A32 migration 0017 isolated QA only
- A33 Owner source: (보호된 로컬 경로 — 저장소 미포함)
- A33 SHA-256: a0db64335a28dfdf81dbf33c293bda307d58b5b795a4e1d6d68c9405e351cf79; 53,988 bytes / 1,956 lines; byte-exact match verified
- Manifest: (보호된 로컬 경로 — 저장소 미포함)
- Raw source must never be committed or pushed. Only non-identifying summary/IDs may enter GitHub.

## Current work packages
- WP01: AI-first Runtime/context — R-AI31-01~08, A33-AI-01~05
- WP02: A32 attachments/direct registration — R-DATA32-01~06, A33-ATT-01~03
- WP03: service data audit/CBR/source evidence — A33-CBR-01~09, A33-EVID-01~03, A33-AUDIT-01~02
- WP04: chat scroll/layout resize — A33-UI-01~03, A33-LAYOUT-01~03
- WP05: role/team lead/Master/common memory — A33-ROLE-01~05, A33-MASTER-01, A33-MEM-01~02, A33-REVIEW-01
- WP06: QC/Cal material products/Lot — A33-QCLOT-01~06
- WP07: team schedule/work management — R-WORK-01~03, R-TEAM-01~03, R-SCHED-A27-01~07, A33-TEAM-01~05
- WP08: Dot proactive personal AI — R-PA-01~05, A33-DOT-01~05
- WP09: independent reviewer — R-DATA32-03/04, A33-REV-01~05
- WP10: residual defects/data protection/integrated QA — A33-REG-01, A33-DATA-01~02, A33-DEPLOY-01~02, A33-QA-01~02, A33-EXEC-01

## Completed in this session
1. Retrieved the uploaded a33.md raw bytes through Files materialization.
2. Preserved the original byte-exact at the protected local path.
3. Verified SHA-256 a0db64335a28dfdf81dbf33c293bda307d58b5b795a4e1d6d68c9405e351cf79 and 53,988 bytes.
4. Wrote private source manifest.
5. Verified local HEAD 684b9b6 and clean worktree.
6. Inspected v2.3, A21-A32 traceability, decisions, QA report, code and release history.
7. Identified A31 raw-source provenance gap; its summary is not to be treated as the Owner original.
8. Identified A31 postdeploy table-level diff only; row-level comparison and postdeploy API volume check remain unresolved.

## Owner-confirmed policy updates
- New customer/device Master records may be directly registered by staff after validation; existing Master correction/merge/move/delete protections remain.
- Common memory approval moves to the practical team lead; personal/common memory separation and provenance remain.
- System administrator and practical team lead are separate roles; no automatic ADMIN privilege for team lead.
- A32 direct-registration records may be searched/viewed as clearly labelled reference material; they remain excluded from confirmed statistics/confirmed technical judgments until verified.
- A28-A30 automatic commit/push/Railway policy remains; failed safety gates block only that release, not independent local development.

## Risks and blockers
1. A31 postdeploy dynamic table six-table row-level PK/fingerprint preservation is unverified; only table-level count/hash deltas are known.
2. API original storage volume postdeploy manifest/hash check incomplete.
3. A32 migration 0017 verified only on isolated DB; Railway DB remains 0016.
4. Exact A31 Owner original not recovered; A31 requirements/decision/QA tracking retained, but summary must not be represented as original.
5. Real team-lead account/TeamMember mapping cannot be guessed from synthetic data. Read-only identity match required before role assignment.
6. Actual Gemini Planner is disabled; do not activate before model/API/free-tier/terms/data-scope/cost checks.
7. No paid external API, no company data/PII to external AI, no Railway setting/account/credential/plan changes.

## Must preserve
- One integrated per-employee AI agent + one overall orchestrator. No feature-specific agents.
- All A21-A32 requirements, unresolved defects, F05-F12 and N01-N10.
- Existing originals, approval/change/delete history and data integrity.
- Reviewer is read-only for business data; cannot edit/delete/rework/assign/approve.
- No unrestricted team-lead access to private chats or personal memory.
- Existing Master correction/merge/move/delete protections.
- Separate Mock/DEMO/actual model/local DB/browser/production/Owner validation evidence.
- Do not push private development DAG. Keep non-identifying release candidate policy. No force push.

## Next actions
1. [DONE 2026-11-29] Complete A33 map and synchronize v2.3, 03 source index, 04 STATUS, 05 decisions, 08 traceability, QA_REPORT, 00 handoff, CLAUDE and AGENTS. Local documentation diff check PASS; no A33 code changed.
2. [PARTIAL 2026-11-29] WP01/WP02 source-code audit complete and Railway live service/volume metadata checked read-only. Actual production DB row-level comparison and postdeploy API-volume manifest/hash remain BLOCKED/NOT_VERIFIED.
3. [NEXT] Resolve WP01 foundation: provider-native Tool Calling, AI-generated final response, Planner persistent-context restoration, and CBR/Web tool contracts. Then connect existing CBR and status-aware A32 reference search; do not bypass the separate reference/trusted evidence boundary.
4. Independently implement/test WP04 scroll behaviour where safe.
5. Update this checkpoint after each logical unit, error, before context compaction, and handoff.
6. Commit verified local units. Push/Railway only from a sanitized release candidate after A31 preservation + actual PG18 backup/restore + 0017 compatibility + API volume gates.

## Not yet done
- A33 functional code implementation/tests: not started. Documentation-only local commit: 5da68641b4215f8c76fbfe4b48edbf4f8658eb4a. GitHub Push/Railway deployment: not done.
- A33 browser/Owner QA: not tested.
- Actual AI inference: not run.
- Actual Railway DB migration: not applied.


## 2026-11-29 progress — T0 A33 정본/인수인계 동기화

- A33 작업 주체를 ChatGPT 개발세션으로 바로잡았다. Claude 실행 프로세스는 A33 수행 근거로 사용하지 않는다.
- PROJECT_SPEC_v2.3.md, 03 Owner source index, 04 STATUS, 05 DECISIONS, 08 REQUIREMENTS_TRACEABILITY, QA_REPORT, 00 handoff, AGENTS.md 및 CLAUDE.md에 A33 비식별 요약과 상태를 반영했다.
- 00 인수인계 프롬프트의 Claude 전용 수신자/이전 작업자 가정을 AI 개발세션 공통으로 수정했다.
- A33 원문은 보호된 로컬 파일에 유지했다. 사용자 Desktop 원본과 보호 사본 SHA-256 일치: a0db64335a28dfdf81dbf33c293bda307d58b5b795a4e1d6d68c9405e351cf79.
- Git diff --check: PASS. 문서 외 기능 코드 변경 없음. A33 코드 구현/시험/Push/배포는 여전히 시작되지 않았다.
- 다음 작업: WP01/WP02 잔여 구현과 서비스 데이터 read-only 감사, A31 postdeploy row-level preservation 및 API volume gate 해결 가능성 조사.

## 2026-11-29 progress — WP01/WP02 source audit

- WP01/WP02 source-code audit: completed read-only. No application code changed and no tests were run in this audit unit.
- WP01 blockers: Planner defaults disabled/RESTRICTED_LEGACY; provider-native Tool Calling absent (Gemini plan contract sends tools=[]); READ final response is deterministic server render; cross-session restore is only in legacy route and requires same customer; Planner registry has 17 tools but no CBR/Web/general record write/memory approval; CBR is rule/SQL based without vector/semantic retrieval; web search is separate legacy route with MOCK default and live Gemini grounding blocked.
- WP02 blockers: reviewer WorkJob is queued but excluded from jobs.claim; independent_review_enabled=false; trusted() excludes every RecordRegistration from search/statistics/CBR/personal evidence; no separate reference-only path; DirectSourcePanel has no original preview; raw original endpoint is ADMIN-only and employee page access is limited to ServiceReport-linked documents; attachment evidence is capped (5 attachments, 5 candidates/document, 30 measurement rows) and lacks raw field/page evidence; PNG/PDF-to-direct-registration E2E is not established.
- Policy conflict found: TestAIProvider conversational system prompt still tells employees that admin approval is required for DB registration, contradicting A32 direct-registration policy. attachments.py header comment is stale.
- Railway read-only metadata: (Railway 프로젝트) production API/Web deployments both SUCCESS at b9a33becb14552a2e0a398cfd66911968077842b. API volume live 500MB at /data/storage; Postgres volume live 500MB. STORAGE_DIR variable name exists but value was not read; actual path mapping and postdeploy volume hash remain unverified.
- A31 data integrity: six dynamic tables had postdeploy row-count deltas; row-level old-record preservation not verified. API volume postdeploy manifest/hash was not reached. Actual DB revision 0016; 0017 only isolated QA.
- No production DB rows, API secrets or variable values were accessed. No production data was changed. Push/deploy not performed.
- Next: WP01-A provider-native Tool Calling + AI final response + Planner context contract, then CBR/Web integration and status-aware reference path. Preserve separate trusted/REFERENCE evidence classes. WP02 source viewer, OCR→direct registration E2E and independent reviewer remain separate work units.

## A33-T01 — 실행 중 체크포인트 (WP01)
- Owner 범위: Native Tool Calling만, A33 §3 / R-AI31-02 / A33-AI-01/03/04/05. 실제 Gemini/유료 호출, 운영 DB, Push, Railway, UI/CBR/첨부/최종 응답 고도화 및 후속 WP 금지.
- 시작 HEAD bd5c6c0be9041a50361c460bf2a0d2c1e93d0a4d clean; 보호 A33 원문 SHA256 재일치.
- 코드: Gemini native declaration/response/transcript, 별도 protocol/기본 off mock gate, 기존 typed executor/F06/lease/승인/재실행 차단 재사용. Native 17개 기존 도구만; JSON planner 호환.
- 변경 8개 Python 파일, 기존 테스트는 격리 full12 allowlist 추가 외 기대값 변경 없음. git diff --check PASS, 지정 민감정보 패턴 검사 0.
- 첫 targeted 35 PASS/6 FAIL (self checkpoint hash 변동으로 정상 후속 native 호출 차단); 원본 요청 유지 및 자기 job checkpoint digest만 동적 비교에서 제외, 실제 progress digest 검증 강화. 신규 24 PASS 후 추가 보호 검증, 최종 targeted 49/49 PASS (신규32+기존17, 23.38s). fresh full12 전체 시험 진행 중, 완료 전 정상 구현 커밋/완료 판정 금지.
- 다음: 전체 시험 결과 수집, Worker 안전 종료, diff/정본 갱신 후 검증된 local commit. T01 종료, 후속 태스크 자동 진행 금지.
- 실제 모델/운영/배포 미실행. 기존 WP01~WP10 및 A21~A32 잔여와 보존 gate 유지.


## A33-T01 — WP01 Provider-native Tool Calling (2026-11-29)
구현 커밋: 92f54e27b0155dbf205b1da7b4b50682f1a72160; parent bd5c6c0be9041a50361c460bf2a0d2c1e93d0a4d. 기존 R-AI31-02/A33-AI-01/03/04/05에 연결된 실행 세부 태스크이며 새 기능 요구사항을 중복 생성하지 않는다. T01 로컬 구현·검증 COMPLETE, WP01 전체 및 실제 모델은 미완료.
- 기존 17개 서버 Registry 스키마를 정확한 Gemini functionDeclarations/parametersJsonSchema로 변환. 명시적 allowlist, AUTO functionCallingConfig. JSON_PLANNER 호환 경로 유지; GEMINI_NATIVE 별도 protocol, llm_planner_native_enabled 기본 false. Native 실제 호출은 NATIVE_LIVE_BLOCKED (MockTransport만).
- native functionCall 검증 및 기존 executor 연결, 동일 모델 응답 Part 순서/원본 thoughtSignature/선택적 provider ID 유지, 실제 SQL 결과를 functionResponse에 ref와 함께 반환. ID 없는 경우 round/part index/local ToolCall ref 연계. 복수 호출 최대2/round 순차 실행, 기존 최대4 rounds/6 calls/40s trial 상한 유지. DONE/CLARIFY는 기존 서버 계약; native 모드에서 CALL JSON 금지. 최종 READ prose 변경 없음.
- 기존 WorkJob/ToolCall/AgentRun 재사용. 로컬 checkpoint에 실제 모델 응답(이번 시험은 합성), 실행/오류/미실행/폐기 상태, 원본 call/result/ref, progress digest/receipt 기록. 권한 회수 시 user-facing 결과/결정/호출 audit 제거. 재시도 불확실성은 기존 marker/lease/quarantine, checkpoint 자체 지문 변조 검증 강화.
- F06 원본 첫 요청 및 전송된 native transcript 전체 보존, 기존 context.prepare와 exact countTokens/generateContent wire 검증 유지. 동일 실행 자신의 checkpoint digest 변화만 비교 예외(저장 digest는 별도 검증); 다른 현재 맥락 변화는 fail closed. 도구 실패/권한 거부/모호함은 기존 fail closed/NEEDS_INPUT 경로로 종료하고 후속 모델 호출 없음.
- PostgreSQL schema/API/UI/Registry 업무 종류 변경 없음. 승인되지 않은 쓰기/SQL/권한 확대 없음. 신규32/32 + 기존 Gemini17/17 = targeted49/49 PASS(23.38s); 전체 256/256 PASS(103.90s, exit0, dependency deprecation warning1). fresh isolated full12 PostgreSQL 0017/합성 fixtures/Worker. 실제 외부 모델/브라우저/운영 DB/Push/Railway 미실행. 기존 224개 기대값 변경 없음; test_h01_s014 격리 DB allowlist만 추가. QA Worker 종료, DB 보존.
- 실제 provider contract 및 한국어 의도/추론 성능 NOT_TESTED/BLOCKED; 장문 압축된 업무 맥락 복구 일반화, AI 최종 응답, CBR/Web/첨부 업무 전환, UI 및 나머지 WP는 기존 잔여. 신규 tool 등록 시 explicit native allowlist/contract 재검증 필요. 배포 안전 gate 유지. T01에서 후속 태스크 진행 금지.
### T01 종료 체크포인트
현재 패키지 WP01, 실행 태스크 A33-T01 완료(로컬 검증). 위 코드 커밋이 구현 기준점이며 이 체크포인트를 포함한 후속 문서 커밋 HEAD는 git rev-parse HEAD로 확인한다. 원문 SHA 일치 유지. 실제 기능 코드/시험 변경 8개 파일: backend/app/config.py, providers/base.py, providers/gemini_native.py, providers/gemini_plan.py, harness/llm_planner.py, harness/runtime.py, tests/test_a33_t01_native.py, tests/test_h01_s014.py. 다음 실행은 Owner의 별도 지시를 받은 후 시작; 이미 승인된 A33 전체 범위는 유지하되 이 세션에서 T02/WP02~10으로 넘어가지 않는다. 기존 운영 데이터 보존 미검증 및 0017 실제 migration gate BLOCKED 유지.


## A33-T02 — WP01 AI 도구 결과 분석 및 근거 기반 최종 응답 (2026-11-29)
- 실행 주체: Claude Code 클라우드 세션(Owner 2026-11-29 지시로 재지정). 기존 체크포인트의 'ChatGPT 개발세션' 기록과 다르므로 이 단위 결과는 재검증 가능하도록 명령·수치를 남긴다.
- 입력: Owner PC `git archive HEAD`(01a1d01, docs/screenshots 제외, CRLF→LF 정규화) + 미커밋 T02 패치(UTF-8). 복원 후 패치 대상 blob 해시(claims c25c9ad→84b6054, final_response 9f9dd32, runtime e40ec94 등) 일치 확인.
- 환경: 격리 PostgreSQL 18(127.0.0.1:55439/labmediline_qa_f09, migration 0001~0017, 합성 seed), MODEL_PROVIDER=fixture, 실제 Gemini/운영 DB/Push/Railway 미실행. SECRET_KEY 는 시험 세션 환경변수로만 주입(코드·문서 미기록).
- 기준선 재현: T01 기준 전체 256/256 PASS(188.92s) — Owner PC 결과와 일치.
- 수정 1(결함): `llm_planner.Decision.final_response` 필드명이 모듈 `final_response` 를 클래스 범위에서 가려 import 시 AttributeError → 시험 수집 단계에서 Planner 관련 3개 시험 모듈 전체 실패. `FinalResponse` 직접 import 로 수정.
- 수정 2(설계 충돌): 실행 규칙상 실행된 결과는 모두 answer_refs 에 포함해야 하는데(숨김 금지), 검증기는 '서비스리포트만' 요청에서 answer_refs 에 식별 조회가 있으면 차단 → 거래처/장비 식별 후 항상 대체 응답. 인용 제한을 claim evidence_ref 단위로 이동(FINAL_RESPONSE_CLAIM_SOURCE_SCOPE_VIOLATION).
- 보완 3(출처 범위): 등록 도구 17개 전체에 출처 분류표 TOOL_SOURCE_CLASS. COMPANY_DB_ONLY 는 회사 DB 도구만 실행·인용(첨부 OCR 제외, 일정 제안은 실행만), SERVICE_REPORTS_ONLY 는 서비스리포트 인용 + 거래처·장비 식별 실행만. 분류되지 않은 신규 도구는 제한 범위에서 자동 차단(fail closed) — 신규 도구 등록 시 분류표 갱신 필수(T02-20 이 강제).
- 보완 4(비교 분석): COMPARISON 은 서로 다른 레코드여야 함(COMPARISON_SAME_RECORD). '다른 거래처/거래처 간' 서술은 실제 소유 거래처가 2곳 이상, '같은 거래처' 서술은 1곳일 때만 통과.
- 보완 5(A33-AI-05): 최종 응답 누락·검증 실패 시 결정론 응답 앞에 '[제한 모드 · AI 최종 응답 미검증(사유)]' 표시. ai_final_response_success=false 기록 유지.
- 시험: 신규 tests/test_a33_t02_final_response.py T02-01~20(21 실행) 21/21 PASS(31.00s). 전체 백엔드 277/277 PASS(223.11s, 기존 256 기대값 변경 없음, deprecation warning 1). git diff --check PASS, 지정 민감정보 패턴 0.
- 한계: 의미 검증은 구조화 필드·라벨·값·숫자/코드 결속 검사이며 임의 자연어 함의 증명이 아님. 실제 모델이 이 계약(claims/segments)을 얼마나 지키는지 = 대체 응답 비율은 실제 모델 시험 전까지 NOT_TESTED(모의 스크립트로는 측정 불가). 실제 Gemini 무료 등급 사용은 데이터 약관 결정 전 BLOCKED 유지.
- 커밋(세션 로컬): 7aeb492(결함 수정), 3214778(T02 보완·시험), 문서 커밋. Owner PC 반영은 format-patch 로 전달. Push/Railway 없음.
- 다음: Owner 확인 후 WP01 잔여(영속 업무 맥락 일반화, CBR/Web 도구 계약). T02 에서 후속 태스크 자동 진행 안 함.
