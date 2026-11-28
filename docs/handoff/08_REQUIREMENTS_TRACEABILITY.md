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
| R-QUAL-02 | 회귀 데이터셋 등록 → 하네스 변경 전후 자동 재실행·비교·롤백 | 확정 | A6-5·6, A9 5.2·7.4 | `harness/versions.py`, `harness_versions`·`regression_runs`, `/api/harness/*`, 모니터링 화면 | IMPLEMENTED | VERIFIED(pytest 잘못된 변경 차단·활성화·롤백) | 없음 | 회귀 판정 = 기록된 실패 코드 재검출. AGENT_RUN 의 SEC·WEB·RET 코드는 외부 상태 의존으로 기록값 비교(한계) |
| R-QUAL-03 | 동일 모델 에이전트 간 공통 오류 검증 | 확정 | A6-6 | 없음 | PENDING | NOT TESTED | 없음 | 실제 모델 없이 의미 있는 검증 불가 → 5단계, 설계만 |
| R-QUAL-04 | 관리자 대시보드에서 검색 누락·잘못된 출처·환각 사례 검토 | 확정 | A3-12 | 품질 평가 화면(사례 목록)·문제 유형 필터(`GET /api/quality/issue-types`, `cases?issue=`) | IMPLEMENTED | VERIFIED(E17, pytest `test_quality_issue_type_filter`) | 없음 | 2026-11-28 유형 필터 구현(검색 누락·웹 검색 실패·출처·모순·환각) |
| R-UI-01 | 관리자 UI 전 화면(업로드·검수·승인·품질·통계·설정) | 확정 | v2.2, A2-6 | `frontend/app/*` 15화면 | IMPLEMENTED | VERIFIED(E01~E20) | 없음 | "업무 진행 상태 관리"(A9 2.6) 전용 화면 없음 → R-MON-01 로 통합 |
| R-UI-02 | 모바일 우선·Claude 유사 UI | 확정(지시) | A8 #16·#19 | ADR-030 | IMPLEMENTED | VERIFIED(E19, 모바일 스크린샷) | 없음 | 클라이언트 확인 대기 |
| R-OPS-01 | 임시 공개 검수(터널), 상시 배포 금지 | 확정 | A8 #21 | `deploy/review/*`, compose `tunnel`, ADR-031 | IMPLEMENTED | 부분(PC 실행 NOT TESTED) | 없음 | — |
| R-OPS-02 | 개발 맥락 보존(graphify·재개 가이드) | 확정 | A8 #17 | `graphify-out/`, `CLAUDE.md` | IMPLEMENTED | 수동 확인 | 없음 | 문서 역할 표준화 → R-DEV-01 |
| R-CTX-01 | Context Manager(사용량·잔여 토큰 감시, 모델 사양 기반·하드코딩 금지) | 확정 | A9 3.2 | `harness/context.py measure/prepare`, `model_specs`, `context_usage` | IMPLEMENTED(MOCK 추정) | VERIFIED(pytest·E22) | — | 실계수는 5단계(NOT TESTED) |
| R-CTX-02 | 자동 압축·체크포인트·인계(같은 채팅창), 원문 보존, 확정/추정 분리 | 확정 | A9 3.2~3.4 | `context.prepare/build_state/verify`, `context_checkpoints`, `context_handoffs` | IMPLEMENTED(규칙 요약) | VERIFIED(pytest 수치·원문 보존, E22 브라우저) | — | QA 중 '압축 후 한도 초과' 결함 발견·수정(CTX-02) |
| R-CTX-03 | 새 세션에서 관련 업무 맥락만 복원(권한·관련성) | 확정 | A9 3.4 | `context.restore_related` | IMPLEMENTED | VERIFIED(pytest 같은 거래처만·타 직원 차단) | — | — |
| R-CTX-04 | 로그인 세션·웹 채팅 세션·모델 컨텍스트 구분 관리 | 확정 | A9 3.2 | JWT 쿠키 / `chat_sessions` / 실행별 `context_usage` | IMPLEMENTED | 코드 확인 | — | — |
| R-CTX-05 | 영속 업무 큐, 소유권 잠금, 타임아웃, 제한 재시도, 실패 격리, 재시작 복원 | 확정 | A9 3.5·4.1 | `app/jobs.py`, `work_jobs`, API 내장 job loop | IMPLEMENTED | VERIFIED(pytest 커밋 전·후 장애, 격리, 중복 전달; **실제 kill -9 시험 PASS** `docs/qa/kill_recovery.json`) | — | ADR-005 대체(ADR-032) |
| R-CTX-06 | Transactional Outbox·중복 방지·커밋 전후 장애 구분 | 확정 | A9 4.1 | `outbox`(dedupe_key)·`session_inbox` UNIQUE, OUTBOX_SWEEP 업무 | IMPLEMENTED | VERIFIED(전달 pytest) / 스윕 단독 시험 NOT TESTED | — | 같은 DB 전달은 승인 트랜잭션 내 원자 처리(ADR-033) |
| R-CTX-07 | 인계 검증 실패 시 완료 금지·관리자 검토 | 확정 | A9 4.2 | `context.verify`, 재개 시 `JOB_RETRY` 인계 검증(권한·소유·하네스 버전) | IMPLEMENTED | VERIFIED(pytest 권한 변경 후 재개 차단) | — | — |
| R-MON-01 | 관리자 모니터링(에이전트·세션·컨텍스트·큐·체크포인트·복구·중복 차단·버전·검토 필요, 모의/실제 구분) | 확정 | A9 5.3 | `/api/monitor/*`, 화면 `/monitor` | IMPLEMENTED | VERIFIED(E21, pytest overview) | — | — |
| R-HAR-01 | 하네스 변경 = 관리자 승인·버전·회귀·롤백 | 확정 | A6-5, A9 5.2 | R-QUAL-02 와 동일 | IMPLEMENTED | VERIFIED | — | — |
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
| R-ROAD-01 | 7단계 로드맵, 현재 승인 1~4단계, 유료 API·외부 배포·실데이터 금지 유지 | 확정 | v2.2, A9 2.7·8 | — | 준수 | — | 없음 | 7단계 표현: v2.2 "GPT Live 유사 음성" = A9 "GPT Live 수준 목표" — 동일 취지 |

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
