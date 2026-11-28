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

**실행 승인 범위: 1~4단계 로컬 MVP.** 유료 Claude API·실제 웹 검색·외부 배포(임시 검수 터널 제외)·실제 회사 자료 처리는 별도 승인 전 금지.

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
