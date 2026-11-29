# 통합 AI 업무지원 시스템 — 공식 종합 기획서 v2.3 (개발 정본, Markdown)

> **상태: v2.3 초안(Owner 확인 전).** v2.2(원본 docx) + Owner 확정 요구 A1~A9 + 실제 구현 상태를 통합했다.
> 운영 기준(가중치·임계값·평가 기준·모의 모델 한도)은 모두 **제안값(PROPOSED)** 이며 Owner 승인 전 확정이 아니다.
> 근거 원문: `docs/handoff/03_Owner_추가요구사항_원문.md`(A0~A9 원문) · 요구사항 추적: `docs/handoff/08_REQUIREMENTS_TRACEABILITY.md`.

## 0. 문서 관리 방식 (원본 관리 규칙)
| 문서 | 역할 | 수정 규칙 |
|---|---|---|
| `docs/spec/original/AI_업무지원_공식_종합기획서_v2.2.docx` | v2.2 원본(Owner 배포본) | **수정 금지**(보존용) |
| `docs/handoff/01_공식종합기획서_v2.2.md` | v2.2 텍스트 변환본(대조 결과 91% 문자 일치, 표 구분자만 차이) | 수정 금지 |
| **이 파일** `docs/spec/PROJECT_SPEC_v2.3.md` | **v2.3 개발 정본(유일한 편집 원본)** | 개발 AI·Owner 모두 이 파일만 고친다 |
| `docs/spec/AI_업무지원_공식_종합기획서_v2.3.docx` | 배포용 Word | 이 md 에서 `pandoc` 으로 **생성만** 한다(직접 편집 금지) → 두 문서가 독립 수정되어 충돌하는 일을 막는다 |

생성 명령: `pandoc docs/spec/PROJECT_SPEC_v2.3.md -o docs/spec/AI_업무지원_공식_종합기획서_v2.3.docx`

## 1. 목적과 범위
과거 서비스리포트·QC/Cal·상담·매뉴얼을 검증된 회사 지식(PostgreSQL 정본)으로 만들고, 직원별 개인 업무 에이전트가 자유 대화에서 관련 이력을 자동 조회·기록·분석하게 한다. 총괄 오케스트레이터는 검증·평가·복합 분석·승인된 공용 메모리 갱신과 관련 세션 전달을 맡는다.

**실행 승인 범위:** 기존 1~4단계 MVP 및 A18 핵심 하네스 안정화, A19 개인 에이전트·실제 웹 검색 등 추가 개발(§17). 기존 7단계 로드맵 유지. Gemini 지정 시험 계정의 무료 공개정보 검색 시험만 추가 허용하며 유료 호출·운영 활성화·자동 배포·운영 DB 변경·Railway 설정/자격 증명 변경은 별도 승인 전 금지. 이전 승인 운영 자료의 현상 유지와 F01~F04 결정은 변경하지 않는다.

## 2. 확정 요구사항 (출처별 요약 — 원문 우선)
| 묶음 | 확정 내용 | 출처 |
|---|---|---|
| 구조 | 단일 Claude API Key(운영 목표 Opus 5.5, 실제 연동 전 모델 ID·기능 공식 확인), 직원별 로그인·에이전트 1·세션 N, 총괄 1, 개별/총괄 하네스 분리, 공통 Gateway, 통합 PostgreSQL, 권한·개인 메모리 격리. **기능별 중앙 에이전트 금지** | v2.2, A5-1, A9 2.1 |
| 데이터 통합 | 데이터 통합 관리 메뉴, Excel/PDF 6유형 일괄 업로드, 매핑·미리보기·수정·승인, 원본·OCR·시트/행·페이지·검증 상태 보존, 저장소 인터페이스(Local→Supabase) | A1 |
| 기준 데이터 우선 | 거래처 → 장비 → 서비스리포트 → QC/Cal → 기타 이력. 내부 고유 ID, 모델 표준화, 이전·교체·폐기, 별칭, **동명 자동 병합 금지**, 식별 불가는 미연결 보존 | A2 |
| 거래처 Master | 고객사가 별도 등록. 시스템이 병원명을 수집해 자동 생성하지 않음 | A7 |
| 웹 검색 | 하네스 내 내부·외부 검색, 자동/내부 전용/웹 설정, 공식 출처 우선, 출처·일자·검증 상태 구분, 모순 표시, 인젝션 방어, 민감정보 질의 차단, 이력·비용 기록 | A3 |
| 업무 기록 | 세션별 구조화 패널(JSON Schema, 미확인, 직원 수정, Raw 보존) → Staging → 검증 → 승인 → 정본·공용 메모리 → 권한 있는 관련 세션 전달 | A4 |
| 사례 분석 | 동의어 검색, 동일 모델, 해결·재발 분석, SQL 통계, 근거 기반 우선순위, 제조사 지침, 출처 검증, 요청 세션 전달. 빈도≠효과, 미확인 분리 | A5 |
| 품질 | SQL 집계/RAG 분리, 분류 사전 버전, 독립 객관 검증, 기술자료 유효성, 회귀 데이터셋, 하네스 변경은 승인·회귀·롤백 | A6 |
| UI | 모바일 우선·대화 중심(Claude 유사) UI. 데스크톱은 좌측 메뉴·우측 업무 기록 | A8, ADR-030 |
| 업무 연속성 | 맥락 관리(사용량·압축·체크포인트·인계·관련 메모리 복원·복구), 총괄 업무 단위 실행 컨텍스트, 영속 큐·멱등·잠금·재시도·격리·outbox, 인계 검증, 관리자 모니터링 | A9 |

## 3. 7단계 로드맵
| 단계 | 내용 | 상태 |
|---|---|---|
| 1 | 서비스리포트 디지털화·파일 수입(OCR, 체크포인트, 재시도) | MVP 구현·검증 |
| 2 | PostgreSQL 통합 DB·기준 데이터 | MVP 구현·검증 |
| 3 | 데이터 검증·관리자 평가 | MVP 구현·검증 |
| 4 | 개별 업무 에이전트 구조·웹 MVP (+업무 연속성 기반) | MVP 구현·검증(모의 모델) |

**1~4단계 완료 판정(2026-11-28)**: §15 릴리스 차단 테스트 6/6 실측 PASS(`docs/qa/release_gate.json`), Docker 전체 스택만 BLOCKED. 실제 스캔본 전량 DB화는 자료·승인 전이라 미수행. 5~7단계 계획: `docs/handoff/09_후속계획_5-7단계.md`.
| 5 | Claude API·실시간 웹 검색·토큰 실계수·AI 압축 | 승인 대기(인터페이스만) |
| 6 | 총괄 오케스트레이터 자동화·통합 메모리 운영 | 승인 대기(규칙 엔진으로 계약 구현) |
| 7 | GPT Live 수준 목표 실시간 음성(WebRTC·스트리밍 STT/TTS·끼어들기) | 계획 유지 |

## 4. 시스템 아키텍처
```
직원 브라우저(Next.js, 모바일 우선) ──/api/*──▶ FastAPI
   │                                         ├─ 개인 에이전트 하네스(직원별 1): planner → tools(파라미터 SQL) → web(정제 질의) → 업무 기록 Staging
   │                                         │        → 맥락 관리자(context) → Gateway(Fixture/Manual | 5단계 Anthropic) → verifier
   │                                         ├─ 총괄 오케스트레이터(1): 제한 도구 10종(규칙·SQL), 업무 단위 상태·체크포인트
   │                                         ├─ 영속 업무 큐(work_jobs) + job loop(API 내장) / 별도 worker
   │                                         └─ 수입 worker(OCR, documents 큐)
   └──────────────────────────────────────────▶ PostgreSQL 16 (정본·Staging·로그·체크포인트) + 원본 파일 저장소
```
- 모델은 DB 에 직접 접근하지 않고 임의 SQL 을 실행하지 않는다. 권한 범위·대상 세션은 인증 주체로 백엔드가 확정한다.
- API Key 는 기억을 보존하지 않는다. 기억은 DB(원문·구조화 상태·체크포인트·메모리)에 있다.

## 5. 하네스 설계
### 5.1 개인 업무 에이전트 하네스
의도·식별(규칙) → 필수 조회(서비스·QC·Cal·상담·매뉴얼·유사 사례) → [사례 분석 질문 → 총괄 요청] → [웹 검색: 설정·필요 시, 질의 정제·민감정보 2차 검사] → 업무 기록 Staging 갱신 → **맥락 관리**(아래 §8) → 모델 호출 → 검증(근거 없는 수치·기록 ID 문장 차단) → 실행 평가 사례.
### 5.2 총괄 오케스트레이터 하네스
요청 1건 = 독립 실행 컨텍스트. `orchestrator_requests` 에 요청자·대상 세션·입력·단계(`steps_done`, `next_step`)·체크포인트·하네스 버전·전달 상태·재시도를 영속 저장하고, 재개 시 전체 대화가 아니라 이 상태와 근거로 복원한다. 다른 직원의 업무와 섞이지 않는다.
### 5.3 하네스 버전 관리
`harness_versions`: DRAFT → 회귀 재실행(기준 버전 대비) PASS → 관리자 활성화(ACTIVE, 직원 에이전트 버전 갱신) → 문제 시 롤백. 회귀 판정 = 관리자가 확정한 실패 사례의 실패 코드를 새 버전도 여전히 검출하는가. **자동 맥락 전환은 하네스를 바꾸지 않는다.** MVP 스위치: `verifier.block_unknown_numbers`, `rules.numeric_check`, `cbr.exclude_prohibited`.

## 6. 데이터 모델 (PostgreSQL, migration 0001~0005, 62 테이블)
상세 ERD: `docs/ERD.md`(자동 생성). 주요 묶음:
- 조직·사용자·권한: `orgs`, `users`, `user_customer_scopes`
- 기준 데이터: `customers`, `customer_aliases`, `customer_name_history`, `equipment_models`, `devices`, `device_events`
- 수입·원본: `import_batches`, `documents`, `pages`, `source_rows`, `import_mappings`, `job_logs`
- 후보·검증·정본: `record_candidates`, `extracted_fields`, `candidate_qc_rows`, `corrections`, `validation_cases`, `failure_items`, `scores`, `admin_reviews`, `service_reports`, `qc_results`, `cal_events`, `consultations`, `knowledge_documents/chunks`
- 에이전트·세션: `agents`, `chat_sessions`, `messages`, `agent_runs`, `run_events`, `agent_memories`, `session_work_records(_revisions)`, `web_search_requests`, `web_sources`
- 사례 분석·품질: `failure_cases`, `case_visits`, `case_actions`, `case_revisions`, `symptom_codes(_history)`, `action_guidelines`, `cbr_settings`, `orchestrator_requests`, `tool_calls`, `regression_cases`
- 공용 메모리: `memory_versions`, `outbox`, `session_inbox`
- **업무 연속성(0004~0005 신규)**: `work_jobs`(영속 큐), `model_specs`(모델 한도), `context_checkpoints`, `context_handoffs`, `context_usage`, `harness_versions`, `regression_runs`
- 감사: `audit_logs`

## 7. API (상세: `docs/API.md` 자동 생성)
기존 69 경로 + 신규: `GET /api/monitor/overview|jobs|checkpoints`, `POST /api/monitor/jobs/{id}/requeue`, `GET/POST /api/harness/versions`, `POST /api/harness/versions/{v}/regression|activate|rollback`, `GET /api/auth/config`.
에이전트 실행: `POST /api/v1/agent/runs`(202, request_id 멱등) → 업무 큐 → SSE `/events`(status·plan·retrieval·web·cbr·work_record·context·done).

## 8. 맥락 자동 관리 (A9 PHASE 3)
| 기능 | 구현(MVP) | 5단계 이후 |
|---|---|---|
| Context Manager | 모델 호출 직전 system·도구 정의·체크포인트 요약·대화·근거·메모리·예상 출력 합산. 한도는 `model_specs` 표에서 읽음(하드코딩 금지) | 토큰 계수 API 로 실계수, 실제 모델 한도 VERIFIED |
| Compaction | 사용률 > 압축 기준(제안 75%) → 오래된 구간을 체크포인트로 압축, 최근 원문 2~4개는 그대로. **원문 삭제 없음**(범위 참조) | Claude 요약 추가(구조화 상태·원문 참조는 유지) |
| Checkpoint | 구조화 상태: 목표·최근 요청·식별 정보·확정/추정 분리·미확인·원문 수치(단위·메시지 ID)·출처·승인 대기·오류·원문 참조 | 동일 |
| Handoff 검증 | 수치·출처·식별·원문 범위·하네스 버전·권한을 프로그램으로 확인. 실패 시 압축본 미사용(원문으로 계속) + 관리자 검토. 압축 후에도 한도 초과면 CTX-02 | 동일 |
| Memory Retrieval | 개인 메모리는 질문·식별 대상 관련 것만(최대 5). 새 세션은 같은 직원·같은 거래처(권한 범위) 체크포인트만 최근 2건 복원 | 의미 검색 추가 |
| Recovery | 영속 큐 lease 만료·죽은 프로세스 감지 → 재개, 재개 전 권한·소유·하네스 버전 재확인 | 동일 |
로그인 세션(JWT 12시간) · 웹 채팅 세션(`chat_sessions`) · 모델 컨텍스트(실행별 구성)는 서로 다른 개념으로 관리한다.

## 9. 업무 연속성·장애 복구 (A9 PHASE 4)
- 업무 생성은 요청 트랜잭션 안(`idempotency_key` UNIQUE) → API 응답이 끊겨도 업무 유지. 같은 request_id 재전송은 기존 실행 반환(중복 차단 감사 기록).
- 점유: `FOR UPDATE SKIP LOCKED` + lease(60초, 단계마다 갱신). 타임아웃 300초. 재시도 최대 3회(backoff), 초과 시 **QUARANTINED + 관리자 검토**.
- 외부 호출 결과(웹 검색)는 업무 체크포인트에 저장해 재시도 시 재사용(유료 호출 중복 방지). 총괄 분석은 완료 결과 재사용.
- 최종 응답·평가·전달 완료 표시·업무 완료는 **한 트랜잭션** → 커밋 직전 장애는 전부 롤백 후 재실행, 커밋 직후 장애는 재실행되지 않음.
- 공용 메모리 전달: 전달 대상이 같은 DB 이므로 승인 트랜잭션 안에서 원자적으로 전달((session, event) UNIQUE), 남은 PENDING 은 OUTBOX_SWEEP 업무가 재처리.

## 10. 관리자 개입·모니터링 (A9 PHASE 5)
자동: 사용량 감시·압축·체크포인트·인계·관련 메모리 조회·재개·제한 재시도. 관리자 검토: 반복 실패 격리, 인계 검증 실패, 무효 체크포인트, 하네스 변경·롤백, 정책·권한 변경.
운영 모니터링 화면(`/monitor`): 활성 에이전트·세션, 에이전트별 컨텍스트 사용률(MOCK 표시), 자동 압축 수, 총괄 진행 업무, 업무 큐·재시도·중복 차단, 검토 필요 항목(재실행 버튼), 체크포인트 목록, 하네스 버전(회귀·활성화·롤백), 모델 사양·API 사용량.

## 11. UI
모바일(1200px 미만): 상단바 — 좌측 상단 **업무 기록 펼치기**(왼쪽 패널, 갱신 시 표시 점) · 우측 상단 새 대화·**메뉴**(오른쪽 드로어: 메뉴·최근 대화) — + 대화 + 하단 고정 작성창(위 칩으로 근거·사례·외부 자료 바로 열기). Owner 결정 2026-11-27. 데스크톱: 좌측 메뉴, ≥1200px 우측 업무 기록·근거 패널. 화면 16개(업무 현황, AI 채팅, 이력, 리포트·QC, 장애 분석, 데이터 통합, 원본 검수, 품질 평가, **운영 모니터링**, 설정 등). 스크린샷: `docs/screenshots/`.

## 12. 보안·권한
httpOnly JWT + CSRF 헤더, 직원별 세션 격리(타 직원 세션 404), 거래처 범위 제한, 로그인 실패 제한(이메일·접속지 10분 5회), 임시 공개 모드(계정 안내 숨김·HTTPS 쿠키·데모 비밀번호 무작위화), 웹 질의 민감정보 제거·인젝션 차단, 재개 시 권한 재확인, 감사 로그. `.env`·원본·백업은 Git 제외.

## 13. QA 계획과 현재 결과
`docs/qa/QA_REPORT.md` — pytest 45(연속 2회), 브라우저 E2E 24, §15 릴리스 게이트 6/6, 실제 kill -9 복구 시험, OCR 정답셋, 백업·복원. 결과 구분: PASS / FAIL / BLOCKED / NOT TESTED.

## 14. 미해결 사항
1. Docker Compose 전체 스택·임시 터널 실행 — 사용자 PC 필요(NOT TESTED).
2. 실제 모델 토큰 계수·AI 압축 품질·동일 모델 에이전트 간 공통 오류 — 5단계(NOT TESTED).
3. 웹 원문 열람(Web Fetch) — Mock 없음, 5단계.
4. 의미 검색(pgvector) 미구현 — RAG 는 키워드.
5. 성능·부하(동시 10명, 대량 Excel) 미측정.
7. `NEEDS_MORE` 재검증 시 상태 고정 여부.

## 15. Owner 미승인 제안 (PROPOSED)
CBR 파라미터(ADR-016/022/023/025), 점수 배점·등급(ADR-015), OCR 단위 오인식 처리(ADR-003), 수기 정정 차단 해제(ADR-004), 모의 모델 한도 12,000·압축 기준 75%(ADR-034), 업무 큐 재시도 3회·lease 60초·타임아웃 300초(ADR-032), 분류 사전 초안, 웹 출처 등급 도메인 목록.

## 16. 변경 이력
| 버전 | 일자 | 변경 |
|---|---|---|
| v2.2 | 2026-11-27 | 공식 종합 기획서(Owner) |
| v2.3-a~g | 2026-11-27 | A1~A7 반영(데이터 통합·기준 데이터·웹 검색·업무 기록·CBR·품질·거래처 등록) — 상세 `docs/handoff/06` |
| v2.3-h | 2026-11-27 | A8: 모바일 우선 UI, 개발 맥락 보존(graphify), 임시 터널 검수 |
| v2.3-i | 2026-11-27 | A9: 맥락 자동 관리·업무 연속성·장애 복구·관리자 모니터링·하네스 버전·문서 체계 |

## 17. A19 — 개인 에이전트 및 실제 웹 검색 (2026-11-29, Owner 구현 승인)

### 17.1 우선순위와 책임
A18 및 F07~F12·N01~N09 검토/수정 의무를 유지한다. F09 실제 통합 검증 → H01·F06 업무/메모리·인계 → F05 사실·과잉차단 → 다단계 Tool Calling → Gemini 검색/지도 → 개인 UI → 채팅 일정 → 서버 예약/08:00 브리핑 → 미완료 업무/제안 → 통합 QA. 공식 7단계 로드맵은 대체하지 않는다. 총괄 Claude 실제 연동·Slack 상시 감시·실시간 음성은 이번 범위 아님.
LLM: 의도/참조/업무 목표, 계획, 도구 선택, 결과 분석·추가 조회, 기술 설명·제안·답변. 서버: 권한, 스키마/인자, SQL/승인, 증거·업무 완료, 멱등/예약/예산/기록/복구. 하나의 직원 Agent ID·공통 Gateway·기존 PostgreSQL 큐/도구 레지스트리를 재사용. 기능별 별도 AI 및 임의 SQL 금지. 반복/시간/비용 상한 상세는 PROPOSED.

### 17.2 개인 에이전트 UI (R-PA-01)
사이드바 AI 업무 채팅 → 개인 에이전트 → 대시보드 → 업무 현황 → 나머지 기존 메뉴. 다크 테마·폰트·버튼·반응형 유지. 상태(활성, 모델, 최근/다음 예약 실행, 진행/실패/확인 필요), 오늘 업무(일정, 방문, 미완료, 검증·승인, 후속, 우선순위), 브리핑(오늘/이력, 생성시각, 근거, 읽음), 설정(일일 브리핑 활성·시각 기본 08:00, 미완료 알림, 제안), 업무/메모리(추적 ID, 출처·갱신·정정 요청), 자연어 대화. 시스템 프롬프트/인증정보 비노출. 기존 채팅과 동일 직원 Agent ID·메모리·하네스 사용, 개별 세션 맥락 분리.

### 17.3 예약·이벤트·브리핑 (R-PA-02/03)
Scheduler/Scheduled Trigger/Event Trigger/Task Manager/Proactive Agent Runtime/Notification Queue는 기존 Agent의 논리 구성요소. 서버 예약/이벤트 → 현재 활성 계정/권한 → 업무 상태·관련 메모리 → 도구 → 생성 → 근거 검증 → 전용 알림함 → 저장. 브라우저 종료·로그아웃에도 실행, 모델 상시 호출 금지.
Asia/Seoul 매일 기본 08:00(활성 직원별): 당일 일정, 방문 거래처/장비, 이전 미완료 업무 ID, 검증/승인/확인 대기, 충돌, 관련 서비스리포트·QC/Cal·승인 특이사항, 후속·우선순위·선제 조치. 확정 일정과 제안 분리, 없는 일정/업무 생성 금지, 채팅 추측만으로 미완료 확정 금지.
전용 페이지/대화/알림함, 읽음 및 원본 연결, 일반 채팅에 무관 브리핑 삽입 금지. 직원+날짜 멱등/재시작 복구/제한 재시도/지연 표시/계정 비활성화 중단/모델 실패 시 DB 기본 브리핑. 미허용 계정 DEMO 또는 결정론적 브리핑, 시험 계정 제한 유지. 기본 활성 범위·알림 빈도는 PROPOSED, 운영 활성 금지.

### 17.4 채팅 일정 및 추적 (R-PA-04/05)
기존 팀 일정 DB/API만 사용. 오늘/내일/이번 주/다음 주, 본인·권한 내 팀원·병원 방문 조회, 등록·변경·취소·충돌·미완료. 상대 날짜/오후/첫 번째/아까/그 병원 참조에서 일정·거래처·직원 ID와 시간조건 유지. 서비스 이력 후속 및 일정 적은 직원 질의. 모호한 변경/취소 확인, 명확한 조회 재승인 불필요. 기존 등록 승인 정책 유지, 사용자 요청 없이 일정 변경/자동 배정 금지.
미완료 업무 ID·상태·출처 추적, 선제 알림/제안은 제안으로 기록; 정본 자동 변경 금지. 개인/세션/예약 업무가 목표·업무 ID·일정 ID·거래처/장비 ID·도구 결과·최신 정본·대기/승인·다음 단계 복원. 무관 병원 혼합·제안의 무조건 장기 저장 금지. F06 실제 인계, F09 필수 회귀 적용.

### 17.5 다단계 실행 및 검증 (R-AGENT-01)
업무 맥락 → LLM 계획 → 서버 허용 도구/권한/인자 → 실행 → 결과 재입력 → 추가 도구 → 사실/업무 완료 검증 → 최종/상태. 거래처/장비/정확 모델 동일 보유 거래처, 서비스/QC/Cal, 일정 조회/변경, 미완료, 개인/공용 승인 메모리, 웹/지도/거리/브리핑 도구. H01 S-014 및 F05/F06 통합. 3100/7180/AU480 모델명·코드와 측정값 분리; 내부 사실/외부 출처/계산/식별자/일반 설명/추론/미검증 직원 정보 구분. 조회만 한 업무의 서비스 기록 자동 생성 금지. 이미 확정한 대상이나 검색 재질문 방지. 기존 승인·권한·근거 통제 유지.

### 17.6 Google 웹 검색 (R-WEB-REAL-01/02)
실제 사용 모델마다 Google Search/URL Context/Maps Grounding/Function Calling 공식 지원+API 응답 검증. 기존 OpenAI 호환 기능 확인 후 필요 시 Native API 어댑터; 기존 스트리밍/대체/계정 제한·Gateway 유지. 명시적 검색은 실행, 자동 모드는 LLM 선택. 제조사 장비·매뉴얼/기술/학술/공공·병원 공개 주소/연락처·최신 제품·공개 정보. 설정 모드와 실행 상태 별도: INTERNAL/WEB/HYBRID/MOCK/UNAVAILABLE/FAILED. 출처 제목·원본 URL·조회·발표/수정일(알려진 경우)·관련 근거·도구·실제 모델·성공 여부. Google 출처/검색 제안 표시 요건 준수. 출처/실제 검색 증거 없으면 실검색 완료 금지. 비공개 QC·S/N·직원·업무기록 외부 질의 금지, 승인 전 정본 편입 금지.
공식 문서: https://ai.google.dev/gemini-api/docs/google-search ; /openai ; /maps-grounding ; /url-context ; /function-calling ; /pricing. 2026-11-29 문서 확인: 3.8 Flash 및 3.6 Flash의 채팅 무료 등급과 Grounding 과금 조건은 다름. 3.x Search/Maps Grounding Free Tier 미지원, Paid Tier의 포함량과 혼동 금지. 2.5 Flash 계열 무료 Search는 문서상 후보이나 실제 제공/종료/쿼터/키·요금제 미확인; 자동 대체는 확정하지 않음. 실제 무료임을 보장할 수 없으면 API 호출 금지. 모의와 실측 분리.

### 17.7 위치·거리 (R-MAP-01)
기준 거래처 확정→최신 승인 모델→권한 내 전체 동일 모델 보유 거래처 조회→기준 제외→공개 주소/동명 확인→지도 위치/거리→정렬→실제 최대 5곳+근거. 모델명 정확/승인 별칭, 임의 5개 선별 금지, 장비 보유는 DB만. 직선/도로거리/자동차 예상시간/대중교통시간 구분, 없는 거리 생성 금지. Grounding Maps 출처/링크 요건과 거리 정확성 구분. 필요 시 Routes Compute Route Matrix 어댑터 검토(https://developers.google.com/maps/documentation/routes/compute_route_matrix), 유료 활성 별도 승인.

### 17.8 QA·운영 경계
A19 §12 전 항목(명시 검색·출처·실패, 지도/거리·모델 미지원, 다단계, 모델명 과잉차단, 단순 조회 기록 금지, 후속/최신 DB, 일정 조회/변경/취소, 업무 복원, 08:00·로그아웃·멱등·재시작·모델 장애 fallback·비활성 권한, 전체 회귀) 필수. 실제 호출/합성 모의 분리. 기존 무료 Gemini 시험의 공개정보만 허용; 유료 Claude/Gemini/지도, 결제수단, 운영 DB/기능 활성화, Railway 설정·비밀, 배포 푸시 별도 승인. 기존 상태와 원본 보존. 신규 요구 구현/검증은 현재 PENDING, 세부 운영 기준은 PROPOSED.

### 17.9 A20 최신 Owner 정합성 및 실행 승인
A19 제0~13절 전부 실제 구현 대상이다. 이전 기획서만 반영 결정은 A19에서 대체되었고 A20에서 재확인되었다. A20 실행 순서가 §17.1 순서를 구체화한다: F09→H01→F06→F05→나머지 기존 안정화→Gemini 실제 검색/다단계→개인 에이전트/능동 업무→통합 QA. A19 세부 기능·테스트/기존 공식 7단계는 모두 유지. 격리 가상환경/의존성/별도 PostgreSQL/합성 데이터/마이그레이션/로컬 QA 서버 및 무료 개발 도구 설치 승인; 관리자 권한 상승, 유료/운영 변경은 별도 승인. 단계 중간 보고 후 다음 안전 작업 계속, 필수 검증 실패 등은 해당 작업 차단·보고.

### 17.10 A21 통합 실행 (최신 상단 보정 우선)
A21 전체 원문은 Owner 원문 문서 참조. A19/A20 및 공식 7단계 유지. 최신 세부 실행 순서는 ADR-055. 공통 업무 ID/담당·공동 담당·팀·기한·상태·결과·후속·연결 원본/일정/이력, 실무 상태/검증 상태/실행 상태 분리. 업무량은 실제 업무/방문을 구분해 SQL 집계. 개인·캘린더·팀장 동일 데이터 재사용. 업무 현황은 실무 팀장용으로 개편, 기존 시스템 지표는 통합관리/품질/모니터링에 보존. 팀 권한 후보 및 상태 전이 세부 정책은 PROPOSED, 승인 전 운영 활성 금지. A21 §4~6 전체 QA 추적. F07/F10/장애복구는 예약 기능 완료 검증 이전 해결. N10 정식 결함 등록.

### 17.11 A22 보강 (A21 유지)
F06의 잔여 Provider wire integrity: 모델별 사양표 및 출력 예약·관련성 압축·원문 재조회, 최종 직렬화 바이트의 원본 대조, 모델별 재검사, 복구 실패 시 호출 금지. 실제 공급자 API 실행과 모의 HTTP 검증 분리. F05 Claim의 회사 사실/일반 설명/외부 자료/AI 추론/직원 보고 구분, 자동 차단 검사와 의미 검증 상태 분리. 기존 시험 전후 diff와 근거, N10 기존 데이터 업그레이드 및 참조 검증 필수. ADR-055 순서 유지. Owner 원문 A22 참조.


## A23 구현 추적 — Gemini Planner 시험 경로

A21 통합 범위/로드맵 및 기존 승인 정책 유지. 별도 활성화와 검증된 합성 시험 권한 없이는 실제 Gemini Planner 요청을 차단한다. 모델별 공식 metadata/전체 요청 countTokens/실제 전달 JSON bytes/응답 usage를 검증한다. 시험 예산 및 실행 횟수는 PROPOSED(ADR-063/064). 서버가 등록된 read-only 도구와 인자·권한·결과를 검증하며 모델에게 SQL/쓰기/승인 권한 없음. 실제 모델 의미 추론 검증은 계정 무료 조건 확인 전 BLOCKED. 전체 세부 결과는 QA_REPORT A23 및 추적표 참조.


## A24/A25 구현 추적
A21 승인 범위 유지. 실제 Grounding 결과의 저장·재사용·타 모델 전달 및 유료 호출 차단; 일반 추론과 검색 Provider 분리, 의료 행정/공개자료와 임상 판단·기기 제어 구분. 공통 업무 ID/업무 이력/원본 링크와 개인 에이전트 설정·브리핑을 0015로 증분 추가. 팀 권한/알림 기본 범위 PROPOSED, 예약 서버 기본 비활성. 기존 데이터 현황 페이지 보존. A25 QA 복구 단계 결과는 QA_REPORT 참조.


### A25 일정 및 예약 구현 추적
기존 TeamEvent와 공통 PracticalTask 데이터 유지. 조회는 등록된 read tool 및 DEMO 경로, 변경·취소는 사용자 확정과 최신 ID/해시/권한 검증 후 실행. 브리핑은 기존 WorkJob 큐, agent/day 유일성, DB 기반 출처 ID, 예약 KST, 현 권한 검사, 장애 복구. 구체 팀장 권한 및 운영 예약 활성화 미확정. ADR-066 및 QA_REPORT 참조.


## A26 — 개발 이력 관리
A21 기능 범위 및 순서 유지. 개발 전용 브랜치 dev/agent-stabilization에 한하여 A26의 운영 배포 격리·보안 검증 조건 충족 후 자동 Commit/Push와 원격 SHA 대조 허용. CLAUDE.md 및 Owner 원문 A26 참조. 확인 불가 시 Push만 보류, 로컬 개발 지속.


## A27 지능형 일정 관리
A21 확장으로 R-SCHED-A27-01~07 등록. Owner 요구사항은 03 원문 기록과 해당 지시 채팅(실명 가능 정보는 Git에 기록하지 않음) 참조. 기존 TeamEvent, PracticalTask, 개인 Agent/Planner/Tool Calling 재사용. 명시 권한 있는 직접 요청과 AI 추천/복수 이동 승인 분리, 기존 승인/운영 경계 유지. 출처/유효기간/최신성, 이동·업무 시간, 원자 변경 및 이력 요구. 세부 점수·시간·팀 권한 PROPOSED. A26 gate 유지.


### A27 1차 구현 추적
방문 제약은 CustomerNote 원문/해시와 MemoryVersion 승인 기록을 연결. 0016은 VisitConstraint 및 EventPlanning만 증분 추가. A/B 후보는 PostgreSQL 일정/업무/승인 규칙으로 검증하되 정확 소요·이동시간 미확인 시 REVIEW_REQUIRED. 명시적 저긴급 CONTACT 이동 가능 후보만 B. 개인 화면 및 DB 브리핑 재검토 표시. 점수/시간/팀/알림 정책 PROPOSED. 실제 외부 및 운영 차단. 상세 QA_REPORT.


### A27 복수 일정 변경 및 이동 검토
명시 본인 CONTACT 복수 변경은 서버 서명 preview와 confirm으로 최신 상태 및 업무 기한/소요시간/권한 확인 후 원자 갱신. 실제 방문/담당자/신규 생성은 이 경로에서 제외. 지역 그룹과 실제 DRIVE 시간 검증 구분, Mock과 실제 분리. 운영 외부 호출 및 자동 변경 금지.


## A28 데모 배포 관리
기존 A26의 개발 전용 브랜치 및 배포 격리 조건/자동 배포 금지 부분만 데모 단계 SUPERSEDED. Owner 단독 기존 Railway 데모에 검증된 논리 단위별 Commit/Push/자동 배포, 데이터 보존형 증분 migration 및 스키마 호환 복구 승인. 최초/각 배포의 실제 환경, 백업/복원, 전체 신규 전송 이력 보안, 관련 QA, API/Web 호환, 실배포 SHA/실사이트 검증 필수. 개인정보·실자료·비밀·DB 초기화·볼륨/원본 삭제·force push·직원 권한/기능 무단 변경·유료 API/요금제 변경 금지 유지. A21~A27 잔여 및 독립 QA 유지. 상세 A28 원문/CLAUDE/QA_REPORT.


### A29 배포 계승 및 대시보드 계획 조건
A28 자동 배포 유지. 실제 Railway DB18 백업/복원 및 원본 volume 보호 gate; 미입증 시 해당 배포만 보류. 비식별 후보는 원본 DAG와 분리하고 각 소스 checkpoint와 release parent/tree/SHA 대응, 전송 객체 검사 필수. 일정 등록 시 명시적 EventPlanning을 동일 transaction으로 저장, 기존 조건은 본인 전용 GET/PUT 및 화면의 updated_at 대조, 연결된 PracticalTask의 ID/긴급도/기한/장비 읽기 전용. 미입력 조건 추정 금지. 기존 권한 정책/미완료 업무 상태 보존.


### A30 실제 최초 배포
A28/A29 policy 유지. 승인된 personal SSH 전용 공개키를 등록해 기존 PG/API read-only backup, protected local backup 및 격리 PG18 restore/migration, 실제 postdeploy row/FK/volume 보존 검증 완료. 기존 원격 09363bf에서 비식별 2d20d87로 FF, API/Web SUCCESS, actual DB0016. 새 deployment는 actual remote release DAG 기준, private source history merge 금지. 기존 staff auth/roles/settings/비용 변경 없음. 실제 scheduler off/test AI 경계 및 A21~A29 잔여 유지.


### A31 AI-first phase1/2 slice
A31 Owner directive extends A21~A30. Runtime activated planning route precedes all natural-language legacy handlers; existing rule path restricted and labeled. Model chooses typed Registry tools, backend executes/validates. New calendar roster/dept/current-event/recommendation/proposal, historical query scope/date/ref from persisted AgentRun, current permission and freshness; explicit server confirmation only, no model approval, current DB revalidate, actual receipt. Team shared calendar read policy unchanged, no team lead/write expansion. Remaining full registry, batch, general final answer, team timeline, proactive Dot UI/jobs and live model QA tracked. No actual external/scheduler activation without existing gates.


## A32 — Owner 확정 정책 (2026-11-29)
A21~A31 유지. QC·Cal·서비스리포트에 한해 관리자 원본 사전 승인 요구 SUPERSEDED. 직원 직접 업로드/AI 채팅의 정상 자료는 기본 검증 후 실제 PostgreSQL 업무 데이터에 등록하고, 독립 검수는 비동기 분리. 거래처·장비 Master 정정, 공용 메모리 승인, 기존 기록 삭제 정책은 유지. 원본/OCR/구조화 값/ID·측정일·단위·Lot/직원·시각/업무·채팅·메시지/페이지·위치/버전·검수 이력 보존. 미확인 값 추정 금지, 식별 실패·오류는 원본/후보 보존. 미검수 자료 즉시 권한 내 조회 가능하되 확정 통계·기술 판단에 무조건 유입 금지.
A31과 동일 개인 AI/하네스/Tool Registry/DB 및 영속 업무 맥락: 첨부 분석이 핵심이면 OCR/표 우선, 진행 중 동일 작업 확인, 동명 거래처 선택 후 최초 첨부 분석 복귀, 실제 저장 결과 확인. 별도 AI 생성 금지. 공식 6단계 총괄 AI 독립 검수 게이트는 원본·채팅·OCR·개인 AI 해석·실제 DB·Master·이력·규칙을 독립 비교(수치·단위·항목·분류·식별·날짜·누락·중복·환각·모순·조치/결과·추론 오류). 정상은 근거 및 검수 완료, 추가 승인/반복 알림 불필요. 이상은 검토 필요 및 관리자/권한 있는 팀장에게 문제 항목, 원본/DB 값, 근거·참조·우선순위·시각 안내. 총괄 AI는 실제 업무 자료 수정/삭제/재작업 지시/직원 자동 배정/승인 대행 금지. 기존 별도 승인 역할 유지. 팀장 권한 자동 확장 금지, 개인 채팅/메모리 전체 노출 금지. 사람 정정 전후 이력 보존. 기존 WorkJob/Scheduler/오케스트레이터 재사용, version dedupe/retry/recovery/scope/freshness/alert dedupe. AI 미연동이면 대기 유지, 모의 검수로 완료 표시 금지. 기존 대기 자료 무조건 소급 승인/삭제 금지. A32 OQA Cal PNG→동명 병원 선택→첨부 분석 복귀→기본 검증→직접 DB→독립 검수 대기; 실제 검수 시 원본/DB 비교→알림만. 실제 AI/모의 AI/규칙 QA 분리, 전체 회귀 및 E2E. 자동 Commit/Push/Railway 정책과 데이터/비용 보호 유지. 원문은 A32 Owner 대화 전문이며 이 항목은 요구사항 요약(축어 복제 아님).

## A33 — 통합 AI 업무수행·실무 권한·CBR·독립 검수 고도화 (2026-11-29)

A33은 A21~A32의 기존 요구사항과 미완료 의무를 유지하면서 다음 범위를 통합 추가한다. 별도 기능별 AI 에이전트를 만들지 않는다. 직원별 통합 AI 에이전트, 총괄 오케스트레이터, 기존 Model Gateway, Planner, Tool Registry, Context Manager, PostgreSQL 및 WorkJob을 재사용한다.

### A33 개발 Work Package

1. WP01 — AI-first Runtime 및 영속 업무 맥락
2. WP02 — A32 첨부 자료 분석 및 직접 등록 완성
3. WP03 — 서비스리포트 데이터 감사, CBR 및 원본 근거
4. WP04 — 채팅 자동 스크롤 및 화면 크기 조절
5. WP05 — 시스템 관리자/실무 팀장 역할 분리, Master 직접 등록, 공용 메모리 승인
6. WP06 — QC·Cal 물질 제품명 및 Lot 관리
7. WP07 — 팀원별 일정 관제 및 실무 업무관리
8. WP08 — Dot 능동형 개인 AI
9. WP09 — 총괄 AI 독립 검수 및 이상 안내
10. WP10 — 잔여 결함, 데이터 보호, 통합 QA 및 독립 감사

상세 요구사항 ID, Owner 원문 위치, 의존성, 상태 및 시험 계획은 docs/handoff/A33_REQUIREMENTS_MAP.md를 따른다. 이 매핑 문서는 Owner 원문을 대체하지 않는다.

### A33에서 명시적으로 변경한 정책

- 신규 거래처·장비는 직원이 기본 검증 후 직접 등록할 수 있다. 기존 Master의 정정·병합·소속 변경·삭제 보호 정책은 유지한다.
- 공용 메모리 승인 권한은 실무 팀장으로 이전한다. 개인/공용 메모리 분리, 출처 및 승인 이력을 유지한다.
- 시스템 관리자는 시스템 운영을 담당하고 실무 팀장은 팀 업무를 담당한다. 실무 팀장에게 ADMIN 권한을 자동 부여하지 않는다.
- A32 직접 등록 자료는 상태를 명확히 표시한 참고 검색·열람을 허용한다. 독립 검수 전 확정 통계 및 확정 기술 판단에는 사용하지 않는다. 이상·식별 오류 자료는 확정 근거에서 제외한다.
- 기존 Master 보호, 총괄 AI의 업무 데이터 read-only, 개인 채팅/메모리 비공개, 승인 없는 타인 업무 변경 금지 및 기존 A21~A32 의무는 유지한다.

### 실행·검증·배포 원칙

AI가 의도·계획·도구 선택·도구 결과 분석·최종 응답을 담당하고, 서버 하네스가 인증·권한·입력·실행·무결성·승인·복구를 강제한다. Mock, DEMO, 제한 모드, 실제 모델 추론, 로컬 DB, 브라우저, 실제 배포 및 Owner 검증을 서로 구분한다. 실제 모델은 약관·무료 사용 조건·데이터 범위·비용을 확인하기 전 활성화하지 않는다.

A33 Owner 원문은 보호된 로컬 파일 A33_OWNER_DIRECTIVE.md에 §0~§26 전체를 보존한다. 원문 SHA-256은 a0db64335a28dfdf81dbf33c293bda307d58b5b795a4e1d6d68c9405e351cf79이다. 원문 및 식별정보는 GitHub에 포함하지 않는다.

공식 6단계 총괄 AI 오케스트레이터의 실제 연결과 공식 7단계 실시간 음성 로드맵은 계속 유지한다.

A33 기준점에서 코드 구현·커밋·Push·배포는 시작되지 않았다. 기존 A31 postdeploy row-level 데이터 보존 확인, API 원본 볼륨 postdeploy 검증 및 실제 Railway DB migration 0017 gate를 유지한다.
