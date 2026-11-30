# migration 0018 묶음 설계안 (구현 완료·세션 브랜치 — 운영 배포는 Owner 백업 확인 후)

> 2026-12-01 Owner '전부 작업 진행' 지시로 구현. 3절 미결 항목(부서·활동 유형·팀장 계정·KPI)은 계속 PROPOSED.

- 작성: 2026-11-30, Claude Code. 상태: **PROPOSED**. 근거: A33 §11~§16, 2026-11-30 최종 개발지시 §7(A34), ADR-A33-ROLE-STAFF-01.
- 원칙: 추가형(add-only) migration. 기존 행 수정·삭제 없음, 기존 열 의미 변경 없음. 0017 다음 번호 0018 하나로 묶어 운영 적용 횟수를 줄인다.
- 배포 조건: migration 포함 Push 는 Railway 기동 시 운영 DB에 자동 적용되므로 **Owner가 Railway Postgres 백업을 먼저 확보**한 뒤에만 Push. 0017 무백업 예외는 재사용하지 않는다.

## 1. 현재 구조 조사 결과(코드 기준)
| 영역 | 현재 | A33/A34 요구와의 차이 |
|---|---|---|
| 역할 | `users.role` = STAFF \| ADMIN | 실무 팀장 역할 없음(A33 §11). ADMIN 겸임 금지 |
| 공용 메모리 | `customer_notes`: "기억해" 즉시 저장, 승인 단계 없음 | 제안→팀장 승인/반려, 승인자·사유·유효기간·이력 없음(A33 §13) |
| QC·Cal Lot | `qc_results.lot`, `cal_events.lot` 단일 문자열 | Control·Calibrator·Reagent 구분·복수 물질 연결 불가(A33 §16) |
| 업무 활동 | `session_work_records`(JSON 초안) → 후보 → `service_reports`/`consultations`. 일정 `team_events`, 실무 `practical_tasks` | 부서 공통 활동 단위·시작/종료·대면 여부·발생 당시 부서·중복 방지 키 없음(A34-DATA-01) |

## 2. 제안 테이블

### 2.1 역할 이력 `user_practice_roles` (A33-ROLE-01~05)
`user_id, org_id, role(TEAM_LEAD), department_scope(기술부/학술부/…), granted_by, granted_at, revoked_by, revoked_at, reason`
- ADMIN 과 독립. 팀장 지정·변경은 시스템 관리자 화면에서 **정확한 user_id 선택**으로만(이름 하드코딩·자동 매핑 금지). 권한 판정은 매 요청 `revoked_at IS NULL` 재확인 → 팀장 변경 즉시 이전 팀장 승인 불가.
- 실제 팀장 계정 연결은 운영 DB의 기존 직원 계정을 Owner가 확인 후 지정(동명이인·미확인 시 지정 안 함).

### 2.2 공용 메모리 승인 — `customer_notes` 열 추가 (A33-MEM-01~02)
`status(PROPOSED|APPROVED|REJECTED|LEGACY_ACTIVE), reviewed_by, reviewed_at, review_reason, valid_until, scope, revision`
- 기존 행은 `LEGACY_ACTIVE`(지금처럼 계속 표시, 일괄 미승인 전환 금지). 신규 "기억해"는 PROPOSED → 팀장 승인 시 APPROVED. 본인 제안 자기 승인 불가. 변경 이력은 기존 `memory_versions` 재사용.

### 2.3 물질·Lot `materials` + `record_materials` (A33-QCLOT-01~06)
- `materials(material_id, org_id, kind CONTROL|CALIBRATOR|REAGENT, manufacturer, product_name, lot_no, level_or_point, analyte, expires_on, source_document_id, page_no, source_row, created_by)` — 고유키 (org, kind, manufacturer, product_name, lot_no, level_or_point).
- `record_materials(record_type QC|CAL, record_id, material_id, role, source_ref, created_by)` — 한 기록에 복수 물질·Lot.
- 기존 `lot` 열은 그대로(분류 미상 과거 값). 읽을 수 없는 제품명·Lot 은 저장하지 않고 '미확인'.

### 2.4 A34 공통 업무 활동 `work_activities` + `work_activity_revisions` + `work_activity_links`
| 필드 | 비고 |
|---|---|
| activity_id, org_id, request_key(고유, 이중 클릭·재시도 중복 방지) | |
| incident_ref_type/id | 장애 사건(FailureCase)·실무 업무(practical_tasks) 등 사건 단위. 1 사건 N 활동 |
| performer_user_id, performer_department(발생 당시 값 복사), co_performer_ids | 직원 부서 변경 시에도 당시 값 보존 |
| occurred_on, start_at, end_at, duration_min(서버 계산, 둘 다 있을 때만), travel_min, wait_min(기록된 경우만) | NULL 은 0으로 집계하지 않음 |
| customer_id, device link(→ links) | 권한 범위 검증 |
| activity_type(VISIT/REMOTE/CALL/EDUCATION/SALES_CONTACT/QUOTE/…), purpose, face_to_face(bool/null) | 부서별 유형 표는 Owner 확인 |
| detail, action, result, progress_status, resolution_status, follow_up | 해결 상태 ≠ 직원 확인 ≠ 독립 검수 |
| confirmation_status(DRAFT/CONFIRMED), confirmed_by/at | 직원 승인 후에만 CONFIRMED(관리자 사전 승인 없음) |
| review_status(PENDING_AI/REVIEWED/FLAGGED) | 총괄 AI 독립 검수(읽기 전용) 결과만 기록 |
| source_session_id, source_message_ids, source_attachment_ids | 원본 채팅·첨부 |
| version | 수정은 revisions 에 전/후 보존 |
- `work_activity_links(activity_id, target_type REPORT|EVENT|CONSULT|TASK|DEVICE|SALE, target_id)` — 동일 사건의 콜·일정·SR·업무를 연결하되 **KPI 는 activity_id 단위로 1회만 집계**(중복 실적 방지).
- 영업: 상담≠계약, 견적≠매출. 판매 실적은 기존 `sales_lines` 연결만(회계 시스템 확대 없음).

## 3. Owner 확인이 필요한 항목
1. 위 4개 묶음을 0018 하나로 적용해도 되는지, 적용 전 Railway Postgres 백업 확보 가능 여부.
2. 부서 목록(기술부·학술부·영업부 외 관리부 등)과 부서별 활동 유형 표, 필수 입력값.
3. 실무 팀장으로 지정할 운영 계정(정확한 계정 확인 후 관리자 화면에서 지정).
4. 기존 공용 특이사항을 `LEGACY_ACTIVE` 로 유지하는 방식 동의 여부.
5. KPI 가중치·목표·평가 산식은 계속 PROPOSED(구현은 집계·근거 표시까지만).
