# Owner 시연 보고 — 현재 개발 결과물 확인 (2026-11-28)

> 합성 데이터·로컬 환경 기준. 이번 작업에서 유료 API 호출·실제 회사 데이터 외부 전송·공개 배포·DB 초기화(seed --reset)는 하지 않았다(데이터는 추가만).
> 근거 파일: `docs/qa/demo_walkthrough.json`(시연 16단계) · `docs/qa/release_gate.json`(기획서 §15) · `docs/qa/e2e_result.json`(E2E 25) · `docs/qa/kill_recovery.json` · 스크린샷 `docs/screenshots/demo/`

## 1. 현재 개발 상태 (실측)
| 항목 | 상태 |
|---|---|
| 기준 문서 | 기획서 v2.3 개발 정본 `docs/spec/PROJECT_SPEC_v2.3.md`(초안, Owner 확인 대기) · v2.2 원본 docx 보존 · Owner 원문 A0~A9 `docs/handoff/03` |
| 저장소·브랜치 | `github.com/Foonimon/Labmediline` · `wip/mvp-stage1-4` (미커밋 변경 0, 작업 단위마다 푸시) |
| 개발 환경(이 작업 컨테이너) | Ubuntu 24.04 · Docker 29.9 / Compose v5.7 · Python 3.12 · Node 22 · Tesseract 5.3.4(kor+eng) |
| Owner PC | Windows + WSL2 + Docker Desktop 설치 완료, `start_review.ps1` 로 전체 스택 기동·화면 확인 완료(Owner 스크린샷) |
| PostgreSQL | 16, 연결 정상(`/api/health` db ok), migration **0005(head)**, 테이블 62 |
| 백엔드(FastAPI) | 실행 중, 업무 큐 job loop 내장, 수입 worker 실행 중, 로그 오류 0 |
| 프론트엔드(Next.js) | 실행 중(http 200) |
| 해결 중인 문제 | 없음(이번 시연 중 발견한 결함 4건은 수정·재검증 완료 — §7) |

## 2. 실행 구조와 Docker·WSL2 를 쓰는 이유
```
[브라우저] ─ http://localhost:3000 ─▶ [web 컨테이너: Next.js 화면]
                                          │  /api/* 를 내부로 전달(같은 출처 쿠키 → 로그인 유지)
                                          ▼
                                   [api 컨테이너: FastAPI + 업무 큐 job loop]
                                          │                       ▲
                                          ▼                       │ 같은 DB·원본 볼륨
                                   [db 컨테이너: PostgreSQL 16] ◀─ [worker 컨테이너: OCR(Tesseract)·추출]
            볼륨: pgdata(DB 데이터) · originals(원본 파일)   ·   PC 폴더 data_import ↔ /data/import
```
- **왜 Docker 인가**: 이 시스템은 PostgreSQL·OCR 엔진(Tesseract 한국어)·PDF 변환기(poppler)·Python·Node 가 함께 맞물려야 한다. Windows 에 각각 설치하면 버전·경로·한글 인코딩 문제가 생기기 쉽다. Docker 는 검증된 구성 그대로를 "상자" 째 실행해 **어느 PC 에서나 같은 결과**를 내고, 실제 서버 이전 시에도 같은 구성을 쓴다.
- **왜 WSL2(가상 머신 플랫폼)인가**: Docker 컨테이너는 리눅스 위에서 돈다. Windows 에서는 WSL2 라는 경량 리눅스 가상환경이 그 바탕이 된다. 그래서 설치 때 "Virtual Machine Platform" 기능이 필요했다.
- **데이터 보존**: 컨테이너를 멈추거나 지워도 DB·원본 파일은 Docker 볼륨에 남는다(`docker compose down -v` 만 삭제 — 사용 금지).
- **모드 2가지**: ① 로컬(`deploy/local/start_local.ps1`, 본인 PC 에서만 접속) ② 임시 공개 검수(`deploy/review/start_review.ps1`, Cloudflare 임시 주소 · HTTPS 전용 쿠키 · 무작위 비밀번호).

## 3. 접속 주소·계정·실행 방법 (Owner PC)
| 항목 | 내용 |
|---|---|
| 접속 주소 | **http://localhost:3000** (로컬 모드) — 외부 검수 시에는 `start_review.ps1` 이 출력하는 `https://….trycloudflare.com` |
| 관리자 | `admin@demo.local` / `Demo!2026` (품질관리) |
| 기술부 | `staff.a@demo.local` / `Demo!2026` (전체 거래처) |
| 학술부 | `staff.b@demo.local` / `Demo!2026` (가람내과의원·다온의원만) |

> 위 비밀번호는 **로컬 모드에서만** 적용된다(`start_local.ps1` 이 기본값으로 복원). 임시 공개 검수 모드에서는 매번 무작위 비밀번호가 출력된다.

**실행**(PowerShell, 저장소 폴더):
```powershell
cd C:\Users\USER\Labmediline
git pull
powershell -ExecutionPolicy Bypass -File deploy\local\start_local.ps1 -Build
```
- 처음·코드 변경 후에는 `-Build`, 그 외에는 생략. 완료 시 브라우저가 자동으로 열린다.

**종료**: `powershell -ExecutionPolicy Bypass -File deploy\local\stop_local.ps1` (데이터 보존)

**PC 재부팅 후**: Docker Desktop 을 실행(설정 → General → "Start Docker Desktop when you sign in" 을 켜 두면 자동) → 컨테이너는 `restart: unless-stopped` 로 자동 재시작 → http://localhost:3000 접속. 자동으로 안 뜨면 `start_local.ps1`(‑Build 없이) 실행.

## 4. 기능별 시연 결과 (`e2e/demo_walkthrough.cjs`, 실제 브라우저, 16/16 PASS)
| # | 기능 | 결과 | 실제 / Mock 구분 | 스크린샷 |
|---|---|---|---|---|
| D01 | 직원 로그인(관리자·기술부·학술부) | PASS | 실제 | 01 |
| D02 | 관리자 대시보드(DB 실시간 집계) | PASS | 실제 | 02 |
| D03 | Excel·PDF 업로드(사용 승인 체크·SHA-256 중복 차단·대사) | PASS | 실제 | 03a·03b |
| D04 | OCR 및 필드 추출 → 원본 비교 검수 | PASS | 실제(Tesseract) | 04 |
| D05 | 중앙 DB 저장 — OCR 이 놓친 QC 값 관리자 정정(원본 확인) → 재검증 → 승인 → 정본 SR-0018 · Excel 통과 행 일괄 승인(단위 오류 행 차단) | PASS | 실제 | 05·05a·05b |
| D06 | 거래처·장비 이력 / 과거 서비스리포트 조회 | PASS | 실제(SQL) | 06a·06b·06c |
| D07 | 검증 실패 기록 및 평가(규칙 점수·관리자 평가 분리) | PASS | 실제(규칙) · **AI 평가 미실행(6단계)** | 07a·07b |
| D08 | 총괄 업무·세션 상태·업무 큐·체크포인트·하네스 버전 | PASS | 실행 상태 실제 · **토큰 사용량 MOCK 추정** | 08a·08b·08c |
| D09 | 개별 채팅 세션·병원/장비 자동 식별·SQL 자동 조회·근거 목록→팝업 | PASS | 식별·조회 실제 · **응답 문장 DEMO(모의)** | 09a·09b·09c |
| D10 | 업무기록 표 정리·직원 수정·검증 요청 | PASS | 실제(규칙 추출기 rules-1.0) · **AI 추출은 5단계** | 10a·10b |
| D11 | 과거 유사 장애 사례 분석(7180 누수: 해결률 80%·재발률 33.3%·유사명 제외·금지 조치 제외) | PASS | 실제(SQL·규칙 엔진) · **자연어 총괄 6단계** | 11 |
| D12 | 세션 저장 및 복원(재로그인 후 대화·검증 번호 유지) | PASS | 실제 | 12 |
| D13 | 검증 요청 관리자 승인 — 채팅 업무 기록: 방문일 누락(EXT-01) → 정정 → 원본 확인 표시 → 승인 → 정본 SR-0020 · 직원 화면 '승인' 반영 | PASS(추가 시연) | 실제 · 원본 확인 허용 규칙은 **ADR-004 제안값** | 13·13b·13c |
| D14 | 접근 권한(타 직원 세션 차단·학술부 거래처 2곳·범위 밖 질의 차단) | PASS | 실제 | 14a·14b |
| D15 | 모바일 채팅·업무 기록(좌측 상단 펼침) | PASS | 실제 | 15a·15b |
| — | 업무 체크포인트·장애 복구(API 실제 kill -9 → 재기동 1.2초 내 완료, 응답 1건) | PASS | 실제 | `kill_recovery.json` · 08b |

## 5. 브라우저 UI 검수 (스크린샷 `docs/screenshots/demo/`)
| 화면 | 상태 | 파일 |
|---|---|---|
| 직원용 AI 채팅 | 구현·확인 | 09a·09b·09c·11·15a |
| 실시간 업무기록 구조화 | 구현·확인 | 10a·10b·15b |
| 거래처·장비 관리 | **조회·이력·타임라인 구현**, 직접 편집 화면은 **미구현**(등록·변경은 Excel 업로드 → 검수·승인 경로) | 06a |
| 데이터 업로드 | 구현·확인 | 03a·03b·05b |
| 서비스리포트 원본 검수 | 구현·확인 | 04·05·05a·13b·13c |
| 관리자 대시보드 | 구현·확인 | 02 |
| AI 품질 평가 | 구현·확인(AI 자동 평가는 미실행 표시) | 07a·07b |
| 총괄 업무 및 세션 상태 관리 | 구현·확인(운영 모니터링) | 08a·08b·08c |

## 6. 요구사항별 구현 현황 (추적표 `docs/handoff/08` 35개 + 5~7단계 6개 = 41개 기준)
| 분류 | 개수 | 항목 |
|---|---|---|
| 구현 및 테스트 완료 | **22** | R-ARCH-02·03, R-DATA-01~04, R-CHAT-01·03·04·05, R-REC-01, R-CBR-01, R-QUAL-01·02, R-UI-01·02, R-CTX-02·03·05·07, R-MON-01, R-HAR-01 |
| 구현 완료, 테스트 미완료 | **8** | R-ARCH-04(구조 원칙, 코드 확인만), R-DATA-05(Supabase 이전 경로), R-CTX-04(세션 개념 구분, 코드 확인만), R-CTX-06(outbox 재처리 단독 시험), R-OPS-01(터널 주소 단계 PC 미확인), R-OPS-02(graphify), R-DEV-01(실제 압축 시점 Hook), R-SPEC-01(v2.3 초안 승인 전) |
| 부분 구현 | **1** | R-QUAL-04(품질 화면 검색 누락·환각 유형 필터 없음) |
| 모의 구현 | **3** | R-ARCH-01(Claude API — Fixture/수동 어댑터), R-CHAT-02(웹 검색 Mock), R-CTX-01(토큰 사용량 MOCK 추정) |
| 미구현 | **7** | R-QUAL-03(동일 모델 에이전트 공통 오류 검증) · 5단계: Claude API 실연동, 실제 웹 검색·원문 열람, AI 업무기록 추출·AI 압축 · 6단계: 총괄 Claude 자동화(비동기), AI 평가 점수 · 7단계: 실시간 음성 |
| 오류로 진행 불가 | **0** | (Docker 실행은 Owner PC 에서 확인되어 해소) |

**산출(근거: 위 분류 개수)**: 전체 41개 중 테스트 완료 22개(53.7%), 어떤 형태로든 구현(테스트 완료·미완료·부분·모의) 34개(82.9%). 1~4단계 범위 35개 기준 테스트 완료 22개(62.9%), 구현 34개(97.1%). 개수 기반 비율이며 기능별 난이도·비중은 반영하지 않는다.

**완료된 개발 단계**: 1~4단계 — 기획서 v2.2 §15 릴리스 차단 테스트 6/6 PASS(합성 데이터). 5~7단계는 승인 전(미착수).

## 7. 이번 시연 중 발견·수정한 결함 (모두 재검증 완료)
| 결함 | 영향 | 조치·검증 |
|---|---|---|
| 관리자가 값 변경 없이 '원본 확인'만 표시하면 서버가 무시(필드·QC 행) | 수기 입력값을 나중에 확인 처리할 수 없어 승인 불가 | 표시만 바꿔도 반영·정정 이력 기록. pytest `test_verify_flag_without_value_change` |
| 정정으로 새 버전이 생긴 뒤 승인해도 직원 채팅의 업무 기록이 '보완 필요'로 남음 | 직원이 승인 여부를 잘못 앎 | 계보(lineage) 기준 동기화. pytest `test_work_record_status_follows_corrected_version`, 시연 기록 상태 '승인' 확인 |
| 같은 DB 의 다른 처리 프로세스가 방금 들어온 업무를 먼저 가져가는 경합 | 간헐 테스트 실패, 불필요한 프로세스 간 이동 | 요청 수신 프로세스 우선 처리 유예 2초(제안값). pytest 47/47 4회 연속 |
| 릴리스 게이트가 관리자 원본 확인 정정값·자기 패턴을 오판 | 게이트 오탐 | 별도 집계·패턴 분리. 게이트 6/6 PASS |

## 8. 미완료 기능·기술적 문제
- 5~7단계 전체(§6 미구현), 품질 화면 유형 필터, 거래처·장비 직접 편집 화면, 대량 Excel 성능(DUP-03·집계 SQL화), 동시 10명 부하 측정.
- 업무기록 규칙 추출기의 한계: 질문 문장을 증상으로 넣음·말투 그대로·"해결했어" 결과 미인식·뒤늦게 말한 거래처로 장비 미연결(Owner 지적) → 규칙 보강 가능(비용 0) 또는 5단계 AI 추출.
- 임시 터널 주소 출력 단계는 Owner PC 에서 아직 확인 보고 없음.

## 9. 후속 개발 순서(제안)
1. Owner 로컬 실행 확인(`start_local.ps1`) → 화면 피드백
2. 업무기록 규칙 추출기 보강(질문 제외·결과 인식·장비 연결) — 비용 0
3. 품질 화면 유형 필터, 거래처·장비 편집 화면(필요 여부 결정 후)
4. 실제 자료 표본 20~50건 투입(승인 후) → 릴리스 게이트 → OCR 정확도 재측정
5. 5단계(Claude API·웹 검색) — API Key·예산 승인 후

## 10. Owner 확인·승인 필요
1. 기획서 v2.3 초안 승인
2. UI 방향(클라이언트 확인)
3. 운영 기준 제안값: 보완 요청 후 상태 고정, **관리자 원본 확인 정정 허용(ADR-004 — 이번 시연에서 실제로 사용됨)**, 사례 분석 파라미터, 점수 배점, 업무 큐·맥락 수치(재시도 3회·lease 60초·타임아웃 300초·처리 유예 2초·모의 한도 12,000·압축 75%)
4. 5단계 착수 조건: API Key·예산, 실제 자료 사용 승인, 웹 검색 공식 도메인 목록, 상시 배포 여부
5. 거래처·장비 직접 편집 화면 필요 여부(현재는 Excel 등록·검수 경로만)
