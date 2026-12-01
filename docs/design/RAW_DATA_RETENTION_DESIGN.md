# RQ-02 Raw Data 공통 보관 정책 설계 (PROPOSED — 설계만, 삭제·활성화 없음)

- 작성: 2026-12-01, Claude Code. 근거: Owner 지시 "Raw Data 관리를 서비스 리포트 전용으로 구현하지 않는다. 전체 시스템 공통 보관 정책을 설계한다", 기존 정책 "Raw 3개월", RV-01 감사(RQ-02), `docs/design/SR_PIPELINE_DESIGN.md` §14.
- **실행 제한**: 기존 원본·데이터를 삭제하지 않는다. 보관 정책을 활성화하지 않는다. migration 번호를 배정하지 않는다.
- 표기: [확인] 코드 확인 · [제안] · [Owner 확정] · **UNKNOWN** · **[보류]** Owner 확정 전 보류.

## 1. 원칙

1. **정본·이력은 Raw 가 아니다.** 업무 정본(SR·QC·Cal·거래처·장비·활동·일정), 정정·개정·검수 이력, 감사 로그는 Raw 만료 대상이 아니다(v2.3 "이력 보존", `CLAUDE.md` "원본·이력 덮어쓰기 금지").
2. **Raw = 다시 만들 수 있거나 업무 판단에 쓴 중간 산출물**: 대화 원문, OCR 응답, AI 실행 원문, 첨부 파일, 임시 파일. 보관 3개월 [Owner 확정 정책 — 대상 범위는 이 설계로 제안].
3. **업무 증빙 원본(서비스 리포트 원본 PDF·스캔, 계약·청구 증빙 등)은 [보류].** 법정·계약 보관 의무가 UNKNOWN 이므로 Owner 확정 전에는 만료 대상에서 제외한다.
4. **지우는 것은 내용, 남기는 것은 흔적.** 만료 시 본문·파일만 비우고 ID·해시·크기·시각·작성자·만료 기록은 남긴다. 업무 기록이 가리키는 근거 ID 는 깨지지 않는다("원문 만료" 표시).
5. **법적 보존(legal hold)** 이 걸린 대상은 만료하지 않는다.
6. 단일 공통 작업이 모든 분류를 처리한다(기능별 삭제 코드 금지).

## 2. 현재 Raw 데이터 위치 [확인]

| 분류 코드(제안) | 데이터 | 위치 | 비고 |
|---|---|---|---|
| `CHAT_TEXT` | 대화 원문 | `messages.content`(NOT NULL)·`content_blocks` | RQ-01 기억·업무 후보가 `source_message_ids` 로 참조 |
| `AI_RUN` | AI 실행 원문 | `agent_runs.plan`·`retrieval`·`verification`·`manual_prompt`·`error`, `run_events.data`, `tool_calls.args`, `work_jobs.checkpoint`·`history`·`last_error` | 메타(모델·시각·결과 코드·시간)는 지표용으로 유지 |
| `AI_CONTEXT` | 맥락 압축·인계 | `context_checkpoints.state`·`summary`, `context_handoffs.checks` | |
| `WEB_RAW` | 웹 검색 원문 | `web_sources.snippet` | |
| `OCR_RAW` | OCR 응답 | `pages.ocr_text`·`words`(단어·좌표) | 필드 근거 발췌(`extracted_fields.source_text`·bbox)는 업무 근거로 유지 |
| `ATTACHMENT` | 채팅 첨부(`CHAT_FILE`) 파일 | 파일 저장소(`storage_dir`, 운영 api 볼륨) + `documents` | 업무 등록에 쓰인 첨부는 `EVIDENCE` 로 승격 |
| `EVIDENCE` | 업무 증빙 원본(SR·QC·Cal 업로드 원본 등) | 파일 저장소 + `documents` | **[보류]** |
| `TEMP` | 임시 파일 | 저장소 `.tmp` 원자적 쓰기(`ingest/storage.py`), `ops_bootstrap` 임시 폴더, 자산 대조 업로드 `storage_dir/asset_reconcile` | 처리 직후 삭제가 원칙 |
| `BRIEFING` | 개인 브리핑·알림 payload | `personal_briefings.payload`, `outbox.payload`, `session_inbox.summary` | |
| (대상 아님) | 감사 로그·정본·개정 이력 | `audit_logs`, 업무 테이블, `*_revisions`, `corrections` | 만료 없음 |
| (대상 아님) | 평가 이벤트 | RQ-03 별도 저장소 | 자체 정책 |
| UNKNOWN | 운영 백업·볼륨 스냅샷 | 운영 Postgres **백업 0건**(RV-01) | 백업 도입 시 보관 주기 정렬 필요 |

기존 보관·만료 코드는 없다(`retention`·`purge` 검색 결과 없음).

## 3. 데이터 모델 [제안, 추가형, 번호 미정]

```sql
CREATE TABLE retention_classes (
  class_code varchar(20) PRIMARY KEY,           -- CHAT_TEXT, AI_RUN, OCR_RAW, ATTACHMENT, EVIDENCE, TEMP ...
  description text NOT NULL,
  retain_period interval,                        -- '3 months'(달력 기준). NULL = 만료 없음. 일수로 환산하지 않는다
  action varchar(20) NOT NULL CHECK (action IN ('CLEAR_CONTENT','DELETE_FILE','KEEP')),
  status varchar(12) NOT NULL DEFAULT 'PROPOSED' CHECK (status IN ('PROPOSED','DRY_RUN','ACTIVE','HOLD')),
  approved_by uuid REFERENCES users(user_id), approved_at timestamptz);

CREATE TABLE retention_holds (                   -- 법적 보존·조사 보존
  hold_id uuid PRIMARY KEY, org_id uuid NOT NULL REFERENCES orgs(org_id),
  target_type varchar(30) NOT NULL, target_id uuid NOT NULL, reason text NOT NULL,
  created_by uuid NOT NULL REFERENCES users(user_id), created_at timestamptz NOT NULL DEFAULT now(), released_at timestamptz);

CREATE TABLE retention_purges (                  -- 만료 실행 기록(삭제 대신 남는 흔적)
  purge_id uuid PRIMARY KEY, org_id uuid NOT NULL, class_code varchar(20) NOT NULL REFERENCES retention_classes(class_code),
  target_type varchar(30) NOT NULL, target_id uuid NOT NULL, content_sha256 char(64), bytes bigint,
  mode varchar(10) NOT NULL CHECK (mode IN ('DRY_RUN','PURGED')), run_id uuid NOT NULL, purged_at timestamptz NOT NULL DEFAULT now());

-- 대상 테이블에는 표시 열만 추가
ALTER TABLE messages  ADD COLUMN content_purged_at timestamptz;   -- content 는 '[원문 만료]' 로 교체(NOT NULL 유지)
ALTER TABLE pages     ADD COLUMN ocr_purged_at timestamptz;
ALTER TABLE documents ADD COLUMN retention_class varchar(20), ADD COLUMN file_purged_at timestamptz;
ALTER TABLE agent_runs ADD COLUMN raw_purged_at timestamptz;
```

초기 분류값(모두 `PROPOSED`): `CHAT_TEXT`·`AI_RUN`·`AI_CONTEXT`·`WEB_RAW`·`OCR_RAW`·`ATTACHMENT`·`BRIEFING` = **3개월(달력 기준: 생성 시각 + interval '3 months', 기준 시각 KST)** — v2.1: 임의로 90일로 확정하지 않는다(Owner 확인 대상) / `TEMP` = 처리 완료 즉시(최대 기간은 Owner 결정) / `EVIDENCE` = `HOLD`(보류).

## 4. 분류 규칙

| 규칙 | 내용 |
|---|---|
| 첨부 승격 | 채팅 첨부가 업무 등록(SR·QC·Cal 후보 승인·직접 등록)에 쓰이면 `ATTACHMENT` → `EVIDENCE`(만료 제외, 보류) |
| 참조 보호(v2.1 제한) | 검수 대기 후보·진행 중 업무가 참조하는 원문만 만료를 연기하되 **연기 상한**을 둔다(원 만료 + 상한, 상한은 Owner 결정). 상한 도달 시 원문은 만료하고 후보·업무에는 '원문 만료' 표시 |
| AI 기억 참조(v2.1) | **AI 구조화 기억(RQ-01)의 `source_message_ids` 참조는 보호 사유가 아니다.** 기억은 구조화된 요지만 남기고 원문은 정해진 기간에 만료한다. 기억이 원문을 계속 필요로 하면 그 내용을 기억에 구조화해 옮기는 것이 원칙(원문 보관 연장 금지) |
| 기억과의 관계 | RQ-01 구조화 기억은 원문 만료 후에도 남고 근거 ID 는 "원문 만료"로 표시 |
| OCR 근거 | `pages.ocr_text`·`words` 는 만료, 필드별 짧은 발췌·bbox·쪽 번호·파일 해시는 유지 |
| 백업(v2.1) | 백업 보관 기간 ≤ Raw 보관 기간(3개월)으로 맞춰 만료분이 백업에서도 정해진 기간 안에 사라지게 한다. 만료분이 백업에 남는 최대 기간(= 백업 보관 기간)을 정책에 공개 |
| 백업 복원 재노출(v2.1) | 복원하면 이미 만료한 원문이 되살아난다. `retention_purges`(만료 기록)는 업무 기록처럼 복원 대상에서 최신본을 유지하고, **복원 직후 재만료 작업을 필수 단계로 실행**(복원 절차서에 포함, 재만료 완료 전 서비스 재개 금지). 복원 훈련에서 재만료 결과(되살아난 원문 0건)를 검증 |

## 5. 실행 방식 [제안]

1. 공통 작업 1개(`work_jobs` kind `RETENTION`, 일 1회). 분류별 대상 조회 → hold·참조 보호 제외 → 처리.
2. 단계: `PROPOSED` → `DRY_RUN`(대상 목록·용량만 `retention_purges(mode=DRY_RUN)` 기록, 관리자 화면 미리보기, 최소 30일) → Owner 승인 → `ACTIVE`.
3. 처리: `CLEAR_CONTENT`(본문을 표지 문자열/NULL 로, 해시 기록) / `DELETE_FILE`(파일 삭제, `documents` 행 유지).
4. 감사: 실행마다 `audit_logs` + `retention_purges`.
5. 화면: 관리자 '보관 정책' — 분류별 대상 수·용량·다음 실행·hold 관리.

## 6. 시험 계획

- DRY_RUN 은 어떤 행·파일도 바꾸지 않음.
- hold·참조 보호 대상 제외.
- 만료 후 업무 정본·필드 근거·개정 이력·감사 조회 정상, 원문 링크는 "원문 만료".
- `EVIDENCE` 는 어떤 설정에서도 `HOLD` 상태면 처리 0.
- 재실행 멱등(이미 만료된 대상 재처리 없음).
- (v2.1) AI 기억만 참조하는 원문은 만료됨, 연기 상한 도달 원문은 만료됨.
- (v2.1) 만료 후 백업에서 복원 → 재만료 작업 → 되살아난 원문 0건.
- (v2.1) 3개월 경계: 월말(예: 11-30 생성 → 2월 말) 계산이 달력 기준으로 맞는지.

## 7. 단계

| 단계 | 내용 | 조건 |
|---|---|---|
| RD1 | 분류표·hold·purge 기록 테이블, 분류 지정(첨부 승격 포함) | migration 배포 전 운영 백업·복원 검증 |
| RD2 | DRY_RUN 작업·미리보기 화면 | 삭제 없음 |
| RD3 | 분류별 ACTIVE 전환 | Owner 승인(분류마다) |
| RD4 | `EVIDENCE` 정책 | Owner·법무 확정 후 별도 설계 |

## 8. Owner 결정 필요

1. Raw 보관 기간 정의 확정: '3개월'을 달력 3개월로 볼지(제안), 임시 파일 최대 기간, 참조 보호 연기 상한.
2. 업무 증빙 원본(`EVIDENCE`) 보관 기간 — 법정·계약 의무 확인 전 보류 유지.
3. 대화 원문 만료 시 사용자 화면 표시 방식(표지 문자열).
4. 운영 백업 도입 시 백업 보관 기간.
5. RD3 활성화 승인자.

## 9. Owner 결정 기록 (2026-12-01)

- **보관 기간**: 달력 3개월(생성 시각 + interval '3 months'), **연장 없음** — §4 의 '참조 보호(연기 상한)'는 적용하지 않는다. 참조 중인 원문도 만료하고 후보·업무·기억에는 '원문 만료'로 표시.
- **업무 증빙 원본(`EVIDENCE`)**: Raw 와 같은 3개월 — §1-3·§2·§3 의 `HOLD` 기본값을 3개월로 대체. 정본·필드 근거(짧은 발췌·bbox·쪽)·파일 해시·정정/개정 이력·감사는 계속 영구 보존.
- **[선제 제안] 위험**: 의료기기 수리·점검 기록의 법정·계약 보관 의무는 여전히 UNKNOWN. 의무가 있으면 3개월 삭제는 위반이 될 수 있으므로 **`EVIDENCE` 분류의 ACTIVE 전환(실제 삭제) 직전에 법무 확인을 권고**한다. 결정 자체는 기록, 실행은 RD3 별도 승인.
- 실행 단계는 그대로: PROPOSED → DRY_RUN(30일, 삭제 없음) → 분류별 Owner 승인 → ACTIVE. 백업 보관 ≤ 3개월, 복원 직후 재만료 필수.
