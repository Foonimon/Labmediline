# 요구사항 추적표 (REQUIREMENTS_TRACEABILITY) — PHASE 1 결과

> 작성: 2026-11-27, 브랜치 `wip/mvp-stage1-4` @ `b00d714` (작업 전 상태). 갱신 시 이 파일만 고친다(중복 문서 금지).
> 상태 정의(A9 원문): CONFIRMED 원문 확인 · MISSING 누락 · DISTORTED 왜곡 · CONFLICT 결정 충돌 · IMPLEMENTED 구현 확인 · VERIFIED 테스트 통과 · PENDING 미완료 · UNKNOWN 근거 부족 · PROPOSED Owner 미승인.
> 한 행에 여러 상태가 해당되면 `/` 로 병기한다(예: CONFIRMED/VERIFIED = 원문 확인 + 테스트 통과).

## 0. 검증 방법과 근거 (무엇을 실제로 대조했는가)
| 대조 대상 | 방법 | 결과 |
|---|---|---|
| Owner 메시지 원문 22건 | 이 세션 transcript(`~/.claude/projects/...jsonl`, 14MB, **접근 가능**)에서 사용자·대기열 메시지를 기계 추출 → `03` 과 공백·기호 정규화 후 문자열 대조 | A0~A7: 내용 일치(A1·A2·A3·A4·A6 100%, A5 96.6% — 목록 서식만 압축). **#12~#22(인수인계 이후 지시 10건 + 이번 지시) 가 `03` 에 없었음 → MISSING → A8·A9 로 원문 그대로 복원** |
| 기획서 v2.2 docx ↔ `01` md | docx XML 텍스트 추출 후 정규화 대조 | 91% 문자 일치. 차이 34곳은 표 셀 구분자(`/`·`→`)·줄바꿈 변환 — 문구 누락 아님. 정본은 docx |
| 실행 프롬프트 ↔ `02` | 바이트 비교(`cmp`) | **완전 동일** |
| 압축 요약(이번 세션 컨텍스트) ↔ 원문 | 요약 항목별 원문 존재 확인 | 왜곡 발견 없음. 단 요약은 A8 해석만 담고 원문은 담지 않음 → A8 복원으로 해소 |
| 실제 코드·DB | alembic `0003 (head)`, 테이블 55+1, `pytest 33/33`(2026-11-27 재실행), E2E 20/20(직전 커밋 기준) | 아래 표 |
| 접근 불가 | 이 세션 이전의 다른 대화, 클라이언트 측 대화 | **확인 불가(UNKNOWN)** — 추측 복원하지 않음 |

## 1. 현재 상태 스냅샷 (작업 전)
- 경로 `/home/user/labmediline` · 브랜치 `wip/mvp-stage1-4` · 최근 커밋 `b00d714`(임시 공개 검수) ← `412ee33` ← `9bf66c8`(모바일 UI) ← `60c1eac` ← `69e4732`(QA 완료)
- 미커밋 변경: 없음(작업 시작 시). stash 없음
- DB: migration `0001~0003`, head `0003`, 테이블 55. 데이터는 합성(seed). 문서 상태 FAILED 1 · NEEDS_REVIEW 16 · APPROVED 8 · NEEDS_INPUT 1
- **이번 세션 중 작업 컨테이너가 재시작됨**(uptime 3분 확인) — Docker·API·worker·dev 서버가 모두 내려갔고 볼륨 데이터는 보존. 진행 중이던 에이전트 실행이 있었다면 SYS-INTERRUPTED 로 FAILED 처리됐을 것(ADR-005 한계의 실증)
- 작업 목록: 1~8 완료 표시(작업 도구). 남은 일은 `04` §5 와 이 표의 PENDING
- Owner 승인 대기: ADR-030(UI 방향, 클라이언트 확인), 모든 PROPOSED 운영 기준(ADR-003/004/015/016/022/023/025), NEEDS_MORE 상태 고정 여부

## 2. 추적표
| ID | 요구사항 (요약, 원문은 출처) | 승인 | 출처 | 구현 파일·DB·API | 구현 | 테스트 | 유실 여부 | 충돌·누락 / 조치 |
|---|---|---|---|---|---|---|---|---|
| R-ARCH-01 | 단일 Claude API Key(운영 Opus 5.5), MVP 는 모의 어댑터 | 확정 | A0, v2.2 §공용 AI, A3-2 | `providers/`(Fixture·Manual·Anthropic 차단), `config.anthropic_model=claude-opus-5-5` | IMPLEMENTED(인터페이스) | VERIFIED(DEMO 표시 E05) | 없음 | 실제 모델 ID·기능 확인은 5단계 착수 시(A9 2.1) — PENDING |
| R-ARCH-02 | 직원별 로그인·에이전트 1개·세션 N개·권한/개인 메모리 격리 | 확정 | v2.2, A5-1 | `users`·`agents`·`chat_sessions`·`agent_memories`·`user_customer_scopes`, `/api/auth/*`, `/api/sessions` | IMPLEMENTED | VERIFIED(E11·E12, pytest 격리·범위) | 없음 | — |
| R-ARCH-03 | 총괄 오케스트레이터 1개, 개별/총괄 하네스 분리, 공통 Gateway | 확정 | v2.2 §구성, A5-8, A9 3.5 | `harness/orchestrator.py`(규칙·SQL, 도구 10), `orchestrator_requests`(+steps_done·next_step·checkpoint·delivery_status), `context_checkpoints(ORCH_TASK)` | IMPLEMENTED(규칙 엔진, 업무 단위 상태 영속) | VERIFIED(pytest 동시 요청 격리·전달) | 없음 | 자연어 총괄은 6단계 |
| R-ARCH-04 | 기능별 중앙 에이전트 추가 금지 | 확정 | A5-1, A9 2.1 | 구조 유지 | IMPLEMENTED | 코드 확인 | 없음 | — |
| R-DATA-01 | 데이터 통합 메뉴, Excel/PDF 6유형 일괄 업로드, 매핑·미리보기·수정·승인 | 확정 | A1 | `integration.py`·`datatypes.py`·`ingest/tabular.py`, `/api/integration/*`, 화면 `/integration` | IMPLEMENTED | VERIFIED(E13~E16, seed) | 없음 | — |
| R-DATA-02 | Master 우선 순서, 고유 ID, 모델 표준화, 이전·교체 이력, 동명 자동 병합 금지 | 확정 | A2 | `customers`·`devices`·`device_events`·`customer_aliases`, `identify.py` | IMPLEMENTED | VERIFIED(pytest master_first·same_name) | 없음 | — |
| R-DATA-03 | 원본·OCR·시트/행·페이지·검증 상태 보존·추적 | 확정 | A1-6, A2-5 | `documents`·`pages`·`source_rows`·`extracted_fields`, SourceViewer | IMPLEMENTED | VERIFIED(E15, 백업 roundtrip) | 없음 | — |
| R-DATA-04 | 거래처 Master 는 고객사 등록 자료만(자동 생성 금지) | 확정 | A7 | ADR-018, `identify.py` | IMPLEMENTED | VERIFIED(미연결 보존 pytest) | 없음 | — |
| R-DATA-05 | 정식 배포 시 Supabase Storage·관리형 PG 이전 가능한 저장소 인터페이스 | 확정 | A1-11 | `ingest/storage.py`, `STORAGE_BACKEND` | IMPLEMENTED(local 만) | NOT TESTED(supabase) | 없음 | 배포 승인 후 |
| R-CHAT-01 | 자연어 대화·의도 분석·거래처/장비 식별·선제 내부 검색(명령 불필요) | 확정 | v2.2, A3-3 | `harness/planner.py`·`tools.py` | IMPLEMENTED(규칙) | VERIFIED(E06, pytest 자동 조회·EMPTY/AMBIGUOUS) | 없음 | AI 의도 분석은 5단계 |
| R-CHAT-02 | 웹 검색: 자동/내부 전용/웹 사용 설정, 출처 등급, 인젝션 방어, 민감정보 제거, 이력·비용 기록 | 확정 | A3 | `harness/websearch.py`, `web_search_requests`·`web_sources` | IMPLEMENTED(Mock) | VERIFIED(pytest 2) | 없음 | **웹 원문 열람(Web Fetch)은 MVP 에서 Mock 미구현 — 5단계 설계만** (PENDING, A3-2) |
| R-CHAT-03 | 내부·외부 자료 구분, 근거·출처 표시, 모순 표시 | 확정 | A3-6·7 | Evidence/Web 패널 | IMPLEMENTED | VERIFIED(E06) | 없음 | 내부↔외부 모순 자동 검출은 규칙 수준 — 실제 외부 자료 없이 검증 불가(NOT TESTED) |
| R-CHAT-04 | 세션별 업무 기록 구조화 패널(JSON Schema·미확인·직원 수정·Raw 보존·Staging) | 확정 | A4 | `harness/work_records.py`, `session_work_records(_revisions)`, WorkRecord 패널 | IMPLEMENTED | VERIFIED(E07·E08, pytest) | 없음 | A4-2: ≥1200px 좌측 대화·우측 기록. 모바일은 Owner 결정(2026-11-27 "3번 우측상단")대로 좌측 상단 버튼으로 업무 기록 펼침 — **충돌 해소**(E23) |
| R-CHAT-05 | 관련 과거 메모리 자동 활용, 승인 메모리의 관련 세션 전달 | 확정 | v2.2, A4-13, A9 3.4 | `context.select_memories`·`restore_related`, `memory_delivery.py`, `session_inbox` | IMPLEMENTED | VERIFIED(pytest 관련성 필터·전달) | 없음 | 2026-11-27 관련성 필터 적용(이전: 전부 주입) |
| R-REC-01 | 대화→기록표→직원 확인→Staging→검증→승인→정본→공용 메모리, 실패 보존 | 확정 | v2.2, A4, A9 2.4 | `candidates.py`, `validation/`, `memory_versions`·`outbox` | IMPLEMENTED | VERIFIED(pytest staging→delivery, 미승인 노출 0) | 없음 | outbox 는 승인 트랜잭션 내 **동기** 처리(ADR-014) → R-CTX-06 |
| R-CBR-01 | CBR: 동의어 검색·동일 모델·해결/재발·SQL 통계·우선순위·제조사 지침·출처·세션 전달 | 확정 | A5 | `cbr.py`, `orchestrator.py`, `/api/cbr/*`, Cbr 패널 | IMPLEMENTED(규칙) | VERIFIED(E04, pytest 13) | 없음 | 운영 파라미터 PROPOSED(ADR-016/022/023/025) |
| R-QUAL-01 | SQL 전체 집계/RAG 분리, 분류 사전 버전, 객관 검증, 문서 유효성 | 확정 | A6-1~4 | `symptom_codes(_history)`, `knowledge_documents`, `action_guidelines` | IMPLEMENTED | VERIFIED(pytest rag_topk·dictionary·old_manual) | 없음 | 의미 검색(pgvector) 미구현 — RAG 는 키워드 |
| R-QUAL-02 | 회귀 데이터셋 등록 → 실제 재실행·전후/절대 기준 비교·롤백 | 확정 | A6-5·6, A9, A18 F09 | versions.py, regression_cases/runs, /api/harness/* | 수정 후보 적용 | 대상 통합 3/3·단위 19/19 PASS; 전체 QA PENDING | F09 | 과거 PASS는 현재 게이트의 검증으로 인정하지 않음. SEC/WEB/RET 재현 및 기대 의미 검증 잔존 |
| R-QUAL-03 | 동일 모델 에이전트 간 공통 오류 검증 | 확정 | A6-6 | 없음 | PENDING | NOT TESTED | 없음 | 실제 모델 없이 의미 있는 검증 불가 → 5단계, 설계만 |
| R-QUAL-04 | 관리자 대시보드에서 검색 누락·잘못된 출처·환각 사례 검토 | 확정 | A3-12 | 품질 평가 화면(사례 목록)·문제 유형 필터(`GET /api/quality/issue-types`, `cases?issue=`) | IMPLEMENTED | VERIFIED(E17, pytest `test_quality_issue_type_filter`) | 없음 | 2026-11-28 유형 필터 구현(검색 누락·웹 검색 실패·출처·모순·환각) |
| R-UI-01 | 관리자 UI 전 화면(업로드·검수·승인·품질·통계·설정) | 확정 | v2.2, A2-6 | `frontend/app/*` 15화면 | IMPLEMENTED | VERIFIED(E01~E20) | 없음 | "업무 진행 상태 관리"(A9 2.6) 전용 화면 없음 → R-MON-01 로 통합 |
| R-UI-02 | 모바일 우선·Claude 유사 UI | 확정(지시) | A8 #16·#19 | ADR-030 | IMPLEMENTED | VERIFIED(E19, 모바일 스크린샷) | 없음 | 클라이언트 확인 대기 |
| R-OPS-01 | 임시 공개 검수(터널), 상시 배포 금지 | 확정 | A8 #21 | `deploy/review/*`, compose `tunnel`, ADR-031 | IMPLEMENTED | 부분(PC 실행 NOT TESTED) | 없음 | — |
| R-OPS-02 | 개발 맥락 보존(graphify·재개 가이드) | 확정 | A8 #17 | `graphify-out/`, `CLAUDE.md` | IMPLEMENTED | 수동 확인 | 없음 | 문서 역할 표준화 → R-DEV-01 |
| R-CTX-01 | Context Manager(사용량·잔여 토큰 감시, 모델 사양 기반·하드코딩 금지) | 확정 | A9 3.2 | `harness/context.py measure/prepare`, `model_specs`, `context_usage` | IMPLEMENTED(MOCK 추정) | VERIFIED(pytest·E22) | — | 실계수는 5단계(NOT TESTED) |
| R-CTX-02 | 자동 압축·체크포인트·인계, 원문 보존, 확정/추정 분리 | 확정 | A9, A18 F06, A19 §10 | context.prepare/build_state/verify | IMPLEMENTED(기존 부분) | 현 결함 UNRESOLVED | F06 | 압축 후 한도 초과 호출과 실제 pending 상태 비교 결함; 수정 필요 |
| R-CTX-03 | 새 세션에서 관련 업무 맥락만 복원(권한·관련성) | 확정 | A9 3.4 | `context.restore_related` | IMPLEMENTED | VERIFIED(pytest 같은 거래처만·타 직원 차단) | — | — |
| R-CTX-04 | 로그인 세션·웹 채팅 세션·모델 컨텍스트 구분 관리 | 확정 | A9 3.2 | JWT 쿠키 / `chat_sessions` / 실행별 `context_usage` | IMPLEMENTED | 코드 확인 | — | — |
| R-CTX-05 | 영속 업무 큐, 소유권 잠금, 타임아웃, 제한 재시도, 실패 격리, 재시작 복원 | 확정 | A9 3.5·4.1 | `app/jobs.py`, `work_jobs`, API 내장 job loop | IMPLEMENTED | VERIFIED(pytest 커밋 전·후 장애, 격리, 중복 전달; **실제 kill -9 시험 PASS** `docs/qa/kill_recovery.json`) | — | ADR-005 대체(ADR-032) |
| R-CTX-06 | Transactional Outbox·중복 방지·커밋 전후 장애 구분 | 확정 | A9 4.1 | `outbox`(dedupe_key)·`session_inbox` UNIQUE, OUTBOX_SWEEP 업무 | IMPLEMENTED | VERIFIED(전달 pytest) / 스윕 단독 시험 NOT TESTED | — | 같은 DB 전달은 승인 트랜잭션 내 원자 처리(ADR-033) |
| R-CTX-07 | 인계 실패/한도 초과 시 안전 복구·재검증 없이는 모델 호출 및 완료 금지 | 확정 | A9, A18, A19 | context.verify, runtime | IMPLEMENTED(기존 부분) | 현 결함 UNRESOLVED | F06 | 과거 권한 재개 시험은 전체 인계 검증 아님 |
| R-MON-01 | 관리자 모니터링(에이전트·세션·컨텍스트·큐·체크포인트·복구·중복 차단·버전·검토 필요, 모의/실제 구분) | 확정 | A9 5.3 | `/api/monitor/*`, 화면 `/monitor` | IMPLEMENTED | VERIFIED(E21, pytest overview) | — | — |
| R-HAR-01 | 하네스 변경 = 관리자 승인·버전·실제 회귀/절대 게이트·롤백 | 확정 | A6-5, A9, A18 | R-QUAL-02 | 수정 후보 적용 | 대상 통합 3/3·단위 19/19 PASS; 전체 QA PENDING | F09 | 미검증/실패/빈 데이터셋 활성화 차단; 비상 롤백 기존 유지 |
| R-SPEC-01 | 공식 기획서 v2.3(docx 보존 + md 정본, 관리 방식 명시) | 확정 | A9 6.1 | `docs/spec/PROJECT_SPEC_v2.3.md`(편집 원본) → pandoc docx, v2.2 원본 docx 보존 | IMPLEMENTED(초안) | — | — | Owner 확인 대기 |
| R-DEV-01 | 개발 세션 문서 체계 + Hook 자동화 | 확정 | A9 6.2 | §3 매핑, `.claude/settings.json` SessionStart·PreCompact Hook | IMPLEMENTED | Hook 스크립트 수동 실행 확인 / 실제 압축 시점 동작 NOT TESTED | — | — |
| R-MASTER-01 | Master(거래처·장비)는 Owner 초안 — 직원이 채팅 세션으로 잘못된 정보 정정·추가, 미연결은 보류 유지 후 추가·수정 | 확정 | A10 | `app/master_changes.py`, `api/master_changes.py`, 채팅 카드 `components/MasterChange.tsx`, `/changes`, 거래처·장비 이력 정정 버튼, migration 0008 | IMPLEMENTED | VERIFIED(pytest `test_master_changes.py` 3, 브라우저 시연 19~24) | 없음 | 정정 문장 해석은 규칙 기반(rules-mc-1.0) — 5단계 AI 로 교체 시 동일 카드·승인 경로 사용 |
| R-OPS-01 | 운영용 DB 에 고객사 Excel 2개(Master·매출명세) 적재 후 실제 거래처로 시연 | 확정 | A11 | `scripts/ops_load.py`, `app/names.py`, `app/sales_import.py`(migration 0009), `deploy/local/start_operational.ps1`, 거래처 프로필 도구 `get_customer_profile` | IMPLEMENTED | VERIFIED(클라우드 세션 운영 DB 실적재·브라우저 시연, pytest `test_ops_data.py`) / PC Windows 실행 NOT TESTED(구문 검사만) | 없음 | 결과 집계 `docs/handoff/11` |
| R-TESTAI-01 | 무료 AI 키(Google Gemini 3.8 Flash, 10초 무응답·과부하 시 3.6 Flash 전환; EXAONE 폐기)를 별도 테스트 계정에서만 임시 사용 | 확정(임시) | A11·A12 | `providers/test_ai.py`, `scripts/test_account.py`, `-EnableTestAI` | IMPLEMENTED | VERIFIED(pytest: 허용 계정만·그 외 DEMO, 외부 호출은 모의) / 실제 키 호출 PENDING(키 미수령) | 없음 | 실자료 외부 전송 — 약관 확인 |
| R-DEPLOY-01 | Railway 배포로 내부 직원에게 웹 주소 제공(실자료) | 확정 | A13 | `backend/start.sh`·`railway.json`, `scripts/ops_init.py`, `app/ops_bootstrap.py`, `/api/ops/load`·운영 자료 적재 화면, `docs/handoff/12` | IMPLEMENTED | VERIFIED(Railway 유사 로컬 실행·실자료 웹 적재 337초) / 실제 Railway 배포 PENDING(Owner 계정) | 없음 | 해외 리전 저장 고지 |
| R-DATA-QA-01 | 원본 제조사·장비명 매칭 의심 점검, 거래처 검색 우선 목록 | 확정 | A13 | `app/device_check.py`(SRC-CAT)·`/api/devices/source-check.csv`, 거래처 목록 묶음 SQL·검색 즉시 필터(상위 30) | IMPLEMENTED | VERIFIED(pytest) | 없음 | 원본 수정은 Owner 확인·정정 요청 |
| R-OCR-02 | 서비스리포트·QC·Cal 이미지 업로드 → OCR → 표 DB | 확정 | A13 | 서비스리포트 이미지: 기존(1단계 OCR·필드 추출). QC·Cal: png/jpg 허용 → 페이지 OCR → 단어 위치로 표 행 복원 → 헤더 매핑(OCR 오독 시 날짜 열 값 기반 추정) → 검증 → 승인 | IMPLEMENTED | VERIFIED(합성 QC 표 이미지 6행 중 4행 정확·2행 항목 오독은 EXT-04 로 보완 필요 차단, pytest) | 없음 | **실제 회사 양식 이미지로 정확도 미측정** — 표본 필요 |
| R-USER-01 | 일반 팀원 계정·웹 채팅 장비 등록·AI 사용 | 확정 | A15 | `api/users.py`(관리자 계정 생성·AI 허용·비활성화·비밀번호 재설정, 본인 비밀번호 변경), migration 0010, `/users`·`/account`, 채팅 장비 등록 요청(직원)→관리자 승인 | IMPLEMENTED | VERIFIED(pytest: 직원 채팅 등록→승인, 계정·AI 허용·비밀번호·비활성화) | 없음 | 직원 요청 즉시 반영(승인 생략)은 미채택(PROPOSED 유지) |
| R-CHAT-RES-01 | 채팅 중 탭 전환·세션 이동·인터넷 끊김에도 답변 유지 | 확정 | A16 | 서버 실행은 영속 업무 큐(기존). 화면: 세션 진입 시 진행 중 실행 이어받기, 스트림 끊김 시 재연결·상태 재확인, 탭 복귀·온라인 복귀 시 새로 고침 | IMPLEMENTED | VERIFIED(브라우저: 응답 8초 지연에서 세션 이동 3.1초·다른 탭 3.5초·오프라인 4초 후 4.1초 만에 표시) | 없음 | — |
| R-CHAT-ATT-01 | 채팅에서 클립보드·사진·파일 바로 업로드 | 확정 | A16 | `api/attachments.py`, 📎 버튼·붙여넣기·끌어놓기, 유형 자동/선택, 세션 메시지 첨부 카드(처리 상태 실시간), 직원 허용·정본 반영은 관리자 승인 | IMPLEMENTED | VERIFIED(pytest·브라우저: QC 사진 → 후보 6·통과 4·보완 2) | 없음 | — |
| R-ROAD-01 | 공식 7단계 로드맵 유지, 추가 안정화 및 A19 개발 승인 | 확정 | v2.2, A9, A18, A19 | — | 준수 | — | — | 기존 운영 승인 유지, 신규 무료 Gemini 공개정보 시험만 예외, 유료/운영 활성/푸시 금지 |

## 3. 문서 역할 매핑 (A9 6.2 — 중복 생성하지 않고 기존 문서 재사용)
| A9 역할 | 담당 파일 | 비고 |
|---|---|---|
| PROJECT_SPEC.md | `docs/handoff/01_공식종합기획서_v2.2.md` → v2.3 작성 시 `docs/spec/PROJECT_SPEC_v2.3.md` 로 교체 | 정본은 docx, md 는 개발용 사본(관리 방식은 v2.3 에 명시 예정) |
| REQUIREMENTS_TRACEABILITY.md | **이 파일** | 신규 |
| OWNER_DECISIONS.md | `03_Owner_추가요구사항_원문.md`(원문) + `05_DECISIONS.md`(ADR·승인 상태) | 원문과 해석 분리 유지 |
| PROJECT_STATE.md | `04_구현현황_STATUS.md` | |
| HANDOFF.md | `00_인수인계_프롬프트.md` + 루트 `CLAUDE.md` | |
| CHANGELOG.md | `docs/CHANGELOG.md`(신규, 짧게) + `06`(기획서 변경) | |
| OPEN_ISSUES.md | `04` §5 + 이 표의 PENDING/CONFLICT | 별도 파일 만들지 않음 |
| QA_REPORT.md | `docs/qa/QA_REPORT.md` | |

## 4-2. 2026-11-28 1~4단계 완료 판정
v2.2 §15 릴리스 차단 테스트 6개 실측 PASS(`docs/qa/release_gate.json`). 게이트로 발견한 결함 2건 수정: Excel 수입 QC·Cal 조회 누락(R-DATA-01·R-CHAT-01 영향), 업무 기록 검증 결과 새로고침 후 소실(R-CHAT-04). §16 산출물: OpenAPI(`docs/openapi.json`)·5~7단계 계획(`09`) 추가. 잔여: Docker BLOCKED.

## 4-1. 2026-11-27 갱신(PHASE 3~8 구현 후)
신규 요구(A9) R-CTX-01~07·R-MON-01·R-HAR-01·R-QUAL-02·R-SPEC-01·R-DEV-01 구현. 남은 PENDING: R-QUAL-03(5단계), R-CHAT-02 Web Fetch(5단계), R-ARCH-01 실제 모델 확인(5단계). CONFLICT: 없음(R-CHAT-04 는 Owner 결정으로 해소).

## 4. PHASE 1 결론
- **Owner 원문 유실: 정본 문서 기준 10건 누락(인수인계 이후 지시) → 원문 그대로 복원 완료.** A0~A7 은 내용 손실·왜곡 없음(A5 는 서식만 압축, 문구 보존).
- 완료로 기록됐으나 실제 미구현인 항목: 발견 없음. 단 `04` 의 A3 "PASS(Mock)" 는 Web Fetch(원문 열람) Mock 이 없다는 점을 명시하지 않았음 → 표에 PENDING 으로 정정.
- 구현됐으나 테스트되지 않은 항목: 저장소 Supabase 인터페이스, 내부↔외부 모순 검출, 터널 PC 실행.
- Owner 미승인 변경: 없음(ADR-030 은 지시에 따른 구현이나 A4-2 레이아웃과의 경미한 충돌은 확인 필요).
- 신규 요구(A9)로 PENDING: R-CTX-01~07, R-MON-01, R-HAR-01, R-SPEC-01, R-DEV-01(부분), 기존 PENDING R-QUAL-02·03.

## 5. A19 — 개인 에이전트 및 실제 웹 검색 (2026-11-29)
신규 승인: CONFIRMED. 구현과 실행 검증은 별도이며 기존 공식 7단계와 A18 결함 의무를 유지. 세부 운영 기준은 PROPOSED.

| ID | 요구사항 및 합격 기준 | Owner 근거 | 구현 | QA/운영 제약 |
|---|---|---|---|---|
| R-AGENT-01 | LLM 계획/다단계 실행, 서버 검증, 완료 판정; H01/F06 공유 상태, 모델 식별·일반지식·검색 근거 구분, 조회만으로 기록 생성 금지 | A19 §1,8,9,10; A20 §1 | 부분 구현(H01) | S-014, 실제 도구 호출/추가 호출, 최신 DB, 모델명/정상 답변, 조회 부작용 |
| R-WEB-REAL-01 | 명시/자동 실제 Google 검색, 출처·모델·조회/발표/수정·근거·실행 상태, URL Context 검토 | §6 | PENDING (기존 MOCK) | MOCK/실행/실패/미지원 분리, 실제 출처 확인 필수 |
| R-WEB-REAL-02 | Gemini 모델별 지원·요금제·Gateway/호환 또는 Native, 검색 제안 표시, 계정·비용·비공개 질의 통제 | §6,13 | PENDING | 모의/실제 분리; 유료 금지; 3.x 무료 Grounding 미지원, 2.5 후보 실제 미검증 |
| R-MAP-01 | 동일 모델 전체 후보→공개 주소→거리 종류·출처→상위 5; 정확 모델/권한/중복 정책 | §7 | PENDING | 전체 후보·실제 거리 검증, Routes 별도 과금 승인 |
| R-PA-01 | 개인 UI 메뉴 순서·기존 테마, 상태/오늘/브리핑/설정/메모리/대화, 동일 Agent | §2 | PENDING | 데스크톱/모바일 E2E, 권한/비밀 비노출 |
| R-PA-04 | 기존 팀 일정 자연어 조회/등록/변경/취소/충돌, 후속 참조 ID | §5 | PENDING (기존 부분) | 오늘/내일/주, 첫 번째/아까/그 병원, 모호 변경 확인, 팀 권한 |
| R-PA-02 | 서버 예약/이벤트, 기존 큐, 현재 권한·멱등·재시작·제한 재시도 | §3,4 | PENDING | 로그아웃 실행·계정 비활성·경쟁/중복/복구 |
| R-PA-03 | KST 기본 08:00 직원별 활성 브리핑, 확정/추천 분리, 알림/읽음/근거, 지연·DEMO fallback | §4 | PENDING | 합성 일정/이력/업무, 미존재 생성 금지, 동일 직원/날짜 중복 차단 |
| R-PA-05 | 업무 ID/상태 기반 미완료 추적, 선제 제안/알림, 메모리 복원 및 원본 보존 | §2,3,4,10 | PENDING | F06 인계·F09 필수 회귀, 미승인 제안 정본/장기 기억 자동 편입 금지 |
| R-PA-QA-01 | A19 §12 전 항목 및 기존 회귀, 독립 검수 | §12,13 | PENDING | 실제 API 미실행이면 NOT_TESTED/BLOCKED, 비용 기록 |

## 6. A20 정합성 및 안정화 추적
A19 신규 10개 요구사항은 **CONFIRMED(실제 개발 승인)**, 이전 기획서 전용 보류는 SUPERSEDED. A20이 이를 재확인하며 기존 상세 마스터 프롬프트의 모든 QA 및 공식 7단계 로드맵 유지. 개발 환경만 승인 확대, 운영/유료/배포 금지 유지.
| ID | 범위 | 상태 | 근거/검증 |
|---|---|---|---|
| R-H01-01 | 거래처 선택 후 동일 task ID·원래 요청 복원, 최신 승인 모델 기준 동일 모델 검색, 결과/미실행 구분, 조회 기록 부작용 방지 | PARTIAL / 대상 4 PASS | A18 §2, A19, A20. test_h01_s014.py 실제 API/PG 및 토큰 검사. 범용 LLM 계획·도구 루프, 전체 회귀·독립 검수·필수 활성화 게이트 연계 미완료 |
| R-DEV-02 | 독립 Python/npm/PG/합성 DB, 무료 도구 및 로컬 QA 실행 | PARTIAL / 대상 실행 PASS | A20 §2. 기존 Docker 중지 유지, PostgreSQL 16.16 별도 인스턴스; OCR/Poppler 전체 fixture 및 전체 QA 미확보 |

| R-F06-01 | 원문/업무 상태/실제 모델 전달 3계층 검증, 실패 시 모델 호출 금지·관리자 격리; 총괄 결과 전달 검증 | PARTIAL / 대상 4 PASS | A18 §4.1, A19, A20. test_f06_context_guard.py; 실 PostgreSQL, fixture; 장기·실모델·권한/복구·전체 독립 QA 잔존 |

| R-F05-01 | 회사 사실 Claim 원본 행 일치, 미검증 근거 분리, 안전한 스트리밍, 정상 지식 설명 | PARTIAL / 대상 6 PASS | A18 §3/A19/A20. test_f05_claim_guard.py; QC 구조화/SQL/노출 차단 시험; 전 유형 및 실모델/브라우저/독립 QA 잔존 |

## 7. A21 신규 및 보강 요구 (Owner 승인 / 구현 / 시험 / 독립 QA / 운영 분리)
| ID | 요구 | 승인 | 구현 | 시험 | 독립 QA/운영 |
|---|---|---|---|---|---|
| R-WORK-01 | 공통 업무 ID 및 실제 업무/검증/실행 상태 분리, 일정/개인/팀장 공유 | CONFIRMED | PENDING | NOT_TESTED | NOT_TESTED / 미활성 |
| R-WORK-02 | 업무 담당/공동/팀/기한/우선순위/결과/후속/원본/변경 이력, 전이 정책 | 범위 CONFIRMED, 전이 세부 PROPOSED | PENDING | NOT_TESTED | NOT_TESTED / 미활성 |
| R-WORK-03 | SQL 업무량, 방문·장애·실무 실적 분리, 단순 조회/채팅/일정 종료 제외 | CONFIRMED | PENDING | NOT_TESTED | NOT_TESTED / 미활성 |
| R-TEAM-01 | 실무 팀장 권한과 ADMIN 분리, 비공개 대화/메모리 보호 | 범위 CONFIRMED, 권한 세부 OWNER_DECISION_REQUIRED | PENDING | NOT_TESTED | NOT_TESTED / 미활성 |
| R-TEAM-02 | 업무 현황 요약·팀원별·확인 필요·배정·통계 및 기존 시스템 지표 보존 | CONFIRMED | PENDING | NOT_TESTED | NOT_TESTED / 미활성 |
| R-TEAM-03 | 기존 직원/총괄 AI 재사용, 추천/확정 분리, 무승인 변경 금지 | CONFIRMED | PENDING | NOT_TESTED | NOT_TESTED / 미활성 |
| R-F06-02 | 자동 복구·재검증·동일 세션 재개 | CONFIRMED | PARTIAL (일시 오류 1회 재구성, 원문/권한 무결성 실패 차단) | 대상 PASS, 전체 backend 119 PASS | NOT_TESTED / 미활성 |
| N10 | symptom_codes 전역 PK 충돌, 조직별 사전 참조 검토 | CONFIRMED | 0013 복합 PK 및 조직별 사전 수정 | 실 PG 재현→PASS; 전체 backend 119 PASS; 동시성/복원 잔여 | NOT_TESTED / 미활성 |
A21 §8 전체 QA 및 A18~20 기존 요구 유지. ADR-055 최신 순서 적용.

### A21 구현·회귀 갱신
| ID | 구현/시험 | 잔존 |
|---|---|---|
| R-H01-01 | PARTIAL, S-014 및 복합 모델 인식 PASS, 전체 backend 119 PASS | 범용 LLM 실행·완료 검증 |
| R-F06-01/02 | PARTIAL, 자동 복구/재검증/같은 세션, 전체 backend 119 PASS | 실제 provider payload·장기/권한회수/동시성 |
| R-F05-01 | PARTIAL, QC/Cal/해결률/재발률 검증, 전체 backend 119 PASS | 범용 모델 Claim 및 전체 자연어 의미 |
| R-DEV-02 | PARTIAL, 독립 PG/Worker/OCR/전체 pytest PASS | 브라우저/복원/독립 QA |
운영 및 독립 QA 미승인/미실행. A21 신규 R-WORK/R-TEAM 및 R-AGENT/R-WEB/R-MAP/R-PA 실제 구현 잔여.

## 8. A22 추가 검증 추적
| ID | 범위 | 구현/시험 | 잔존 |
|---|---|---|---|
| F06-WIRE / R-F06-03 | 최종 전송 직렬화·예산·회복 | 모의 HTTP 9 PASS, 전체 133 PASS. 0014 모델별 로컬 예산, 실제 bytes seal, 원본/현재 DB 재조회 | 실제 tokenizer/모델 사양, 장기/동시/권한회수, 실제 Anthropic 전송 미구현, 큰 필수 결과는 차단(추가 페이지 조회 Planner 필요) |
| R-F05-02 | 범용 Claim·출처 구분 | 구조화 QC/Cal/통계/장비 및 외부 인용, provenance metadata/UI, 신규 5 PASS, 전체 133 PASS | 모델의 실제 Claim 생성 정확도·전체 자연어 의미 및 전 유형, 독립 QA |
| R-DEV-03 | 기존 QA 시험 변경 증적 | docs/qa/a21-legacy-test-changes.diff 및 a22-existing-test-changes.diff, QA_REPORT 근거 | 독립 reviewer 판정 미실행 |
| N10 | 기존 행 있는 0012→0013 | 독립 QA DB 업그레이드/7개 테이블 내용/논리 join/FK 동일, 동일 코드 신규 조직, 충돌 downgrade 차단 PASS | 실제 운영 백업/복원, 동시 초기화, 독립 QA |
승인 범위 CONFIRMED. 구현 및 자체 시험과 운영 활성/독립 QA는 구분. A21 기존 순서 유지.

### A22 Planner 추가 갱신
| ID | 구현/시험 | 잔존 |
|---|---|---|
| R-AGENT-01 / R-H01-01 | PARTIAL: DEMO opt-in typed model plan loop + registered read tools, 실제 PG 결과 참조·완료 검증, 신규 9/9 PASS | 실제 LLM/공급자, 복합 의도·다중 결과·재개/취소·동시성, 실환경 및 독립 검수 |
ADR-062 한도/활성화 PROPOSED. 기존 H01/쓰기·승인 경로 유지. 이후 실제 웹/지도 및 A21 순서 유지.


## A23 추적 추가

| 범위 | 구현/증적 | 상태 |
|---|---|---|
| 범용 LLM Planner/다단계 | gemini_plan.py, llm_planner.py, runtime.py, test_gemini_plan.py | IMPLEMENTED / MOCK_HTTP PASS / LIVE BLOCKED |
| 모델 사양/토큰/전달 무결성 | models.get, countTokens, exact bytes seal, usage 검사; 원본 맥락 복원 | MOCK_HTTP PASS / LIVE NOT_TESTED |
| 실행 제한/중복/복구 | 외부 Planner 전용 durable checkpoint/lease fence/timeout/격리 | 부분 검증, F07 전체 OPEN |
| 무료 시험 및 데이터 경계 | FreeTierProof, 별도 합성 시험 스크립트 | 실제 계정 증거 미확인, BLOCKED |
| A21 후속 범위 | 웹/지도→공통 실무→개인→08:00→팀장 | 실제 모델 시험 이후; 미착수 |
| F07~F12/N01~N10 잔여 | 기존 추적표 유지 | 종결 선언 없음 |


## A25 복구 체크포인트
| 범위 | 구현 및 검증 | 잔존 |
|---|---|---|
| R-WEB / R-MAP | MOCK HTTP + 거리 검증 12 PASS | 실제 Grounding/Routes BLOCKED, H01 연동 잔여 |
| 공통 실무 / R-PA | 0015, 자기 업무 API, 개인/업무 현황 UI, 4 API 테스트 PASS | 팀 권한 PROPOSED, 자동 업무보고 연동, 추가 브리핑 근거/복구 |
| 채팅 일정 | structured contract 9 PASS | runtime 연결 전 |
| 0015 | 기존 합성 DB 67테이블/3454행 해시 일치 | 운영 미적용 |
| QA | 25 대상 PASS, tsc PASS | 전체/브라우저/독립 미실행 |
F07~F12/N01~N10 의무 유지.


## A25 일정 및 예약 통합 갱신
| ID/범위 | 증거 | 잔여 |
|---|---|---|
| R-PA 일정 | schedule_runtime.py / test_schedule_runtime.py, 실제 API/PG 6 PASS | 팀 일정 업무량 통계, 복합 자연어/실모델, 범용 완료 검증 |
| R-PA 예약 | personal.py, test_practical_personal.py 6 PASS, 두 실제 OS process와 장애 주입/lease 만료 모의 | 장기 미가동/시간 변경, 실제 벽시계 장기 운전, LLM 미검증 |
| F07 | job claim receipt/attempt/ownership/deadline fencing, stale attempt 시험 | 전체 일반 Provider heartbeat/hard timeout/취소/실패 callback 경쟁 |
| F10/N02 | 공유 일정 고객 scope 및 신규 일정 과거 응답 범위 검사 | 기존 세션/메모리/SSE/첨부 전반 잔여 |
| N03/N07 | 일정 atomic checkpoint, 정확 시간·다음 주·부정 요청 시험 | 범용 자연어, legacy 별도 경로 전반 추가 QA |
| 공통 실무/팀장 | 본인 업무 공통 UI, ID/상태/이력/일정 연결 | 팀 권한 PROPOSED, 공동 담당·팀 지표·업무보고 링크 자동화 |
| QA | 192/192 backend, tsc/build PASS | 브라우저 별도, 독립 QA/운영 미승인 |
실제 Gemini/grounding/유료 호출 BLOCKED. F05~F12/H01/N01~N10 기존 의무 유지.

### A25 브라우저 검증 추가 증거
- R-PA 및 공통 실무: `docs/qa/a25-browser-initial-result.json`, `a25-browser-resume-result.json` — 신규 UI01~10 고유 항목 최종 PASS, 초기 선택기 timeout 및 재개 이력 보존. 실제 정각 장기 운영·기존 전체 브라우저 E2E·독립 QA 미검증.
- R-TEAM: 공통 task_id/SELF_ONLY/관리자 타인 업무 자동 노출 없음 검증. 역할·배정·공동담당은 PROPOSED/미구현 유지.
- F07/F10: 신규 경로 부분 보강 및 시험만 완료; 기존 전체 경로 종결 아님. F08/F11/F12 및 N01~N10 잔여 의무 유지.

## A26 개발 이력 보존 요구사항
| ID | 요구사항 | 상태 |
|---|---|---|
| R-DEV-A26-01 | 지정 개발 브랜치만 조건부 Push, Railway/Actions/Webhook 격리 | BLOCKED: 운영 연결 설정 전체 미확인 |
| R-DEV-A26-02 | 논리 단위 Commit, ID/시험/QA 추적, WIP 표시 | 정책 반영 |
| R-DEV-A26-03 | 전체 전송 이력 및 추적 파일 보안, 운영 금지 유지 | 보안 preflight 필수 |
| R-DEV-A26-04 | 원격 HEAD 대조 및 독립 QA | 개발 원격 ref 미생성, SHA 대조 NOT_TESTED |
A21 및 잔여 안정화 순서 유지.


## A27 일정 최적화 확장
| ID | 범위 | 상태 |
|---|---|---|
| R-SCHED-A27-01 | 명시 날짜/대상 직접 변경, 동일 ID·전후 이력·권한 | 대상 시험 9 PASS, 자연어 일반화/전체 QA 잔여 |
| R-SCHED-A27-02 | 승인 메모리 조건/출처/유효기간/선호 | OPEN |
| R-SCHED-A27-03 | A/B 추천, 긴급도/기한/변경불가 | OPEN |
| R-SCHED-A27-04 | 지역/도로·시간/소요/업무량 | OPEN |
| R-SCHED-A27-05 | 변경 감지/중복 방지/08시 | OPEN |
| R-SCHED-A27-06 | 최신 재검증/복수 원자 변경/이력 | 단일 변경 부분 PASS; 다중 OPEN |
| R-SCHED-A27-07 | 개인/팀장/화면 일치 및 전체 QA | OPEN; 팀 권한 PROPOSED |
기존 A21 F/N 의무 및 A26 gate 유지.


### A27 방문 추천 1차 구현 증거
| ID | 검증 | 잔여 |
|---|---|---|
| R-SCHED-A27-01 | 명시 날짜 직접 동일 ID 변경 및 권한/전후 감사 PASS | 범용 LLM·담당자 변경/유사 이름 확대 |
| R-SCHED-A27-02 | 원문/해시/승인/유효기간/요일/오전·오후 구조, 승인/원문 비활성 시험 PASS | 자유형 개인 기억·시간 세분화, 상충/선호 가중치 추가 QA |
| R-SCHED-A27-03 | 노송 A/B, 확정 약속·기한 보호 PASS | 정확한 시작/종료·실제 도로·대체 슬롯, B 실행 |
| R-SCHED-A27-04 | 이동 불필요 CONTACT 구분 | 실제 지역/도로/이동·팀 추천 미완료 |
| R-SCHED-A27-05 | 규칙 승인 후 현재 일정 재검토, 안정 ID, DB 브리핑 payload 시험 PASS | 영속 이벤트/알림 dedupe·실제 UI browser/시간 경과 |
| R-SCHED-A27-06 | 단일 변경 최신 검증/감사/조직 잠금 | 다중 원자 실행 및 전역 동시성 QA |
| R-SCHED-A27-07 | 개인 UI 연결·tsc/build PASS | 신규 browser, 팀 권한 PROPOSED |
F07~F12/H01/F05/F06/N01~N10 및 A21 잔여 유지. A26 Push BLOCKED.


### A27 복수 변경 및 이동 검토 추가
- R-SCHED-A27-04: 내부 지역 그룹, CONTACT 분리, 선택적 DRIVE provider 계약 및 Mock 거리 시간/업무 충돌 2 PASS. 운영 위치/도로 검증, 실제 경로 순서 최적화 및 팀 추천 OPEN.
- R-SCHED-A27-06: CONTACT 복수 날짜/시간 변경 API 3 PASS, 서명 preview+confirm+최신 검증, 트랜잭션 장애 롤백. 새 방문 포함 B안 및 방문 복수 재배치 OPEN, F10 동시 권한 전역 검증 OPEN.
- R-SCHED-A27-07: 최종 backend 203/203, 이전 동일 UI tsc/build PASS; 신규 browser/독립 미실행. A21 및 F07/F08/F10/F11/F12/N01~N10 잔여 의무 유지. A26 Push BLOCKED.


## A28 데모 자동 배포
| ID | 요구사항 | 상태 |
|---|---|---|
| R-DEPLOY-A28-01 | 데모 배포 승인/정본, A26 격리 제한만 대체 | 정책 반영 |
| R-DEPLOY-A28-02 | 실제 Railway source/branch/SHA/DB/환경/호환 확인 | 부분 확인: 서비스 Online 및 health; 상세 BLOCKED |
| R-DEPLOY-A28-03 | 실제 DB 백업/복원/증분 데이터 및 FK 보존 | BLOCKED; 합성 시험을 대체 근거로 사용 금지 |
| R-DEPLOY-A28-04 | 전체 신규 전송 Git 이력/민감정보/안전 통합 | 원본 로컬 DAG BLOCKED: 거래처 사례 명칭; 로컬 이력 보존 |
| R-DEPLOY-A28-05 | 배포 후보 관련 QA 및 A27 브라우저 | 기존 203 backend/tsc/build, A27 신규 9/9 local Chrome PASS |
| R-DEPLOY-A28-06 | GitHub Push/실제 Railway 배포 및 웹 검증 | BLOCKED; 미실행 |
| R-DEPLOY-A28-07 | 후속 논리 단위 개발→QA→Commit→안전 Push/배포→실웹 | 정책 승인; A21~A27 잔여 유지 |
이전 A26 R-DEV-A26-01의 브랜치 분리 조건만 SUPERSEDED, 보안/이력/검증 요구 유지.


### A28 배포 후보 추가 증적
R-DEPLOY-A28-04: 원본 history 차단, 비식별 별도 local v2 58151d7d0dad4b1cb3a2b2febabca5ddb3cac90c; 신규 전송 패턴/경로/binary 검사 통과, 앱 tree 동일. 실제 배포 gate 미입증. R-DEPLOY-A28-02/03/06 BLOCKED 유지, R-DEPLOY-A28-05 local QA PASS(기존 203 및 신규 browser 9).


### A29 추적 추가
| ID | 요구사항 | 상태 |
|---|---|---|
| R-DEPLOY-A29-01 | 실제 Railway source/deploy 확인 및 별도 프로젝트 영향 | 직접 조회 PASS; 비용 총액 미확인 |
| R-DEPLOY-A29-02 | PostgreSQL 18 및 원본 볼륨 backup/restore/revision | BLOCKED: account tools disabled, TCP 없음, authenticated CLI 없음 |
| R-DEPLOY-A29-03 | 비식별 release history 대응/Push/실배포 QA | 대응 기록 유지; 실제 배포 BLOCKED |
| R-SCHED-A29-01 | EventPlanning 생성/편집 대시보드 및 공통 업무 정보 | 신규 API/Chrome 검증 PASS (상세 QA); 범용 재배치 등 A27 잔여 유지 |


R-DEPLOY-A29-03: successor candidate 2d20d876510b96e4eeaef802dcee4e4f0db08c96, exact source trees and outgoing scan PASS, original candidate preserved. R-DEPLOY-A29-02: isolated CLI installed, user authentication required; actual DB18 restore/revision/volume gate BLOCKED. R-SCHED-A29-01: full 206/206 + new Chrome 5/5 PASS; independent QA pending.


R-DEPLOY-A29-02: CLI authenticated PASS, SSH key local/registered absent BLOCKED, API volume files read BLOCKED. PG18 synthetic restore+0012→0016 migration PASS(67 tables,3450 rows,167 FKs); actual Railway DB/volume still BLOCKED. Existing A28/A29 release preserved.


### A30 실제 배포 추적
| ID | 요구사항 | 상태 |
|---|---|---|
| R-DEPLOY-A30-01 | 전용 SSH key 생성/공개 등록/보안/기록 | PASS; 계정 범위, 프로젝트 제한 없음 |
| R-DEPLOY-A30-02 | 실제 PG18 dump/복원/0012→0016 및 데이터/FK 보존 | PASS; 원본 ownership/ACL 복원 NOT_TESTED |
| R-DEPLOY-A30-03 | API 원본 volume 보호 | PASS: tar 및 파일 hash 비교 |
| R-DEPLOY-A30-04 | 비식별 전송/FF Push/동일 SHA 실제 Railway | PASS |
| R-DEPLOY-A30-05 | 실사이트 세션/조회/UI/recommend/로그 | 부분 PASS; fresh login 및 live synthetic write NOT_TESTED |
R-DEPLOY-A29-02/03의 actual data backup/restore/first release gate 해소. 기존 실모델/지도 BLOCKED 및 scheduler off, A27/A21/F/N 잔여 유지. 개인정보/백업/키 전송 금지.


### A31
| ID | 요구사항 | 상태 |
|---|---|---|
| F-A31-01 / R-AI31-01 | 자연어 AI-first 선점 방지 | opt-in route local MOCK/DEMO PASS; live BLOCKED; legacy restricted |
| R-AI31-02 | 전체 기존 기능 typed Tool Registry, AI 결과 기반 final prose | PARTIAL: 기존 read tools+4 calendar tools, 나머지 writes/CBR/web/draft/final prose pending |
| R-AI31-03 | 영속 목표/ID/scope/period/approval/recovery | PARTIAL: persisted prior calendar run, fresh refs, pending proposal; general multi-task recovery pending |
| R-AI31-04 | OQA01~06 | synthetic scripted cases PASS; OQA04 batch execution pending, live inference BLOCKED |
| R-AI31-05 | calendar write authorization/actual DB/duplicate | single proposal/create/update/cancel contract + explicit approval; tested create/update/stale/other/replay, cancel and batch residual |
| R-AI31-06 | team timeline UI | NOT_TESTED/미구현 |
| R-AI31-07 | Dot UI/actual proactive jobs | PARTIAL existing A21~A30, A31 new pending |
| R-AI31-08 | integrated regression + live independent QA | 219/219, 5 Chrome local, tsc/build PASS; live + independent pending |
기존 A21~A30/F05~F12/N01~N10 의무 유지.


R-AI31-08: source/release 487e4e2/b9a33be, 219 backend + 5 scripted Chrome, tsc/build and actual deployment SUCCESS. Actual fresh backup/restore predeploy PASS. Postdeploy whole-snapshot equality FAIL (six dynamic tables append counts; other tables/FK equal), row-level recheck BLOCKED, volume postdeploy NOT_TESTED; full preservation NOT_VERIFIED. Live health/navigation PASS; actual OQA model and writes BLOCKED/NOT_TESTED. Independent QA pending.


### A32 (A31 공통 요구사항은 기존 ID에 연결)
| ID | 범위 | 상태 |
|---|---|---|
| R-DATA32-01 | QC/Cal/SR 실제 직접 등록, 출처/ID/권한/중복/기본 검증 | PARTIAL: 실제 PostgreSQL API/worker 5 신규 테스트 PASS, 채팅 UI E2E 미확인 |
| R-DATA32-02 | 등록/검수 상태 분리, 즉시 권한 조회, 확정 통계 제외, 기존 자료 보호 | PARTIAL: 0017, PENDING_AI/NOT_RUN, 기존 승인 조회·CBR 근거 필터, 소급 전환 없음; 전체 소비 경로 감사 잔여 |
| R-DATA32-03 | 독립 검수 version queue/원본 계약/복구 | PARTIAL: WorkJob unique queue, worker claim 차단; 실제 독립 검수·버전 최신성·재시도/재시작 QA 잔여 |
| R-DATA32-04 | 독립 원본 대조·이상 알림·read-only·정정 이력·관리자/팀장 UI | NOT_IMPLEMENTED; 실제 모델 연동 BLOCKED |
| R-DATA32-05 | 기존 승인 대기 자료 분류 및 영향 검토 | NOT_TESTED; 기존 자료 자동 변경 없음 |
| R-DATA32-06 | A32 OQA 및 전체 QA, 운영 적용 | 224/224 backend, tsc/build PASS, browser BLOCKED, 실제 DB0017 미적용 |
R-AI31-02/03: A32 get_session_attachments typed tool 및 첨부 ID/후보/추출값 참조 추가, scope 검증 강화. 첨부 우선 지침 추가; PNG OCR→동명 선택→원 업무 복귀, 업무 기록 도구 완전 전환 및 일반 영속 맥락은 PARTIAL/NOT_TESTED. R-AI31-06/07 및 기존 A21~A31 F/N 의무 유지. A31 postdeploy preservation NOT_VERIFIED 해소 전 release 금지.

## A33 — 통합 요구사항 추적 기준

A33 Owner 원문 §0~§26은 보호된 로컬 A33_OWNER_DIRECTIVE.md에 byte-exact 보존한다. SHA-256: a0db64335a28dfdf81dbf33c293bda307d58b5b795a4e1d6d68c9405e351cf79. 원문 전체를 이 파일이나 GitHub에 복제하지 않는다.

상세 ID·원문 절/행·기존 요구사항 의존성·구현 조건·시험명·상태는 docs/handoff/A33_REQUIREMENTS_MAP.md에서 추적한다. 이 파일은 상세 맵의 색인 역할을 하며 A33 원문을 대체하지 않는다.

| Work Package | 범위 | 대표 요구사항 ID | 기준 상태 |
|---|---|---|---|
| WP01 | AI-first Runtime 및 영속 업무 맥락 | R-AI31-01~08, A33-AI-01~05 | PARTIAL/BLOCKED |
| WP02 | A32 첨부 분석 및 직접 등록 | R-DATA32-01~06, A33-ATT-01~03 | PARTIAL/NOT_TESTED |
| WP03 | 서비스 데이터 감사, CBR 및 원본 근거 | A33-CBR-01~09, A33-EVID-01~03, A33-AUDIT-01~02 | PARTIAL/NOT_IMPLEMENTED |
| WP04 | 채팅 스크롤 및 화면 크기 조절 | A33-UI-01~03, A33-LAYOUT-01~03 | NOT_IMPLEMENTED |
| WP05 | 역할 분리, Master, 공용 메모리 | A33-ROLE-01~05, A33-MASTER-01, A33-MEM-01~02, A33-REVIEW-01 | PARTIAL/BLOCKED |
| WP06 | QC·Cal 물질 제품명 및 Lot | A33-QCLOT-01~06 | PARTIAL/NOT_IMPLEMENTED |
| WP07 | 팀 일정 및 실무 업무관리 | R-WORK-01~03, R-TEAM-01~03, R-SCHED-A27-01~07, A33-TEAM-01~05 | PARTIAL/NOT_IMPLEMENTED |
| WP08 | Dot 능동형 개인 AI | R-PA-01~05, A33-DOT-01~05 | PARTIAL/NOT_IMPLEMENTED |
| WP09 | 총괄 AI 독립 검수 | R-DATA32-03/04, A33-REV-01~05 | PARTIAL/NOT_IMPLEMENTED |
| WP10 | 잔여 결함, 데이터 보호, 통합 QA/배포 | A33-REG-01, A33-DATA-01~02, A33-DEPLOY-01~02, A33-QA-01~02, A33-EXEC-01 | BLOCKED/NOT_TESTED |

위 상태는 A33 기준점의 초기 판정이며, 기능 완료율을 의미하지 않는다. 모든 A33 항목은 baseline에서 A33 구현 커밋/배포가 없고, QA 매트릭스는 PLANNED/NOT_TESTED다. 기존 A21~A32/F05~F12/N01~N10 의무는 유지한다.

**배포 차단:** A31 postdeploy 동적 테이블 row-level 보존은 NOT_VERIFIED, API 원본 볼륨 postdeploy 검증은 NOT_TESTED, 실제 Railway DB는 0016이다. migration 0017은 격리 QA에서만 검증되었다. 실제 보존/백업/복원/호환 gate 없이 Push/배포를 진행하지 않는다.

## A33 WP01/WP02 source audit trace — T01 이전 기준점(역사 기록; T01 갱신은 하단 참조)

정적 감사 결과는 A33_REQUIREMENTS_MAP.md의 WP01/WP02별 근거와 잔여 조건을 참조한다. 요약:
- WP01: R-AI31 Planner 선점/도구 전환/영속 맥락은 PARTIAL/BLOCKED. 현재 JSON CALL planner protocol은 provider-native Tool Calling이 아니며, READ final answer는 server deterministic renderer다. Cross-session context restore는 Planner 경로에 연결되지 않았다.
- WP02: R-DATA32 직접 등록·출처·기본 검증은 구현되어 있으나 독립 reviewer는 미구현. 직접 등록 자료의 REFERENCE 경로가 없고 trusted()에서 전체 제외된다. OCR→PNG/PDF direct registration end-to-end는 NOT_TESTED.
- WP03 dependency: CBR는 기존 승인 ServiceReport 기반 규칙/SQL 엔진이며 Planner tool 및 semantic retrieval은 미구현. Direct records는 reference/trusted 분리 후에만 연결한다.
- WP09 dependency: RECORD_REVIEW job 생성은 있으나 jobs.claim에서 제외되고 independent_review_enabled=false.
- WP10: Railway API volume mount metadata는 확인했지만 실제 STORAGE_DIR mapping/postdeploy hash 및 A31 row-level preservation은 NOT_VERIFIED. 실제 DB 0016, migration 0017 격리 QA만 확인.


## A33-T01 — WP01 Provider-native Tool Calling (2026-11-29)
구현 커밋: 92f54e27b0155dbf205b1da7b4b50682f1a72160; parent bd5c6c0be9041a50361c460bf2a0d2c1e93d0a4d. 기존 R-AI31-02/A33-AI-01/03/04/05에 연결된 실행 세부 태스크이며 새 기능 요구사항을 중복 생성하지 않는다. T01 로컬 구현·검증 COMPLETE, WP01 전체 및 실제 모델은 미완료.
- 기존 17개 서버 Registry 스키마를 정확한 Gemini functionDeclarations/parametersJsonSchema로 변환. 명시적 allowlist, AUTO functionCallingConfig. JSON_PLANNER 호환 경로 유지; GEMINI_NATIVE 별도 protocol, llm_planner_native_enabled 기본 false. Native 실제 호출은 NATIVE_LIVE_BLOCKED (MockTransport만).
- native functionCall 검증 및 기존 executor 연결, 동일 모델 응답 Part 순서/원본 thoughtSignature/선택적 provider ID 유지, 실제 SQL 결과를 functionResponse에 ref와 함께 반환. ID 없는 경우 round/part index/local ToolCall ref 연계. 복수 호출 최대2/round 순차 실행, 기존 최대4 rounds/6 calls/40s trial 상한 유지. DONE/CLARIFY는 기존 서버 계약; native 모드에서 CALL JSON 금지. 최종 READ prose 변경 없음.
- 기존 WorkJob/ToolCall/AgentRun 재사용. 로컬 checkpoint에 실제 모델 응답(이번 시험은 합성), 실행/오류/미실행/폐기 상태, 원본 call/result/ref, progress digest/receipt 기록. 권한 회수 시 user-facing 결과/결정/호출 audit 제거. 재시도 불확실성은 기존 marker/lease/quarantine, checkpoint 자체 지문 변조 검증 강화.
- F06 원본 첫 요청 및 전송된 native transcript 전체 보존, 기존 context.prepare와 exact countTokens/generateContent wire 검증 유지. 동일 실행 자신의 checkpoint digest 변화만 비교 예외(저장 digest는 별도 검증); 다른 현재 맥락 변화는 fail closed. 도구 실패/권한 거부/모호함은 기존 fail closed/NEEDS_INPUT 경로로 종료하고 후속 모델 호출 없음.
- PostgreSQL schema/API/UI/Registry 업무 종류 변경 없음. 승인되지 않은 쓰기/SQL/권한 확대 없음. 신규32/32 + 기존 Gemini17/17 = targeted49/49 PASS(23.38s); 전체 256/256 PASS(103.90s, exit0, dependency deprecation warning1). fresh isolated full12 PostgreSQL 0017/합성 fixtures/Worker. 실제 외부 모델/브라우저/운영 DB/Push/Railway 미실행. 기존 224개 기대값 변경 없음; test_h01_s014 격리 DB allowlist만 추가. QA Worker 종료, DB 보존.
- 실제 provider contract 및 한국어 의도/추론 성능 NOT_TESTED/BLOCKED; 장문 압축된 업무 맥락 복구 일반화, AI 최종 응답, CBR/Web/첨부 업무 전환, UI 및 나머지 WP는 기존 잔여. 신규 tool 등록 시 explicit native allowlist/contract 재검증 필요. 배포 안전 gate 유지. T01에서 후속 태스크 진행 금지.
T01 검증 ID T01-01~12는 A33-AI-01/03/04/05, R-AI31-02/03 및 F06/F07/F08/F10 관련 기존 ID의 세부 시험으로 연결한다. Native 구조 부분만 local verified; A33 전체/실제 추론/배포 완료로 집계하지 않는다. 이전 정적 audit는 baseline 역사 기록.


## A33-T02 추적 (2026-11-29, 기존 ID 연결 — 신규 기능 요구사항 ID 생성 없음)
| 요구사항 ID | 원문 위치 | T02 구현 | 상태 / 시험 / 커밋 / 배포 |
|---|---|---|---|
| A33-AI-01 | §3 L149-176 | AI 최종 응답 계약(objective/claims/segments/completion) + 서버 근거 검증, 실패 시 결정론 대체 | PARTIAL(Mock+DB 검증); T02-01~08,15,16; 3214778; 배포 없음 |
| A33-AI-05 | §3.3 L249-280 | AI 검증 응답과 제한 모드 대체 응답 구분 표시·기록 | Mock 검증 PASS; T02-02,03; 실제 모델 NOT_TESTED |
| A33-CBR-06 | §4.6 L483-530 | 조치→해결 인과 단정, 후속 기록 없음→재발 없음 단정 차단, 미확인 필드 표시 | Mock 검증 PASS; T02-09~11; CBR 연결은 미구현 |
| A33-EVID-01 | §4.3, §5.2 | claim 단위 실제 record_id·field_path·값 결속, 허위 ID 차단 | Mock 검증 PASS; T02-04~07; 원본 팝업은 미구현 |
| A33-CBR-05 | §4.5 L425-482 | 잘린 결과는 PARTIAL+제한 설명 필수, 전체 건수는 SQL 결과 필드 | Mock 검증 PASS; T02-16 |
| A33-AI-03 | §3.1 L177-212 | 등록 도구 출처 분류표, 출처 전용 요청 실행·인용 분리, 미분류 도구 fail closed | Mock 검증 PASS; T02-17~20 |

## A34 — 신규 클라이언트 요구: 전 부서 업무 기록 구조화·DB화·KPI 기반 (2026-11-30 등록, Claude Code 인계)
원문: Owner 2026-11-30 최종 개발지시 §7·§8(원문 Owner 보관, 여기는 비식별 요약). 기존 A33 잔여(WP01~WP10)와 별도 추적. ID 충돌 검사: A34/R-ACT/R-KPI 기존 사용 없음.

| ID | 요구 요약 | 상태 |
|---|---|---|
| A34-ACT-01 | 직원 자연어 보고 → AI가 실제 수행 업무만 활동 후보로 추출(단순 문의·가정·예정 일정은 실적 아님), 한 메시지 복수 활동 분리 | NOT_IMPLEMENTED (기존 SessionWorkRecord rules 추출기는 SR/상담 위주) |
| A34-ACT-02 | 누락 정보만 질문, 미제공 값은 미확인 유지(시간·금액·해결 여부·직원 추측 금지) | NOT_IMPLEMENTED |
| A34-ACT-03 | 편집 가능한 구조화 표 → 직원 확인/승인 → 서버 재검증 → PostgreSQL 확정 저장(관리자 사전 승인 추가 금지) | PARTIAL (SessionWorkRecord 제출 경로 존재, 공통 활동 테이블 없음) |
| A34-ACT-04 | 처리시간 서버 계산(입력 시각 기준), 이동/대기/휴식 분리 | NOT_IMPLEMENTED |
| A34-ACT-05 | 직원 확인·독립 검수·업무 해결 상태 분리, A32 명시형 업로드 예외와 구분 | NOT_IMPLEMENTED |
| A34-ACT-06 | 승인된 활동을 콜/일정/SR/업무와 연결, 동일 사건 중복 실적 방지 | NOT_IMPLEMENTED |
| A34-DATA-01 | 공통 활동 데이터 모델(활동 ID·사례/업무 ID·발생 당시 직원/부서·대면/비대면·시작/종료·원본 참조·버전 이력·공동 수행·복수 장비) — 기존 스키마 대조 후 확정안 Owner 보고 | NOT_IMPLEMENTED (설계 착수 전) |
| A34-DATA-02 | 방문 활동 ≠ 장애 사건(1사건 N방문) 집계 단위 분리 | NOT_IMPLEMENTED |
| A34-DATA-03 | 기존 SR/QC/Cal/콜/일정/거래처/장비/판매 자료 source inventory 대사표(파일·행·추출·후보·저장·연결·검수·검색가능·보류/실패) | NOT_TESTED (실제 자료는 Owner 제공·승인 범위만) |
| A34-DATA-04 | 기존 레코드 수정/삭제 없는 구조화·연결, 중복 차단, 원본 보존, 재시작 복구. 전량 이관/정정은 Owner 승인 | CONFIRMED / 정책 |
| A34-KPI-01 | 확정 활동 SQL 집계(일/주/월/분기/년/사용자 지정, KST)·상세 원본 조회·개인/팀장/경영진 권한별 | NOT_IMPLEMENTED |
| A34-KPI-02 | 콜 접수·배정·대면/비대면 처리·해결·미해결/후속·방문·처리시간·소모품 판매 연결 | NOT_IMPLEMENTED |
| A34-KPI-03 | 미검수·누락 별도 커버리지, NULL 시간 0 계산 금지, 분모·제외 조건·기간 기준 공개 | NOT_IMPLEMENTED |
| A34-KPI-04 | 기술부/학술부/영업부 KPI 후보 — 가중치·목표·평가 산식은 PROPOSED(Owner/클라이언트 확정 전 구현 금지) | OWNER_DECISION_REQUIRED |
| A34-KPI-05 | 상담≠계약, 견적≠매출. 회계/판매 시스템 전체 구축으로 확대 금지 | CONFIRMED / 정책 |
| A34-ORCH-01 | 총괄 AI A: 독립 검수(읽기 전용, WorkJob 재사용, 이상 시 팀장·관리자 알림, 미연동 시 PENDING_AI/NOT_RUN) — 기존 A33-REV-01~05와 연결 | NOT_IMPLEMENTED |
| A34-ORCH-02 | 총괄 AI B: KPI 분석·경영진 보고(정량 사실/AI 해석 분리, 근거 클릭, 자동 인사등급·순위·징계 금지, 법적 검토 기록) | NOT_IMPLEMENTED / 활성화는 Owner 승인 |
| A34-ORCH-03 | 총괄 AI C: Owner 요청형 DB 관리/개발 지원 — OWNER-INTENT-A33-ORCH-01 보존, 기획·추적만, 실행 권한 활성화 금지 | CONFIRMED / 설계만 |

## Claude C01 — WP01 권한 회수 후 과거 답변 근거 재노출 차단 (2026-11-30, 기존 ID 연결: R-AI31-03 · A33-EVID-03 · A33 §4.5)
- 결함: 규칙/제한 모드 경로의 과거 답변(거래처·장비·S/N 포함)이 거래처 권한 회수 후에도 메시지·실행 조회 API로 재노출.
- 수정: `schedule_runtime.referenced_customer_ids` + `historical_visible` 경로 공통 검사. 시험 `tests/test_wp01_scope_history.py` 2건(수정 전 1 FAIL 재현 → 2/2 PASS).
- 상태: IMPLEMENTED · LOCAL_PASS(격리 PG18). DEPLOYED/OWNER_ACCEPTED 아님.

## Claude C02·C07 (2026-11-30, 기존 ID 연결)
- C02 R-AI31-03 / A33-CBR-08: 거래처 전환·후보 선택·특이사항 기록 시 세션 업무 상태(task, pending_calendar, last_models 등) 소실 수정. `tests/test_wp01_context_persist.py` 2건(수정 전 2 FAIL). IMPLEMENTED · LOCAL_PASS.
- C07 A33-UI-01~03: 채팅 자동 스크롤·읽는 중 정지·새 메시지 버튼·전송 실패 표시, 진행 단계 누적 결함 수정. `e2e/a33_chat_scroll.cjs` PC·모바일 LOCAL 브라우저 PASS. A33-UI 상태 NOT_IMPLEMENTED → IMPLEMENTED · LOCAL_PASS(실사이트 미검증).
- Owner 결정 ADR-A33-ROLE-STAFF-01 등록(관리자·팀장 전용 구역 외 전 기능 직원 허용) — 구현은 C11.

## Claude C03~C05 (2026-11-30, 기존 ID 연결)
| ID | 변경 | 상태 |
|---|---|---|
| A33-CBR-01/03/05/06 | `search_failure_cases` Planner 도구(단계별 검색·SQL 전체 집계·완료≠해결·미확인) | IMPLEMENTED · MOCK_PASS · LOCAL_PASS (실제 모델 NOT_TESTED) |
| A33-CBR-02 | 모델 동일 판정 model_identity 재사용, 유사명은 RELATED_MODEL 단계로만 | LOCAL_PASS |
| A33-CBR-04 | 증상 표현은 AI가 사전 코드 선택(정규식 추가 없음). 의미 벡터 검색 없음 | PARTIAL |
| A33-CBR-07 | 직원 직접 등록 자료 참고 검색 | NOT_IMPLEMENTED(승인 사례만 반환, 제외 사실 표시) |
| A33-CBR-08 / A33-EVID-01 | case_state 순번·report_id 영속, 재로그인 복원, 권한 재필터 | LOCAL_PASS |
| A33-EVID-02/03 | 채팅 내 원본 모달·매 클릭 서버 ACL·모바일 | LOCAL 브라우저 PASS(실사이트 미검증) |
| A33-AI-03 | Registry 21개(CBR 읽기 2종 추가), JSON 계획 계약 스키마 압축 | LOCAL_PASS |
| A33-AUDIT-01/02 · A34-DATA-03 | `scripts/audit_service_reports.py` 읽기 전용 단계 수량 감사 | IMPLEMENTED · LOCAL_PASS(합성). 운영 실행 BLOCKED(Owner 실행 필요) |
| A33-LAYOUT-01~03 | 패널 크기 조절·저장·초기화·접기(PC), 모바일 유지 — `e2e/a33_layout_resize.cjs` | IMPLEMENTED · LOCAL 브라우저 PASS |
| A33 §15 (WP04/검색 UI) | 서버 검색형 거래처·장비 선택(SR/QC/Cal 화면) — test_c09_lookup, e2e/a33_pickers | IMPLEMENTED · LOCAL_PASS. 일정·업무 기록·직접 등록 화면 적용 잔여 |
| A33-ROLE/MEM/QCLOT · A34-DATA-01 | migration 0018 묶음 설계안 `docs/design/0018_SCHEMA_PROPOSAL.md` | PROPOSED · OWNER_DECISION_REQUIRED |
| A33-ATT-02 / A33 §19(Cal 첨부→장비 목록 답변, 동명 거래처 맥락 유실) | test_c10_attachment_resume, DEMO 답변 첨부 우선 표시, 숫자형 모델 장비 줄 오차단 수정 | LOCAL_PASS(제한 모드). AI 경로 실제 모델 NOT_TESTED |
| A33-LAYOUT-01 (Owner 2026-11-30 실사이트 요청) | 좌측 메뉴↔대화 목록 경계 세로 크기 조절(저장·초기화, 목록 없는 화면에서 숨김) — e2e/a33_sidebar_split | LOCAL 브라우저 PASS |

## Owner 2026-11-30 실사이트 요청 (기존 ID 연결)
| ID | 변경 | 상태 |
|---|---|---|
| A33 §19(도구 있는데 등록 불가 답변)·R-SCHED | '일정에 A, B, C 등록' 인식·복수 거래처 다건 등록·사유 표시·중복 차단 | LOCAL_PASS(제한 모드) |
| R-CHAT(세션 관리) | 대화 삭제(목록·조회·이어쓰기 제거, 원본 감사 보존) | LOCAL_PASS |
| A33-LAYOUT | 좌측 메뉴 목록 독립 스크롤, 메뉴명 '캘린더' | LOCAL 브라우저 PASS |
| A33-TEAM-01/02 | 업무 현황 = 팀원별 D-1/D-day/D+1 한 줄 일정(캘린더 데이터 동일) | LOCAL 브라우저 PASS · 팀장 전용 범위는 0018 이후 |
| A33 §6.2 / A33-DOT-02·04 | 방문 전 자료 준비(prepare_visit 도구 + 08시 브리핑 체크리스트·타 거래처 사례) — test_c16_visit_prep | IMPLEMENTED · MOCK/LOCAL_PASS. 운영 AI-first 꺼짐 시 채팅 도구 미사용 |
| A33-MASTER-01 / A33-ROLE-04 / A33 §12 | 직원 신규 거래처·장비 직접 등록(제출 즉시 중복 검사 후 반영, 동명 거래처는 직원 확인+지역 필수, 기존 Master 정정은 승인 유지). Gemini 안내문의 'QC·Cal·SR 관리자 승인' 문구 수정(A33 §19). 기존 A15 기대값(신규도 승인) 시험 3곳 SUPERSEDED 갱신 — test_c12_direct_master | IMPLEMENTED · LOCAL_PASS. Excel 일괄 업로드(§12.2)는 잔여 |
| ADR-OWNER-20261130-DIRECT-CHAT · R-AI31-01/02 · A33-AI-01/03/04 | 직접 대화형 에이전트(일반 지식 + 회사 DB 도구 + Claude 웹검색 준비), 줄임말 거래처 해석 — test_direct_agent 6 | IMPLEMENTED · MOCK_PASS. 운영 배포는 Owner 확인 대기(회사 DB 조회 결과의 외부 모델 전송 방식 변경) |
| A19 §6 / A3-9·10 / ADR-012·050 | 직접 AI 채팅(Gemini) 실제 웹 검색 도구 web_search — 체크박스·서버 활성 분리, 정제 질의 별도 Native grounding 호출, 웹검색 결과/회사 DB 구분, 실패·결과 없음 명시, MOCK 표시 — test_gemini_web_search 8 | IMPLEMENTED · MOCK_PASS. 실제 grounding NOT_TESTED(이 환경 Native 키 미주입). 운영 활성 `GEMINI_WEB_SEARCH_ENABLED=true` 는 Owner 무료 등급 확인 후(PROPOSED) |

## OD — Owner 확정 결정 2026-12-03 (ADR-OWNER-20261203-OD, `OWNER_APPROVED_PLAN_2026-12-03.md`)
| ID | 요구 | 상태(2026-12-03 실측) |
|---|---|---|
| OD-01 | Hermes 운영·약관 해결 완료(재검증 없음), 직원 자동 위임은 비활성 유지 | CONFIRMED · 위임 도구 없음(직원 에이전트 도구 목록에 Hermes 호출 없음) |
| OD-02/04 | Hermes 자율 데이터 운영 후 보고, 사전 승인 경계(스키마·영구삭제·코드/배포·계정/보안/과금) | PENDING — 현재 운영 Hermes 는 읽기 3종+propose_task 만(DEPLOYED f193cef). 자율 쓰기는 OD-09 백업·복구·권한 검증 후 |
| OD-03 | Hermes 업무 채팅 원문 독립 검수(개인 기억·업무 외·인증정보 제외) | PENDING — 도구 미구현, 활성화 전 직원 고지·외부 전송·감사·분리 확인 필요 |
| OD-05 | Hydrogen·모델 분리 반려 | CONFIRMED(구현 안 함) |
| OD-06 | 기억·스킬·평가 분리, Raw 3개월 미리보기만 | PENDING(RQ-01·RQ-03·Raw 미리보기 미구현) |
| OD-07 | 초기 적재/신규 판독 분리, 정본 ID·개정 보존, R2 수정 선행 | R2: LOCAL_PASS(재처리=같은 계보 새 버전, 승인=정본 개정·감사 전후값, 반려 계보 비연속, 옛 버전 되돌리기 차단, 직접 등록은 개정 경로로 유도). 운영 미배포 |
| OD-08 | 팀장 지정·공용 메모 메뉴 복원, 실제 역할 기준 지시 판별, 개인 메모 분리 | PENDING(P4) |
| OD-09 | Claude Pro·Extra Usage OFF·동시 1·토큰 절감·백업/복구/롤백·보고 | PARTIAL — Pro 연결·동시 1·Extra OFF(Owner) DEPLOYED/LIVE(Owner 화면). 토큰 절감 DEPLOYED(Owner 점검 30,995). 백업·복구·롤백 격리 훈련 LOCAL_PASS(`docs/design/BACKUP_RESTORE_PLAN.md`, `deploy/backup/restore_drill.py`). 운영 볼륨 백업 0건·일정 없음 — 플랜 확인·비용 승인 대기. 일일 보고 PENDING |
| OD-10 | P1~P5 순서, 2026-12-31 목표 | CONFIRMED |
| PILOT-MAN-01 | 한글 지침서·사용자 매뉴얼 파일럿 수입·검색(빈 페이지 허용·버전·Master 기준 모델·검색 순위·구버전 오표시 방지, HWP·docx 직접 추출, DUP-01 본문 유사도, 제목 추출) | DEPLOYED — 1단계 `be8947f`, HWP·docx·DUP-01(0.8, PROPOSED) `253971c`, 제목 추출(PROPOSED)·검색 `source_file` 12-09 배포. 시험 `test_pilot_manual_stage1`·`test_pilot_office_formats`·`test_pilot_manual_dup`·`test_pilot_manual_title`. 실자료 운영 적재는 Owner 수행(제조사 자료 저작권 확인 후). SUPERSEDED 검색 제외·계보 필드·2단계 색인은 PENDING(Owner 결정 필요). 상세 `04_구현현황_STATUS.md` 12-08·12-09 절 |


## v2.4 (Owner 2026-12-15) 추적 — 정본 `docs/spec/PROJECT_SPEC_v2.4.md`
| ID | 요구 | 상태(2026-12-15) | 근거·시험 |
|---|---|---|---|
| V24-C3/C18 | SR Gemini 등록 즉시 DB + Hermes 사후 검수(항상), 문제 시 등록 직원 에이전트 탭 확인 요청 | DEPLOYED(ab19ad2) | `post_review.py` · `test_post_review.py` |
| V24-C24 | Gemini 조직 하루 10달러 상한, 웹 검색 포함, 상한 후 무료 전환 | DEPLOYED — 무료 키 미설정(K4) → 상한 후 차단 | `gemini_budget.py` · `test_gemini_budget.py` |
| V24-C20 | 웹 검색 항상 켜짐 | DEPLOYED(운영 web_search_enabled=true 확인) | `config.py` · `test_gemini_web_search.py` |
| V24-C19 | 맥락 요약 압축·화면 표시, 원문 보존 | DEPLOYED | `harness/compaction.py` · `test_compaction.py` |
| V24-C21 | 업무 현황 팀 전체 일정(일반 팀원 외근·휴가만) | DEPLOYED — 팀장 상세 범위 Owner 확인 필요 | `/api/team/week` · `test_team_week.py` |
| V24-C17 | 의미 기반 사례 검색(필수) | DEPLOYED(임베딩 파일 캐시, migration 없음) — 실제 임베딩 호출은 운영에서 미확인 | `semantic.py` · `test_semantic_search.py` |
| V24-C16 | 엔지니어 배정 추천(거리+이동 시간, 전원 정렬, 배정 담당 에이전트 탭) | DEPLOYED(직선거리 추정) — 배정 담당 미지정·좌표 미입력이면 보내지 않음 | `assignment.py` · `test_assignment.py` |
| R-MAP-01(v2.3 유지분) | 동일 모델 보유 거래처 거리순 5곳 | LOCAL_PASS | `assignment.nearby_same_model` · `test_assignment.py` |
| V24-C23 | 선제 안내(에이전트 탭, Gemini) | DEPLOYED — 알릴 항목·시점 Owner 미정 | `harness/proactive.py` · `test_proactive_guide.py` |
| V24-A5 | 웹 검색 모순 표시(실제 경로) | LOCAL_PASS | `gemini_web._internal_units` · `test_gemini_web_search.py` |
| V24-D3 | site_api 차단 경로 우회 보완 | DEPLOYED — 허용 목록 전환은 Owner 결정 | `test_sr_split_dealer.py` |
| V24-C22 | Lot 비교 | 보류(Owner) | — |

## 통합 지시서 PHASE 1 (2026-12-16 Owner 예약 지시) — 기존 v2.4 ID 연결, migration 없음
| ID | 지시서 | 요구 | 상태 | 근거·시험 |
|---|---|---|---|---|
| FX-P1-SAVE | §2 | 저장 제안 → 명시 승인 후 정확한 내용만 저장, 웹 우회 차단 | LOCAL_PASS | `memory_tools.py` · `test_save_consent.py` · `test_owner_20261207/08.py` |
| FX-P1-BUDGET | §3 | 예약→정산→해제, 동시 호출 상한 초과 없음 | LOCAL_PASS | `gemini_budget.py` · `test_budget_reservation.py` |
| FX-P1-PR | §4·§5·§9.5 | 사후 검수 실행 보장·개정 일치·근거 메시지 범위 | LOCAL_PASS | `post_review.py` · `test_post_review.py` |
| FX-P1-FACT | §6 | 회사 DB 주장 대조(번호·건수·완료), 출처 유형 구분 | LOCAL_PASS(MOCK 모델) | `harness/fact_check.py` · `test_direct_agent.py` |
| FX-P1-SEC | §7 | Next.js 지원 패치·의존성 취약점 0 | LOCAL_PASS(npm audit 0, build) | `frontend/package.json` |
| FX-P1-MEM | §8.1·§8.2 | 요약 근거 참조·무효화·재구성, 전달된 공용 기억 최신 연결 | LOCAL_PASS | `harness/freshness.py` · `test_compaction.py` |
| FX-P1-SEM | §8.3 | 모델 키 통일, 캐시 메타·신선도, 큐 색인, 방식 표시, 복합 검색 | LOCAL_PASS(MOCK 임베딩) | `semantic.py`·`kgraph.py`·`names.py` · `test_semantic_search.py` |
| FX-P1-WEB2 | §9.2 | 웹 이중 검수 단계 구분, 독립 재검색 없으면 OK 불가 | LOCAL_PASS | `hermes_verify.py` · `test_owner_20261207.py` |
| FX-P1-ASSIGN | §9.3 | 직무 구분·충돌·동선·좌표 미확인·변경 시 재추천 | LOCAL_PASS | `assignment.py` · `test_assignment.py` |
| FX-P1-CAL | §9.4 | 일정 화면 역할별 노출 점검 | CONFLICT — Owner 확인 필요(캘린더 상세 전 직원 공개 vs 12-15 업무 현황 '외근·휴가만') | `api/team.py` |
| FX-P1-QC | §9.1 | 직접 등록 QC/Cal 검수 상태와 통계 반영 분리 표시 | LOCAL_PASS(기존 화면 확인, D5 Owner 결정 유지) | `direct-records/page.tsx` |

## 통합 지시서 PHASE 2 (2026-12-16) — Hermes 학습·자율 개선, migration 없음
| ID | 지시서 | 요구 | 상태 | 근거·시험 |
|---|---|---|---|---|
| FX-P2-CYCLE | §11·§13 | 사건 1건 전체 순환(등록→검수→질문→정정→재검수→사례 지식→다른 직원 검색→피드백→분류·교정→회귀→효과) | LOCAL_PASS(MOCK Hermes 호출) | `test_hermes_learning.py::test_one_case_through_the_whole_learning_cycle` |
| FX-P2-MEM | §12 | 목적별 기억(개인·공용·운영·평가) 분리, 버전·근거·상태 | LOCAL_PASS — 개인·공용은 기존, 운영=HERMES_OPS, 평가=regression_cases | `hermes_learning.py` |
| FX-P2-TOOLGAP | §14 | 도구 공백 탐지·구조화 제안·단계·개발 명세 | LOCAL_PASS — 개발 시스템 자동 연결 없음(명세 복사) | `tool_gap_signals`·`set_stage`·`dev_spec` |
| FX-P2-SKILL | §15 | 스킬 버전·이유·오류 사례·격리 평가·Owner 승인·복구 | LOCAL_PASS — 평가는 Hermes 기록(자동 하네스 아님) | `skill_*` · `test_hermes_learning.py` |
| FX-P2-FB | §16 | 피드백 7종 → 원인 10종 분류 → 조치·회귀 사례·반복 평가 | LOCAL_PASS | `give_feedback`·`classify`·`repeats` |

## 통합 지시서 PHASE 3 (2026-12-16) — 채팅 경험, migration 없음
| ID | 지시서 | 요구 | 상태 | 근거·시험 |
|---|---|---|---|---|
| FX-P3-MD | §17.1 | Markdown·GFM 표·코드·목차·접기·복사·다운로드, 위험 HTML·링크 차단 | LOCAL_PASS(build·브라우저 확인은 QA 보고) | `Markdown.tsx` |
| FX-P3-MODE | §17.2 | 빠른·상세·보고서 모드(검증 우회 없음) | LOCAL_PASS(MOCK 모델) | `test_chat_ux.py::test_answer_mode_*` |
| FX-P3-STOP | §17.3 | 생성 중단·부분/완료/실패 구분·재실행 없음·이어쓰기·재시도 | LOCAL_PASS(MOCK 모델) | `test_chat_ux.py::test_cancel_*`·`test_late_cancel_*` |
| FX-P3-CHART | §20 | DB 계산 그래프·조건·표본·근거·데이터 없으면 미생성 | LOCAL_PASS | `charts.py` · `test_chat_ux.py::test_make_chart_*` |
| FX-P3-DOC | §21 | XLSX·DOCX·PPTX·PDF·MD 실제 파일·본인만·DB 미등록 표시 | LOCAL_PASS | `docgen.py` · `test_chat_ux.py::test_make_document_*` |
| FX-P3-IMGIN | §18 | 원본 이미지 직접 판독 vs OCR 비교·정답셋 평가 | PENDING — 실자료 정답셋 필요(외부 전송 범위 Owner 확인) | — |
| FX-P4-IMGGEN | §19 | 이미지 생성 | IMPLEMENTED·MOCK_PASS — 운영 BLOCKED(유료 이미지 모델 Owner 승인 전 미활성) | `imagegen.py` · `test_imagegen.py` |
| FX-P4-G4 | §22 | Gemini 4 비교 | 하네스 MOCK_PASS — 실제 비교 BLOCKED(신규 유료 호출 Owner 승인 대상) | `scripts/model_compare.py` · `test_model_compare.py` |

## 통합 지시서 PART D (2026-12-16) — 실무 화면, migration 없음
| ID | 지시서 | 요구 | 상태 | 근거·시험 |
|---|---|---|---|---|
| FX-PD-NAV | §23 | 오늘·AI 채팅·거래처·기록·일정 메뉴, 기존 주소 호환 | LOCAL_PASS(tsc·build) | `components/Shell.tsx` |
| FX-PD-CALL | §25 | 콜 접수→배정→처리→결과·해결→SR 연결→종결, 통계, 종결≠해결 | LOCAL_PASS | `calls.py`·`/calls` · `test_calls.py` |
| FX-PD-ROLE | §24 | 역할별 첫 화면 | PARTIAL — 기존 화면 조합, 전용 화면 미구현 | — |
| FX-PD-STATUS | §26 | 검수·등록·통계 상태 표시 정합성 | PARTIAL — Hermes 배지·품질 평가 고정 문구 수정, 나머지 화면 UAT 점검 | `ChatBubble.tsx`·`api/quality.py` |
| SV-01 | Owner 2026-12-18 | 고객사 관리자 계정(직원 업무 기록 점검용, 조회 전용) | IMPLEMENTED·LOCAL_PASS — 역할 `SUPERVISOR`(migration 없음, users.role 제약 없음). 직원 계정 화면에서 역할 선택. 개인 AI 에이전트 없음. 서버 공통 검사(`security.current_user`)가 `/api/auth/`·`/api/oversight/` 밖의 모든 API 를 403 `SUPERVISOR_READ_ONLY` 로 거부, 화면은 현황·내 계정만. 동료 선택·질문 대상·팀원 현황에서 제외 | `security.py`·`api/users.py`·`Shell.tsx`·`tests/test_oversight.py` |
| SV-02 | Owner 2026-12-18 | 직원별 AI 활용률·DB 저장량 일·주·월 한 화면 | IMPLEMENTED·LOCAL_PASS — `/oversight`: 기간 합계·이전 기간 대비, 추이(14일·8주·6개월, 지표별 막대 2개·표 보기), 직원별 AI 요청·사용일/평일·DB 도구·저장 도구·저장 기록(유형별)·점검 신호. 대화 내용·대화 제목은 집계·표시하지 않음(횟수만) | `oversight.py`·`api/oversight.py`·`app/oversight/page.tsx` |
| SV-03 | Owner 2026-12-18 | 직원별 작성 내용 요약(한 화면) | IMPLEMENTED·LOCAL_PASS — 직원 선택 시 서비스리포트(증상·조치·결과, 빈칸 표시)·업무 활동(확인 여부)·콜·거래처 메모·상담·일정을 저장된 칸만 줄여 표시(AI 생성 요약 아님, 외부 전송 없음). 열람은 감사 기록(`oversight.staff_view`, 내용 없음). OWNER_ACCEPTED 대기 | 같은 파일 |
| MN-01 | Owner 2026-12-18 | 장비 매뉴얼을 다른 직원도 등록 | IMPLEMENTED·LOCAL_PASS — 직원용 `/manuals`(장비 매뉴얼·파라미터): 업로드(PDF·DOCX·HWP·XLSX·XLS, 사용 허락 확인) → worker 글자 추출·자동 검수 → 검수 통과(VERIFIED)면 올린 직원이 '등록' 확정(검수 소견 건은 관리자 검수 화면). 등록 자료는 전 직원 목록·쪽 보기·원본 내려받기, AI 매뉴얼 검색 조각 생성. 감사 `manual.register`·`manual.view_original`. 관리자 기존 경로 유지 | `api/manuals.py`·`app/manuals/page.tsx`·`tests/test_manuals_staff.py` |
| MN-02 | Owner 2026-12-18 | 탭이 여러 개인 엑셀을 캡처한 듯한 이미지 여러 장으로 | IMPLEMENTED·LOCAL_PASS — 매뉴얼 유형 엑셀은 시트(탭)·45행 묶음마다 PNG 1장(열 머리 A,B…·행 번호·제목 띠) + 모든 셀 글자를 쪽 글자로 저장(검색·AI 근거). 제목=파일명, 파일명·본문에 parameter/파라미터 → 종류 '시약 파라미터'. 빈 시트 제외, 이미지 열 26개·120장 상한(글자는 전체) | `ingest/sheet_render.py`·`ingest/worker.py`·`integration.process_pdf_document` |
| MN-03 | Owner 2026-12-18 | 장비별 시약 PARAMETER DB 구조(구조만 먼저) | **DEPLOYED(운영 DB 0021, `3f5916f`)** — 2026-12-18 14:35 UTC 사전 백업 덤프 17.0MB(표 85·행 120,007, 0020 시점)·임시 클러스터 복원 시험 통과 후 적용, 보존본 `_backups/premigration/0020-to-0021-*` · IMPLEMENTED·LOCAL_PASS(격리 PG18: upgrade·downgrade·재upgrade, 제약 시험) · Owner 2026-12-18 '백업도 니가 하고' → migration 직전 자동 백업·복원 시험 통과 시에만 적용(`scripts/pre_migration_backup.py`, start.sh) — migration 0021: `reagent_parameter_sets`(장비 모델×검사 항목×시약×버전, 상태 PROPOSED/ACTIVE/SUPERSEDED/VOID, ACTIVE 는 승인 필수·모델·항목·시약당 1개, 이전 버전 보존, 원본 엑셀 시트·쪽·등록 매뉴얼 추적) + `reagent_parameters`(항목 이름·원문 값·숫자 값·단위·원본 행/열, 묶음 안 순번 고유). 가져오기·화면·AI 도구는 아직 없음(다음 단계) | `alembic/versions/0021_reagent_parameters.py`·`models.py`·`tests/test_reagent_parameters.py` |
| SV-04 | Owner 2026-12-21 | 고객사 관리자도 Owner 처럼 기록·일정·관리·데이터 품질 접근, Hermes·SR 전산화본 가져오기·SR 거래처 후보·SR OCR 재분석은 완전 제외 | **DEPLOYED(`7e58411`, Railway 변수 STAFF_DATA_INTEGRATION·MANUAL_AUTO_REGISTER=true)** · IMPLEMENTED·LOCAL_PASS — 조회(GET)는 '조회 전용 관리자'(DB 와 분리된 사본 role=ADMIN, DB 역할은 SUPERVISOR 그대로), 쓰기는 본인 비밀번호·로그아웃만(403 SUPERVISOR_READ_ONLY), 조회 요청 DB 세션은 flush 단계에서 감사 기록 외 변경 차단. 제외(조회도 403 SUPERVISOR_EXCLUDED): `/api/admin/hermes`·`/api/admin/sr-transcript`·`/api/admin/sr-reprocess`·`/api/admin/sr/`·채팅(`/api/sessions`·`/api/v1/agent`·`/api/personal-agent`·`/api/me/`)·웹검색 기록·대화 압축 요약. 품질 평가 사례의 대화 원문·실행 계획, 대화 출처 후보의 근거 줄은 가림. 화면: 기록·일정·관리·데이터·품질 메뉴 + 조회 전용 안내, 그 밖의 주소는 현황으로 이동(브라우저 17화면 4xx 0) | `security.py`·`api/quality.py`·`api/candidates.py`·`Shell.tsx`·`tests/test_oversight.py` |
| DI-01 | Owner 2026-12-21 | 모든 직원에게 데이터 통합 관리 권한 전부 | **DEPLOYED(`7e58411`, Railway 변수 STAFF_DATA_INTEGRATION·MANUAL_AUTO_REGISTER=true)** · IMPLEMENTED·LOCAL_PASS — 설정 `STAFF_DATA_INTEGRATION`(운영 true): 업로드·배치·문서·매핑·재검증·폴더 가져오기·후보 검수/정정/승인/일괄 승인·원본 쪽 열람·원본 확인 표시를 직원도(`require_data_manager`). 메뉴 '데이터 통합 관리' 전 직원 표시. 감사 기록 유지. 끄면 기존(관리자만) | `security.can_manage_data`·`api/imports.py`·`api/integration.py`·`api/candidates.py`·`tests/test_staff_data_integration.py` |
| DI-02 | Owner 2026-12-21 | 직원이 장비 매뉴얼 입력 → Hermes 가 DB 저장 | **DEPLOYED(`7e58411`, Railway 변수 STAFF_DATA_INTEGRATION·MANUAL_AUTO_REGISTER=true)** · IMPLEMENTED·LOCAL_PASS — 설정 `MANUAL_AUTO_REGISTER`(운영 true): 자동 검수 통과 매뉴얼·SOP·파라미터는 클릭 없이 등록(승인자=올린 직원, 감사 `manual.auto_register` via=worker|hermes_read). 검수 소견 건은 Hermes 판독 대상에 매뉴얼 추가(표지 제목·모델·버전) → 판독 후 통과하면 자동 등록, 아니면 검수 화면 | `manual_autoreg.py`·`ingest/worker.py`·`hermes_reader.py` |
| DI-03 | Owner 2026-12-21 | 필요할 때 추출해 Gemini 가 확인하고 답 | **DEPLOYED(`7e58411`, Railway 변수 STAFF_DATA_INTEGRATION·MANUAL_AUTO_REGISTER=true)** · IMPLEMENTED·LOCAL_PASS(모의 도구 시험) — 직원 AI 채팅 도구 `read_manual_page`(등록 매뉴얼 쪽 전체 글자, 엑셀은 시트 이미지 1장의 모든 셀, 최대 3쪽) + `search_manuals` 엑셀 위치 표시('엑셀 N번째 시트 이미지'). 지침: 매뉴얼·파라미터 질문은 검색 → 필요하면 쪽 전체 읽기 → 확인한 값만, 제목·위치 출처. 실제 Gemini 응답은 운영 확인 필요 | `harness/tools.py`·`harness/direct_agent.py` |
| SV-05 | Owner 2026-12-21 '쓰기도 허용' | 고객사 관리자 쓰기 권한 | **DEPLOYED(`477f06e`)** · IMPLEMENTED·LOCAL_PASS — SV-04 의 조회 전용을 해제: 허용 범위(기록·일정·관리·데이터 품질)에서 관리자와 같은 등록·승인·수정. 제외 화면(Hermes·SR 전산화본·SR 거래처 후보·SR OCR 재분석·채팅)은 쓰기도 403. 직원 계정은 STAFF 만 생성·수정·비밀번호 초기화(관리자·고객사 관리자 권한 부여·관리자 계정 변경 403 SUPERVISOR_LIMIT — 권한 상승으로 제외 화면에 닿지 않게). 요청 처리는 DB 와 분리된 관리자 사본(DB 역할 SUPERVISOR 유지), 감사 기록은 본인 명의. 대화 원문 가림 유지 | `security.py`·`api/users.py`·`users/page.tsx`·`tests/test_oversight.py` |
| VAL-01 | Owner 2026-12-21 | 검증 ENT-04: 분류명(생화학분석기 등) 빠진 같은 모델은 추론해 통과, 다른 모델(BS-360S≠BS-360E)은 불일치 | **LIVE_PASS(`930b5c4`, 12-21 Owner 재검증 후 운영 ENT-04 1→0건, 읽기 전용 review-queue)** · DEPLOYED(`477f06e`) · IMPLEMENTED·LOCAL_PASS — `names.same_model`(한글 분류명·괄호·쉼표 제거 후 모델 코드 비교, 공백·하이픈 무시, 끝 글자까지 일치해야 함, 분류명만 적힌 경우는 추론 근거 없음). 엑셀 SR(`integration.identify_record`)·사진/PDF SR(`identify.resolve_device`) 모두 적용, 일치 시 `model_inferred`(등록 모델로 보완) 기록·ENT-04 없음. 모델로 후보 찾기도 분류명 무시. 기존 막힌 후보는 '미연결 이력 재검증'으로 다시 검증 — `930b5c4`: 재식별을 건너뛰는 후보(대화 출처·장비 확인됨)의 저장된 불일치도 재검증 때 새 규칙으로(운영 1차 재검증 후 ENT-04 1건 잔존 원인). Hermes 호출 없이 검증 단계에서 즉시 추론(비용 0) | `names.py`·`integration.py`·`identify.py`·`tests/test_model_inference.py` |
| HL-01 | Owner 2026-12-22 "대기 건 전부 연결, 거래처는 OCR 추정치로, 미등록이면 직접 등록" | `app/sr_link.py` · owner_action `link_pending_sr` — 원문 병원명 연결 → 새 거래처 등록(MC 이력) → 승인, 승인된 리포트 빈 장비 연결. 하나로 정할 수 없으면 후보와 함께 Hermes 판단 요청. 새 등록은 Owner 지시 중에만 | `tests/test_sr_link.py` 5건 | 구현·합성 시험, 운영 실행은 Owner 지시 대기 |
| HL-02 | Owner 2026-12-22 Hermes 채팅창 확대·줄간격 | `app/hermes/page.tsx`·`globals.css`(대화 넓게 버튼), `Markdown.tsx`(빈 줄 겹침 제거 — 직원 채팅 공통) | Chromium 화면 확인(PC·휴대폰) | 구현 |
| HL-03 | Owner 2026-12-22 채팅 안 도식 | `components/Diagram.tsx`(mermaid, strict, 외부 주소 차단, 실패 시 원문) · Hermes 안내문 | Chromium 화면 확인 | 구현, 실제 Hermes 도식 응답 미확인 |
| HL-04 | Owner 2026-12-22 "Gemini 가 이미지 출력이 안 되면 Hermes 가 만들어 채팅창에 바로" | 원본 시트·쪽 이미지: `harness/material_tools.py` `show_source_pages`(등록 매뉴얼·공용 지식 원본만). 새 그림: mermaid·svg 직접 작성, 못 하면 `ask_hermes(kind=MATERIAL)` → Hermes 답이 같은 채팅에 자동 표시(`useHermesWait`), PNG 저장 | `tests/test_material_tools.py` 3건, Chromium 화면 확인 | 구현, 실제 Gemini·Hermes 호출 미확인. 사진형 이미지 생성(유료 모델)은 계속 미활성 |
| HL-05 | Owner 2026-12-23 "DOC-0065·0067 을 이미지로 저장, 원할 때마다 Gemini 가 이미지를 직원에게" | `ingest/sheet_office.py`(LibreOffice: 시트별 인쇄영역·서식 그대로 PNG), `sheet_render.py`(긴 시트·변환 불가 시 표 그리기, 여러 줄 셀 오류 수정), Hermes `make_sheet_images`, `show_source_pages(query=검사명)`, `SHEET_IMAGE_DOCS`(worker 시작 때 1회), 조회 `ops/readonly/sheet-images` | `tests/test_sheet_images.py` 4건(합성) | 구현, 실제 Gemini 호출은 직원 사용 시 확인 |
| OR-01 | Owner 2026-12-23 "온라인 접수 만들기"·"온라인접수들을 실시간으로 볼수있는 탭 … 자기가 처리하겠다고 클릭하면 바로 일정칸으로"·"접수서 엑셀로 양식" | 0022 `service_requests`, `app/service_requests.py`, `app/request_form.py`(엑셀 양식·읽기), `api/service_requests.py`, 화면 `/request`(공개)·`/requests`(실시간 5초)·`/dashboard?request=`(일정 등록) | `tests/test_service_requests.py`, `tests/test_request_form.py`, 로컬 브라우저 흐름 확인(합성) | 구현·배포(공개 켜짐), S/N 제외·사전 방문·직원 배정 추가(0023). Hermes 사전 검토 메모·신청자 AI 안내(0024, 모의 응답으로 시험·실제 Hermes 미검증). 보유 기간은 Owner 확인 |
| OR-02 | Owner 2026-12-23 "일정등록하고나서 이 화면에서 어떻게 처리해야할지 먼저 선제적으로 알려주게끔" | `app/request_plan.py`, `GET /api/service-requests/plans`, `components/RequestPlans.tsx`, `harness/proactive.py` | `tests/test_request_precheck.py`(진행 안내), 로컬 브라우저 흐름(합성·모의 Hermes) | 구현 |
| OR-03 | Owner 2026-12-23 "입고수리 체크부분 버튼 … 접수자에게도 안내 … 모든직원들이 인지하게끔" | 0026 `repair_in_at`·`repair_in_by`, `POST /api/service-requests/{id}/repair-in`, `components/RepairNotice.tsx` | `tests/test_request_precheck.py`(입고수리), 로컬 브라우저 흐름(합성) | 구현. 신청자 안내는 상태 화면(자동 문자·메일 없음) |
| OR-04 | Owner 2026-12-25 "헤르메스가 'GEMINI와 직원이 하는 대화'를보고 지속적으로 자기개선적 학습 … 재귀개선 … 불만족한 직원들의 반응을 보고 … 지속적으로 개선" | `app/answer_coach.py`(신호 감지·Hermes 검토·규칙·성적표), `direct_agent`(규칙 적용)·`runtime`(답변별 규칙 기록), `/api/admin/hermes/answer-rules/*`, `components/AnswerCoach.tsx`, 운영 조회 `answer-coach` | `tests/test_answer_coach.py`(Hermes 응답은 모의) | IMPLEMENTED — 실제 Hermes 판단 품질은 운영 기록으로 확인 필요 |
| HT-602 | Hermes 제안 "직원 AI 응답 실패(GEMINI 503·400) 자동 재시도와 원인 기록"(Owner 승인 2026-12-25) | `direct_agent`(`BUSY_WAITS`·`_error_text`), `runtime`(실패 사유·호출 기록), `hermes_learning.tool_gap_signals`, 운영 읽기 `chat-failures` | `tests/test_ht602_busy_retry.py`(모의 503·400) — 실제 Gemini 혼잡 때의 동작은 미확인 |
| ACT-SETUP | Owner 2026-12-30 "신규거래처 세팅에 대한 업무활동 기록을 거래처등록과 동시에 입력되게" | `app/setup_activity.py`, `api/master_changes.py`, `work_tools`(`setup_*`·SETUP 보충), `hermes_owner_actions.setup_customer`, `components/MasterChange.tsx` | `tests/test_setup_activity.py`(카드·채팅·Hermes, 합성 Mock), 로컬 Chrome |
| OR-05 | Owner 2026-12-30 "온라인 접수건에 대해서 담당자를 복수로 선택가능하게 … 설치요청 / AS요청 건인지 구별해서 등록되게 신청서양식만으로 판단되고 처리목록에 나타나게" | 0027 `co_handlers`, `app/service_requests.py`(`assign`·`team`), `components/ServiceRequests.tsx`(`AssignButton`). 양식으로 구분하던 부분은 OR-06 으로 대체 | `tests/test_service_requests.py`·`tests/test_request_form.py`, 로컬 Chrome |
| OR-06 | Owner 2026-12-30 "기존 양식은 변동없이 AS인지 설치인지 온라인접수창에서만 확인 … 단독으로 AI가 분석" | `app/request_precheck.py`(`_type`·`type_state`·`fill_types`), `components/ServiceRequests.tsx`(`TypePill`·`RequestMemo`), `app/requests/page.tsx`. 신청 양식은 원래대로 | `tests/test_request_precheck.py`·`tests/test_request_form.py`(Hermes 모의), 로컬 Chrome |
| ACT-SAVE | Owner 2026-12-30 대화 캡처: 신규 거래처의 업무 활동이 저장되지 않았는데 저장했다고 답함 | `work_tools.submit_master_change`(범위 즉시 반영)·`record_activity`, `direct_agent.save_failures`·`write_check`, `components/ChatBubble.tsx`, `hermes_owner_actions.record_activity` | `tests/test_setup_activity.py`(사례 재현·부분 실패·Hermes, 합성 Mock) |
