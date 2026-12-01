# RV-01 최신 구현 통합 감사 보고 (2026-12-01)

- 수행: Claude Code. 범위: Owner RV-01 지시. **신규 기능 개발·운영 데이터 수정·migration·신규 유료 API 없음.**
- 시험 환경: 격리 PostgreSQL 18(`labmediline_qa_full12`, 합성 seed). 운영 DB 접속 권한 없음 — 운영 확인은 Railway API·배포 로그로만 했다.
- 상태 라벨: IMPLEMENTED · MOCK_PASS · LOCAL_PASS · DEPLOYED · LIVE_PASS · OWNER_ACCEPTED · PARTIAL · BLOCKED · NOT_TESTED.
  시험 PASS 는 운영 검증 완료가 아니다. 'LOCAL_PASS(실 Gemini)'는 **실제 Gemini + 합성 격리 DB**를 뜻한다.

## 1. 최신 GitHub 및 Railway 상태

| 항목 | 값 | 상태 |
|---|---|---|
| GitHub 기본 브랜치 | `wip/mvp-stage1-4` = `4d39eba` | 확인 |
| 세션 브랜치 | `claude/affectionate-thompson-s8tf4x` = `4d39eba` | 확인 |
| Railway api / web 배포 | 둘 다 `4d39eba`, SUCCESS, 소스 `Foonimon/Labmediline@wip/mvp-stage1-4` | DEPLOYED |
| 운영 DB revision | `def01f1` 배포 로그 `Running upgrade 0017 -> 0018` 확인, `4d39eba` 기동 로그는 upgrade 없음(= head 0018) | DEPLOYED(로그 근거) · 직접 조회 NOT_TESTED |
| 0018 적용 전 백업 | Railway Postgres 볼륨 백업 목록 **0건**, 백업 일정 **없음**(API 조회) — Owner "백업할 것 없음" 지시로 무백업 적용 | BLOCKED(증거 없음) |
| 격리 환경 복원 검증 | 백업이 없어 불가. 0018 다운그레이드→업그레이드 왕복만 QA DB 에서 확인 | BLOCKED / LOCAL_PASS(왕복) |
| 기존 업무 데이터 보존 | 운영 DB 읽기 권한이 없어 행 수 대사 불가. 0018 은 추가형(기존 행 수정 없음, 기존 메모 LEGACY_ACTIVE) — 코드 근거만 | NOT_TESTED |

## 2. 실제 실행한 검증과 결과

| 검증 | 결과 | 상태 |
|---|---|---|
| 백엔드 전체 시험(새 seed) | 199 PASS, 3 XFAIL(아래 결함 재현) | LOCAL_PASS(MOCK) |
| 화면 타입 검사·빌드 | tsc·next build 통과 | LOCAL_PASS |
| 레거시 제거 후 보안·복구 불변식 | 권한 회수 후 과거 답변 숨김, 커밋 직전/직후 장애 복구·중복 없음, 하네스 장애 재시도 후 격리, 세션 격리, 권한 밖 거래처 차단 | MOCK_PASS |
| record_activity 재시도·중복·동시 | 같은 실행 재호출·재전송 시 중복(D1·D2), 서로 다른 실행 동시 2건은 충돌·예외 없음 | 결함 재현 / LOCAL_PASS(동시) |
| 저장 성공 후 AI 응답 실패 | 저장은 커밋되나 사용자에게 실패 안내만, 카드 없음(D3) | 결함 재현 |
| Gemini 실제 도구 호출·저장 | 1턴에서 거래처 확인 2·장비 조회·활동 기록·일정 등록 → DB 활동 +1, 일정 +1, 카드 일치(12.1초) / 신규 장비 draft→submit → 장비 +1(2.8초) / '기억해' → 메모 +1(PROPOSED) | LOCAL_PASS(실 Gemini) |
| 첨부 맥락 | 이미지: OCR 원문·이력 포함 / PDF: OCR 원문 74자 전달 / Excel: 내용 0(D5) / 기존 동일 파일: 열람 불가(D4) | 부분 · 결함 재현 |
| 팀장·공용 메모 승인 | 지정·해제 즉시 반영, 본인 승인 불가, 승인 전 작성자만 보임 | MOCK_PASS |
| QC/Cal 물질·Lot | 같은 물질 재사용, 범위 밖 기록 거부 | MOCK_PASS |
| 공통 활동·KPI | 초안→직원 확인, 확정만 집계, NULL 시간 0 계산 안 함, 팀·전사 권한 | MOCK_PASS |
| 운영 사이트 실제 조작 | 운영 계정·권한 없음 | NOT_TESTED |

## 3. 발견한 결함 및 재현 방법 (수정하지 않음)

재현 시험: `backend/tests/test_rv01_audit.py` (xfail strict — 고쳐지면 XPASS 로 실패해 알려 줌).

| ID | 심각도 | 결함 | 재현 |
|---|---|---|---|
| RV01-D1 | P0 · **FX-01 수정** | 같은 실행에서 모델이 같은 `record_activity` 를 다시 호출하면 활동 2건 생성. 키가 `run:{run_id}:{순번}` 이라 내용 기반 중복 방지가 없음 | `test_record_activity_identical_retry_in_same_run_is_deduplicated` — 2건 생성 확인 |
| RV01-D2 | P0 · **FX-01 수정** | 사용자가 같은 보고를 다시 보내면(새 실행) 같은 활동이 또 생성 | `test_resent_same_report_does_not_duplicate_activity` — 2건 |
| RV01-D3 | P0 · **FX-02 수정(2026-12-01)** | 도구 저장(커밋) 후 다음 모델 호출이 실패하면 사용자에게 "[AI 응답 실패]"만 보이고 저장된 결과·확인 카드가 없음 → 재요청 시 D2 로 중복 위험. 일정(apply_schedule)·장비 등록(submit_master_change)도 같은 구조 | `test_saved_write_is_reported_when_model_fails_afterwards` — 저장 1건, 응답 FAILED, activity_ids 없음 |
| RV01-D4 | P1 · **FX-03 수정** | 채팅에 올린 파일이 이미 등록된 파일(같은 해시, 다른 사용자·초기 적재)이면 DUPLICATE 로 기존 문서에 연결되지만, 소유 확인(`owned_document`) 때문에 업로더·AI 모두 열람 불가(상태 조회 404) | 합성 fixture PDF 를 staff.a 가 채팅 첨부 → outcome DUPLICATE, 상태 조회 404 |
| RV01-D5 | P1 · **FX-04 수정** | 채팅 Excel 첨부는 기존 자동 분류(QC_CAL) 경로로 가고, 열 매핑이 안 되면 후보 0건 + OCR 원문 없음 → AI 가 내용을 전혀 못 봄 | 새 합성 xlsx 첨부 → QC_CAL·NEEDS_REVIEW, 후보 0, ocr_text 0자 |
| RV01-D6 | P2 · **FX-05 정정·일부 정리** | 레거시 잔여 코드: (정정) `harness/context.py` 는 `digest` 가 장애 분석·일정 API 에서 쓰여 **사용 중**, 맥락 압축 부분만 채팅에서 미사용. `providers/*.generate`·`gateway.generate` 호출처 없음, `planner.py` 일부·`verifier` 는 다른 화면용으로 남음 | 정적 확인(import·호출처 0) |
| RV01-D7 | 운영 | 운영 Postgres 백업·일정 없음 — 0018 은 무백업 적용 | Railway `volumeInstanceBackupList`=[] |

## 4. 기존 기능별 구현·검증 상태

| 기능 | 상태 |
|---|---|
| AI 직접 대화(전 직원, Gemini flash-lite, 스트리밍) | IMPLEMENTED · DEPLOYED · LOCAL_PASS(실 Gemini) · 운영 LIVE NOT_TESTED |
| Claude Sonnet 경로 | IMPLEMENTED · MOCK_PASS · 미활성(키·유료 승인 없음) |
| 규칙 엔진·planner 응답 경로 제거 | IMPLEMENTED · DEPLOYED · MOCK_PASS(불변식) |
| 일정 실제 등록·완료 주장 확인 | IMPLEMENTED · DEPLOYED · LOCAL_PASS(실 Gemini) |
| 장비·거래처 AI 등록(draft→submit) | IMPLEMENTED · DEPLOYED · LOCAL_PASS(실 Gemini) |
| 첨부 OCR 맥락(이미지·PDF) | IMPLEMENTED · DEPLOYED · LOCAL_PASS / Excel·중복 파일 PARTIAL(D4·D5) |
| 업무 기록 Staging·'기억해' | IMPLEMENTED · DEPLOYED · LOCAL_PASS(실 Gemini) |
| 팀장 역할·공용 메모 승인(C11) | IMPLEMENTED · DEPLOYED · MOCK_PASS · 운영 팀장 지정은 Owner 수행(미확인) |
| QC/Cal 물질·Lot(C13) | IMPLEMENTED · DEPLOYED · MOCK_PASS · 채팅 실사용 NOT_TESTED |
| 공통 업무 활동(C14) | IMPLEMENTED · DEPLOYED · LOCAL_PASS(실 Gemini) · 중복 결함 D1~D3 |
| KPI 집계(C17) | IMPLEMENTED · DEPLOYED · MOCK_PASS · 가중치·목표 PROPOSED |
| 팀장 업무 현황(C15) | IMPLEMENTED · DEPLOYED · MOCK_PASS |
| 독립 검수(C18) | IMPLEMENTED · DEPLOYED(꺼짐) · MOCK_PASS · Owner 보류 |
| Dot 개인 비서(C16) | IMPLEMENTED · DEPLOYED · MOCK_PASS |
| OWNER_ACCEPTED | 없음(실사이트 Owner 승인 기록 없음) |

## 5. 신규 Owner 요구사항과 현재 코드의 차이 (조사만)

| 요구 | 현재 코드 | 차이 |
|---|---|---|
| AI 의 업무 DB 접근을 추가로 제한하지 않는다 | AI 는 도구(약 30개)로만 접근. 서버가 직원별 거래처 범위·조직·쓰기 도구 실행 중 여부를 확인. 결과 6000자, 왕복 6회, 50초 상한. 임의 SQL 없음 | 새 제한은 추가하지 않았음. 기존 한계(도구에 없는 조회 불가, 결과 잘림·왕복 상한)는 남아 있음 — 넓힐지는 Owner 결정 |
| PostgreSQL 이 초기 적재·이후 업무 데이터 관리 | 거래처·장비·SR·QC/Cal·일정·업무·활동·메모 모두 PostgreSQL | 일치 |
| 대화는 AI 가 의미를 판단·구조화해 기억 | 대화 원문은 messages 에 저장, AI 에는 최근 12턴 원문만 전달. 구조화 저장은 AI 도구 호출 시에만(업무 기록 Staging·활동·메모·CBR 순번). `agent_memories` 는 수동 API 로만 기록, 레거시 맥락 압축(`context.py`)은 미사용 | AI 가 대화를 구조화해 장기 기억하는 저장소·쓰기 경로 없음(세션 넘어가면 원문 12턴 외 기억 없음) |
| Raw Data 3개월 보관 | messages·run_events·attachments(documents/pages)·audit_logs 모두 기간 제한 없음, 삭제/보관 작업 없음. 세션 삭제는 soft delete | 보관 기간·대상 정의·만료 처리 없음. 원본 문서(SR·QC 원본)는 정본 근거라 3개월 삭제 대상에서 제외할지 결정 필요 |
| 직원 업무평가는 대화 원문이 아닌 업무 API 이벤트 기반 별도 저장소 | KPI 는 `work_activities` 집계 — 활동은 **AI 가 대화에서 만든 초안을 직원이 확인**한 것(대화 파생). 업무 API 이벤트는 audit_logs 에 일부 남지만 평가용 이벤트 스키마·별도 저장소 없음 | 평가 이벤트 수집 지점·스키마·저장소 없음. 현재 KPI 원천이 대화 파생이라 요구와 다름 |

평가 이벤트 후보 수집 지점(코드 위치): 활동 확인 `api/practice.py confirm_activity`, 일정 변경 `harness/schedule_mutations.py _record`, 장비·거래처 등록 `api/master_changes.py submit`·`harness/work_tools.py submit_master_change`, 기록 직접 등록 `direct_records.py`, 업무 상태 변경 `api/practical.py`, SR/QC/Cal 승인 `candidates.py`.

## 6. 수정 대상 파일 및 후속 태스크(제안)

| 후속 | 대상 | 내용 |
|---|---|---|
| FX-01 (D1·D2) | `harness/work_tools.py record_activity`, 필요 시 0019 | 내용 기반 멱등키(수행자·일자·거래처·유형·시작시각) 또는 직전 동일 활동 확인 후 기존 반환 |
| FX-02 (D3) | `harness/runtime.py _direct_failure_reply`, `harness/direct_agent.py` | 실패 시에도 이미 성공한 쓰기 도구 결과(활동·일정·장비·메모 카드)를 응답 블록에 붙이고 "저장됨" 명시 |
| FX-03 (D4) | `direct_records.owned_document`, `api/attachments.py` | 중복 파일이면 업로더 세션에서 읽을 수 있게(본인 세션 첨부 메시지 기준 허용) 또는 사본 문서 |
| FX-04 (D5) | `api/attachments.py`, `ingest/worker.py` | 채팅 Excel 도 CHAT_FILE 로 시트 텍스트 추출해 AI 에 제공 |
| FX-05 (D6) | `harness/context.py`, `providers/*.generate`, `gateway.generate` | 미사용 레거시 제거 |
| RQ-01 | 신규 | AI 구조화 기억 설계(무엇을·언제·어디에) — 저장 기술 선정은 Owner 결정 후 |
| RQ-02 | 신규 | Raw Data 3개월 보관 정책(대상·예외·만료 작업) |
| RQ-03 | 신규 | 업무 API 이벤트 기반 평가 저장소(이벤트 스키마·수집 지점·KPI 원천 전환) |

## 7. Owner 결정이 필요한 사항

1. 운영 Postgres 백업 정책: 현재 백업·일정이 없다. Railway 볼륨 백업 일정 설정 여부(비용·보관 기간 확인 필요).
2. 운영 데이터 보존 대사: 운영 DB 읽기 전용 접근(또는 관리자 대사 API 실행) 허용 여부.
3. Raw Data 3개월 대상 범위: 대화·실행 이벤트·첨부 원본·감사 로그 중 무엇을 지우고, SR·QC 원본 문서처럼 정본 근거는 예외로 둘지.
4. 평가 저장소: 별도 DB/스키마/서비스 중 무엇으로 할지, KPI 원천을 대화 파생 활동에서 업무 API 이벤트로 바꿀지.
5. AI DB 접근 범위: 결과 6000자·왕복 6회·도구 목록 밖 조회 불가를 넓힐지.
6. FX-01~05 수정 착수 순서(권장: FX-02 → FX-01 → FX-03 → FX-04 → FX-05).

## 수정 이력
- FX-02(D3): 실패 응답에 실제 커밋된 쓰기 결과(활동·일정·장비/거래처·메모·업무 기록)만 카드·문장으로 표시, 롤백된 쓰기는 표시 안 함. 시험 `test_saved_write_is_reported_when_model_fails_afterwards`, `test_rolled_back_write_is_not_reported_as_saved`.
- FX-01(D1·D2): record_activity — 직원별 DB 잠금(pg_advisory_xact_lock)으로 직렬화 후 같은 날·거래처·유형·시작시각 활동이 있으면 저장하지 않고 DUPLICATE_SUSPECT(기존 기록) 반환, 사용자가 별개 활동이라 확인하면 allow_duplicate 로 저장. 동시 실행 2건 → 1건. 실제 Gemini: 같은 보고 재전송 시 신규 0건·기존 기록 안내 확인.
- FX-03(D4): 같은 파일이라 기존 문서에 연결된(DUPLICATE) 본인 채팅 첨부는 읽기(상태·미리보기·AI 열람)만 허용, 유형 변경·등록 등 쓰기는 기존대로 소유자만. 거래처 범위 필터 유지.
- FX-04(D5): AI 첨부 도구가 xlsx 시트 내용(시트별 최대 60행·15열, 3000자)을 읽기 전용으로 전달. 구형 xls 는 '읽지 못함' 안내.
- FX-05(D6): 삭제된 planner 모듈을 참조해 실행 불가였던 `scripts/qa_gemini_planner_live.py` 제거. `context.py`·provider `generate`(페이로드 보호 시험 대상)는 사용 중이라 유지 — D6 일부 정정.
