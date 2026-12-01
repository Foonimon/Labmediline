# 서비스 리포트 데이터 구조화 및 PostgreSQL 적재 파이프라인 설계

- 상태: **PROPOSED**(Owner 확인 전). 이번 단계는 감사·설계·태스크 분해만 했고, 운영 스키마 변경·migration·실제 적재·유료 OCR 도입은 하지 않았다.
- 작성: 2026-12-01, Claude Code. 기준 커밋 `6bcfc68`(GitHub `wip/mvp-stage1-4` = Railway api/web 배포본, 운영 DB revision 0019).
- 표기 규칙: **[확인]** 코드·문서로 직접 확인 · **[제안]** 이 문서의 설계 제안 · **[Owner 확정]** Owner 확정 정책 · **UNKNOWN** 확인하지 못함.

## 0. 자료 확인 결과

| 자료 | 상태 |
|---|---|
| GitHub 저장소·개발 브랜치 | [확인] `Foonimon/Labmediline` 기본 브랜치 `wip/mvp-stage1-4`, 개발 세션 브랜치 `claude/affectionate-thompson-s8tf4x` |
| 인수인계·Owner 확정 문서 | [확인] `CLAUDE.md`, `docs/handoff/CLAUDE_EXECUTION_CHECKPOINT.md`, `docs/spec/PROJECT_SPEC_v2.3.md`(개발 정본) |
| Google Drive 프로젝트 정본 | **UNKNOWN** — 이 세션에 Google Drive 연결이 없음 |
| PostgreSQL 스키마·migration | [확인] `backend/app/models.py`, `backend/alembic/versions/0001~0019` |
| 첨부 ① 서비스 리포트 원본 PDF(35쪽) | **UNKNOWN — 업로드되지 않음**(세션 업로드 폴더에 없음) |
| 첨부 ② Gemini OCR 분석 보고서 PDF | **UNKNOWN — 업로드되지 않음** |
| 첨부 ③ `service_reports_editable.pptx` | **UNKNOWN — 업로드되지 않음** |

양식 3종(1~14쪽 공급사(타사) 양식, 15~23·35쪽 자사 의뢰·완료일 양식, 24~34쪽 자사 단일 날짜 양식)과 Gemini 결과의 문제점은 **지시서 기재 내용만 근거**로 설계했다. 페이지별 필드 위치·실제 체크박스 형태·부품표 열 구성은 원본 확인 후 확정한다(§16 T0).

## 1. 현재 프로젝트 및 기존 DB 구조 감사

### 1.1 서비스 리포트 관련 기존 구현 [확인]

| 영역 | 기존 구현 | 근거 |
|---|---|---|
| 원본 파일 | `import_batches`·`documents`(sha256, storage_key, data_type, status, lease)·`pages`(ocr_text, words JSONB=단어·좌표, ocr_engine, confidence) | `models.py`, migration 0001~ |
| OCR | 로컬 tesseract(kor+eng, psm6), PDF 텍스트 레이어 우선 — 외부 전송 없음 | `ingest/ocr.py` |
| 서비스 리포트 추출 | 규칙 추출기: 방문일·병원명·모델·일련번호·담당자·증상·추정원인·확정원인·조치·결과·후속조치 11개 필드 | `ingest/extract.py FIELDS` |
| Staging | `record_candidates`(lineage_id·version·parent_candidate_id·schema/extractor_version·status) + `extracted_fields`(raw_value·normalized_value·page_no·bbox·source_text·confidence·origin·manual_verified) | `candidates.py` |
| 정정 이력 | `corrections`(from/to candidate, target, old/new, reason, corrected_by) | `models.py` |
| 검증 | `validation_cases`·`failure_items`(규칙 코드·심각도·page_no) | `validation/rules.py` |
| 정본 | `service_reports`(customer_id, device_id, occurred_at DATE NOT NULL, symptom·suspected_cause·confirmed_cause·action·outcome TEXT, technician VARCHAR, follow_up, revision, source_type, source_document_id, source_page, candidate_id, approved_by/at) | `models.py` |
| 직접 등록(A32) | `record_registrations`(검증 후 직원 등록, review_status PENDING_AI 등) | migration 0017, `direct_records.py` |
| CBR(장애 사례) | `failure_cases`·`case_visits`·`case_actions`(parts TEXT)·`case_revisions`, 증상 사전 `symptom_codes` | `cbr.py` |
| QC/Cal | `qc_results`·`cal_events`(report_id FK 선택) + 0018 `materials`·`record_materials` | migration 0018 |
| 마스터 | `customers`(+`customer_aliases`, 이름 이력), `devices`(serial_no NOT NULL, model_id→`equipment_models`), `device_events`, `users`(department), `team_members` | `models.py` |
| 활동 | `work_activities`·`work_activity_links(target_type REPORT 포함)` | migration 0018 |
| 콜 관리 | **전용 테이블 없음** — 가장 가까운 것은 `consultations`(상담·통화 이력) | `models.py` |
| AI 도구 | 직접 대화 에이전트(Gemini 함수 호출, Claude tool use 준비): `get_service_report`·`search_service_history`·`search_failure_cases`·`get_session_attachments`·`classify_attachment`·`propose_record_registration`·`update_work_record`·`record_activity` 등 | `harness/direct_agent.py`, `harness/tools.py` |
| 화면 | 리포트 목록·상세(`/reports`), 원본 비교 검수(`/review`), 데이터 통합(`/integration`), 직접 등록 패널 | `frontend/app/*` |
| 첨부 | 채팅 이미지·PDF 는 `CHAT_FILE`(OCR 만), AI 가 유형 처리 판단 | R2 |

### 1.2 기존 구조의 한계(이번 요구 대비) [확인]

1. `service_reports` 는 텍스트 6칸 + 날짜 1개 — **작업 구분 복수 선택·부품·측정값·의뢰/완료일 구분·양식 유형·필드별 상태**를 담을 곳이 없다.
2. `occurred_at` 이 NOT NULL DATE — 날짜 누락·오기 의심 원문을 보존할 수 없다(억지 날짜 생성 위험).
3. `extracted_fields` 는 필드별 원문/정규화/위치/수동확인을 갖췄지만 **필드 상태(confirmed/unreadable/blank/inferred/conflicting)** 열이 없다(`manual_verified` 불리언뿐).
4. 부품은 `case_actions.parts` TEXT(장애 사례 전용) 외에 구조화 테이블이 없다. `sales_lines`(판매 원장)와 연결 개념 없음.
5. 전산화 PPT(검수본)를 원본 페이지와 1:1 로 묶어 "검수자 수정본이 OCR 재처리로 덮이지 않게" 하는 경로가 없다.
6. Raw Data 보관 기간·삭제 작업이 없다(RV-01 D 항목과 동일).

## 2. 기존 확정 정책과의 충돌 여부

| # | 충돌 | 근거 | 해결안 [제안] |
|---|---|---|---|
| C1 | **Raw 3개월 삭제** vs v2.3 정본 "원본/OCR/구조화 값/…/검수 이력 **보존**" | `PROJECT_SPEC_v2.3.md` §A31 계열(223행), `CLAUDE.md` "원본·이력 덮어쓰기 금지" | 3개월 후 삭제는 **원본 파일·원시 OCR 응답·임시 파일**에 한정하고, 해시·페이지 번호·필드별 최소 전사 근거(raw_value·source_text 발췌)·검수/정정 이력·정본 데이터는 영구 보존. 정본 문구를 "원본 파일은 3개월, 근거·이력은 보존"으로 개정하는 Owner 확인 필요 |
| C2 | 서비스 리포트 = 의료기기 수리·점검 기록의 **법정 보관 의무** 가능성 | UNKNOWN(법무 확인 전) | 자동 삭제 활성화 전 법무 확인. 의무가 있으면 해당 원본은 보관 예외(별도 보관 영역) |
| C3 | 자동 처리(검증 통과분 바로 등록) vs 관리자 승인 | v2.3 §A32: QC·Cal·SR 은 **기본 검증 후 직원 직접 등록, 독립 검수 비동기**(관리자 사전 승인 SUPERSEDED) | 충돌 없음 — Pipeline B 자동 처리는 A32 와 일치. 초기 적재(Pipeline A)는 Owner 지시대로 승인 단계 유지 |
| C4 | 채팅 원문을 업무 DB 에 넣지 않음 | [Owner 확정], 현재 `messages` 는 대화 저장소(업무 테이블 아님) | 충돌 없음. SR 에는 원문 대신 `source_message_ids` 참조만 |
| C5 | 직원 평가 데이터 분리 | [Owner 확정], 현재 KPI 는 `work_activities` 집계(같은 DB) | SR 설계는 평가 저장소에 쓰지 않음. SR→평가 연결은 RQ-03 설계 후 이벤트로만 |
| C6 | 외부 AI OCR(Gemini 비전) 사용 시 원본 이미지가 외부로 전송 | `CLAUDE.md` 회사 자료 외부 전송 제한, 현재 운영은 Gemini 무료 사용 중 | 수기 판독 품질상 비전 모델이 필요할 가능성 큼 → 외부 전송·요금제(무료 키의 데이터 이용 조건) Owner 결정 필요(§14) |

## 3. 기존 테이블 재사용과 신규 테이블 필요성

| 논리 테이블(지시서) | 판단 | 근거 |
|---|---|---|
| customers | **재사용** `customers`(+aliases) | 이미 정본·별칭·이름 이력 |
| equipment | **재사용** `devices`·`equipment_models`·`device_events` | serial 기반 식별, 모델 표준화 |
| employees | **재사용** `users`(+`team_members`) — 엔지니어는 `users` 매핑, 미매핑은 원문 유지 | |
| service_reports | **재사용 + 열 추가(add-only)** | 기존 API·화면·CBR 이 참조(`case_visits.report_id` 등) — 새 테이블로 쪼개면 중복 |
| service_report_sources | **재사용** `documents`·`pages` + `service_reports.source_*` / **신규** 전산화본 대응 열만 추가 | 원본 해시·페이지 이미 존재 |
| service_report_reviews | **재사용** `record_candidates`(버전)·`corrections`·`validation_cases`·`record_registrations` | 검수·정정 이력 구조 존재 |
| service_report_types | **신규** `service_report_work_types` | 복수 작업 구분 저장처 없음 |
| service_actions | **신규** `service_report_actions` | `case_actions` 는 장애 사례(CBR) 전용 — SR 정본의 작업 세부와 역할 다름. CBR 은 이를 참조하도록 후행 연결 |
| service_report_parts | **신규** `service_report_parts` | 구조화 부품 사용 테이블 없음. `sales_lines`(판매) 와 분리, 선택적 연결 |
| service_measurements | **신규** `service_report_measurements` | `qc_results`(정도관리) 와 성격 다름(점검 측정·전후 비교) |
| 필드별 상태 | **열 추가** `extracted_fields.field_status`, `reason` | 기존 필드 근거 테이블 재사용 |
| 콜·활동 연결 | **재사용** `work_activity_links(target_type='REPORT')` | 0018 |

신규 4개 테이블 + 기존 2개 테이블 열 추가로 충분하다(중복 테이블 없음).

## 4. 서비스 리포트 데이터 사전

상태 열 `*_status` 는 §9 의 6가지 값. "원문"은 전사 그대로, "정규화"는 해석값.

### 4.1 문서 기본정보 (`service_reports` + `documents`/`pages`)

| 항목 | 저장 위치 | 형식 | 비고 |
|---|---|---|---|
| 원본 문서 식별자 | `service_reports.source_document_id` → `documents.document_id` [확인] | UUID | |
| 원본 페이지 | `service_reports.source_page` [확인] | INT | 1 리포트 = 원본 1쪽(35쪽 → 35건) [제안, 원본 확인 필요] |
| 원본 파일 해시 | `documents.sha256` [확인] | CHAR(64) | 3개월 후에도 유지 |
| 양식 유형 | **신규** `service_reports.form_type` | VARCHAR(30) | `VENDOR_FORM_V1`·`LMD_REQ_DONE`·`LMD_SINGLE_DATE`(코드명 제안) |
| 양식 발행처 | **신규** `form_issuer` | VARCHAR(50) | 공급사(타사) / 자사 |
| 양식 버전 | **신규** `form_version` | VARCHAR(20) | 원본 확인 후 |
| 전산화본 | **신규** `transcript_document_id`, `transcript_page` | UUID, INT | PPT/PDF 검수본과 1:1 |
| 처리 상태 | **신규** `data_status` | VARCHAR(20) | `STAGED`·`REVIEW`·`CONFIRMED`·`SUPERSEDED` |

### 4.2 작업 구분 (`service_report_work_types`, 신규)

| 항목 | 형식 | 비고 |
|---|---|---|
| work_type | `INSTALLATION`·`PM`·`REPAIR`·`TRAINING` | 행 단위 복수 |
| mark_status | 필드 상태 6종 | 체크 불확실 → `unreadable`/`pending_review`, **미체크로 확정 금지** |
| evidence | JSONB(page, bbox, source) | |

### 4.3 장비·거래처

| 항목 | 원문 | 정규화·매핑 |
|---|---|---|
| 장비명 | `extracted_fields(field=device_name)` | `service_reports.device_id`(매핑) + **신규** `device_match_status` |
| 제조원 | `field=manufacturer` | `equipment_models.manufacturer` 비교 |
| 설치일자 | `field=installed_on_raw` | DATE 는 확실할 때만 |
| 일련번호 | `field=serial_no` | `devices.serial_no` 정확 일치만 매핑 |
| 제조년월 | `field=manufactured_ym` | 'YYYY-MM' |
| 병원명 | `field=hospital` | `service_reports.customer_id` + **신규** `customer_match_status` |
| 전화·주소 | `field=phone`·`address` | **업무 테이블에 복제하지 않음**(거래처 정본과 다르면 정정 후보로만) |

### 4.4 업무 내용

| 항목 | 저장 | 비고 |
|---|---|---|
| 고장내역 | `service_reports.symptom` [확인 기존 열] | **수리내역과 분리** |
| 수리내역 | `service_reports.action` [확인] | |
| 점검확인 | **신규** `inspection_note` TEXT | |
| 작업별 세부 | `service_report_actions`(신규): seq, action_kind(`REPAIR`·`REPLACE`·`ADJUST`·`CLEAN`·`INSPECT`·`TRAIN`·`INSTALL`·`OTHER`), description, **occurrence**(`PERFORMED`·`PLANNED`·`RECOMMENDED`·`HYPOTHETICAL`) | 수행/예정/권장/가정 구분 |
| 측정값·전후 비교 | `service_report_measurements`(신규) | 단위 없으면 NULL |
| 후속 조치 | `service_reports.follow_up` [확인] + action occurrence=PLANNED/RECOMMENDED | |

### 4.5 부품 (`service_report_parts`, 신규)

| 항목 | 형식 | 비고 |
|---|---|---|
| part_no, part_name | VARCHAR | 원문 + 정규화 분리 |
| quantity / quantity_raw / quantity_unit | NUMERIC / TEXT / VARCHAR | 미기입 → NULL(0 금지) |
| unit_price, amount | NUMERIC(14,2) | |
| basis | `PARTS_TABLE`·`REPAIR_TEXT`·`RECOMMENDATION`·`UNCERTAIN_QTY` | 부품표 명시 vs 수리내역 언급 vs 권장 |
| billing_status | `BILLED_CONFIRMED`·`UNKNOWN`·`NOT_BILLED` | **교체 사실만으로 판매 확정 금지** |
| sales_line_id | UUID null | `sales_lines` 와 확인된 경우만 연결 |
| 합계·VAT 포함 청구금액 | `service_reports.parts_total`, `billed_total_vat` NUMERIC null + 상태 | 원문 합계와 계산 합계 불일치 → conflicting |

### 4.6 업무 수행

| 항목 | 저장 | 비고 |
|---|---|---|
| 의뢰일 | **신규** `requested_on` DATE null + `requested_on_raw` TEXT + 상태 | |
| 완료일 | **신규** `completed_on` DATE null + raw + 상태 | |
| 단일 기재 날짜 | **신규** `written_on` DATE null + raw + 상태 | **완료일로 자동 확정 금지** |
| 기존 `occurred_at` | 유지(NOT NULL 제약 완화 필요 — §6 주의) | 조회 호환용 "대표 날짜" = completed_on → written_on → requested_on 순, 없으면 NULL |
| 엔지니어 | `technician`(원문) [확인] + **신규** `engineer_user_id` + 상태 | 서명 추정은 inferred |
| 고객확인 소속·담당자 | **신규** `customer_signer_org`, `customer_signer_name` + 상태 | |
| 서명 | **신규** `signature_present` BOOL null, `signature_status` | |

## 5. ERD 및 관계

```mermaid
erDiagram
  documents ||--o{ pages : has
  documents ||--o{ service_reports : "source_document_id"
  documents ||--o{ service_reports : "transcript_document_id"
  record_candidates ||--o{ extracted_fields : has
  record_candidates ||--o| service_reports : "candidate_id"
  record_candidates ||--o{ corrections : "from/to"
  customers ||--o{ service_reports : customer_id
  devices ||--o{ service_reports : device_id
  users ||--o{ service_reports : engineer_user_id
  service_reports ||--o{ service_report_work_types : has
  service_reports ||--o{ service_report_actions : has
  service_reports ||--o{ service_report_parts : has
  service_reports ||--o{ service_report_measurements : has
  service_report_parts }o--o| sales_lines : "확인된 경우만"
  service_reports ||--o{ case_visits : "CBR 기존"
  service_reports ||--o{ qc_results : "report_id 기존"
  service_reports ||--o{ cal_events : "report_id 기존"
  work_activities ||--o{ work_activity_links : "target REPORT"
```

## 6. DDL 및 Migration 초안 (0020, 미실행)

```sql
-- 0020_service_report_structure (PROPOSED, 실행 금지) — 추가형
ALTER TABLE service_reports
  ADD COLUMN form_type varchar(30), ADD COLUMN form_issuer varchar(50), ADD COLUMN form_version varchar(20),
  ADD COLUMN transcript_document_id uuid REFERENCES documents(document_id), ADD COLUMN transcript_page int,
  ADD COLUMN data_status varchar(20) NOT NULL DEFAULT 'CONFIRMED',          -- 기존 행은 기존 의미 유지
  ADD COLUMN requested_on date, ADD COLUMN requested_on_raw text, ADD COLUMN requested_on_status varchar(20),
  ADD COLUMN completed_on date, ADD COLUMN completed_on_raw text, ADD COLUMN completed_on_status varchar(20),
  ADD COLUMN written_on date,   ADD COLUMN written_on_raw text,   ADD COLUMN written_on_status varchar(20),
  ADD COLUMN inspection_note text,
  ADD COLUMN engineer_user_id uuid REFERENCES users(user_id), ADD COLUMN engineer_status varchar(20),
  ADD COLUMN customer_signer_org varchar(100), ADD COLUMN customer_signer_name varchar(100), ADD COLUMN customer_signer_status varchar(20),
  ADD COLUMN signature_present boolean, ADD COLUMN signature_status varchar(20),
  ADD COLUMN customer_match_status varchar(20), ADD COLUMN device_match_status varchar(20),
  ADD COLUMN parts_total numeric(14,2), ADD COLUMN billed_total_vat numeric(14,2), ADD COLUMN totals_status varchar(20),
  ADD COLUMN business_dup_key varchar(64);                                   -- 업무 중복 후보 탐지용(고유 제약 아님)
-- occurred_at NOT NULL 완화는 기존 API·CBR 영향 검토 후 별도 결정(UNKNOWN 영향 범위) — 0020 에서는 대표 날짜 없으면 Staging 에만 둔다.

CREATE TABLE service_report_work_types (
  report_id uuid NOT NULL REFERENCES service_reports(report_id),
  work_type varchar(20) NOT NULL CHECK (work_type IN ('INSTALLATION','PM','REPAIR','TRAINING')),
  mark_status varchar(20) NOT NULL, evidence jsonb NOT NULL DEFAULT '{}',
  PRIMARY KEY (report_id, work_type));

CREATE TABLE service_report_actions (
  action_id uuid PRIMARY KEY, report_id uuid NOT NULL REFERENCES service_reports(report_id), seq int NOT NULL,
  action_kind varchar(20) NOT NULL, occurrence varchar(20) NOT NULL CHECK (occurrence IN ('PERFORMED','PLANNED','RECOMMENDED','HYPOTHETICAL')),
  description text NOT NULL, description_raw text, field_status varchar(20) NOT NULL, evidence jsonb NOT NULL DEFAULT '{}',
  UNIQUE (report_id, seq));

CREATE TABLE service_report_parts (
  part_line_id uuid PRIMARY KEY, report_id uuid NOT NULL REFERENCES service_reports(report_id), seq int NOT NULL,
  part_no varchar(100), part_no_raw text, part_name varchar(200), part_name_raw text,
  quantity numeric(12,3), quantity_raw text, quantity_unit varchar(20), unit_price numeric(14,2), amount numeric(14,2),
  basis varchar(20) NOT NULL CHECK (basis IN ('PARTS_TABLE','REPAIR_TEXT','RECOMMENDATION','UNCERTAIN_QTY')),
  billing_status varchar(20) NOT NULL DEFAULT 'UNKNOWN', sales_line_id uuid REFERENCES sales_lines(sales_line_id),
  field_status jsonb NOT NULL DEFAULT '{}', evidence jsonb NOT NULL DEFAULT '{}', UNIQUE (report_id, seq));

CREATE TABLE service_report_measurements (
  measurement_id uuid PRIMARY KEY, report_id uuid NOT NULL REFERENCES service_reports(report_id), seq int NOT NULL,
  item varchar(100) NOT NULL, item_raw text, phase varchar(10) CHECK (phase IN ('BEFORE','AFTER','SINGLE')),
  value numeric(14,4), value_raw text, unit varchar(30),            -- 단위 원문에 없으면 NULL
  reference_raw text, field_status varchar(20) NOT NULL, evidence jsonb NOT NULL DEFAULT '{}', UNIQUE (report_id, seq, phase));

ALTER TABLE extracted_fields ADD COLUMN field_status varchar(20), ADD COLUMN status_reason text;   -- 기존 행 NULL = 이전 규칙
CREATE INDEX ix_sr_business_dup ON service_reports (org_id, business_dup_key);
```

## 7. OCR 필드별 JSON Schema (전사 → 구조화 공통 계약)

```json
{
  "$id": "labmediline/service-report-extraction/1.0",
  "type": "object", "additionalProperties": false,
  "required": ["source", "form", "fields", "work_types", "actions", "parts", "measurements"],
  "$defs": {
    "status": {"enum": ["confirmed", "pending_review", "unreadable", "blank", "inferred", "conflicting"]},
    "field": {"type": "object", "additionalProperties": false, "required": ["raw", "status"],
      "properties": {"raw": {"type": ["string", "null"]}, "normalized": {"type": ["string", "number", "boolean", "null"]},
        "status": {"$ref": "#/$defs/status"}, "reason": {"type": "string"},
        "evidence": {"type": "object", "properties": {"page": {"type": "integer"}, "bbox": {"type": "array"},
          "origin": {"enum": ["OCR", "AI_VISION", "TRANSCRIPT_PPT", "REVIEWER", "SESSION"]}}}}}
  },
  "properties": {
    "source": {"type": "object", "required": ["document_sha256", "page"], "properties": {
      "document_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"}, "page": {"type": "integer"},
      "transcript_sha256": {"type": ["string", "null"]}, "transcript_page": {"type": ["integer", "null"]}}},
    "form": {"type": "object", "properties": {"type": {"enum": ["VENDOR_FORM_V1", "LMD_REQ_DONE", "LMD_SINGLE_DATE", "UNKNOWN"]},
      "issuer": {"type": "string"}, "version": {"type": "string"}}},
    "fields": {"type": "object", "additionalProperties": {"$ref": "#/$defs/field"}, "propertyNames": {"enum": [
      "device_name", "manufacturer", "installed_on", "serial_no", "manufactured_ym", "hospital", "phone", "address",
      "symptom", "repair", "inspection", "follow_up", "requested_on", "completed_on", "written_on",
      "engineer", "customer_signer_org", "customer_signer_name", "signature", "parts_total", "billed_total_vat"]}},
    "work_types": {"type": "array", "items": {"type": "object", "required": ["type", "status"],
      "properties": {"type": {"enum": ["INSTALLATION", "PM", "REPAIR", "TRAINING"]}, "checked": {"type": ["boolean", "null"]},
        "status": {"$ref": "#/$defs/status"}, "evidence": {"type": "object"}}}},
    "actions": {"type": "array", "items": {"type": "object", "required": ["kind", "occurrence", "description"], "properties": {
      "kind": {"type": "string"}, "occurrence": {"enum": ["PERFORMED", "PLANNED", "RECOMMENDED", "HYPOTHETICAL"]},
      "description": {"$ref": "#/$defs/field"}}}},
    "parts": {"type": "array", "items": {"type": "object", "required": ["basis"], "properties": {
      "part_no": {"$ref": "#/$defs/field"}, "part_name": {"$ref": "#/$defs/field"}, "quantity": {"$ref": "#/$defs/field"},
      "unit": {"$ref": "#/$defs/field"}, "unit_price": {"$ref": "#/$defs/field"}, "amount": {"$ref": "#/$defs/field"},
      "basis": {"enum": ["PARTS_TABLE", "REPAIR_TEXT", "RECOMMENDATION", "UNCERTAIN_QTY"]}}}},
    "measurements": {"type": "array", "items": {"type": "object", "required": ["item", "value"], "properties": {
      "item": {"$ref": "#/$defs/field"}, "phase": {"enum": ["BEFORE", "AFTER", "SINGLE"]}, "value": {"$ref": "#/$defs/field"},
      "unit": {"$ref": "#/$defs/field"}}}}
  }
}
```

## 8. 원문 전사 ↔ 정규화 매핑 규칙

1. **두 층 분리**: 전사층(`extracted_fields.raw_value`, `*_raw` 열)은 원문 그대로, 해석층(`normalized_value`, FK·DATE·NUMERIC)은 별도. 해석 실패 시 해석층 NULL + 상태 `pending_review`.
2. **출처 우선순위(덮어쓰기 방지)**: `REVIEWER`(검수자 직접 수정) > `TRANSCRIPT_PPT`(검수 완료 전산화본) > `AI_VISION` > `OCR`. 상위 출처 값은 하위 출처 재처리로 바뀌지 않는다(재처리는 새 candidate 버전 + 차이는 `conflicting` 로만 표시).
3. **장비**: `serial_no` 정확 일치(공백·대소문자 정규화)만 `device_id` 매핑. 모델명 유사(예: 원문 'X-100A' → 정규화 'X-100')는 `equipment_models` 후보로만, `device_match_status=pending_review`. **S/N 없으면 같은 병원·같은 모델이어도 미매핑**(기존 `identify` 의 동명 자동 병합 금지 원칙과 동일).
4. **거래처**: `customer_aliases` 정확 일치 → `confirmed`; 유사 이름 → 후보만(`pending_review`); 여러 곳 → `conflicting`(지역 필요). 협력업체 위치는 0019 의 '협력업체(병원명)' 규칙.
5. **직원**: `users.name` 정확 일치 1명 → 매핑; 동명·서명 추정 → `inferred`(확정 직원과 구분).
6. **날짜**: 'YYYY.MM.DD'·'YY.M.D' 등 완전한 날짜만 DATE. 일부 누락('2025.3.')·오기 의심(존재하지 않는 날짜)은 DATE NULL + raw 보존 + `pending_review`. AI 가 고쳐 쓰지 않는다.
7. **수량·금액**: 미기입 NULL(0 금지), '1ea'→ 1 + 단위 'ea', 판독불명 → `unreadable`. 합계 불일치 → `conflicting`.
8. **측정 단위**: 원문에 없으면 NULL.
9. **작업 구분 체크**: 확실한 체크만 `checked=true, confirmed`; 흐림·애매 → `checked=null, unreadable`; 명확한 빈칸 → `checked=false, confirmed`.

## 9. 필드 상태 정책

| 상태 | 뜻 | 정본 반영 |
|---|---|---|
| confirmed | 원문·검수로 확인 | 반영 |
| pending_review | 검수 필요 | 반영 보류(Staging) |
| unreadable | 원문 있음·판독불명 | 값 NULL 로 반영, 상태 보존 |
| blank | 원본 미기입 | 값 NULL, '공란' 명시 |
| inferred | 문맥 추론 | 정본 확정 값과 분리 표시, 통계 제외 기본 |
| conflicting | 근거 간 충돌 | 반영 보류 |

AI 신뢰도(confidence)는 정렬·우선 검수용 참고값이며 `confirmed` 근거가 아니다.

## 10. 처리 파이프라인

### Pipeline A — 기존 35쪽 초기 적재
| 단계 | 구현 근거 |
|---|---|
| 1-2 원본 수집·해시·페이지 ID | 기존 `register_file`(sha256 중복 차단)·`pages` [확인] |
| 3 양식 분류 | [제안] 페이지별 AI 비전 분류 + 사람 확인(35쪽은 범위가 지시서에 명시) |
| 4 AI OCR·필드 전사 | [제안] AI 비전(수기) 전사 → JSON Schema §7, 로컬 tesseract 텍스트는 보조 |
| 5-7 전산화본(PPT/PDF) 생성·대조·수정 | [제안] 기존 PPT 를 원본 쪽과 1:1 연결(`transcript_document_id/page`). 수정된 PPT 를 다시 올리면 **텍스트 상자 값을 그대로 추출(AI 재해석 금지)** → origin `TRANSCRIPT_PPT`, 검수자 확인분 `REVIEWER` |
| 8 구조화 JSON | §7 스키마 |
| 9 마스터 매핑 | §8 규칙, 기존 `identify`·`resolve_customer` 재사용 |
| 10 정규화·검증 | 기존 `validation_cases`·`failure_items` + 신규 SR 규칙(날짜·수량·합계·필수항목) |
| 11 중복 검증 | §11 |
| 12 Staging 확인 | 기존 `record_candidates`(SERVICE_REPORT) + 원본 비교 검수 화면 확장 |
| 13 초기 적재 승인 | 관리자(배치 단위) |
| 14 트랜잭션 적재 | 리포트 1건 = 본문+작업구분+작업+부품+측정을 한 트랜잭션, 배치는 건별 savepoint |
| 15 결과·실패 검증 | 적재 결과 보고(성공/보류/실패 사유) |

### Pipeline B — 신규 업무 데이터
- 입력: 문서 업로드·스캔 이미지·전산 리포트(기존 업로드·`CHAT_FILE`) / AI 업무 세션(직접 대화 에이전트) / 화면 구조화 입력.
- AI 가 판단: [제안] 새 도구 `submit_service_report(extraction JSON)` — 실제 수행(PERFORMED) 작업만 리포트 본문, 예정·권장은 action occurrence 로, 단순 질문·가정은 저장하지 않음. 채팅 원문은 `source_message_ids` 참조만.
- 서버 하네스: 스키마·권한(거래처 범위)·근거(page/bbox 또는 메시지 ID)·중복·무결성 검증.
- 자동 처리: 필수 필드(병원·장비·대표 날짜·작업 구분 1개 이상) 모두 `confirmed` + 충돌 없음 → 기존 A32 직접 등록 경로로 바로 정본 + 독립 검수 비동기. 그 외 → 검수 대기.

## 11. 중복·검수·버전·롤백

| 상황 | 처리 |
|---|---|
| 같은 PDF 재업로드 / 파일명만 다름 | `documents.sha256` 일치 → DUPLICATE(기존 동작) [확인] |
| 같은 문서 재스캔(해시 다름) | `business_dup_key = hash(customer_id, device_id 또는 serial 원문, 대표 날짜, 작업구분 집합)` 같은 후보 → '중복 의심' 표시만, 자동 삭제·병합 없음 |
| 같은 리포트 수정본 | 새 `record_candidates` 버전(lineage 유지), 정본은 `revision` 증가 + `corrections` 이력 |
| OCR 재처리 | 새 candidate 버전, 상위 출처(REVIEWER·TRANSCRIPT) 값 보존, 차이는 conflicting |
| 날짜·장비 같은 별개 작업 | business_dup_key 같아도 원본 해시·페이지 다르면 별개로 허용(사람 확인 표시) |
| 멱등성 | 적재 키 = (document sha256, page, candidate version) — 같은 키 재적재는 무시 |
| 롤백 | 리포트 단위 트랜잭션. 적재 후 취소는 삭제가 아닌 `data_status='SUPERSEDED'` + 정정 이력 |

## 12. Raw Data 3개월 보관 정책

| 데이터 | 현재 위치 [확인] | 3개월 후 [제안] |
|---|---|---|
| 원본 PDF·이미지 | 파일 저장소(로컬 볼륨 `/data/storage` — 운영 api-volume, `storage_backend` local/supabase 인터페이스) | 파일 삭제, `documents` 행은 유지하고 `storage_key` 비움 + `purged_at` 기록 |
| 원시 OCR 응답 | `pages.ocr_text`, `pages.words`(단어·좌표) | 비움. 필드별 `extracted_fields.source_text`(짧은 발췌)·bbox 는 유지 |
| AI 원시 응답 | `agent_runs`/`run_events`·job checkpoint 일부 | 응답 본문 비움, 메타(모델·시각·결과 코드) 유지 |
| 임시 입력·처리 파일 | OCR 작업 임시 폴더(작업 후 삭제), 대조 업로드(`storage/asset_reconcile`) | 처리 완료 즉시 또는 3개월 |
| 채팅 첨부(CHAT_FILE) | documents/pages | 위와 동일 |
| 백업·복제본 | **운영 Postgres 백업 없음**(RV-01 확인) · 볼륨 스냅샷 UNKNOWN | 백업 도입 시 보관 주기 ≤ 3개월로 정렬 |
| 영구 보존 | 정본(service_reports·하위 테이블), 해시, 페이지 번호, 필드 전사 근거, 검수·정정 이력, 감사 로그 | 삭제 안 함 |

- 실행: 일 1회 작업 큐(`work_jobs`) 정리 작업, 대상 목록 미리보기 → 관리자 확인 후 활성화(처음 30일은 '삭제 예정' 표시만).
- **지금 삭제하지 않는다.** 활성화는 C1·C2 결정 후.

## 13. 검증 테스트 케이스 및 합격 기준

| # | 사례 | 합격 기준 |
|---|---|---|
| T1 | 35쪽 원본 ↔ 전산화 35쪽 1:1 | 쪽 대응 35/35, 누락·중복 0 |
| T2 | 양식 3종 | 쪽별 양식 분류 35/35 정답(사람 정답표) |
| T3 | 복수 작업 구분 | 정답표 대비 작업구분 행 정확도 100%(불확실은 unreadable 허용, 미체크 오분류 0) |
| T4 | 체크박스 판독불명 | unreadable 로 남고 미체크 확정 0건 |
| T5 | 부품 수량 오류 | 수량 원문 보존, 정답표 대비 불일치는 conflicting |
| T6 | 날짜 오기·일부 누락 | DATE 생성 0건(raw 보존) |
| T7 | 공란 vs 판독불명 | 두 상태 혼동 0 |
| T8 | 부품표 없고 수리내역만 교체 | basis=REPAIR_TEXT, billing UNKNOWN |
| T9 | 단위 없는 측정값 | unit NULL |
| T10 | S/N 미기재 | device_id 미매핑 |
| T11 | 고객·직원 매핑 실패 | 원문 유지·미매핑 |
| T12 | 중복 업로드·재처리 | 정본 중복 0, 상위 출처 값 보존 |
| T13 | 수정 후 재적재 | revision 증가·정정 이력 1건 |
| T14 | 부분 실패 롤백 | 실패 리포트 하위 행 0, 다른 리포트 영향 0 |
| T15 | Raw 삭제 후 조회 | 정본·근거 발췌·해시로 조회 가능 |
| T16 | AI 세션 추출 | 수행/예정/권장/가정 분류 정답, 질문·가정 저장 0 |
| T17 | 평가 데이터 분리 | SR 적재가 평가 저장소에 행을 만들지 않음 |

정확도는 **사람이 검수한 필드 정답표** 기준으로만 측정하고, 미검수 필드는 별도 집계한다(Gemini·PPT 결과를 정답으로 쓰지 않음).

## 14. 예상 비용·외부 API 의존성

| 항목 | 내용 | 비용 |
|---|---|---|
| 로컬 OCR(tesseract) | 현재 사용, 수기 판독 품질 낮음(인쇄 양식 칸 위치용) | 0 |
| AI 비전 전사(수기) | Gemini(현재 무료 키) 또는 Claude Sonnet 5.5 비전 | Gemini 무료: 분당 한도로 35쪽은 수 분, **무료 키 데이터 이용 조건 확인 필요**. Claude Sonnet 5.5: 입력 $2/출력 $10 per MTok — 쪽당 이미지·지시 약 3~5천 토큰, 출력 약 1~2천 토큰 가정 시 35쪽 ≈ $1 미만(추정, 유료 승인 필요) |
| 개발 공수 | §16 T1~T9 | 약 10~14 개발일(추정) |
| 신규 서비스 | 없음(기존 PostgreSQL·볼륨·작업 큐) | 0 |

## 15. 기존 태스크와의 선후행

- 선행: RQ-02(Raw 3개월) 결정 → §12 활성화. RQ-01(AI 기억)과 독립.
- 병행 가능: RQ-03(평가 저장소) — SR 은 이벤트만 발행하도록 경계만 맞춤.
- 영향: CBR(`failure_cases`·`case_actions`)는 SR 정본 확장 후 `service_report_actions`·`parts` 를 참조하도록 후행 개선.
- 운영 DB 백업 정책(RV-01 D7) 결정 후 0020 배포.

## 16. 단계별 구현 태스크

| ID | 내용 | 완료 조건 |
|---|---|---|
| T0 | 첨부 3종 확보·쪽별 양식/필드 위치 확정, 사람 정답표(35쪽) 작성 | 정답표 승인 |
| T1 | 0020 migration(§6) + 모델 + 기존 API 호환 | QA DB 왕복·기존 시험 통과 |
| T2 | JSON Schema 검증기·필드 상태 저장(`extracted_fields.field_status`) | T4·T7·T9 단위 시험 |
| T3 | AI 비전 전사(무료/유료 결정 후) + 양식 분류 | T2 기준 35쪽 전사 생성 |
| T4 | 전산화 PPT 업로드·쪽 대응·텍스트 그대로 추출(origin TRANSCRIPT_PPT) | T1·T12 |
| T5 | 매핑·정규화·중복 후보(§8·§11) | T10·T11·T12 |
| T6 | Staging 검수 화면 확장(필드 상태·출처·쪽 이미지 나란히) | 관리자 검수 가능 |
| T7 | 초기 적재(승인·트랜잭션·결과 보고) | T13·T14, 35건 적재 보고 |
| T8 | Pipeline B 도구 `submit_service_report` + 자동 처리 규칙 | T16·T17 |
| T9 | Raw 보관 작업(미리보기→활성화) | T15, Owner 승인 후 활성화 |

## 17. Owner 결정 필요

1. 첨부 3종(원본 PDF·Gemini 보고서·PPT) 업로드 — T0 시작 조건.
2. **C1** 정본 문구 개정: "원본 파일·원시 OCR 3개월, 근거·이력 영구"로 확정할지.
3. **C2** 서비스 리포트 원본의 법정·계약 보관 의무 확인(법무).
4. **C6** 수기 판독용 AI 비전: Gemini 무료(외부 전송·데이터 이용 조건) / Claude 유료 / 로컬만(품질 낮음) 중 선택.
5. 양식 코드명·`occurred_at` NOT NULL 완화 여부(기존 화면·CBR 영향 검토 후).
6. 부품 단가·금액의 업무 DB 저장 범위(판매 원장 `sales_lines` 와의 역할 구분).
7. 0020 배포 전 운영 Postgres 백업 정책(현재 백업 0건).
8. 콜 관리 전용 모델 필요 여부(현재 `consultations` 만 존재).
