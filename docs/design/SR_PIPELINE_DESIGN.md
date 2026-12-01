# 서비스 리포트 데이터 구조화 및 PostgreSQL 적재 파이프라인 설계 (v2)

- 상태: **PROPOSED**(Owner 확인 전). 설계·태스크 분해만 한다. 운영 스키마 변경·migration 실행·실제 적재·유료 API·운영 브랜치 Push·배포는 하지 않는다.
- v1: 2026-12-01 `c55ac23`. **v2: 2026-12-01 Owner 독립 검수 반영**(아래 §0). 기준 코드: 세션 브랜치 HEAD(운영 배포본 `6bcfc68` + 설계 문서), 운영 DB revision 0019.
- 표기: **[확인]** 코드·문서로 직접 확인 · **[제안]** 이 문서의 설계 · **[Owner 확정]** · **UNKNOWN** 확인 못 함 · **[미확정]** Owner 결정 대기.
- 이 설계는 **업무 데이터 정밀화 트랙**의 하위 태스크(SR-PIPE)다(§17).

## 0. v2 변경 요약 (독립 검수 지적 → 반영 위치)

| 검수 지적 | v2 반영 | 위치 |
|---|---|---|
| JSON Schema `checked` 와 작업 구분 테이블 불일치 | 양쪽 모두 `mark ∈ {CHECKED, UNCHECKED, UNREADABLE}` + 별도 `status`. 행 없음 = 양식에 해당 칸 없음/근거 없음(≠ 미체크) | §5.2, §7, §8 |
| 체크·미체크·판독불명 구분 | 판정 규칙·DB CHECK 제약·집계 규칙 명시 | §5.2 |
| 리포트 영속 ID 와 OCR 처리 버전 ID 분리 | 영속 `report_id`/`report_no` ↔ 처리 버전 `candidate_id`(lineage·version) ↔ 출처 고정 `source_anchor` | §4 |
| 재처리·수정본 적재 시 정본 중복 방지 | 출처 앵커 고유 제약 + `target_report_id` 갱신 경로 + 리포트 수정 이력 테이블. 현 코드의 중복 경로 4가지를 근거로 제시 | §1.3, §12 |
| PPT 수정값 ↔ 업무 필드 연결 | 필드 참조 문법(`field_ref`) + 슬라이드 메타 + 도형 이름 계약 + 매핑표 | §9 |
| A32 직접 등록·독립 AI 검수 유지 | Pipeline B 는 기존 `propose_record_registration` → `direct_records` 경로, 수정본도 `PENDING_AI` 검수 대상 | §11 |
| 기존 모델·API 최대 재사용 | QC/Cal 측정은 기존 `qc_results`·`cal_events`, 후보·검증·정정·승인 API 재사용, 신규 테이블 최소화 | §3 |
| Raw Data 를 SR 전용으로 만들지 말 것 | SR 문서에서 분리 → 전사 공통 설계 `docs/design/RAW_DATA_RETENTION_DESIGN.md`(RQ-02). 업무 증빙 원본은 보류 | §13 |
| Migration 0020 번호 확정 금지 | "M-SR(번호 미정)"으로 표기 | §7 |
| 로드맵 정합성 | 업무 데이터 정밀화 편입, 콜은 A34, 기억·Raw 는 전사 공통, 평가는 RQ-03 연계만 | §17 |

## 0.2 v2.1 보완 (2차 독립 검수 반영, 부분 보완 — 나머지는 v2 그대로)

| 검수 지적 | 반영 | 위치 |
|---|---|---|
| `source.anchor` 가 파일 해시·쪽을 필수로 요구 | 출처 종류별 식별자 계약(문서 쪽·이미지·AI 대화·화면 입력·정본 수정)으로 분리, 물리 앵커는 문서·이미지만 | §4.1, §8 |
| 첨부 없는 자연어 보고 | 대화 출처(`chat`)로 정상 구조화·등록, 기존 `create_from_chat` 경로 재사용 | §12 B-0 |
| 기존 정본 앵커 Backfill·기존 중복 조사·충돌 규칙 | 읽기 전용 조사 → 분류 → 충돌은 앵커 미생성·사람 결정(자동 삭제·병합 금지) | §13.1 |
| 동시 등록·개정 트랜잭션 안전성 | 기존 조직 단위 잠금 재사용(격리 QA 재현으로 확인) + 행 잠금 + 고유 제약 3중 | §13.2 |
| CBR·QC/CAL·활동의 최신 개정 조회 | 소비처별 "참조 vs 복사" 조사 결과와 검증 계획 | §13.3 |
| 기존 코드 결함 재현 | `backend/tests/test_sr_dup_repro.py` 10건 — 결과 §1.3 | §1.3 |
| T0 원본 자료 | 첨부 3종 분석(비식별 요약) | §20 |
| Raw: 기억 참조로 무기한 보관 금지·백업 복원 재노출·3개월≠90일 | `RAW_DATA_RETENTION_DESIGN.md` 보완 | RQ-02 문서 |

## 0.1 자료 확인

| 자료 | 상태 |
|---|---|
| 저장소·브랜치 | [확인] `wip/mvp-stage1-4`(운영), 세션 브랜치 `claude/affectionate-thompson-s8tf4x` |
| 인수인계·정본 | [확인] `CLAUDE.md`, `docs/handoff/CLAUDE_EXECUTION_CHECKPOINT.md`, `docs/spec/PROJECT_SPEC_v2.3.md` |
| Google Drive 정본 | **UNKNOWN**(세션에 연결 없음) |
| 첨부 ① 원본 PDF 35쪽 · ② Gemini OCR 보고서 · ③ `service_reports_editable.pptx` | **UNKNOWN — 미업로드**. T0 착수 조건(§18) |

양식 3종(1~14쪽 공급사(타사) 양식, 15~23·35쪽 자사 의뢰·완료일 양식, 24~34쪽 자사 단일 날짜 양식)은 지시서 기재 내용만 근거로 설계했다.

## 1. 현재 프로젝트·DB 감사

### 1.1 서비스 리포트 관련 기존 구현 [확인]

| 영역 | 기존 구현 | 근거 |
|---|---|---|
| 원본 파일 | `documents`(sha256, storage_key, data_type, status) · `pages`(ocr_text, words JSONB, ocr_engine, confidence) | `app/models.py` |
| OCR | 로컬 tesseract(kor+eng), PDF 텍스트 레이어 우선 — 외부 전송 없음 | `app/ingest/ocr.py` |
| SR 추출 | 규칙 추출기 11개 필드(방문일·병원·모델·일련번호·담당자·증상·추정/확정원인·조치·결과·후속) | `app/ingest/extract.py FIELDS` |
| 처리 버전 | `record_candidates`(candidate_id, **lineage_id, version**, parent_candidate_id, schema/extractor_version, status) — `UNIQUE(lineage_id, version)` | `models.py:291~313` |
| 필드 근거 | `extracted_fields`(field_name **VARCHAR(50)**, raw_value, normalized_value, page_no, bbox, source_text, confidence, origin EXTRACTED/MANUAL, manual_verified) — `UNIQUE(candidate_id, field_name)` | `models.py:316~332` |
| QC/Cal 행 | `candidate_qc_rows` → 승인 시 `qc_results`·`cal_events`(report_id FK) | `candidates.py:_approve_report` |
| 정정 | `revise()` 는 원 버전을 고치지 않고 새 버전 생성 + `corrections` | `candidates.py:249` |
| 검증 | `validation_cases`·`failure_items`, 중복 규칙 DUP-01~03 | `integration.py` |
| 정본 | `service_reports`(report_id, **report_no IDENTITY**, occurred_at DATE NOT NULL, 텍스트 6칸, revision, source_*, **candidate_id UNIQUE NOT NULL**) | `models.py:371` |
| 승인 경로 | 관리자 승인 `POST /api/candidates/{id}/approve` → `_approve_report`(candidate_id 기준 멱등) | `api/candidates.py:171`, `candidates.py:436` |
| A32 직접 등록 | `direct_records`: 기본 검증 → 정본 저장 → `record_registrations`(review_status `PENDING_AI`, **report_id UNIQUE**) → `RECORD_REVIEW` 작업 등록 | `direct_records.py:137~175`, `models.py:1501` |
| 독립 검수 | `RECORD_REVIEW` 작업은 큐가 아직 가져가지 않음(Owner 활성화 전 대기), 활동 검수는 `AI_REVIEW_ENABLED=false` | `jobs.py:79`, `reviewer.py` |
| AI 도구 | `classify_attachment` → `get_session_attachments` → `propose_record_registration` | `harness/direct_agent.py:97`, `work_tools.py` |
| CBR | `failure_cases`·`case_visits(report_id)`·`case_actions(parts TEXT)`·`case_revisions` | `cbr.py` |
| 마스터 | `customers`(+aliases·이름 이력), `devices`(serial_no), `equipment_models`, `users`, `materials`(0018) | |
| 활동 | `work_activities`·`work_activity_links(target REPORT)` | 0018 |
| 콜 | 전용 테이블 없음(`consultations` 만) | |

### 1.2 이번 요구 대비 한계 [확인]
1. 작업 구분 복수·부품·측정값(QC/Cal 외)·의뢰/완료/단일 날짜 구분·양식 유형·필드 상태를 담을 곳이 없다.
2. `occurred_at` NOT NULL — 날짜 불명 원문을 정본에 둘 수 없다.
3. `extracted_fields` 에 필드 상태(6종) 열이 없다(`manual_verified` 불리언뿐).
4. 전산화 PPT 를 원본 쪽·필드와 묶는 계약이 없다.

### 1.3 정본 중복 경로 — 격리 QA 재현 결과 (v2.1, `backend/tests/test_sr_dup_repro.py`)

v2 의 코드 판독 중 **D-4 는 틀렸다**: SR 도 기존 정본 중복 규칙이 있다(`validation/rules.py:196` DUP-01 = 같은 거래처·장비·방문일, `candidates.py:88 _duplicates`, MAJOR → 승인 차단). 재현 시험으로 다시 판정했다(합성 조직·합성 데이터, PostgreSQL 18 격리 DB).

| # | Owner 검증 항목 | 시험 | 결과 |
|---|---|---|---|
| R1 | 같은 원본 반복 추출·승인 | 같은 문서·쪽을 같은 값으로 재처리 | **새 계보 생성(D-1 재현)**, 그러나 DUP-01 로 승인 차단 → 정본 1건 유지 |
| R2 | 같은 쪽 신규 계보 | 재처리에서 방문일만 하루 다르게 판독 | **결함 재현: 같은 원본 쪽에서 정본 2건**(xfail strict). 단, 현재 문서 재처리 API 는 없어 워커 함수로 모의 — **잠재 결함**(재처리·재OCR 기능 추가 시 실제화) |
| R3 | 등록 리포트 정정·재처리 | 승인 후보 정정 요청 | `409 NOT_EDITABLE`, 정본 무변경 — 중복은 없으나 **정정 경로 자체가 없음(D-3, 기능 공백)** |
| R4 | 같은 후보 반복 승인 | 같은 후보 2회 승인 | 멱등(같은 report_id) — 안전 |
| R5 | 동시 승인 | 같은 키의 대기 후보 2건을 동시 승인(스레드 2개) | 1건 200·1건 409, 정본 1건 — **조직 단위 advisory lock**(`candidates.py:388`, `direct_records.py:91`)과 승인 직전 재검증이 막음 — 안전 |
| R5b | 순차 승인 | 대기 후보 2건 순차 승인 | 두 번째 DUP-01 차단 — 안전 |
| R6 | 재스캔 문서 | 해시 다른 같은 내용 | DUP-01 표시·승인 차단 — 안전 |
| R6b | 재스캔 + S/N 판독 실패 | 장비 미식별 | ENT-02 로 차단 — 안전(장비 확정 후 DUP-01 판정) |
| R7 | 업무 데이터 변경 | 차단된 중복 시도 후 기존 정본 | 값·revision·candidate_id 불변 — 안전 |
| R8 | Excel 매핑 재적용(실제 API 반복 추출 경로) | 1행 승인 후 같은 매핑 재적용 | 승인 행 재생성 없음, 미승인 행만 재생성 — 안전 |

추가 확인(코드):
- **D-6 문서 1개 = 리포트 1건**: 워커가 SR PDF 전체 쪽을 한 번에 추출해 후보 1건을 만든다(`ingest/worker.py:149-151`). 35쪽 묶음 PDF 는 리포트 35건이 아니라 1건이 된다 → 쪽 단위 분할이 선행 과제(§12 A-2).
- **D-5** `record_registrations.report_id UNIQUE`(수정본 검수 이력 저장처 없음)는 그대로 유효.
- Excel 재적용은 `APPROVED` 행만 건너뛰고 `REGISTERED`(A32 직접 등록) 행은 다시 만든다(`integration.py:474`) — 값이 같으면 DUP-01 이 막지만 값이 다르면 R2 와 같은 위험(미재현, 코드 판독).
- 장비 S/N 퍼지 일치(`identify.py:132`, 유사도 0.85)는 오판독 S/N 을 다른 장비로 연결할 수 있음(미재현, 검토 대상).

전체 백엔드 시험: **220 passed, 1 xfailed**(R2).

## 2. 기존 확정 정책과의 충돌

| # | 충돌 | 해결안 |
|---|---|---|
| C1 | Raw 3개월 vs v2.3 "원본·이력 보존" | **SR 범위에서 다루지 않음** → 전사 공통 RQ-02 설계로 이관. 업무 증빙 원본(SR 원본 PDF 등)의 보관·삭제는 **Owner 확정 전 보류**(§13) |
| C2 | SR 원본의 법정·계약 보관 의무 | UNKNOWN — RQ-02 의 보류 근거 |
| C3 | 자동 등록 vs 관리자 승인 | 충돌 없음. Pipeline B = A32 직접 등록 + 비동기 독립 검수. Pipeline A(과거 35건 초기 적재)는 Owner 지시대로 관리자 일괄 승인 |
| C4 | 채팅 원문 업무 DB 저장 금지 | 충돌 없음. `source_message_ids` 참조만 |
| C5 | 평가 데이터 분리 | SR 은 평가 저장소에 쓰지 않음. RQ-03 이벤트 연계만(§17) |
| C6 | 수기 판독용 외부 AI 비전 = 회사 문서 외부 전송 | Owner 결정(§19). 유료 API 는 승인 전 금지 |

## 3. 재사용 vs 신규

| 필요 | 판단 | 이유 |
|---|---|---|
| 거래처·장비·직원·모델 | **재사용** `customers`·`devices`·`users`·`equipment_models` | |
| 원본·쪽·OCR | **재사용** `documents`·`pages` | |
| 처리 버전·필드 근거·정정·검증 | **재사용** `record_candidates`·`extracted_fields`·`corrections`·`validation_cases` (+열 추가) | |
| 승인·직접 등록 API | **재사용** `POST /api/candidates/{id}/approve`, `direct_records`, AI 도구 `propose_record_registration` | 신규 등록 도구를 만들지 않음 |
| 정본 본문 | **재사용** `service_reports` + 열 추가 | CBR·QC/Cal·활동이 report_id 를 참조 |
| QC/Cal 성격 측정값 | **재사용** `candidate_qc_rows` → `qc_results`·`cal_events` | 이미 SR 하위로 저장 |
| 소모품·시약 Lot | **재사용** `materials`·`record_materials`(0018) | 부품 행에서 선택 연결 |
| CBR | **재사용**, 후행으로 SR 작업·부품 참조 | |
| 작업 구분(복수) | **신규** `service_report_work_types` | 저장처 없음 |
| 작업 세부(수행/예정/권장/가정) | **신규** `service_report_actions` | `case_actions` 는 장애 사례 전용 |
| 부품 | **신규** `service_report_parts` | 구조화 부품 없음, `sales_lines` 와 분리 |
| QC/Cal 외 점검 측정(전후 비교) | **신규** `service_report_measurements` | 온도·압력·전압 등 |
| 출처 고정(중복 방지) | **신규** `service_report_sources` | §4 |
| 정본 수정 이력·수정본 검수 | **신규** `service_report_revisions` | D-3·D-5 |
| PPT 필드 매핑 | **신규** `transcript_field_maps` | §9 |

## 4. 식별자 모델 (영속 ID ↔ 처리 버전 ID 분리) [제안]

| 층 | 식별자 | 바뀌는가 | 용도 |
|---|---|---|---|
| 업무 리포트(정본) | `service_reports.report_id`(UUID) · `report_no`(사람용 번호) [확인 기존] | **불변** | CBR·QC/Cal·활동·화면 링크 |
| 출처 앵커 | `source_anchor = sha256(원본 파일):쪽번호` (`service_report_sources`) | 불변 | "이 원본 쪽은 이미 리포트 R 이다" 판정 |
| 처리 계보 | `record_candidates.lineage_id` | 앵커당 1개(재처리도 같은 계보) | OCR·AI·PPT·검수 버전 묶음 |
| 처리 버전 | `record_candidates.candidate_id` + `version` + `extractor_version` | 처리마다 새로 | OCR 재처리·PPT 반영·검수자 수정 각각 |
| 정본 개정 | `service_reports.revision` + `service_report_revisions` | 반영마다 +1 | 어떤 처리 버전이 정본에 반영됐는지 |

규칙:
1. 정본은 **처리 버전이 아니라 앵커에 묶인다**. `service_reports.candidate_id` 는 "현재 반영된 처리 버전"을 가리키는 포인터로 의미를 바꾼다(UNIQUE 유지 — 한 버전은 한 리포트에만 반영).
2. 후보에 `target_report_id`(nullable)를 추가해 "기존 리포트 R 의 개정 후보"를 표시한다. 있으면 승인·등록이 **INSERT 가 아니라 개정**이 된다.
3. 같은 앵커로 재처리하면 새 계보를 만들지 않고 기존 계보에 `version+1` 을 만든다(D-1 해소). 계보의 이전 미확정 버전은 `SUPERSEDED`.
4. 앵커는 `UNIQUE(org_id, document_sha256, page_no, role)` — 같은 원본 쪽이 두 리포트에 연결될 수 없다(D-2 해소).

### 4.1 출처 종류별 식별자 계약 (v2.1)

| 출처 종류 `kind` | 필수 식별자 | 앵커 문자열 | 정본 1건에만 연결(고유) | 비고 |
|---|---|---|---|---|
| `DOCUMENT_PAGE` PDF·스캔 1쪽 | document_sha256, page | `doc:<sha256>:<page>` | **예**(물리 원본) | 35쪽 묶음은 쪽마다 |
| `DOCUMENT_WHOLE` 쪽 구분 불가 문서(기존 정본 Backfill 용) | document_sha256 | `docwhole:<sha256>` | 예 | 기존 다쪽 문서 정본 |
| `IMAGE` 사진·캡처 | document_sha256 | `img:<sha256>` | 예 | 쪽 = 1 |
| `SHEET_ROW` Excel 행 | document_sha256, sheet, row | `xls:<sha256>:<sheet>:<row>` | 예 | |
| `CHAT` AI 대화(첨부 없음 포함) | session_id, message_ids(≥1), 후보 계보 | `chat:<session_id>:<lineage_id>` | 아니오 — 멱등 키로만 사용 | 원문은 참조만(저장 금지 정책 유지) |
| `FORM` 화면 직접 입력 | 클라이언트 제출 키(submission_id), user_id | `form:<submission_id>` | 아니오 — 멱등 키 | 같은 제출 재전송 중복 방지 |
| `REVISION` 정본 수정 | report_id, base_revision | (앵커 없음) | — | 새 리포트를 만들지 않고 개정 |

- 물리 앵커(문서·이미지·Excel 행)만 "한 원본 = 한 리포트"를 강제한다. 대화·화면 입력은 같은 사건을 다른 날 다시 말할 수 있으므로 앵커로 막지 않고 **업무 키 중복(DUP-01)** 으로 사람 확인을 받는다.
- 한 리포트는 출처를 여러 개 가질 수 있다(예: 대화로 먼저 등록 → 나중에 스캔 첨부). 나중 출처는 `REVISION`(개정) 또는 `service_report_sources` 행 추가로 연결한다.
- `service_report_sources` 의 `document_sha256`·`page_no` 는 NULL 허용으로 바꾸고 `kind`·`anchor` 열을 둔다. 고유 제약은 물리 출처만: `UNIQUE(org_id, anchor) WHERE kind IN ('DOCUMENT_PAGE','DOCUMENT_WHOLE','IMAGE','SHEET_ROW')`(부분 고유 인덱스).

## 5. 데이터 사전

### 5.1 문서·양식 (`service_reports` 추가 열)
| 항목 | 열 | 형식 | 비고 |
|---|---|---|---|
| 양식 유형 | `form_type` | VARCHAR(30) | `VENDOR_FORM_V1`·`LMD_REQ_DONE`·`LMD_SINGLE_DATE`·`SESSION`(대화 입력) |
| 발행처 | `form_issuer` | VARCHAR(50) | 공급사(타사) / 자사 |
| 양식 버전 | `form_version` | VARCHAR(20) | 원본 확인 후 |
| 데이터 상태 | `data_status` | VARCHAR(20) | `ACTIVE`(기존 행 기본)·`SUPERSEDED`(취소) |

### 5.2 작업 구분 (`service_report_work_types`) — v2 수정

| 열 | 값 | 뜻 |
|---|---|---|
| `work_type` | `INSTALLATION`·`PM`·`REPAIR`·`TRAINING` | |
| `mark` | `CHECKED` | 체크 표시가 있음 |
| | `UNCHECKED` | 칸이 보이고 **명확히 비어 있음** |
| | `UNREADABLE` | 칸은 있으나 체크 여부 판독 불가(흐림·번짐·가림) |
| `status` | 필드 상태 6종 중 `confirmed`·`pending_review`·`unreadable`·`inferred`·`conflicting` (`blank` 불가 — 빈 칸은 `UNCHECKED`) | |

- **행이 없음** = 양식에 그 칸이 없거나(대화 입력 등) 근거가 없음. **미체크로 해석하지 않는다.**
- 제약: `mark='UNREADABLE'` ⇒ `status IN ('unreadable','pending_review')`; `mark='UNCHECKED'` 는 OCR 단독으로 `confirmed` 불가(검수자 또는 PPT 확인 필요) — 빈칸 오판독 방지.
- 집계: "수리 건수"는 `mark='CHECKED' AND status='confirmed'` 만. `UNREADABLE` 은 별도 '판독 불명' 건수로 공개.
- 대화 입력(Pipeline B): 직원이 말한 작업만 `CHECKED` + origin `SESSION`, 말하지 않은 구분은 행을 만들지 않는다.

### 5.3 장비·거래처
| 항목 | 원문(extracted_fields) | 정규화 |
|---|---|---|
| 장비명·제조원·설치일·제조년월 | `device_name`·`manufacturer`·`installed_on`·`manufactured_ym` | `equipment_models` 후보 |
| 일련번호 | `serial_no` | `service_reports.device_id`(정확 일치만) + `device_match_status` |
| 병원명 | `hospital` | `customer_id` + `customer_match_status` |
| 전화·주소 | `phone`·`address` | 업무 테이블에 복제 안 함(거래처 정본과 다르면 정정 후보만) |

### 5.4 업무 내용
| 항목 | 저장 |
|---|---|
| 고장내역 / 수리내역 (분리) | `service_reports.symptom` / `action` [기존] |
| 점검확인 | `service_reports.inspection_note`(신규) |
| 작업 세부 | `service_report_actions`: action_kind, **occurrence `PERFORMED`·`PLANNED`·`RECOMMENDED`·`HYPOTHETICAL`**, description(+raw) |
| QC·Cal 결과 | 기존 `candidate_qc_rows` → `qc_results`·`cal_events` |
| 그 밖의 측정값·전후 비교 | `service_report_measurements`: item, phase `BEFORE`·`AFTER`·`SINGLE`, value NUMERIC + value_raw, unit(원문 없으면 NULL) |
| 후속 조치 | `follow_up` [기존] + action occurrence PLANNED/RECOMMENDED |

### 5.5 부품 (`service_report_parts`)
| 열 | 비고 |
|---|---|
| part_no / part_name (+raw) | 원문·정규화 분리 |
| quantity(NUMERIC) / quantity_raw / quantity_unit | 미기입 NULL(**0 금지**) |
| unit_price / amount | NUMERIC(14,2) |
| basis | `PARTS_TABLE`(부품표 명시)·`REPAIR_TEXT`(수리내역 언급)·`RECOMMENDATION`·`UNCERTAIN_QTY` |
| billing_status | `UNKNOWN` 기본 — **교체 사실만으로 판매 확정 금지** |
| sales_line_id / material_id | 확인된 경우만 연결 |
| 합계·VAT 포함 청구액 | `service_reports.parts_total`·`billed_total_vat` + `totals_status`(원문≠계산 → conflicting) |

### 5.6 날짜·사람
| 항목 | 열 | 비고 |
|---|---|---|
| 의뢰일 / 완료일 / 단일 기재일 | `requested_on`·`completed_on`·`written_on` DATE + `*_raw` + `*_status` | 단일 날짜는 `written_on` 에만 — **완료일로 자동 확정 금지** |
| 대표 날짜 | 기존 `occurred_at` + 신규 `occurred_at_basis`(`COMPLETED`·`WRITTEN`·`REQUESTED`·`VISIT`) | 어느 날짜를 대표로 썼는지 공개. 확정 날짜가 하나도 없으면 정본 등록 보류(현 NOT NULL 유지) |
| 엔지니어 | `technician`(원문, 기존) + `engineer_user_id` + `engineer_status` | 서명 추정은 `inferred` |
| 고객 확인 소속·담당자·서명 | `customer_signer_org`·`customer_signer_name`·`signature_present` + 상태 | |

## 6. ERD

```mermaid
erDiagram
  documents ||--o{ pages : has
  documents ||--o{ service_report_sources : "원본/전산화본 쪽"
  service_reports ||--o{ service_report_sources : "앵커(UNIQUE sha256+page+role)"
  record_candidates }o--o| service_reports : "target_report_id (개정 후보)"
  service_reports |o--|| record_candidates : "candidate_id = 현재 반영 버전"
  record_candidates ||--o{ extracted_fields : "field_ref 별 값"
  record_candidates ||--o{ corrections : from_to
  record_candidates ||--o{ candidate_qc_rows : has
  service_reports ||--o{ service_report_revisions : "개정 이력·검수 상태"
  service_reports ||--o{ service_report_work_types : has
  service_reports ||--o{ service_report_actions : has
  service_reports ||--o{ service_report_parts : has
  service_reports ||--o{ service_report_measurements : has
  service_reports ||--o{ qc_results : "report_id 기존"
  service_reports ||--o{ cal_events : "report_id 기존"
  service_reports ||--o| record_registrations : "A32 최초 등록 기존"
  documents ||--o{ transcript_field_maps : "PPT 도형 ↔ field_ref"
  customers ||--o{ service_reports : customer_id
  devices ||--o{ service_reports : device_id
  users ||--o{ service_reports : engineer_user_id
  service_report_parts }o--o| sales_lines : "확인 시만"
  service_report_parts }o--o| materials : "확인 시만"
  service_reports ||--o{ case_visits : "CBR 기존"
  work_activities ||--o{ work_activity_links : "target REPORT"
```

## 7. DDL 초안 — M-SR (**번호 미정**, 실행 금지)

모두 추가형. 기존 행 의미 유지(새 열 NULL/기본값). 하위 테이블은 **삭제 없이 개정 구간으로 이력 보존**(`rev_from`~`rev_to`, 현재 행은 `rev_to IS NULL`).

```sql
-- M-SR (PROPOSED, number unassigned, DO NOT RUN)
ALTER TABLE service_reports
  ADD COLUMN form_type varchar(30), ADD COLUMN form_issuer varchar(50), ADD COLUMN form_version varchar(20),
  ADD COLUMN data_status varchar(20) NOT NULL DEFAULT 'ACTIVE',
  ADD COLUMN requested_on date, ADD COLUMN requested_on_raw text, ADD COLUMN requested_on_status varchar(20),
  ADD COLUMN completed_on date, ADD COLUMN completed_on_raw text, ADD COLUMN completed_on_status varchar(20),
  ADD COLUMN written_on date,   ADD COLUMN written_on_raw text,   ADD COLUMN written_on_status varchar(20),
  ADD COLUMN occurred_at_basis varchar(12),
  ADD COLUMN inspection_note text,
  ADD COLUMN engineer_user_id uuid REFERENCES users(user_id), ADD COLUMN engineer_status varchar(20),
  ADD COLUMN customer_signer_org varchar(100), ADD COLUMN customer_signer_name varchar(100), ADD COLUMN customer_signer_status varchar(20),
  ADD COLUMN signature_present boolean, ADD COLUMN signature_status varchar(20),
  ADD COLUMN customer_match_status varchar(20), ADD COLUMN device_match_status varchar(20),
  ADD COLUMN parts_total numeric(14,2), ADD COLUMN billed_total_vat numeric(14,2), ADD COLUMN totals_status varchar(20),
  ADD COLUMN business_dup_key varchar(64);
CREATE INDEX ix_sr_business_dup ON service_reports (org_id, business_dup_key);

ALTER TABLE record_candidates
  ADD COLUMN target_report_id uuid REFERENCES service_reports(report_id),   -- 개정 후보
  ADD COLUMN source_anchor varchar(80);                                      -- 'sha256:page' (문서 출처)
CREATE INDEX ix_candidate_anchor ON record_candidates (org_id, source_anchor);

ALTER TABLE extracted_fields
  ADD COLUMN field_status varchar(20),          -- 6종, 기존 행 NULL = 이전 규칙
  ADD COLUMN status_reason text,
  ADD COLUMN origin_rank smallint;              -- 1 OCR < 2 AI_VISION < 3 TRANSCRIPT_PPT < 4 REVIEWER (origin 열은 기존 유지)

CREATE TABLE service_report_sources (
  source_id uuid PRIMARY KEY, org_id uuid NOT NULL REFERENCES orgs(org_id),
  report_id uuid NOT NULL REFERENCES service_reports(report_id),
  kind varchar(16) NOT NULL CHECK (kind IN ('DOCUMENT_PAGE','DOCUMENT_WHOLE','IMAGE','SHEET_ROW','CHAT','FORM')),   -- v2.1 §4.1
  anchor varchar(200) NOT NULL,
  document_id uuid REFERENCES documents(document_id), document_sha256 char(64), page_no int,
  session_id uuid REFERENCES chat_sessions(session_id), message_ids jsonb,
  role varchar(12) NOT NULL CHECK (role IN ('ORIGINAL','TRANSCRIPT')),
  linked_by uuid REFERENCES users(user_id), linked_at timestamptz NOT NULL DEFAULT now(),
  link_method varchar(12) NOT NULL DEFAULT 'REGISTER' CHECK (link_method IN ('REGISTER','BACKFILL','HUMAN')));
CREATE UNIQUE INDEX uq_sr_physical_anchor ON service_report_sources (org_id, anchor, role)
  WHERE kind IN ('DOCUMENT_PAGE','DOCUMENT_WHOLE','IMAGE','SHEET_ROW');
CREATE INDEX ix_sr_sources_report ON service_report_sources (report_id);

CREATE TABLE service_report_backfill_findings (        -- v2.1 §13.1: 충돌은 여기 기록만, 자동 삭제·병합 없음
  finding_id uuid PRIMARY KEY, org_id uuid NOT NULL REFERENCES orgs(org_id), run_id uuid NOT NULL,
  category varchar(24) NOT NULL CHECK (category IN ('NO_SOURCE','ANCHOR_CONFLICT','BUSINESS_KEY_DUP','SAME_LINEAGE_MULTI','MULTI_PAGE_DOC')),
  anchor varchar(200), report_ids jsonb NOT NULL,
  status varchar(12) NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','DISTINCT','SAME_REPORT','DEFERRED')),
  decided_by uuid REFERENCES users(user_id), decided_at timestamptz, note text, created_at timestamptz NOT NULL DEFAULT now());

CREATE TABLE service_report_revisions (
  report_id uuid NOT NULL REFERENCES service_reports(report_id), revision int NOT NULL,
  candidate_id uuid NOT NULL UNIQUE REFERENCES record_candidates(candidate_id),
  change_kind varchar(20) NOT NULL CHECK (change_kind IN ('CREATE','REPROCESS','TRANSCRIPT','REVIEWER_EDIT','CANCEL')),
  before_snapshot jsonb, after_snapshot jsonb NOT NULL, changed_fields jsonb NOT NULL DEFAULT '[]',
  changed_by uuid NOT NULL REFERENCES users(user_id), reason text, changed_at timestamptz NOT NULL DEFAULT now(),
  review_status varchar(30) NOT NULL DEFAULT 'PENDING_AI',     -- A32 독립 검수(수정본도 대상)
  PRIMARY KEY (report_id, revision));

CREATE TABLE service_report_work_types (
  report_id uuid NOT NULL REFERENCES service_reports(report_id),
  work_type varchar(20) NOT NULL CHECK (work_type IN ('INSTALLATION','PM','REPAIR','TRAINING')),
  mark varchar(10) NOT NULL CHECK (mark IN ('CHECKED','UNCHECKED','UNREADABLE')),
  status varchar(20) NOT NULL CHECK (status IN ('confirmed','pending_review','unreadable','inferred','conflicting')),
  evidence jsonb NOT NULL DEFAULT '{}', rev_from int NOT NULL, rev_to int,
  PRIMARY KEY (report_id, work_type, rev_from),
  CHECK (mark <> 'UNREADABLE' OR status IN ('unreadable','pending_review')));
CREATE UNIQUE INDEX uq_srwt_current ON service_report_work_types (report_id, work_type) WHERE rev_to IS NULL;

CREATE TABLE service_report_actions (
  action_id uuid PRIMARY KEY, report_id uuid NOT NULL REFERENCES service_reports(report_id), seq int NOT NULL,
  action_kind varchar(20) NOT NULL,
  occurrence varchar(20) NOT NULL CHECK (occurrence IN ('PERFORMED','PLANNED','RECOMMENDED','HYPOTHETICAL')),
  description text NOT NULL, description_raw text, status varchar(20) NOT NULL, evidence jsonb NOT NULL DEFAULT '{}',
  rev_from int NOT NULL, rev_to int);
CREATE UNIQUE INDEX uq_sra_current ON service_report_actions (report_id, seq) WHERE rev_to IS NULL;

CREATE TABLE service_report_parts (
  part_line_id uuid PRIMARY KEY, report_id uuid NOT NULL REFERENCES service_reports(report_id), seq int NOT NULL,
  part_no varchar(100), part_no_raw text, part_name varchar(200), part_name_raw text,
  quantity numeric(12,3), quantity_raw text, quantity_unit varchar(20), unit_price numeric(14,2), amount numeric(14,2),
  basis varchar(20) NOT NULL CHECK (basis IN ('PARTS_TABLE','REPAIR_TEXT','RECOMMENDATION','UNCERTAIN_QTY')),
  billing_status varchar(20) NOT NULL DEFAULT 'UNKNOWN',
  sales_line_id uuid REFERENCES sales_lines(sales_line_id), material_id uuid REFERENCES materials(material_id),
  field_status jsonb NOT NULL DEFAULT '{}', evidence jsonb NOT NULL DEFAULT '{}', rev_from int NOT NULL, rev_to int);
CREATE UNIQUE INDEX uq_srp_current ON service_report_parts (report_id, seq) WHERE rev_to IS NULL;

CREATE TABLE service_report_measurements (
  measurement_id uuid PRIMARY KEY, report_id uuid NOT NULL REFERENCES service_reports(report_id), seq int NOT NULL,
  item varchar(100) NOT NULL, item_raw text, phase varchar(10) NOT NULL CHECK (phase IN ('BEFORE','AFTER','SINGLE')),
  value numeric(14,4), value_raw text, unit varchar(30), reference_raw text,
  status varchar(20) NOT NULL, evidence jsonb NOT NULL DEFAULT '{}', rev_from int NOT NULL, rev_to int);
CREATE UNIQUE INDEX uq_srm_current ON service_report_measurements (report_id, seq, phase) WHERE rev_to IS NULL;

CREATE TABLE transcript_field_maps (
  document_id uuid NOT NULL REFERENCES documents(document_id), slide_no int NOT NULL, shape_key varchar(100) NOT NULL,
  field_ref varchar(50) NOT NULL, source_sha256 char(64) NOT NULL, source_page int NOT NULL,
  generated_value_hash char(64), mapped_by varchar(10) NOT NULL CHECK (mapped_by IN ('TEMPLATE','HUMAN')),
  PRIMARY KEY (document_id, slide_no, shape_key));
```

- `materials` PK 이름·`occurred_at` NOT NULL 유지 여부는 구현 시 재확인([미확정]).
- `record_registrations.report_id UNIQUE`(D-5)는 **변경하지 않는다** — 최초 등록 기록으로 유지하고, 개정분의 검수 상태는 `service_report_revisions.review_status` 에 둔다.

## 8. 필드 JSON Schema (OCR·AI·PPT·대화 공통 계약, v2)

```json
{
  "$id": "labmediline/service-report-extraction/2.0",
  "type": "object", "additionalProperties": false,
  "required": ["source", "form", "fields", "work_types", "actions", "parts", "measurements"],
  "$defs": {
    "status": {"enum": ["confirmed", "pending_review", "unreadable", "blank", "inferred", "conflicting"]},
    "evidence": {"type": "object", "additionalProperties": false, "properties": {
      "page": {"type": "integer"}, "bbox": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4},
      "origin": {"enum": ["OCR", "AI_VISION", "TRANSCRIPT_PPT", "REVIEWER", "SESSION"]},
      "message_ids": {"type": "array", "items": {"type": "string"}}}},
    "field": {"type": "object", "additionalProperties": false, "required": ["raw", "status"], "properties": {
      "raw": {"type": ["string", "null"]}, "normalized": {"type": ["string", "number", "boolean", "null"]},
      "status": {"$ref": "#/$defs/status"}, "reason": {"type": "string"}, "evidence": {"$ref": "#/$defs/evidence"}}}
  },
  "properties": {
    "source": {"type": "object", "required": ["kind"], "properties": {
      "kind": {"enum": ["DOCUMENT_PAGE", "DOCUMENT_WHOLE", "IMAGE", "SHEET_ROW", "CHAT", "FORM", "REVISION"]},
      "document_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"}, "page": {"type": "integer", "minimum": 1},
      "sheet": {"type": "string"}, "row": {"type": "integer"},
      "session_id": {"type": "string"}, "message_ids": {"type": "array", "items": {"type": "string"}, "minItems": 1},
      "submission_id": {"type": "string"},
      "report_id": {"type": "string"}, "base_revision": {"type": "integer"},
      "transcript": {"type": ["object", "null"], "properties": {"document_sha256": {"type": "string"}, "slide": {"type": "integer"}}}},
      "allOf": [
        {"if": {"properties": {"kind": {"const": "DOCUMENT_PAGE"}}}, "then": {"required": ["document_sha256", "page"]}},
        {"if": {"properties": {"kind": {"enum": ["DOCUMENT_WHOLE", "IMAGE"]}}}, "then": {"required": ["document_sha256"]}},
        {"if": {"properties": {"kind": {"const": "SHEET_ROW"}}}, "then": {"required": ["document_sha256", "sheet", "row"]}},
        {"if": {"properties": {"kind": {"const": "CHAT"}}}, "then": {"required": ["session_id", "message_ids"]}},
        {"if": {"properties": {"kind": {"const": "FORM"}}}, "then": {"required": ["submission_id"]}},
        {"if": {"properties": {"kind": {"const": "REVISION"}}}, "then": {"required": ["report_id", "base_revision"]}}]},
    "form": {"type": "object", "properties": {
      "type": {"enum": ["VENDOR_FORM_V1", "LMD_REQ_DONE", "LMD_SINGLE_DATE", "SESSION", "UNKNOWN"]},
      "issuer": {"type": "string"}, "version": {"type": "string"}}},
    "fields": {"type": "object", "additionalProperties": false, "patternProperties": {
      "^(device_name|manufacturer|installed_on|serial_no|manufactured_ym|hospital|phone|address|symptom|repair|inspection|follow_up|requested_on|completed_on|written_on|engineer|customer_signer_org|customer_signer_name|signature|parts_total|billed_total_vat)$": {"$ref": "#/$defs/field"}}},
    "work_types": {"type": "array", "items": {"type": "object", "additionalProperties": false,
      "required": ["type", "mark", "status"], "properties": {
        "type": {"enum": ["INSTALLATION", "PM", "REPAIR", "TRAINING"]},
        "mark": {"enum": ["CHECKED", "UNCHECKED", "UNREADABLE"]},
        "status": {"enum": ["confirmed", "pending_review", "unreadable", "inferred", "conflicting"]},
        "evidence": {"$ref": "#/$defs/evidence"}},
      "if": {"properties": {"mark": {"const": "UNREADABLE"}}},
      "then": {"properties": {"status": {"enum": ["unreadable", "pending_review"]}}}}},
    "actions": {"type": "array", "items": {"type": "object", "required": ["seq", "kind", "occurrence", "description"], "properties": {
      "seq": {"type": "integer"}, "kind": {"type": "string"},
      "occurrence": {"enum": ["PERFORMED", "PLANNED", "RECOMMENDED", "HYPOTHETICAL"]},
      "description": {"$ref": "#/$defs/field"}}}},
    "parts": {"type": "array", "items": {"type": "object", "required": ["seq", "basis"], "properties": {
      "seq": {"type": "integer"}, "part_no": {"$ref": "#/$defs/field"}, "part_name": {"$ref": "#/$defs/field"},
      "quantity": {"$ref": "#/$defs/field"}, "unit": {"$ref": "#/$defs/field"},
      "unit_price": {"$ref": "#/$defs/field"}, "amount": {"$ref": "#/$defs/field"},
      "basis": {"enum": ["PARTS_TABLE", "REPAIR_TEXT", "RECOMMENDATION", "UNCERTAIN_QTY"]}}}},
    "measurements": {"type": "array", "items": {"type": "object", "required": ["seq", "item", "phase", "value"], "properties": {
      "seq": {"type": "integer"}, "item": {"$ref": "#/$defs/field"}, "phase": {"enum": ["BEFORE", "AFTER", "SINGLE"]},
      "value": {"$ref": "#/$defs/field"}, "unit": {"$ref": "#/$defs/field"}}}},
    "qc_rows": {"type": "array", "description": "QC/Cal 성격 측정 — 기존 candidate_qc_rows 형식 그대로"}
  }
}
```

- JSON → `extracted_fields` 저장 시 `field_name` 에 아래 §9 의 `field_ref` 를 그대로 쓴다(50자 이내).
- DB 표현과 1:1: `work_types[].mark/status` ↔ `service_report_work_types.mark/status`. 배열에 없는 구분은 행 없음.

## 9. PPT 수정값 ↔ 업무 필드 매핑 계약 [제안]

### 9.1 필드 참조 문법(`field_ref`) — OCR·PPT·검수 화면·DB 공통 키
| 대상 | field_ref | 예 |
|---|---|---|
| 단일 필드 | `f.<name>` | `f.symptom`, `f.completed_on` |
| 작업 구분 | `wt.<TYPE>` | `wt.REPAIR` (값: `[V]`·`[ ]`·`[?]`) |
| 작업 세부 | `a<seq>.<attr>` | `a2.occurrence`, `a2.description` |
| 부품 | `p<seq>.<attr>` | `p1.quantity`, `p1.part_no` |
| 측정 | `m<seq>.<phase>.<attr>` | `m1.BEFORE.value` |

### 9.2 전산화 PPT 구조 계약
1. **슬라이드 1장 = 원본 1쪽.** 각 슬라이드에 메타 텍스트 상자(도형 이름 `lmd.meta`, 화면 밖 배치)를 둔다:
   `LMD-SR-TX/1 anchor=<sha256>:<page> candidate=<candidate_id> version=<n>`
2. 편집 가능한 값 상자마다 **도형 이름 = `lmd.<field_ref>`** (PowerPoint 선택 창의 이름). 위치·글꼴은 자유.
3. 값 규약: 일반 텍스트 = 값, `[공란]` = blank, `[판독불명]` = unreadable, `[?]` = 체크 판독불명, 빈 상자 = **오류**(변경으로 보지 않고 검수 필요로 표시 — 공란/판독불명 혼동 방지).
4. 생성 시 각 상자의 초기값 해시를 `transcript_field_maps.generated_value_hash` 에 저장.

### 9.3 PPT 반영 규칙
| 상황 | 처리 |
|---|---|
| 상자 값 = 생성 당시 값 | 변경 없음(기존 origin 유지). 슬라이드에 검수 완료 표시(`lmd.reviewed` = `[V]`)가 있으면 해당 필드 `TRANSCRIPT_PPT`·`confirmed` |
| 상자 값 변경 | 새 처리 버전에 `origin=REVIEWER`(rank 4), 값은 **텍스트 그대로**(AI 재해석·정규화로 덮지 않음). 정규화는 별도 열에서만 시도, 실패 시 `pending_review` |
| 도형 이름이 계약 밖 / 메타 없음 | 반영하지 않고 "매핑 불가 목록"으로 보고(추측 매핑 금지) |
| 슬라이드 수·앵커가 원본과 불일치 | 그 파일 전체 반영 중단 |
| 같은 field_ref 상자 2개 | 해당 필드 `conflicting` |

### 9.4 기존 `service_reports_editable.pptx`(계약 이전 파일)
- 도형 이름 규약이 없을 가능성이 높다(**UNKNOWN**, 파일 미확보). 1회성으로 슬라이드·도형 ↔ field_ref 매핑표를 만들고 사람이 확인(`mapped_by='HUMAN'`) 후에만 반영한다. 이후 생성하는 PPT 는 9.2 템플릿으로 만든다.

## 10. 원문 ↔ 정규화 규칙

1. 두 층 분리: 원문(`raw_value`, `*_raw`) / 해석(`normalized_value`, FK·DATE·NUMERIC). 해석 실패 → NULL + `pending_review`.
2. **출처 우선순위**: REVIEWER(4) > TRANSCRIPT_PPT(3) > AI_VISION(2) > OCR(1). 낮은 순위 처리 결과는 높은 순위 값을 바꾸지 못하고 차이는 `conflicting` 로만 표시.
3. 장비: S/N 정확 일치만 매핑, 모델명 유사(예: 'X-100A' → 'X-100')는 후보만. S/N 없으면 미매핑.
4. 거래처: 별칭 정확 일치 → confirmed, 유사 → 후보, 복수 → conflicting. 협력업체는 0019 '협력업체(병원명)' 규칙.
5. 직원: `users.name` 정확 일치 1명만 매핑, 동명·서명 추정 → inferred.
6. 날짜: 완전한 날짜만 DATE. 일부 누락·존재하지 않는 날짜 → NULL + raw + pending_review. AI 가 고쳐 쓰지 않음.
7. 수량·금액: 미기입 NULL(0 금지), 판독불명 unreadable, 합계 불일치 conflicting.
8. 측정 단위: 원문에 없으면 NULL.
9. 체크박스: §5.2.

## 11. 필드 상태 정책

| 상태 | 정본 반영 |
|---|---|
| confirmed | 반영 |
| pending_review / conflicting | 해당 필드 보류(필수 필드면 리포트 등록 보류) |
| unreadable / blank | 값 NULL 로 반영, 상태 보존(두 상태 구분 유지) |
| inferred | 반영하되 표시 분리, 통계 기본 제외 |

AI 신뢰도는 검수 우선순위용 참고값이며 `confirmed` 근거가 아니다.

## 12. 처리 파이프라인

### Pipeline A — 과거 35건 초기 적재(관리자 일괄 승인, 기존 후보 API 재사용)
| 단계 | 처리 | 재사용 |
|---|---|---|
| 1 원본 등록 | sha256 중복 차단, 쪽별 `pages` | `register_file` |
| 2 쪽 분할·앵커 생성 | **현 워커는 문서 1개 = 후보 1건(D-6)** → SR 묶음 PDF 는 쪽 단위 후보로 분할(양식 머리글 기준, 사람 확인), 쪽마다 `doc:<sha>:<page>`, 기존 앵커 있으면 기존 계보 사용 | (신규 규칙) |
| 3 기존 결과 우선 활용 | Gemini OCR 결과·전산화 PPT 를 각각 처리 버전으로 입력(origin AI_VISION / TRANSCRIPT_PPT) — **미검수 결과는 정답 아님**, 둘 다 `pending_review` 출발 | 후보·필드 |
| 4 불일치 선별 | 두 결과 비교 → 일치 필드는 검수 확인만, 불일치·판독 곤란 필드만 추가 분석 대상(로컬 OCR 보조, 외부 비전은 Owner 결정 후) | |
| 5 검수 | 원본 쪽 이미지와 나란히 확인(PPT 수정 또는 화면 수정) → REVIEWER/TRANSCRIPT 확정 | 원본 비교 검수 화면 확장 |
| 6 검증 | 기존 검증 + SR 규칙(날짜·수량·합계·필수·체크 판독) + 앵커·업무 중복 | `validation_cases` |
| 7 승인·적재 | 관리자 일괄 승인 → 리포트 1건 단위 트랜잭션(본문+작업구분+작업+부품+측정+QC/Cal+출처+개정 1) | `POST /api/candidates/{id}/approve` |
| 8 결과 보고 | 성공/보류/실패 사유, 필드 상태 분포 | |

### Pipeline B — 신규 업무(A32 직접 등록 + 독립 검수)
0. **첨부 없는 자연어 보고(B-0, v2.1)**: "오늘 ○○병원 장비 점검하고 필터 교체했어" 같은 보고만으로 등록할 수 있어야 한다. 현재도 AI 도구 `update_work_record` → `create_from_chat`(source_type CHAT, `source_message_ids`)로 후보가 만들어진다 [확인 `harness/work_records.py:342`, `candidates.py:233`]. 확장: 출처 `kind=CHAT`(§4.1), 작업 구분은 말한 것만 `CHECKED`(§5.2), 부품·측정·날짜는 말한 값만(말하지 않은 값은 blank 가 아니라 **항목 없음**), 판단이 필요한 누락 값(대표 날짜·장비)은 AI 가 되묻거나 검수 대기. 근거 검증은 `sources` = 메시지 원문(기존 규칙 그대로).
1. 입력: 업로드·채팅 첨부(`CHAT_FILE`)·AI 업무 대화.
2. AI 판단: 기존 도구 흐름 `classify_attachment` → `get_session_attachments` → **`propose_record_registration`(입력에 §8 JSON 확장)**. 수행(PERFORMED)만 리포트 본문, 예정·권장은 action occurrence, 단순 질문·가정은 저장 안 함. 원문은 `source_message_ids` 참조만.
3. 서버 검증: 스키마·거래처 권한·근거(쪽/bbox 또는 메시지 ID)·앵커/업무 중복·무결성 — 기존 `direct_records` 기본 검증 재사용.
4. 등록: 필수 필드(거래처·대표 날짜·작업 구분 1개 이상) `confirmed`, 충돌 없음 → **직원 직접 등록**(관리자 사전 승인 없음, A32). 아니면 검수 대기.
5. 독립 검수: 등록·개정마다 `PENDING_AI` + `RECORD_REVIEW` 작업(키 `record-review:{candidate}:v{version}`). 검수는 업무 기록을 바꾸지 않고 상태·감사만 기록. **활성화는 Owner 승인 전까지 대기**(현재 큐 미수거).

## 13. 중복·재처리·수정본·롤백

| 상황 | 처리 | 해소하는 결함 |
|---|---|---|
| 같은 파일 재업로드 | sha256 일치 → DUPLICATE(기존) | |
| 같은 쪽 OCR 재처리 | 앵커로 기존 계보 찾기 → `version+1`(새 계보 안 만듦). 리포트가 이미 있으면 후보에 `target_report_id` → 승인 시 **개정** | D-1, D-2 |
| PPT·검수자 수정 | 같은 계보 새 버전(origin TRANSCRIPT_PPT/REVIEWER) → 개정 | D-3 |
| 개정 반영 | `service_reports` 같은 행 갱신(report_id 불변), `revision+1`, `candidate_id`→새 버전, `service_report_revisions` 에 전/후 스냅샷·변경 필드·`PENDING_AI`. 하위 행은 이전 행 `rev_to` 설정 + 새 행 추가(삭제 없음) | D-3, D-5 |
| 개정 경합 | 승인 시 `expected_revision` 확인(마스터 변경의 stale 보호와 같은 방식), 다르면 거부 | |
| 다른 스캔본(해시 다름) | **기존 DUP-01**(거래처·장비·방문일) 재사용 + 보강 키 `business_dup_key = hash(customer_id, device_id 또는 S/N 원문, 대표 날짜, 작업구분 집합)` → '중복 의심' 표시, 사람이 "같은 리포트에 출처 추가" 또는 "별개" 선택. 자동 병합·삭제 없음 | R6 은 현재도 안전(재현 확인) |
| 같은 날 같은 장비의 별개 작업 | 앵커가 다르면 별개 허용(중복 의심 표시만) | |
| 멱등성 | 등록 키 = candidate_id(기존) + 앵커 고유 제약 | |
| 취소 | 삭제 없이 `data_status='SUPERSEDED'` + 개정(change_kind CANCEL) | |
| 부분 실패 | 리포트 단위 트랜잭션, 배치는 건별 savepoint | |
| 코드 롤백 ≠ DB 롤백 | M-SR 다운그레이드는 새 테이블에 행이 있으면 거부(0018·0019 와 같은 보호) | |

### 13.1 기존 정본 앵커 Backfill·기존 중복 조사 (v2.1)

1. **조사(읽기 전용, migration 전 가능)**: 기존 `service_reports` 를 출처로 분류한다. 조사 SQL 초안은 격리 QA DB 에서 실행 확인했다(앵커 충돌 1건 = R2 재현 데이터를 정확히 검출).
   | 분류 | 판정 | Backfill |
   |---|---|---|
   | 단일 쪽 문서 | `doc:<sha>:<source_page>` | 앵커 생성 |
   | 다쪽 문서(현 워커는 문서 1개=리포트 1건, D-6) | `docwhole:<sha>` | 앵커 생성(쪽 분할은 사람 확인 후 별도) |
   | Excel 행 | `xls:<sha>:<sheet>:<row>` | 앵커 생성 |
   | 대화 | `chat:<session>:<lineage>` | 출처 행만(고유 아님) |
   | `NO_SOURCE`(시드·수동·출처 없음) | — | 앵커 없음, 목록만 |
   | `ANCHOR_CONFLICT`(같은 앵커 2건+) | — | **어느 쪽에도 앵커를 만들지 않음**, findings 기록 |
   | `BUSINESS_KEY_DUP`(거래처·장비·날짜 같음) | — | 앵커는 만들되 findings 기록 |
   | `SAME_LINEAGE_MULTI`(한 계보에 정본 2건+) | — | findings 기록 |
2. **충돌 처리 규칙**: 자동 삭제·병합·SUPERSEDED 처리 금지. 관리자가 findings 화면에서 `DISTINCT`(별개 작업 — 다쪽 문서면 쪽 지정 후 앵커 생성) / `SAME_REPORT`(같은 리포트 — 한쪽을 남기고 다른 쪽은 사람이 사유와 함께 취소 개정, 하위 CBR·QC/Cal 연결은 사람이 이관 결정) / `DEFERRED` 중 선택. 결정은 감사 기록.
3. **실행**: Backfill 작업은 조직 잠금(§13.2)을 잡고 배치 단위로 실행, 재실행 멱등(이미 있는 앵커는 건너뜀). 운영 실행은 백업·복원 검증 후 Owner 승인. 먼저 운영 DB 조사 결과(분류별 건수)만 Owner 에게 보고.

### 13.2 동시 등록·개정 트랜잭션 안전성 (v2.1)

| 층 | 현재 [확인] | 설계 |
|---|---|---|
| 조직 단위 직렬화 | 관리자 승인·A32 직접 등록이 같은 키 `direct-registration:<org>` advisory xact lock 사용 — **R5 동시 승인에서 정본 1건 확인** | 신규 등록·개정·Backfill·PPT 반영 모두 같은 잠금 사용(경로 추가 시 잠금 누락 금지) |
| 행 잠금 | 후보 `FOR UPDATE` | 개정 시 `service_reports` 행 `FOR UPDATE` + `expected_revision` 비교 |
| 최후 방어 | 없음(R2 가 그 증거) | 물리 앵커 부분 고유 인덱스 — 잠금 누락·버그가 있어도 DB 가 거부, 거부 시 트랜잭션 전체 롤백 |
| 하위 행 | — | 본문·하위 행·출처·개정 이력을 같은 트랜잭션 |

검증 시험(구현 시): 동시 신규 등록 2건(같은 앵커) / 개정 2건 동시(같은 base_revision → 1건만 성공) / 개정 vs 신규 등록 / Backfill 실행 중 신규 등록 / 잠금 없이 직접 INSERT 시 고유 인덱스 거부.

### 13.3 수정된 리포트의 최신 개정을 소비처가 일관되게 보는가 (v2.1)

| 소비처 | 현재 방식 [확인] | 위험 | 설계·검증 |
|---|---|---|---|
| 리포트 화면·검색(`api/records.py`, AI `search_service_history`) | `service_reports` 직접 조회 | 없음(개정은 같은 행 갱신) | 개정 후 검색 결과 = 최신 값 |
| CBR `case_visits` | `report_id` 참조 + `visit_date`·`outcome_raw`·`follow_up` **복사** | 개정 후 사례에 옛 값 잔존 | 개정 시 해당 사례에 '원 리포트 개정됨(rev n)' 표시 + 재계산 작업 등록(자동 덮어쓰기 대신 CBR 기존 `case_revisions` 로 개정) |
| CBR `case_actions` | `action_raw` **복사** | 같음 | 같음 |
| QC/Cal(`qc_results`·`cal_events.report_id`) | 승인 시 후보 행에서 생성 | 개정에서 QC 행이 바뀌면 옛 행 잔존 | 하위 행과 같은 `rev_from/rev_to` 방식 또는 개정 시 이전 행 연결 해제(삭제 없음) — 결정 필요 |
| 업무 활동 `work_activity_links(REPORT)` | `report_id` 참조 | 없음 | — |
| 검수 `record_registrations` | 최초 1회(report_id UNIQUE) | 개정분 검수 상태 없음 | `service_report_revisions.review_status` |

검증 시험(구현 시): 개정 → 리포트 API·AI 검색·CBR 사례·QC/Cal·활동 링크 각각이 최신 revision 값 또는 '개정됨' 표시를 반환하는지.

## 14. Raw Data — 전사 공통 정책으로 이관

SR 전용 보관 작업을 만들지 않는다. 채팅 원문·OCR 응답·AI 실행 원문·첨부파일·임시 데이터의 공통 정책은 **`docs/design/RAW_DATA_RETENTION_DESIGN.md`(RQ-02)** 에서 다룬다. SR 과의 접점만:
- SR 정본·필드 근거(`raw_value`·짧은 `source_text`·bbox)·개정 이력·앵커(sha256+쪽)는 업무 기록이며 Raw 만료 대상이 아니다.
- SR 원본 PDF·스캔은 **업무 증빙 원본** — 보관·삭제는 Owner 확정 전 **보류**(삭제·정책 활성화 없음).
- `pages.ocr_text`·`words` 는 OCR 응답(Raw)으로 분류되지만, 실제 만료는 공통 정책 활성화 후에만.

## 15. 시험 케이스·합격 기준

| # | 사례 | 합격 기준 |
|---|---|---|
| T1 | 원본 35쪽 ↔ 전산화 35장 | 앵커 대응 35/35, 누락·중복 0 |
| T2 | 양식 3종 분류 | 사람 정답표 대비 35/35 |
| T3 | 복수 작업 구분 | `mark` 정답 일치, UNREADABLE→UNCHECKED 오분류 0 |
| T4 | 체크박스 판독불명 | `UNREADABLE` 유지, DB CHECK 위반 입력 거부 |
| T5 | 체크 칸 없는 대화 입력 | 말한 구분만 행 생성, 나머지 행 없음 |
| T6 | 부품 수량 오류 | 원문 보존, conflicting |
| T7 | 날짜 오기·누락 | DATE 생성 0, 단일 날짜 → `written_on` 만 |
| T8 | 공란 vs 판독불명 | 혼동 0(PPT `[공란]`/`[판독불명]`/빈 상자 오류 포함) |
| T9 | 수리내역만 교체 언급 | basis REPAIR_TEXT, billing UNKNOWN |
| T10 | 단위 없는 측정 | unit NULL |
| T11 | S/N 미기재·고객/직원 매핑 실패 | 미매핑·원문 유지 |
| T12 | **같은 쪽 OCR 재처리** | 정본 행 수 불변, revision+1, REVIEWER 값 유지 |
| T13 | **PPT 수정 반영** | 변경 상자만 REVIEWER 로 반영, 계약 밖 도형은 보고만 |
| T14 | **등록 후 수정** | report_id 불변, 개정 이력 1, 하위 행 이전 버전 보존, PENDING_AI |
| T15 | **재스캔본** | 중복 의심 표시, 자동 생성·병합 0 |
| T16 | 개정 경합 | 오래된 revision 승인 거부 |
| T17 | 부분 실패 | 실패 리포트 하위 행 0, 다른 리포트 영향 0 |
| T18 | AI 대화 추출 | 수행/예정/권장/가정 정답, 질문·가정 저장 0 |
| T19 | 독립 검수 | 검수는 업무 값 무변경, 상태·감사만 |
| T20 | 평가 분리 | SR 적재가 평가 저장소 행을 만들지 않음 |
| T21 | 첨부 없는 자연어 보고(v2.1) | 대화만으로 후보 생성·등록, 말하지 않은 항목은 행 없음 |
| T22 | 출처 종류별 Schema(v2.1) | CHAT·FORM 은 해시 없이 통과, DOCUMENT_PAGE 는 해시·쪽 없으면 거부 |
| T23 | Backfill 충돌(v2.1) | 충돌 앵커 미생성·findings 기록, 정본 행 수·값 불변 |
| T24 | 동시 개정(v2.1) | 같은 base_revision 2건 중 1건만 성공 |
| T25 | 소비처 최신성(v2.1) | §13.3 표의 모든 소비처 |
| T26 | 기존 결함 회귀(v2.1) | `test_sr_dup_repro.py` R2 가 XPASS(→ xfail 제거) |

정확도는 **사람이 검수한 정답표**로만 측정(Gemini·PPT 원본 결과를 정답으로 쓰지 않음).

## 16. 비용·외부 의존성

| 항목 | 비용 |
|---|---|
| 로컬 tesseract | 0 (수기 품질 낮음) |
| 기존 Gemini OCR 결과·PPT 재사용 | 0 (추가 호출 없음) — **v2 기본** |
| 불일치 필드만 외부 비전 재분석 | Gemini 무료(외부 전송·데이터 이용 조건 확인 필요) 또는 Claude Sonnet 5.5(입력 $2·출력 $10 /MTok, 35쪽 전체여도 약 $1 미만 추정) — **유료는 Owner 승인 전 금지** |
| 신규 서비스 | 없음 |

## 17. 개발 로드맵 정합성

| 항목 | 소속 트랙 | 이번 태스크에서 |
|---|---|---|
| SR 구조화·적재(이 문서) | **업무 데이터 정밀화**(A34-DATA-03 source inventory 계열, QC/Cal/SR 직접 등록 A32 확장) | 설계 |
| 콜 관리 모델 | **A34 업무 활동 전체 설계**(A34-ACT-06·A34-KPI-02) | 다루지 않음(현재 `consultations` 만 존재 기록) |
| AI 구조화 기억 | 전사 공통 RQ-01(`docs/design/RQ01_AI_MEMORY_DESIGN.md`) | 다루지 않음 |
| Raw Data 관리 | 전사 공통 RQ-02(`docs/design/RAW_DATA_RETENTION_DESIGN.md`) | SR 접점만(§14) |
| 직원 평가 | RQ-03 API 이벤트 저장소 | 연계 지점만: SR 등록·개정 시 이벤트 발행 후보(`SR_REGISTERED`·`SR_REVISED`), **구현 안 함** |
| CBR | 기존 | 후행: SR 작업·부품 참조 |

## 18. 단계별 태스크

| ID | 내용 | 완료 조건 | 선행 |
|---|---|---|---|
| T0 | 첨부 3종 확보, 쪽별 양식·필드 위치, PPT 구조 조사, 사람 정답표(35쪽) | 정답표 Owner 확인 | 첨부 업로드 |
| T1 | M-SR migration(번호는 착수 시 배정) + 모델 + 기존 API 호환 | 격리 QA DB 왕복·기존 전체 시험 통과 | T0 |
| T2 | 앵커·계보 재사용·`target_report_id` 개정 경로(D-1~D-5 수정) | T12·T14·T15·T16 | T1 |
| T3 | JSON Schema 검증·필드 상태·field_ref 저장 | T3·T4·T5·T8·T10 | T1 |
| T4 | 기존 Gemini 결과·PPT 입력기(매핑표 HUMAN 확인 포함) + 불일치 선별 | T1·T13 | T0·T3 |
| T5 | 매핑·정규화·SR DUP-01 | T11·T15 | T3 |
| T6 | 검수 화면 확장(필드 상태·출처·쪽 이미지) | 관리자 검수 가능 | T3 |
| T7 | Pipeline A 적재(격리 QA 에서만, 운영 적재는 별도 승인) | T17, 35건 보고 | T2~T6 |
| T8 | Pipeline B: `propose_record_registration` 확장 | T18·T19·T20 | T2·T3 |
| T9 | 후행 연계: CBR 참조, RQ-03 이벤트 후보 | 설계 합의 | RQ-03 |

운영 반영(M-SR 배포)은 **운영 DB 백업·복원 검증 후**에만, 운영 브랜치 Push 는 별도 승인.

## 19. Owner 결정 / 미확정

1. 첨부 3종 업로드(T0 시작 조건).
2. 불일치 필드 재분석 방식: Gemini 무료(외부 전송) / Claude 유료(승인 필요) / 로컬만.
3. `occurred_at` NOT NULL 유지(권장: 유지, 확정 날짜 없으면 등록 보류) 또는 완화.
4. 개정 반영 정책: 정본 갱신 + 개정 이력(권장) — Owner 확인.
5. 부품 단가·금액의 업무 DB 저장 범위(판매 원장과 역할 구분).
6. Pipeline A 운영 적재 시점과 승인자.
7. 운영 Postgres 백업·복원 검증 방법(M-SR 배포 전제).
8. 미확정 기술 항목: M-SR 번호, `materials` 연결 필요 여부. 기존 PPT 도형 구조는 §20 으로 확인됨.
9. (v2.1) Backfill 충돌 결정권자·운영 DB 조사 실행 승인(읽기 전용 SQL, 운영 접속 경로는 Owner).
10. (v2.1) 개정 시 CBR 사례·QC/Cal 하위 행 처리 방식(§13.3).
11. (v2.1) 35쪽 정답표 검수자 지정(§20.4).

## 20. T0 원본 자료 분석 결과 (v2.1, 비식별 요약 — 실자료 파일·값은 저장소에 넣지 않음)

### 20.1 자료 정체
| 자료 | 확인 |
|---|---|
| 원본 PDF 35쪽 | 복합기 스캔 이미지, 텍스트 층 없음 → 로컬 OCR 또는 비전 판독 필요 |
| 재타이핑 검수 초안 PDF 35쪽 | **전산화 PPT 를 PDF 로 낸 것과 글자 단위로 동일**(35/35쪽, 자동 비교). 즉 "Gemini OCR 결과"와 "전산화본"은 **같은 1차 전사본**이며 서로 독립된 두 번째 판독이 아니다. 필드별 신뢰도·근거가 있는 별도 OCR 분석 보고서는 받지 못함(UNKNOWN) |
| 전산화 PPT 35장 | 슬라이드 1장 = 원본 1쪽, 위치 고정 템플릿 2종 |

### 20.2 실제 양식·필드 구조
- 양식 배치 2종: **의뢰일·완료일형** 24쪽(공급사(타사) 양식 14쪽 + 자사 양식 10쪽), **단일 날짜형**(자사) 11쪽. 공급사·자사 의뢰/완료형은 칸 배치가 같다.
- 필드: 작업구분 4칸 / 장비명·설치일자 / 제조원·일련번호/제조년월(한 칸) / 병원명·전화 / 주소 / 고장내역 / 수리내역·점검확인 / 부품표(부품번호·품명·수량·단가·금액 5행) / 계 / 청구금액(VAT 포함) / 의뢰일·완료일 또는 날짜 / 엔지니어확인(서명) / 고객확인(소속·담당·서명). 단일 날짜형 하단에 "견적서로 사용 가능, 수리관리기록서 대체" 문구.
- **"일련번호/제조년월"이 한 칸** → S/N 과 제조년월을 한 원문에서 분리해야 한다(분리 실패 시 pending_review).

### 20.3 초안 품질·패턴 (자동 집계 + 원본 4쪽 대조)
| 항목 | 결과 | 설계 반영 |
|---|---|---|
| 초안 값 337개 표시 | 표시 없음 232 · 추정 57 · 판독불명 27 · 확인 필요 21 | 표시 없는 값도 미검수 — 원본 대조에서 **표시 없는 누락**(수리내역 한 줄의 앞 단어 탈락) 1건 발견 → 표시 없는 값을 정답으로 쓰지 않는다 |
| 작업구분 | 체크 1개 34쪽, 2개(점검+수리) 1쪽, 0개 0쪽 | 복수 선택 실재 |
| PPT 가 표현 못 하는 것 | 체크 표시는 선 도형으로만 그려 **'체크 판독불명'을 표현할 방법이 없음**, 빈칸·공란 구분 표시 없음 | §9 계약(도형 이름·`[?]`·`[공란]`)이 필요한 근거 |
| PPT 도형 이름 | 도형 이름 = 들어 있는 글자(필드 ID 아님), 값은 글자색(남색)·라벨은 검정 | 기존 PPT 는 **좌표+색 기반 1회 매핑**으로 필드 연결 가능(35장 전부 매핑 실패 0, 추출기 시제품 scratchpad) |
| 양식 문구가 값 색으로 들어감 | 고객확인 "소속: 담당:" 문구가 값으로 잡힘 | 템플릿 문구는 값에서 제외(blank) |
| 부품 수량 | 수량 칸 기재 4건뿐, 대부분 **품명 칸에 "x 2ea" 형식** | 품명 원문에서 수량 분리(basis PARTS_TABLE, quantity_raw=원문 일부, 상태 pending_review) |
| 부품표 단가·금액·계·청구금액 | 35쪽 모두 미기재 | 금액 필드는 대부분 blank — 판매 원장 연결은 후순위 |
| 부품표 큰 획(취소 표시) | 3쪽 | 부품 행을 만들지 않고 '취소 표시' 상태로 보존(사람 확인) |
| 측정 전·후 값 | 수리내역 문장 안에 "(전: 15 / 후: 0.5)" 형식, 단위 없음 | 측정 행으로 분리, unit NULL |
| 권장 사항 | 수리내역에 "※ 소모품 교체 필요" | action occurrence=RECOMMENDED |
| 날짜 | 의뢰일 35쪽 모두 공란, 완료일·날짜 34쪽, 연도 추정 표시 4쪽, **미래 연도로 판독된 1쪽** | 단일 날짜는 written_on 만, 미래 날짜 검증 규칙 추가 |
| 서명 | 엔지니어 서명 34쪽 '추정', 고객 서명 21쪽 판독불명 | 서명 → 직원 매핑은 inferred 기본 |
| 병원명 | 추정 7·판독불명 2·확인 필요 1 | 거래처 매핑 전 사람 확인 |

### 20.4 정답표(사람 검수) 준비 — 저장소 밖
- 쪽×필드 검수 통합문서를 scratchpad 에만 만들었다(실자료): 필드 행 598개(우선순위 A 115 = 초안 자체가 확인 필요, B 208 = 핵심 필드·부품, C 275 = 서술), 작업구분 140행. 정답 값·정답 상태 열은 비워 둠 — **사람이 원본과 대조해 채워야 정답**.
- 기존 전사를 우선 활용: 정답표는 초안 값을 미리 채우고, 검수자는 일치 확인만 하거나 고친다. 추가 분석(재판독) 대상은 A 전부 + B 중 불일치 확인분으로 한정.
- 독립된 두 번째 판독이 없으므로 "불일치 필드만 선별"은 현재 **초안 표시 + 사람 대조**로만 가능. 자동 선별을 원하면 로컬 OCR 또는 비전 판독으로 두 번째 판독을 만들어야 함(외부 전송·유료 여부 Owner 결정, §19-2).

## 21. Owner 결정 기록 (2026-12-01, v2.1 이후)

| # | 항목 | 결정 | 반영 |
|---|---|---|---|
| D1 | 35쪽 정답표 검수 | **Owner 본인이 2026-12-02 검수·판정** | §20.4 통합문서(실자료, 저장소 밖) |
| D2 | 두 번째 판독 방식 | **Gemini 무료 우선**. 단 35쪽 재판독 실행은 **보류**(이번엔 사람 검수만). Gemini 는 Pipeline B 구현 시 사용 | §16·§19-2 |
| D3 | 운영 DB 확인 | **railway ssh + 읽기 전용 역할** — `docs/design/PROD_READONLY_ACCESS.md` | §13.1 조사 실행 경로 |
| D4 | Backfill 충돌 결정권자 | **담당 팀장**(관리자는 열람). 거래처→담당 부서 연결이 없는 건은 관리자 결정으로 대체(PROPOSED) | §13.1-2 |
| D5 | 개정 시 CBR·QC/Cal | **'개정됨' 표시만**, 값 수정은 사람이 직접(자동 덮어쓰기·자동 개정 없음). 수정 대기 목록을 화면에 노출해 옛 값이 통계에 오래 남지 않게 함 | §13.3 |
| D6 | Raw 보관 기간 | **달력 3개월, 연장 없음**(참조 중이어도 만료, '원문 만료' 표시) | RQ-02 문서 |
| D7 | 업무 증빙 원본 | **Raw 와 동일 3개월** — 정본·필드 근거·해시·이력은 영구 보존. 실제 삭제 활성화는 여전히 미리보기 30일 후 별도 승인 | RQ-02 문서 |
