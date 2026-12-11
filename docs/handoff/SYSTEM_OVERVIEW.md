# Labmediline 시스템 개요 — 다른 AI 에이전트·개발자용 인수 문서

기준일 2026-12-11 · 운영 배포 기준 커밋 `afea456`(코드) / `05cd531`(문서) · 운영 DB migration revision `0020`

이 문서 하나로 "무엇을 만들었고, 어떻게 돌아가고, 무엇이 남았는지"를 파악할 수 있게 정리했다. 세부 근거는 각 절의 참조 문서를 본다.
운영 주소·배포 ID·계정·비밀번호·실제 회사 자료는 이 문서와 저장소에 넣지 않는다.

---

## 0. 먼저 읽을 순서

1. `CLAUDE.md` — 절대 경계(합성 데이터, 비밀·실자료 금지, migration 증분, 배포 규칙)
2. **이 문서** — 전체 구조·작동 원리·남은 일
3. `docs/handoff/04_구현현황_STATUS.md` 상단 — 현재 상태와 **책갈피 K1·K2·K3**(보류 작업과 재개 순서)
4. `docs/qa/PLAN_AUDIT_2026-12-09.md` — 기획서(Owner 최종 보완 기획서 12-03) 대비 판정
5. 필요할 때: `docs/handoff/OWNER_APPROVED_PLAN_2026-12-03.md`(최신 기획), `05_DECISIONS.md`(ADR), `RECOVERY_WORK_LIST.md`, `08_REQUIREMENTS_TRACEABILITY.md`(일부 행은 실제보다 예전 상태 — 이 문서·PLAN_AUDIT 가 우선)

정본 우선순위: 최신 Owner 지시 > 그 지시가 대체한 이전 정책 > 기획서·ADR·추적표 > 체크포인트·보고서. 기술적 사실은 코드·배포·시험 결과로 판단한다.

---

## 1. 이 시스템은 무엇인가

체외진단 장비(분석기) 판매·설치·유지보수 회사의 **사내 업무 지원 웹 서비스**다.

- 직원: 서비스리포트(방문 수리 기록)·QC·Calibration·상담 기록을 올리고, **직원별 AI 채팅**으로 거래처·장비 이력 조회, 일정, 업무 기록, 매뉴얼 검색을 한다.
- 관리자: 업로드 자료 검수·승인, 거래처/장비 기준 데이터(Master) 관리, 품질·운영 모니터링.
- Owner(대표 1명): **중앙 AI Hermes** 에게 자연어로 지시해 전사 데이터 점검·일괄 처리를 시킨다.

핵심 원칙(변경 금지)
- 승인 전 자료는 "후보"로만 존재하고, 사내 DB(정본)에는 **승인 후에만** 들어간다. 원본 파일과 이력은 덮어쓰지 않는다(새 버전·보존형).
- AI 는 DB 에 직접 접근하거나 임의 SQL 을 실행하지 않는다. 서버가 정의한 **도구(tool)** 로만 조회·등록하며, 서버가 권한·형식·근거를 다시 검사한다.
- 정량 수치(건수·KPI)는 SQL 로 계산하고, AI 는 근거 기반 해석만 한다.

---

## 2. 운영 환경(실제 웹사이트)

### 2.1 Railway 서비스 구성(1개 프로젝트, 4개 서비스)

```
[브라우저/휴대폰]
      │ HTTPS
      ▼
[web]  Next.js 15 (standalone) ── /api/* 를 내부망으로 프록시(rewrites, proxyTimeout 15분)
      │ 내부망(private networking, IPv6)
      ▼
[api]  FastAPI(uvicorn) + 같은 컨테이너에서 ingest worker(백그라운드) + 작업 큐 루프
      │            │                      │
      ▼            ▼                      ▼
[Postgres 18]  [api-volume /data/storage]  [hermes]  Hermes 에이전트(Claude Pro 구독, 내부망 전용)
 업무 정본·후보·   원본 파일·쪽 열람 이미지·     api 의 MCP 엔드포인트(/api/hermes/mcp)로
 작업 큐·감사      서명본 PDF·논리 백업          도구 호출, api 는 /v1/chat/completions 로 지시
```

- **api 는 외부 도메인이 없다.** 브라우저는 web 의 `/api/*` 프록시만 쓴다(쿠키 인증·CSRF 헤더 `X-Requested-With`).
  단 내부 전용 경로 `/api/hermes/mcp`(Hermes→api 내부망)는 `frontend/middleware.ts` 가 웹에서 404 로 막는다. `/api/ops/readonly*`(토큰 조회)는 Owner 결정(12-11)으로 웹에서 열어 둔다(긴 토큰·횟수 제한·건수만). Hermes 의 `SITE_MCP_URL` 은 반드시 api 내부망 주소여야 한다(웹 주소면 연결이 끊긴다).
- 볼륨: api-volume 500MB(**가득 참 — K2**), Postgres 500MB(약 230MB 사용), hermes-volume 500MB.
- 요금제: Hobby. **SMTP 포트(25·465·587) 차단** → 메일 발송 불가(K2). HTTPS 메일(Resend) 코드는 준비됨.
- 기동 순서(`backend/start.sh`): `alembic upgrade head` → `scripts.ops_init`(관리자 초기화, 멱등) → ingest worker 백그라운드 → uvicorn.
  **migration 이 들어간 배포는 기동 시 운영 DB 에 자동 적용**된다 → Owner 가 Railway Postgres 백업을 먼저 받은 뒤에만 배포.

### 2.2 배포 방법(현재 실제로 쓰는 절차)

1. 세션 브랜치 `claude/affectionate-thompson-s8tf4x` 에 커밋·Push
2. 같은 커밋을 `wip/mvp-stage1-4` 로 fast-forward Push(**force push 금지**) — Railway 가 보는 브랜치
3. Railway 자동 배포가 걸리지 않는 경우가 많아, Railway GraphQL `serviceInstanceDeployV2`(api·web·hermes, 같은 commitSha)로 수동 배포 → 세 서비스 `SUCCESS` 와 커밋 해시 확인
4. 확인: 운영 읽기 전용 조회 `revision`(DB revision) + 웹 HTTP 200
- 배포 전 필수: 백엔드 전체 시험 + `tsc --noEmit` + `next build`, 추가된 줄의 민감정보 검사(실명·실거래처·비밀·내부 경로·배포 ID).
- **배포할 때마다 api·hermes 가 재시작**된다. 처리 중이던 Hermes 지시는 작업 큐가 한 번 재시도한다.

### 2.3 운영 상태를 보는 방법(운영 DB 직접 접속 금지)

`GET /api/ops/readonly/{name}` — 읽기 전용 트랜잭션 + SELECT 전용 역할, **건수·분류만** 돌려준다(헤더 `X-Ops-Token`, 운영 변수 `OPS_READONLY_TOKEN`). 웹(`/api/*` 프록시)에서도 토큰으로 조회할 수 있다(Owner 12-11 결정, 개발 세션의 운영 점검 통로). 관리자 로그인으로는 `/api/admin/ops-readonly/{name}`.
웹 주소로 조회하려면 관리자로 로그인한 뒤 `GET /api/admin/ops-readonly/{name}`(같은 고정 조회, 쿠키 인증)을 쓴다. 두 경로는 분당 30회 한도를 공유하고 잘못된 토큰 시도도 센다.

| 조회 이름 | 용도 |
|---|---|
| `revision` | 운영 DB migration revision |
| `table-counts`, `sr-inventory`, `sr-breakdown` | 테이블·서비스리포트 원본/후보/정본 건수 |
| `manual-import` | 매뉴얼 수입 상태·실패 사유(경로 가림) |
| `comparison-read` | 비교검사 Hermes 판독·승인 건수 |
| `storage-usage` | 저장 공간 폴더별 사용량 |
| `mail-status` | 메일 설정 여부(호스트·포트만)·최근 발송 결과 |
| `hermes-health`, `hermes-activity` | Hermes 연결·지시/판독 작업 결과 |
| `backup-status`, `raw-age`, `search-suggestion-stored`, `sr-anchor-survey` | 백업·보존 기한 등 |

운영 로그는 Railway `deploymentLogs`(현재 배포 것만 남음).

### 2.4 주요 운영 변수(이름만 — 값은 Railway 에만)

| 묶음 | 변수 |
|---|---|
| 기본 | `DATABASE_URL`(Postgres 참조), `SECRET_KEY`, `STORAGE_DIR`, `COOKIE_SECURE`, `OPS_READONLY_TOKEN` |
| 직원 AI(Gemini) | `CHAT_AGENT_MODE`, `CHAT_AI_ALL_STAFF`, `TEST_AI_GEMINI_API_KEY`·모델, `GEMINI_WEB_SEARCH_ENABLED`, `CHAT_AGENT_MAX_ROUNDS=0`(무제한) 등 |
| 권한 | `ALL_STAFF_ALL_CUSTOMERS=true`(전 직원 전체 거래처, 12-07 결정) |
| Hermes | `HERMES_ENABLED`, `HERMES_BASE_URL`, `HERMES_API_KEY`, `HERMES_MCP_TOKEN`, `HERMES_AGENT_EMAIL`, `HERMES_OWNER_EMAIL`, `HERMES_VERIFY_ENABLED`, `HERMES_STAFF_DELEGATION_ENABLED`, `HERMES_CHAT_REVIEW_ENABLED`, `HERMES_OWNER_ACTIONS_ENABLED`(기본 true), `HERMES_READ_ENABLED`(기본 **false**, K3), `HERMES_AUTO_READ`, `HERMES_VISION_ENABLED`, `HERMES_AUTONOMOUS_WRITES_ENABLED`(꺼짐) |
| 메일 | `REPORT_EMAIL_ENABLED`, `MAIL_PROVIDER`(smtp·resend), `SMTP_*`, `RESEND_API_KEY` |
| 스케줄러 | `PERSONAL_AGENT_SCHEDULER_ENABLED`(08:00 브리핑, 직원별 기본 OFF) |

전체 목록: `backend/app/config.py`.

---

## 3. 코드 구조

```
backend/                      FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL 18
  app/main.py                 라우터 등록, 수명주기(작업 큐 루프·백업 예약)
  app/api/*.py                HTTP 엔드포인트(아래 표)
  app/models.py               ORM(약 90개 테이블)
  app/ingest/                 worker.py(문서 처리 큐), ocr.py(tesseract/poppler), office.py(hwp·docx), storage.py
  app/candidates.py           후보 생성·정정(revise=새 버전)·검증·승인·반려·폐기
  app/validation/rules.py     검증 규칙(HAL-01 원문에 없는 값, SRC-01 출처, ENT 거래처·장비 식별, DUP 중복 …)
  app/integration.py          Excel/PDF 표·매뉴얼·비교검사 수입, 열 매핑
  app/harness/                직원 AI 도구(tools.py LIVE_REGISTRY, work_tools, 일정, 웹검색 보호 등)
  app/direct_agent.py         직원 AI 채팅 실행 루프(Gemini, 도구 호출, RepeatGuard)
  app/jobs.py                 작업 큐(WorkJob): 임대(lease)·재시도·격리(QUARANTINED)
  app/hermes_*.py             Hermes 연결(bridge), 읽기 도구(tools), 정정(changes, 꺼짐), Owner 지시 실행(owner_actions), 업로드 판독(reader, 보류)
  app/comparison*.py          비교검사(타 기관 vs 원내) 구조화·Hermes 판독
  app/sr_pdf.py               서비스리포트 PDF(SERVICE ASSIGNMENT 양식)
  app/mailer.py               메일(SMTP 또는 Resend HTTPS)
  app/backup.py               매일 논리 덤프·해시, 분리 복원 시험
  alembic/versions/           0001 ~ 0020 (증분만)
  tests/                      pytest(격리 PG18 합성 DB, 500건+), 외부 AI·메일은 모의
frontend/                     Next.js 15 App Router · TypeScript
  app/<화면>/page.tsx         화면(아래 표)
  components/                 Shell(메뉴), ui, Pickers(서버 검색형 거래처·장비 선택), SignaturePad, ReportPdfMail, Activity …
  next.config.mjs             /api 프록시, proxyTimeout
deploy/                       hermes(이미지·설정 템플릿), backup, review, local
e2e/                          Playwright 시나리오(rec09_pages.cjs 가 현재 기준 화면 E2E)
graphify-out/                 코드 지도(로컬 AST, `GRAPHIFY_BACKEND=none graphify update .`)
```

### 3.1 화면 ↔ API

| 화면(경로) | 대상 | 주요 API 모듈 |
|---|---|---|
| AI 업무 채팅 `/chat` | 전 직원 | `sessions`, `attachments` |
| 개인 비서 `/personal-agent` | 직원 | `personal` |
| 캘린더 `/dashboard`(미정 일정 끌어놓기) | 전 직원 | `team`, `schedule_opt` |
| 업무 현황 `/practical-team` | 팀장 | `practical`, `practice` |
| 업무 활동·KPI `/activities` | 직원/팀장/관리자 | `practice` |
| 거래처·장비 이력 `/records` | 전 직원 | `records` |
| 서비스리포트·QC `/reports`, `/reports/[id]` | 전 직원(편집은 관리자·팀장) | `records`, `report_edit`, `report_pdf` |
| 직원 등록 업무 자료 `/direct-records` | 직원 | `direct_records` |
| 장비 비교검사 `/comparisons` | 직원(승인분)/관리자 | `comparisons` |
| 사내 지식(대화 저장) `/knowledge` | 전 직원 | `knowledge` |
| 정보 정정 요청 `/changes` · 장애 분석 `/analytics` | 직원/관리자 | `master_changes`, `cbr` |
| 데이터 통합 관리 `/integration` | 관리자 | `imports`, `integration`, `candidates` |
| 검수 `/review` | 관리자 | `candidates` |
| 운영 자료 적재 `/ops-load` · 자산 대장 대조 `/asset-reconcile` | 관리자 | `ops`, `asset_reconcile` |
| 중앙 AI `/hermes` | **Owner 전용** | `hermes` |
| SR 전산화본·진단·OCR 재분석 `/sr-transcript` `/sr-diagnostics` `/sr-reprocess` | 관리자 | `sr_*` |
| 품질 평가 `/quality` · 운영 모니터링 `/monitor` · 직원 계정 `/users` | 관리자 | `quality`, `monitor`, `users` |

---

## 4. 작동 원리(핵심 흐름)

### 4.1 업로드 → 사내 DB
```
업로드(/api/imports, 여러 파일·zip 가능, 50MB/파일, zip 300MB)
 → 형식·내용 검사, SHA-256 중복 차단, 원본 보존(storage/originals) → Document QUEUED
 → ingest worker: 쪽마다 PDF 글자층 또는 OCR(tesseract) → 쪽 열람 이미지(derived)
 → 유형별 후보 생성(SR 은 쪽 단위 분할) → 검증 규칙 → VERIFIED / NEEDS_INPUT / FAILED
 → 관리자 검수 화면에서 정정(새 버전)·승인 → 정본(ServiceReport·QcResult·CalEvent·KnowledgeDocument …)
 → 승인 시 장애 사례(CBR)·공용 기억 갱신, 감사 기록
```
- Excel/표: 열 매핑(동의어 자동 제안 → 관리자 확정) 후 행 단위 후보.
- 매뉴얼(PDF·hwp·docx): 제목·모델·버전 추출, 승인 후 검색 조각(knowledge_chunks). "검수 통과 매뉴얼 일괄 승인" 버튼.
- 비교검사(xlsx): Hermes 가 양식을 읽어 JSON 변환 → 서버가 차이·참고치 재계산 → 승인 대기 → 관리자 승인. 환자 이름 줄은 가려서 보냄, 저장 안 함.
- 직원 직접 등록(채팅에서 만든 업무 기록): 기본 검증 후 즉시 정본(`RecordRegistration`), 독립 검수는 별도(PENDING_AI).

### 4.2 직원 AI 채팅(Gemini 직접 에이전트)
```
직원 메시지 → AGENT_RUN 작업 → direct_agent 루프:
  Gemini(function calling) ↔ 서버 도구(LIVE_REGISTRY: 거래처·장비·SR·QC·CBR·매뉴얼·비교검사·일정·업무 기록·웹검색 …)
  → 도구는 권한·범위 검사 후 결과 반환(근거 ID 포함) → 최종 답변 + 근거 칩
```
- 기억: 직원별 대화 이력·개인 기억·승인된 공용 기억(MemoryVersion)을 맥락으로 주입. 회전 상한 없음(`CHAT_AGENT_MAX_ROUNDS=0`).
- 웹검색: Gemini 그라운딩. 웹 근거 답변만 Hermes 가 비동기 이중 검수(HERMES_VERIFY). 웹 자료를 사내 지식으로 저장하려면 직원 승인 + Hermes 검수.
- 쓰기 도구(일정 등록, 업무 기록 등)는 "제안 → 직원 확정 → 서버 재검증" 순서.

### 4.3 Hermes(Owner 전용 중앙 AI)
```
Owner 화면 대화 → POST /api/admin/hermes/instruct → HERMES_INSTRUCT 작업(서버 보관, 재시작에도 처리)
 → Hermes(/v1/chat/completions) 가 MCP 도구로 조회·실행:
     읽기: get_system_status, list_failed_*, load_tool_group/call_read_tool(검수·CBR·일일 보고 등)
     실행: owner_action — Owner 지시 처리 중(HERMES_INSTRUCT RUNNING 15분)일 때만:
           검수 통과 일괄 승인·지정 승인/반려·실패 재시도·실패/격리 보존형 정리·제안 결정·비교검사 처리
     제안: propose_task(승인 대기, 실행 안 함)
 → 화면: 왼쪽 대화, 오른쪽 처리 목록·제안, 아래 서버 처리 흐름 원형 그래프, 실패·격리 정리 표
```
- Hermes 가 **스스로** 바꾸는 도구는 없다(자율 정정 `call_change_tool` 은 꺼짐). 실행 주체는 Owner 계정, 감사 `hermes.owner_action`.
- 스키마 변경·영구 삭제·계정/권한/과금/배포 도구는 없다.
- 비상 중지(kill switch)가 모든 지시·도구보다 우선.

### 4.4 서비스리포트 PDF·서명·메일
- PDF: SERVICE ASSIGNMENT 양식 A4 1장(서비스 구분 4칸 + 미정 빈칸 3칸, 장비·병원 정보, 고장내역, 수리내역/점검확인, 부품, 청구금액, 의뢰/완료일, 엔지니어확인, 고객확인). 서비스 구분 체크는 기록 문장 낱말로 **추정**(정본에 구분 칸 없음).
- 휴대폰 메일 흐름: 1단계 고객 터치 서명(SignaturePad) → 서명본 PDF 서버 보관(`storage/signed_reports`, 공간 부족 시 507) → 2단계 메일 주소 → 발송. 서명 미리보기는 파일 내려받기.
- 메일: SMTP 또는 Resend. **현재 발송 불가(K2)**.

### 4.5 작업 큐(WorkJob)와 복구
- 종류: `AGENT_RUN`, `PERSONAL_BRIEFING`, `AI_REVIEW`, `HERMES_VERIFY`, `HERMES_DELEGATE`, `HERMES_INSTRUCT`, `HERMES_COMPARISON`, `HERMES_READ`, `SR_REPROCESS`, `OUTBOX_SWEEP`.
- 임대(lease) 기반 claim, 제한 재시도, 한도 초과 시 `QUARANTINED`(관리자 확인 대상). 재시작 시 진행 중 작업은 `SYS-INTERRUPTED` 처리 후 재시도.
- 문서 처리는 별도 큐(Document status, 쪽 체크포인트로 이어서 처리).

### 4.6 백업·보존
- 매일 논리 덤프·해시(최근 2개, api-volume `_backups`), 주 1회 분리 복원 시험, 참조 검증. Railway 볼륨 백업은 요금제 제약.
- Raw 자료 3개월은 **미리보기만**(실제 삭제 없음).

---

## 5. 기획 대비 구현 현황(요약)

판정 근거·세부: `docs/qa/PLAN_AUDIT_2026-12-09.md`

| 단계(기획 12-03) | 판정 | 남은 것 |
|---|---|---|
| P1 안정화 | 완료 | — |
| P2 Hermes 완성 | 대부분 | Gemini 업무 지침 버전 관리, Hermes 재시작 복구 운영 시험 |
| P3 업무 데이터 | 부분 | Gemini 비전(손글씨) 판독, 콜 접수→배정→처리→해결 흐름·KPI, 구조화 기억·평가 저장소, 실자료 수량 대사(K1·K2) |
| P4 직원 환경 | 대부분 | 지도·거리(거래처 좌표 없음), 경영진 보고 |
| P5 음성·Slack | 2027 | — |

기획과 다르게 간 점(Owner 지시 우선)
1. Hermes 권한: 기획은 "자율 변경 후 보고" → 현재 **"Owner 가 요청한 일만 실행"**(12-09).
2. 판독 주체: 기획은 "Gemini 판독, Hermes 검수" → 12-09 지시로 Hermes 판독기 구현, **보류(K3)**. 재개 전 어느 쪽으로 갈지 결정 필요.
3. 비교검사 Hermes 판독·관리자 승인(12-08 신규).

운영 인수: 대부분 기능이 **Owner 실사이트 확인(OWNER_ACCEPTED) 전**이다.

---

## 6. 미해결·보류(재개 순서)

| 책갈피 | 내용 | 재개 조건·순서 |
|---|---|---|
| **K1** | 비교검사 2건(검체 81·결과 888) 승인 대기, 병원 미지정 | 다른 직원 검수 후 Owner: 병원 지정 → 경고 검체 대조 → 전체 승인 |
| **K2** | ① api-volume 가득 참 — 매뉴얼 PDF 10건 실패, **새 업로드 원본 저장 실패**, 서명본 보관 실패 ② **메일 발송 불가**(Hobby SMTP 포트 차단) | ① 볼륨 확장 → 실패 10건 재시도 → 일괄 승인(대안: 열람 이미지 압축) ② Railway Pro(메일플러그 SMTP 그대로) 또는 Resend 도메인 인증·`MAIL_PROVIDER=resend`·`RESEND_API_KEY` |
| **K3** | Hermes 업로드 판독(손글씨·이미지), 기본 꺼짐 | 판독 주체 결정 → `HERMES_READ_ENABLED=true` → Hermes 대화 "보완 필요 자료 판독" → 원본 대조 후 "판독값 확인, 승인" |

그 밖에 남은 일
- 서비스리포트 "보완 필요" 41건(35쪽 PDF + 사진 6장) — 검수 또는 K3 후 판독.
- 서비스 구분 정확 표시: 작성 화면에 구분 선택 칸 필요(**DB 칸 추가 = migration, Owner 결정**). 아랫줄 3칸 항목명 미정.
- PDF 의 전화번호·상세 주소·의뢰일·부품·청구금액은 저장 칸이 없어 빈칸.
- 직원별 08:00 브리핑 켜기·실생성 확인, 레거시 코드 정리(AF-15) 결정, 콜·KPI·경영진 보고, 구조화 기억(RQ-01)·평가 저장소(RQ-03).
- 알려진 간헐 시험: `test_sr_dup_repro::r6b`(타이밍, 단독 통과).

---

## 7. 개발·시험 방법

로컬(클라우드 세션) 격리 환경: Docker PG18 합성 DB(운영 DB 접속 없음).
```bash
# DB·worker 기동 후
cd backend && .venv/bin/alembic upgrade head && .venv/bin/python -m scripts.seed --reset
.venv/bin/python -m pytest tests -q            # 전체(약 5분, 500건+). ingest worker 가 떠 있어야 함
cd ../frontend && npx tsc --noEmit && npx next build
node e2e/rec09_pages.cjs http://127.0.0.1:3000 # 화면 E2E(관리자·직원 화면 + 권한)
```
- 시험의 외부 AI(Gemini·Hermes)·메일·Resend 는 모두 **모의**다. "모의 통과"를 실제 동작으로 보고하지 않는다.
- 코드 변경 후 worker 를 새 코드로 재기동하지 않으면 새 형식(예: hwp·docx) 시험이 실패한다.
- 시드가 바꾸는 `backend/fixtures`·`frontend/tsconfig.tsbuildinfo` 는 커밋 전에 되돌린다.

---

## 8. 지켜야 할 규칙(요약)

- 실제 회사 자료·실명·거래처명·비밀·운영 주소/배포 ID 를 저장소·커밋·로그에 넣지 않는다. Push 전 추가 줄 검사.
- migration 은 증분만, 배포 전 Owner 의 Railway Postgres 백업 확인.
- force push·이력 삭제·운영 DB 직접 쓰기·유료 API/요금제/자격 증명 변경 금지(Owner 결정 사항).
- 커밋 메시지에 모델 ID 를 넣지 않는다.
- 보고는 한국어, "된 것 / 검증한 것 / 남은 문제", 모의·제한 모드·실제 모델 결과를 구분한다.
