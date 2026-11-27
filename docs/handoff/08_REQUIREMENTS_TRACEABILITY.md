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
| R-ARCH-03 | 총괄 오케스트레이터 1개, 개별/총괄 하네스 분리, 공통 Gateway | 확정 | v2.2 §구성, A5-8 | `harness/orchestrator.py`(규칙·SQL, 도구 10), `orchestrator_requests`·`tool_calls`, `providers/gateway` | IMPLEMENTED(MVP: 동기 규칙 엔진) | VERIFIED(pytest 실패 기록·재시도) | 없음 | 비동기·영속 실행 아님 → R-CTX-05 |
| R-ARCH-04 | 기능별 중앙 에이전트 추가 금지 | 확정 | A5-1, A9 2.1 | 구조 유지 | IMPLEMENTED | 코드 확인 | 없음 | — |
| R-DATA-01 | 데이터 통합 메뉴, Excel/PDF 6유형 일괄 업로드, 매핑·미리보기·수정·승인 | 확정 | A1 | `integration.py`·`datatypes.py`·`ingest/tabular.py`, `/api/integration/*`, 화면 `/integration` | IMPLEMENTED | VERIFIED(E13~E16, seed) | 없음 | — |
| R-DATA-02 | Master 우선 순서, 고유 ID, 모델 표준화, 이전·교체 이력, 동명 자동 병합 금지 | 확정 | A2 | `customers`·`devices`·`device_events`·`customer_aliases`, `identify.py` | IMPLEMENTED | VERIFIED(pytest master_first·same_name) | 없음 | — |
| R-DATA-03 | 원본·OCR·시트/행·페이지·검증 상태 보존·추적 | 확정 | A1-6, A2-5 | `documents`·`pages`·`source_rows`·`extracted_fields`, SourceViewer | IMPLEMENTED | VERIFIED(E15, 백업 roundtrip) | 없음 | — |
| R-DATA-04 | 거래처 Master 는 고객사 등록 자료만(자동 생성 금지) | 확정 | A7 | ADR-018, `identify.py` | IMPLEMENTED | VERIFIED(미연결 보존 pytest) | 없음 | — |
| R-DATA-05 | 정식 배포 시 Supabase Storage·관리형 PG 이전 가능한 저장소 인터페이스 | 확정 | A1-11 | `ingest/storage.py`, `STORAGE_BACKEND` | IMPLEMENTED(local 만) | NOT TESTED(supabase) | 없음 | 배포 승인 후 |
| R-CHAT-01 | 자연어 대화·의도 분석·거래처/장비 식별·선제 내부 검색(명령 불필요) | 확정 | v2.2, A3-3 | `harness/planner.py`·`tools.py` | IMPLEMENTED(규칙) | VERIFIED(E06, pytest 자동 조회·EMPTY/AMBIGUOUS) | 없음 | AI 의도 분석은 5단계 |
| R-CHAT-02 | 웹 검색: 자동/내부 전용/웹 사용 설정, 출처 등급, 인젝션 방어, 민감정보 제거, 이력·비용 기록 | 확정 | A3 | `harness/websearch.py`, `web_search_requests`·`web_sources` | IMPLEMENTED(Mock) | VERIFIED(pytest 2) | 없음 | **웹 원문 열람(Web Fetch)은 MVP 에서 Mock 미구현 — 5단계 설계만** (PENDING, A3-2) |
| R-CHAT-03 | 내부·외부 자료 구분, 근거·출처 표시, 모순 표시 | 확정 | A3-6·7 | Evidence/Web 패널 | IMPLEMENTED | VERIFIED(E06) | 없음 | 내부↔외부 모순 자동 검출은 규칙 수준 — 실제 외부 자료 없이 검증 불가(NOT TESTED) |
| R-CHAT-04 | 세션별 업무 기록 구조화 패널(JSON Schema·미확인·직원 수정·Raw 보존·Staging) | 확정 | A4 | `harness/work_records.py`, `session_work_records(_revisions)`, WorkRecord 패널 | IMPLEMENTED | VERIFIED(E07·E08, pytest) | 없음 | **A4-2 "좌측 대화·우측 기록" — 모바일 UI(ADR-030)에서 1200px 미만은 하단 시트로 변경 → CONFLICT(경미), Owner 확인 필요** |
| R-CHAT-05 | 관련 과거 메모리 자동 활용, 승인 메모리의 관련 세션 전달 | 확정 | v2.2, A4-13 | `agent_memories`, `memory_delivery.py`, `session_inbox` | IMPLEMENTED(부분) | VERIFIED(전달 pytest) | 없음 | 개인 메모리를 **관련성 필터 없이 전부** 주입 → A9 3.4 "관련성·권한에 따라 필요한 것만" 미충족(PENDING) |
| R-REC-01 | 대화→기록표→직원 확인→Staging→검증→승인→정본→공용 메모리, 실패 보존 | 확정 | v2.2, A4, A9 2.4 | `candidates.py`, `validation/`, `memory_versions`·`outbox` | IMPLEMENTED | VERIFIED(pytest staging→delivery, 미승인 노출 0) | 없음 | outbox 는 승인 트랜잭션 내 **동기** 처리(ADR-014) → R-CTX-06 |
| R-CBR-01 | CBR: 동의어 검색·동일 모델·해결/재발·SQL 통계·우선순위·제조사 지침·출처·세션 전달 | 확정 | A5 | `cbr.py`, `orchestrator.py`, `/api/cbr/*`, Cbr 패널 | IMPLEMENTED(규칙) | VERIFIED(E04, pytest 13) | 없음 | 운영 파라미터 PROPOSED(ADR-016/022/023/025) |
| R-QUAL-01 | SQL 전체 집계/RAG 분리, 분류 사전 버전, 객관 검증, 문서 유효성 | 확정 | A6-1~4 | `symptom_codes(_history)`, `knowledge_documents`, `action_guidelines` | IMPLEMENTED | VERIFIED(pytest rag_topk·dictionary·old_manual) | 없음 | 의미 검색(pgvector) 미구현 — RAG 는 키워드 |
| R-QUAL-02 | 회귀 데이터셋 등록 → **하네스·사전·정책 변경 전후 자동 재실행·비교·롤백** | 확정 | A6-5·6, A9 5.2·7.4 | `regression_cases`(등록만) | **PENDING** | 등록만 VERIFIED | 없음 | 실행기·롤백 미구현 — 다음 구현 대상 |
| R-QUAL-03 | 동일 모델 에이전트 간 공통 오류 검증 | 확정 | A6-6 | 없음 | PENDING | NOT TESTED | 없음 | 실제 모델 없이 의미 있는 검증 불가 → 5단계, 설계만 |
| R-QUAL-04 | 관리자 대시보드에서 검색 누락·잘못된 출처·환각 사례 검토 | 확정 | A3-12 | 품질 평가 화면(사례 목록) | IMPLEMENTED(부분) | VERIFIED(E17 목록·상세) | 없음 | 검색 누락·환각 유형 분류 필터 없음(PENDING) |
| R-UI-01 | 관리자 UI 전 화면(업로드·검수·승인·품질·통계·설정) | 확정 | v2.2, A2-6 | `frontend/app/*` 15화면 | IMPLEMENTED | VERIFIED(E01~E20) | 없음 | "업무 진행 상태 관리"(A9 2.6) 전용 화면 없음 → R-MON-01 로 통합 |
| R-UI-02 | 모바일 우선·Claude 유사 UI | 확정(지시) | A8 #16·#19 | ADR-030 | IMPLEMENTED | VERIFIED(E19, 모바일 스크린샷) | 없음 | 클라이언트 확인 대기 |
| R-OPS-01 | 임시 공개 검수(터널), 상시 배포 금지 | 확정 | A8 #21 | `deploy/review/*`, compose `tunnel`, ADR-031 | IMPLEMENTED | 부분(PC 실행 NOT TESTED) | 없음 | — |
| R-OPS-02 | 개발 맥락 보존(graphify·재개 가이드) | 확정 | A8 #17 | `graphify-out/`, `CLAUDE.md` | IMPLEMENTED | 수동 확인 | 없음 | 문서 역할 표준화 → R-DEV-01 |
| R-CTX-01 | Context Manager(사용량·잔여 토큰 감시, 모델 사양 기반·하드코딩 금지) | 확정(신규) | A9 3.2 | 없음 | **PENDING** | — | — | MVP: 모의 토큰 계수기 + 모델 사양 설정 테이블 |
| R-CTX-02 | 자동 압축·체크포인트·인계(같은 채팅창 유지), 원문 보존, 확정/추정 분리 | 확정(신규) | A9 3.2~3.4 | 없음 | PENDING | — | — | MVP: 규칙 기반 구조화 상태 + 원문 ID 참조(AI 요약은 5단계) |
| R-CTX-03 | 새 세션에서 관련 업무 맥락만 복원(권한·관련성) | 확정(신규) | A9 3.4 | 부분(`agent_memories` 전부 주입) | PENDING | — | — | R-CHAT-05 와 함께 수정 |
| R-CTX-04 | 로그인 세션·웹 채팅 세션·모델 컨텍스트 구분 관리 | 확정(신규) | A9 3.2 | 로그인(JWT)·채팅 세션 구분은 있음, 모델 컨텍스트 개념 없음 | PENDING | — | — | — |
| R-CTX-05 | 영속 업무 큐(에이전트 실행·총괄 업무), 소유권 잠금, 타임아웃, 제한 재시도, 실패 격리, 재시작 복원 | 확정(신규) | A9 3.5·4.1 | 수입 worker 는 영속 큐(ADR-006). **에이전트 실행은 BackgroundTasks(ADR-005)·총괄은 동기(ADR-026)** | **PENDING** | — | — | ADR-005/026 의 "MVP 한정" 을 이번에 해소. documents 큐 패턴 재사용 |
| R-CTX-06 | Transactional Outbox 비동기 전달·중복 방지·커밋 전후 장애 구분 | 확정(신규) | A9 4.1 | `outbox` 테이블 있음, 동기 처리 | PENDING | — | — | 전달 worker + 멱등 키 |
| R-CTX-07 | 인계 검증(미완료·수치·근거·권한·하네스 버전) 실패 시 완료 금지·관리자 검토 | 확정(신규) | A9 4.2 | 없음 | PENDING | — | — | — |
| R-MON-01 | 관리자 모니터링(에이전트·세션·컨텍스트 사용량·큐·체크포인트·복구·중복 차단·버전·검토 필요) — 모의/실제 구분 | 확정(신규) | A9 5.3 | 없음 | PENDING | — | — | 신규 화면 1개 |
| R-HAR-01 | 하네스 변경 = 관리자 승인·버전·회귀·롤백 (자동 인계와 구분) | 확정 | A6-5, A9 5.2 | `policy_version` 문자열만 | PENDING | — | — | R-QUAL-02 와 묶어 구현 |
| R-SPEC-01 | 공식 기획서 v2.3(docx 보존 + md 정본, 원본 관리 방식 명시) | 확정(신규) | A9 6.1 | `06_기획서_개정안_v2.3_변경이력.md`(변경 제안만) | PENDING | — | — | v2.3 본문 작성 필요 |
| R-DEV-01 | 개발 세션 문서 체계(SPEC·TRACEABILITY·DECISIONS·STATE·HANDOFF·CHANGELOG·OPEN_ISSUES·QA) + Hook 자동화 | 확정(신규) | A9 6.2 | 대부분 기존 문서로 존재(아래 §3) | 부분 | — | — | 기존 문서 재사용 매핑, Hook 은 지원 범위 확인 후 |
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

## 4. PHASE 1 결론
- **Owner 원문 유실: 정본 문서 기준 10건 누락(인수인계 이후 지시) → 원문 그대로 복원 완료.** A0~A7 은 내용 손실·왜곡 없음(A5 는 서식만 압축, 문구 보존).
- 완료로 기록됐으나 실제 미구현인 항목: 발견 없음. 단 `04` 의 A3 "PASS(Mock)" 는 Web Fetch(원문 열람) Mock 이 없다는 점을 명시하지 않았음 → 표에 PENDING 으로 정정.
- 구현됐으나 테스트되지 않은 항목: 저장소 Supabase 인터페이스, 내부↔외부 모순 검출, 터널 PC 실행.
- Owner 미승인 변경: 없음(ADR-030 은 지시에 따른 구현이나 A4-2 레이아웃과의 경미한 충돌은 확인 필요).
- 신규 요구(A9)로 PENDING: R-CTX-01~07, R-MON-01, R-HAR-01, R-SPEC-01, R-DEV-01(부분), 기존 PENDING R-QUAL-02·03.
