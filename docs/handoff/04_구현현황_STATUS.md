# 구현 현황 (최신 갱신 2026-12-07, 브랜치 `wip/mvp-stage1-4`)

> 요구사항 단위 추적·PENDING 목록은 `08_REQUIREMENTS_TRACEABILITY.md` 가 기준이다.

> 판정: **PASS** = 실제 실행으로 확인 · **부분** = 일부 경로만 확인 · **BLOCKED** = 환경 제약으로 실행 불가 · **미구현** = 코드 없음.
> 모든 결과는 합성 데이터·로컬 환경 기준이며 운영 품질을 보장하지 않는다. 상세 근거: `docs/qa/QA_REPORT.md`.

> **최신 상태 먼저:** 아래 §0~§11 은 2026-11-27~12-02 이력이다. 현재 상태는 바로 다음 '현재 상태(2026-12-07)'와 문서 끝 '2026-12-03~12-07' 절을 본다.

## 현재 상태 (2026-12-07)
| 항목 | 값 |
|---|---|
| 운영 배포 SHA (`wip/mvp-stage1-4` = Railway api·hermes·web) | `cfc5ab0` — 3개 서비스 배포 상태 success(GitHub 커밋 상태 기준), 웹 HTTP 200 |
| 직전 운영 SHA | `8703a89` (P2 Hermes 읽기 도구) |
| 운영 DB migration revision | `0019` (운영 읽기 전용 조회로 확인, 12-07 배포에는 migration 없음) |
| 로컬 회귀 (격리 PG18 합성 DB) | 백엔드 304 passed, 프런트엔드 tsc·next build 통과 (배포 직전 실행) |
| AI 실행 구분 | 직원 채팅 = 직접 대화형 에이전트(Gemini, 회사 DB 도구·웹검색), 총괄 = Hermes(Claude Pro 구독, MCP 도구). 시험의 모델 응답은 fixture/MockTransport 이며 LIVE 판정 아님 |
| Owner 실사이트 검수 | 12-07 변경분 미검수(OWNER_ACCEPTED 없음) |
| 보류 | P2 추가분·P3 (Owner 12-07 지시) |

12-07 추가 결정 A·B·C(ADR-OWNER-20261207-C): 복구도 단위별 Push·배포 유지 / 웹 검수 Gemini·Hermes 이중 검수(웹 결과 Hermes 전달 허용) / 자동 검수·채팅 검수는 웹검색 답변만(비동기, 내부 DB 답변 자동 검증은 `HERMES_VERIFY_DB_ANSWERS` 기본 false).
12-07 운영 설정(Railway api 변수, 값 비공개 항목 없음): `ALL_STAFF_ALL_CUSTOMERS=true`, `HERMES_STAFF_DELEGATION_ENABLED=true`, `HERMES_CHAT_REVIEW_ENABLED=true`, `HERMES_VERIFY_ENABLED=true`. Hermes 자율 쓰기(`HERMES_AUTONOMOUS_WRITES_ENABLED`)는 OD-09 게이트 전까지 꺼짐.
### 2026-12-09 REC-08·09 완료
REC-08(공동 수행자 화면·QC/Cal 정본 개정 표시)·REC-09(화면 E2E 21/21·불안정 시험·graphify·문서) LOCAL_PASS, 백엔드 441 passed·tsc·next build. 매뉴얼 1단계(다른 세션 `3572d84`)는 12-08 병합·배포(`be8947f`). 매뉴얼 2단계(HWP·docx)는 다른 세션 진행 중 — 받을 때 최신 `wip/mvp-stage1-4` 위에서 병합, MANUAL 형식은 현재 pdf 만.

### 책갈피 (Owner 지정, 나중에 이어서 볼 항목)
- **K4 — Gemini 무료 전환용 키 등록 (Owner 2026-12-15 보류)**: 하루 10달러 상한(`gemini_budget.py`)에 닿으면 무료 키로 전환해야 하는데 `GEMINI_FREE_API_KEY` 미설정 → 지금은 상한 도달 시 그날 0시까지 직원 AI 채팅 차단(유료 계속 과금 안 함). 재개 시: ① 결제 미연결 별도 구글 프로젝트에서 무료 등급 API 키 발급 → Railway api 변수 `GEMINI_FREE_API_KEY` ② 무료 모델 확정 — Owner 말씀은 '3.5 Flash' 이나 공식 요금표(2026-12-15 원문 확인)에 'Gemini 3.5 Flash' 없음, 무료 등급 있는 것은 3.5 Flash-Lite(지금 채팅 모델)·3.8 Flash 등 → 기본값 `gemini-3.5-flash-lite`, 바꾸려면 `GEMINI_FREE_MODELS` ③ 무료 등급 조건(분당·하루 한도, 구글 제품 개선 사용 약관 — §19-D17) 확인. 확인: 운영 읽기 전용 조회 `gemini-budget`(free_key_set)·모니터 화면 '모델·API'.
- **K3 — 해제(Owner 2026-12-14, 볼륨 5GB)**: `HERMES_READ_ENABLED` 기본 true. 채팅 첨부가 판독(OCR_DONE)되면 즉시 Hermes 자료 판독 작업(`🤖 자료 판독 · DOC-xxxx`) 접수 → Hermes 가 쪽을 직접 보고(view_page) 유형 판단 → `retype_document`(서비스리포트·QC/Cal·상담·매뉴얼) / `comparison_store`(비교검사, Hermes 검증 후 바로 확정 — Owner 결정) / `save_knowledge`(사내 공용 지식, 출처 DOC 표기) / 불확실하면 show_to_owner. 놓친 자료는 자동 점검이 다시 잡음(`pending_docs`). 끄기: `HERMES_READ_ENABLED=false`. (이전: 2026-12-09 보류)
- **SR Owner 강제 승인·전 직원 리포트 수정(Owner 2026-12-11)**: 검토 화면 `Owner 강제 승인`/`이 원본 SR 전체 강제 승인`(POST `/api/admin/sr/force-approve`, Owner 전용). 보완 필요(MAJOR) 소견은 넘기되 거래처·방문일 필수(DB NOT NULL, 거래처 자동 생성 금지), 치명(CRITICAL) 소견은 넘기지 않음. 불확실 표시([추정])는 값에 보존, 감사 `candidate.owner_force_approve`(넘긴 소견 코드 기록). 리포트 수정은 모든 활성 직원(이전: 관리자·팀장) + 거래처·장비 연결 변경 가능. 전산화본 추가 항목(작업구분·고객서명 등) 정정 시 '알 수 없는 필드' 오류 수정. 시험 `tests/test_sr_force_approve.py`, `test_owner_20261208` 기대값 1줄 변경(직원 editable False→True, Owner 결정).
- **강제 승인 거래처 추정·SR 분리·대리점 거래처(Owner 2026-12-11)**: 강제 승인 거래처 추정 = 검토자 입력값 우선 → 등록명/별칭 → 부르는 이름(…_시약 등) → 동명 여러 곳은 장비 모델 **완전 일치**(표기 차이만 무시, 'bs360'처럼 BS-360S/E 부분 일치로는 연결 안 함 — Owner 지시) 또는 장비 있는 등록 1곳. 운영 조회 `sr-force-approve`(리포트 번호·쪽·결정 방식). 검토 화면 거래처 검색·여러 곳 버튼·없으면 '새 거래처 등록'(정정 요청 CREATE). 대리점(`DEALER_NAMES`, 기본 에이엔바이오·지티바이오)은 '대리점명(병원명)' 형식만 등록 허용, 병원명 별칭 자동 추가. Hermes `report_split` 읽기 묶음(find_merged_reports·read_report_source) + owner_action `split_report`(첫 건=기존 정본 개정, 나머지=새 정본, 분리 전 값 감사 보존, 재분리 차단). 시험 `tests/test_sr_split_dealer.py`.
- **채팅 바로 저장 + Hermes 자율 점검(Owner 2026-12-14)**: Gemini 채팅 도구 `save_work_record`(업무 기록 제출→검증 통과 시 사내 DB 정식 리포트)·`register_record`(첨부 후보 등록) — 카드 버튼과 같은 서버 경로. 거래처·장비 정정은 화면·AI 모두 바로 반영(장비 교체 짝만 두 요청 함께 승인). Hermes 자동 점검: 작업 루프가 30초마다 `maybe_auto` 확인 → 대기 후보·직접 등록이 바뀌었고 30분(`HERMES_AUTO_INTERVAL_MINUTES`) 지났으면 Owner 계정 지시 작업(`🤖 자동 점검`)을 접수 → Hermes 가 승인·정정·강제 승인·사후 검증·분리, 애매하면 show_to_owner 로 사진 질문. 끄기: `HERMES_AUTONOMOUS_ENABLED=false` 또는 Hermes 비상 중지. 비교검사(K1)·계정·권한·삭제는 하지 않음. 시험 `tests/test_hermes_autonomy.py`.
- **비교검사 상관성 그래프(Owner 2026-12-14)**: Gemini `search_comparisons(chart=true)` → 서버가 항목별 X=기준·Y=비교 장비 산점·최소제곱 회귀 y=ax+b·R² 계산(`comparison.correlation_charts`) → 채팅 말풍선이 SVG 로 그림(`components/ComparisonChart.tsx`, 장비업체 'Reagent analysis performance' 형식). 확정(ACTIVE) 비교검사만, 거래처 권한 범위 내.
- **직원 질문·협조 요청(Owner 2026-12-14)**: practical_tasks kind=QUESTION(migration 없음) — 묻는 사람=created_by, 답할 직원=assignee, 답=result. Hermes owner_action `ask_staff`·`questions_asked`, Gemini 도구 `get_my_questions`·`answer_question`·`ask_colleague`, API `/api/questions`(mine·asked·ask·answer). 개인 에이전트는 대화 첫 답변에서 받은 질문·오늘 일정·미완료 업무를 먼저 챙김. 채팅·에이전트 화면 상단 '답해야 할 질문' 카드. **대화 원문은 공유하지 않고 답만 사내 DB**. 답이 오면 Hermes 자동 점검 지문이 바뀌어 다음 점검에서 처리(예: DOC-0045 병원 연결·확정). 시험 `tests/test_staff_questions.py`.
- **아침 브리핑 자동 + 에이전트 빨간 점(Owner 2026-12-14)**: `PERSONAL_AGENT_SCHEDULER_ENABLED` 기본 true, `PERSONAL_BRIEFING_ALL_STAFF` true(회사 정책: 모든 활성 직원, 개인 설정은 시각만), `PERSONAL_BRIEFING_WEEKDAYS_ONLY` true(토·일 제외), 기본 08:00 KST. `/api/me/badges`(답할 질문·읽지 않은 브리핑 7일·미처리 업무) → 사이드바 '에이전트'(합계)·'AI 업무 채팅'(질문) 빨간 숫자, 에이전트 화면 상단 '확인할 것' 요약. 시험 `tests/test_briefing_badges.py`(기존 개인 선택 모드 시험 2건은 정책 끔으로 고정).
- **사내 DB 지식 그래프(Owner 2026-12-15)**: migration 없음 — `app/kgraph.py` 가 요청 때 계산(120초 캐시). 노드 병원(c:)·장비 모델(m:, 표준명 대문자 정확 일치 — BS-360S≠BS-360E)·증상 분류(s:, CBR 사전)·증상 핵심어(k:, 리포트 2건 이상에 나온 낱말)·서비스리포트(r:). 유사 리포트 = 그 증상·핵심어·모델에 직접 닿은 리포트 먼저, 다음 공유 증상 수(+같은 모델 0.5) 순, 결정론 계산. API `/api/graph`·`/neighbors?node=`·`/find?q=`(보는 사람 거래처 범위), 화면 `/graph`(캔버스 힘-배치, 종류 필터·검색·선택 시 연결 강조·오른쪽 유사 리포트), Gemini 도구 `find_related`, Hermes 는 site_api 로 `/api/graph/find`. 시험 `tests/test_kgraph.py`.
- **기획서 v2.4 최종 구현(2026-12-15)** — 정본 `docs/spec/PROJECT_SPEC_v2.4.md` 부록 A 상태표 참조. migration 없음(DB 0020 유지).
  - Hermes 서비스리포트 사후 검수(`post_review.py`, 시험 `test_post_review.py`) · Gemini 하루 10달러 상한·무료 키 전환·웹 검색 기본 켜짐(`gemini_budget.py`, `test_gemini_budget.py`)
  - 직원 채팅 요약 압축·표시(`harness/compaction.py`, `test_compaction.py`) · 업무 현황 팀 주간 일정(`/api/team/week`, `test_team_week.py`)
  - 의미 기반 사례 검색(`semantic.py`, `test_semantic_search.py`) · 엔지니어 배정 추천(`assignment.py`, `test_assignment.py`) · 선제 안내(`harness/proactive.py`, `test_proactive_guide.py`)
  - site_api 경로 우회 보완(§19-D3) · 지식 그래프 두 손가락 확대·끌기 이동
  - Owner 몫: 무료 전환용 `GEMINI_FREE_API_KEY`(무료 등급 별도 프로젝트 키) 등록, 단가 확인(`GEMINI_PRICES_JSON`), 배정 담당 관리자 지정(`ASSIGNMENT_MANAGER_EMAILS`), 거래처 위치 입력, §19 결정 항목
- **v2.4 후속(2026-12-15 2차)**: 공식 요금표 단가 반영(3.5 Flash-Lite 입력 0.30·출력 2.50달러/백만 토큰, 2.5 Flash-Lite 0.10/0.40, 3.6·3.8 Flash 0.75/3.75 → 2027-01-01 부터 2배, 임베딩 0.15, 웹 검색은 하루 1,500건 무료 뒤 1,000건당 35달러) · 404 모델 이름 없음이면 다음 모델 · 실제 웹 검색 경로도 내부 승인 QC 단위와 다르면 CONFLICT 표시 · 같은 모델 장비 쓰는 가까운 거래처(v2.3 R-MAP-01 유지분, `/api/customers/{id}/nearby-same-model`, Gemini 도구 `nearby_same_model_customers`, 거래처 화면 버튼) · 불안정 시험 2건(무작위 날짜·순서 의존) 수정 · ERD/API 재생성.
- **Owner §19 결정 반영(2026-12-15 3차, ADR-OWNER-20261215-D)**: 배정 추천 받는 사람 = 운영 변수 `ASSIGNMENT_MANAGERS`(이름 지원, 실명 저장소 미기록) · Hermes 사이트 전권(안전장치: 자기 제어·사장님 비밀번호, 직원 계정·역할과 삭제는 Owner 지시 중에만) · Hermes 변경 목록·되돌리기(`hermes_audit.py`, Hermes 화면) · QC/Cal 등록 즉시 확정 통계 · 웹 검색 하루 1,500 · 대화 길이 80만 자 · 아침 브리핑에 '오늘 먼저 챙길 것'. 시험 `test_hermes_d3_d4.py` 등. D10 저장소 비공개는 Owner 보류.
- **통합 지시서 PHASE 1 — 핵심 신뢰성 복구(2026-12-16, Owner 예약 지시 03:00 KST)**: migration 없음(DB 0020 유지). 08 추적표 `FX-P1-*` 행.
  - §2 공용 지식·웹 결과 저장 = 제안(내용·해시·30분 만료) → 버튼/엄격한 짧은 승인만 저장(의문·보류 문장은 승인 아님), 다른 저장 도구로 웹 내용 우회 차단 — `memory_tools.py`, `POST /api/sessions/{sid}/save-proposals/{pid}`, `test_save_consent.py`
  - §3 Gemini 비용 = 호출 전 예상 최대 비용 원자적 예약(조직·KST 날짜 advisory lock) → 실제 사용량 정산 / 실패 해제 / 사용량 불명 시 예상액 정산 / 15분 지난 예약 만료 — `gemini_budget.py`, `test_budget_reservation.py`(동시 12건)
  - §4·§5·§9.5 사후 검수 = 근거 메시지만 읽기, 판정 시 리포트 개정 일치 필수(STALE 거절), 직원 수정 시 재검수, 24시간 넘은 미검수는 일일 보고 critical — `post_review.py`, `test_post_review.py`
  - §6 직접 대화 답변 사실 대조(`harness/fact_check.py`) — 답은 고치지 않고 기록 번호·건수·완료 주장만 도구 결과와 대조, 조회 안 한 번호는 모델에 한 번 되돌림, 남으면 FAIL 배지. 출처 유형(회사 DB·제조사·직원 경험·웹·실행 결과·AI 추론·일반) 기록
  - §7 next 15.1.12 → 15.5.29, postcss 8.5.34 override → `npm audit` 0건, tsc·next build 통과
  - §8.1·8.2 압축 요약에 원문 범위·거래처·공용 지식 상태·리포트 개정·웹 여부 연결, 권한·지식·개정·제공자 변경 시 재구성 / 세션에 전달된 공용 기억을 최신 정본과 연결(`harness/freshness.py`, `test_compaction.py`)
  - §8.3 모델 비교 키 통일 `names.model_key`(BS-360S = BS360S ≠ BS-360E — 의미 검색·지식 그래프·배정), 임베딩 캐시 v2(모델·차원·해시·개정), 밀린 색인은 작업 큐 `SEMANTIC_REFRESH`, EMBEDDING/LEXICAL/HYBRID, 병원+모델+증상 복합 검색
  - §9.2 웹 이중 검수 단계 구분(Gemini 최초 / web_check 서버 기록 / Hermes 자체 검색 보고 / 확인 출처) — 독립 재검색 기록 없으면 OK 불가(판단 보류)
  - §9.3 배정 추천: 엔지니어·다른 직무 구분(`ASSIGN_ENGINEER_KEYWORDS`), 같은 시간대 일정·휴가 충돌, 방문 시각 직전 출발지·직후 방문지, 좌표 미확인 명시, 일정·위치 변경 시 다시 추천(이전 미답 추천은 대체 표시)
  - §9.4 점검 결과(변경 없음): 캘린더 `/api/team/events`·AI `get_schedule` 은 거래처 범위 안 일정 상세를 모든 직원에게 보임(기존 공유 캘린더). 12-15 '팀원은 외근·휴가만' 은 업무 현황 화면 결정 → 캘린더 적용 여부 **Owner 확인 필요**(임의 축소 안 함)
- **통합 지시서 PHASE 2 — Hermes 학습·자율 개선(2026-12-16, §10~§16)**: migration 없음 — 기존 표 재사용(`hermes_learning.py`). 학습 = 모델 재학습이 아니라 검증된 지식·스킬·평가 사례를 쌓고 고침.
  - §16 답변 피드백: 채팅 AI 답변 아래 '👍 정확함 / 문제 알리기(잘못됨·부족함·다른 장비·지난 정보·실행 안 됨·원본과 다름)' — 본인 대화만, `validation_cases`+`failure_items`(FB-*). Hermes `learning` 묶음 `answer_feedback`(그 답·바로 앞 질문·도구 상태, 웹 근거 본문 제외) → owner_action `classify_feedback`(원인 10종·조치 6종, 교정 답이 확실하면 `regression_cases` 회귀 평가 사례) → `regression_result`(Hermes 재평가 기록 — 자동 재현 하네스 아님) · `feedback_repeats`(반복 원인)
  - §14 도구 공백 신호 `tool_gap_signals`(도구별 성공·빈 결과·오류, 반복 조회, 반복 호출, 사실 대조 실패, 피드백 반복) → `propose_task`(action_type NEW_TOOL + 구조화 제안 14항목, 단계 발견→분석→제안→협의→승인/반려→개발→시험→배포→효과 검증). Hermes 는 발견~협의·효과 검증, 승인·개발·배포 단계는 Owner(Hermes 화면 '학습·개선'). 승인 후 '개발 명세 복사'(Claude Code 세션에 붙여 넣기 — **자동 전달 연결 없음**)
  - §15 업무 스킬 `HERMES_SKILL`: 실제 도구 이름 검증(텍스트만 스킬 불가)·개선 이유·연결 오류 사례 → `skill_evaluate`(연결 사례 전부 + 기존 동작) → Owner '승인·활성' → 이전 버전 복구(새 버전으로 기록). 모든 버전 보존
  - §12.3 운영 기억 `HERMES_OPS`(검수 오류·품질 문제·실패 원인·정책·절차·결정·결과, 유효기간) — 웹 URL 거부. 스킬·운영 기억은 직원 공용 지식 검색에서 제외
  - §13 사례 지식 `CASE_KNOWLEDGE`: 사후 검수 통과 리포트만 근거, 사실/직원 경험 가설/제조사 구분·같은 모델만·적용 조건·성공·재발·제조사 금지, 빈도(근거 리포트 수)와 효과(적용 성공·실패) 분리, 교정은 새 버전, 근거 리포트 수정 시 '최신 확인' 표시 → 직원 Gemini `search_shared_knowledge` 에 가설은 가설로 표시
  - 자동 점검(AUTO_PROMPT 4-2)·지문에 미분류 피드백 포함. 시험 `test_hermes_learning.py`(사건 1건 전체 순환 + 제안·스킬·운영 기억·신호 + 피드백 개인정보)
- **통합 지시서 PHASE 3 — 채팅 경험(2026-12-16, §17·§20·§21)**: migration 없음.
  - §17.1 답변 Markdown 표시(`components/Markdown.tsx`, react-markdown 10.1.0 + remark-gfm 4.0.1): 표·코드·인용·목록, 코드/표/답변 복사, 긴 답변 목차·접기, `.md` 받기. 원문 HTML 미표시·링크는 http(s)/mailto/사이트 내부만·외부 이미지 차단. 직원 채팅·개인 에이전트·Hermes 화면 공통
  - §17.2 답변 모드(입력창 옆: 자동·빠른·상세·보고서) — 세션 설정 `answer_mode`, 형식 지침만(회사 DB 조회·사실 대조 규칙 그대로)
  - §17.3 '■ 생성 중단'(작성 중 말풍선): 다음 왕복 전에 멈춤, 실행 CANCELLED 유지·업무 완료 처리(재실행·쓰기 중복 없음), 늦게 끝난 답은 '중단된 답변'(PARTIAL). 출력 한도 도달 시 '이어서 쓰기', 실패·중단 뒤 '다시 시도'
  - §20 `make_chart`(`app/charts.py`): QC 추세·Cal 이력·업무 활동(직원은 본인, 관리자 전체)·모델별 장애·거래처별 방문·해결/재발·월별 리포트를 서버가 DB 로 계산 → 화면 SVG(`DataChart.tsx`), 조건·기간·단위·표본 수·근거·데이터 표. 데이터 없거나 단위가 섞이면 만들지 않음. 모델에는 요약만
  - §21 `make_document`(`app/docgen.py`): XLSX·DOCX·PPTX·PDF·MD 실제 파일, 조회하지 않은 기록 번호가 있으면 거부, `GET /api/files/generated/{id}` 만든 본인만, '회사 DB 등록 아님' 표시, 사용자별 최근 200개·파일 20MB 상한. 백엔드 의존성 python-docx 1.1.2·python-pptx 1.0.2 추가
  - 미구현·보류: §18 원본 이미지 직접 판독 비교(실자료 정답셋 필요), §19 이미지 생성(유료 모델 — Owner 승인 전 미활성), §22 Gemini 4 비교(Owner 승인 대상), 스트리밍 중 네트워크 단절 재개는 기존 재연결 유지
- **통합 지시서 PART D — 실무 화면(2026-12-16, §23·§25·§26 일부)**: migration 없음.
  - §23 왼쪽 메뉴를 업무 목적별 5묶음으로 재배치(오늘 · AI 채팅 · 거래처 · 기록 · 일정 + 관리자·계정). 모든 기존 주소 유지(기능 삭제 없음). '오늘' = 개인 에이전트 화면(브리핑·확인할 것·질문·선제 안내), '기록'에 콜 접수·처리·업무 활동 추가
  - §25 콜 접수·처리(`app/calls.py`, `/api/calls`, 화면 `/calls`, AI 채팅 도구 `register_call`·`update_call`·`list_calls`): practical_tasks(kind=CALL) 재사용. 접수 경로·분류·연락처·해결 여부는 설명 끝 메타. 종결(업무 완료)과 해결 여부(해결·임시 조치·미해결·미확인) 분리, 서비스리포트 연결, 결과 없이 종결 불가, 개정 충돌 409, 접수·종결·해결·담당자별 30일 통계. 수정은 접수자·담당자·관리자·실무 팀장. 외부 Slack 콜방은 변경 없음
  - §26 상태 표시 정합성: Hermes 웹 이중 검수·DB 대조 배지를 직접 대화(현재 모든 AI 답변)에도 표시(이전에는 옛 경로에만), 품질 평가 화면의 고정 문구 'AI 평가 미실행' → 실제 Hermes 사후 검수 완료·대기·직원 확인 필요·피드백·회귀 사례 수, 입력창 도구줄 줄바꿈(보내기 버튼이 밀려 안 보이던 문제)
  - 미구현·부분: §24 역할별(영업·기술·학술·팀장·Owner) 전용 첫 화면은 기존 화면 조합 상태(권한 정책 변경 없음), §26 200% 확대·키보드 전체 점검은 UAT 항목으로
- **통합 지시서 PHASE 4 — 모델·생성 기능 준비(2026-12-16, §19·§22)**: 운영 **미활성**(Owner 승인 대상).
  - §19 이미지 생성(`app/imagegen.py`, AI 채팅 도구 `generate_image`): 연결 코드·채팅 표시(확대·저장·비용·'회사 DB 등록 아님')·합성 시험 완료. 켜려면 Railway api 변수 `IMAGE_GEN_ENABLED=true` + `IMAGE_GEN_MODEL`(공식 문서로 확인한 이미지 출력 모델) + `IMAGE_GEN_PRICE_USD`(장당 단가) 셋 다 필요 — 하나라도 없으면 BLOCKED(호출 없음), 채팅에 '이미지 생성: 운영 미활성(Owner 승인 대기)'. 하루 비용 상한 경로로 장당 단가 예약·정산, 상한 도달·무료 전환 중에는 만들지 않음, 이미지가 오지 않으면 실패(가짜 이미지 없음), 파일은 본인만
  - §22 모델 비교 하네스 `python -m scripts.model_compare --questions q.json --models 현재,후보 [--live]`: 같은 질문으로 성공·지연·토큰·비용·도구 선택·기대 문구·사실 대조 비교. `--live` 없으면 MockTransport(외부 호출 없음, 'MOCK' 표시), 격리 QA DB 전용. 실제 Gemini 4 계열 비교는 모델 이름·가격을 공식 문서로 확인한 뒤 Owner 승인 후 실행
- **운영 사고·복구(2026-12-16 09:18~10:06 KST, 약 48분)**: `eb11925` 배포 직후 모든 직원 AI 채팅이 `GEMINI_HTTP_400`. 실제 원인(운영 로그에 남긴 Gemini 거부 사유): `schema at top-level requires unspecified property 'title'` — `tools.compact_schema` 가 메타데이터 title 을 지우며 `title` 이라는 필드까지 지워 `register_call`·`make_document` 의 required 와 properties 가 어긋남. 1차 `4e02a0a`(표 anyOf 제거)는 원인을 잘못 짚어 미해결, 2차 `9c59ede`(400 시 새 도구 제외 1회 재시도·거부 사유 기록)로 10:18 KST 운영 200 확인, 근본 수정 `735204e`(properties·$defs 필드 이름 보존). **LIVE_PASS(운영 `2e2682a`)**: 2026-12-16 20:49~21:39 KST 실제 직원 채팅 Gemini 호출 200 65건·503(모델 과부하) 4건·400 0건(운영 로그). 재발 방지 시험 `test_rec01_protection.py::test_tool_schemas_are_gemini_compatible`(required ⊆ properties 포함)·`test_compact_schema_keeps_fields_named_title`. 교훈: 모의 응답 시험은 실제 Gemini 스키마 검증을 대신하지 못함 → 도구 추가 시 이 시험 필수, 외부 API 거부 본문은 항상 기록
- **통합 지시서 최종 SHA**: 근본 수정 `735204e`(배포 결과는 아래 줄에 갱신), DB 0020. 전체 회귀 `9c59ede` 611 passed, 결과 보고 `DIRECTIVE_20261216_FINAL_REPORT.md`, UAT 대응표 `docs/qa/UAT_DIRECTIVE_20261216.md`
- **고객사 관리자·직원 활용 현황(Owner 2026-12-18, SV-01~03)**: 역할 `SUPERVISOR`(조회 전용, migration 없음) + `/oversight` 한 화면(일·주·월, AI 요청·사용일·DB 도구·저장 도구, DB 저장 기록 유형별, 점검 신호, 직원별 작성 기록 요약). 관리자도 같은 화면을 봄. 직원과 AI 대화 내용·대화 제목·개인 메모는 집계·표시 안 함. 감독 계정은 서버에서 현황·본인 로그인/비밀번호 외 모든 API 403. 계정 생성: 관리자 → 직원 계정 → 역할 '고객사 관리자(조회 전용)'(임시 비밀번호 발급, 첫 로그인 때 변경). 시험 `tests/test_oversight.py`, 격리 QA 브라우저(PC·iPhone 13) 확인
- **장비 매뉴얼·파라미터 직원 등록(Owner 2026-12-18, MN-01·02)**: 메뉴 '장비 매뉴얼·파라미터'(`/manuals`) — 누구나 업로드, 검수 통과분은 올린 직원이 등록 확정, 등록 자료는 전 직원 열람·AI 검색. 탭이 여러 개인 엑셀은 탭마다 캡처 같은 이미지(+셀 글자)로 보임. migration 없음. 시약 PARAMETER 정식 DB 구조는 0021(MN-03). 운영 반영은 migration 직전 자동 백업·복원 시험 통과 시에만(`start.sh`→`scripts/pre_migration_backup.py`, 실패 시 구조 변경 보류). **운영 반영 완료**: `3f5916f` 배포 때 사전 백업(덤프 17.0MB·행 120,007·복원 시험 통과, 20초) 후 DB 0020→0021, 사이트 정상
- **고객사 관리자 조회 범위 확대·전 직원 데이터 통합 관리·매뉴얼 자동 등록·Gemini 매뉴얼 쪽 읽기(Owner 2026-12-21, SV-04·DI-01~03)**: 고객사 관리자 = 관리자 화면 조회·쓰기(SV-05 '쓰기도 허용', Hermes·SR 전산화본·SR 거래처 후보·SR OCR 재분석·채팅 제외, 대화 원문 가림, 관리자 권한 부여 불가). 직원 전원 데이터 통합 관리(`STAFF_DATA_INTEGRATION`), 검수 통과 매뉴얼 자동 등록·Hermes 매뉴얼 판독(`MANUAL_AUTO_REGISTER`), Gemini `read_manual_page`. migration 없음. 운영 `7e58411` 배포·변수 반영. 전체 회귀 629 passed + `test_comparison_import::test_hermes_unparseable_answer_stores_nothing` 1건 간헐 실패(백그라운드 처리 경합, 파일 재실행 8 passed — 기존 불안정 시험, 수정 필요). 브리핑 시험 날짜 의존(월·일요일 실패) 수정
- **고객사 관리자 쓰기 허용(SV-05)·검증 ENT-04 분류명 추론(VAL-01) — 운영 `477f06e`**: 고객사 관리자는 허용 범위 쓰기 가능(직원 계정은 STAFF 만), 장비 모델은 분류명 생략·표기 차이를 같은 장비로 보완(모델 코드 다르면 불일치). 기존 막힌 후보는 '미연결 이력 재검증'. 전체 회귀 640 passed
- **K2 — 운영 api-volume 가득 참(500MB 중 0 남음), 확장 보류(Owner 2026-12-09)**: 매뉴얼 PDF 10건(약 2,880쪽) "No space left" 실패. 원본 216MB·열람 이미지 206MB·백업 10MB. OCR 중간 이미지 저장은 `829e7a3` 에서 중단. 재개 시: Owner 가 Railway api-volume 확장 → 실패 10건 '재시도' → '검수 통과 매뉴얼 일괄 승인'. 대안: 열람 이미지 압축(약 절반). 확인: 읽기 전용 조회 `storage-usage`·`manual-import`. **볼륨이 차 있는 동안 새 업로드(원본 저장)도 실패한다.** **외부 메일 연결도 K2 로 함께 보류(Owner 2026-12-11)**: Railway Hobby 는 SMTP 포트(25·465·587) 차단 — 메일플러그 SMTP 변수는 입력됨(발송 시 TimeoutError). 코드는 Resend HTTPS 발송 준비 완료(`afea456`, `MAIL_PROVIDER=resend`·`RESEND_API_KEY`). 재개: (a) Railway Pro 전환 → 메일플러그 SMTP 그대로, 또는 (b) Resend 가입·회사 도메인 DNS 인증·API 키 → 변수 2개 입력. 확인: 읽기 전용 조회 `mail-status`. 그동안 PDF 보기·서명 미리보기는 동작, 메일 발송만 안 됨.
- **K1 — 비교검사 DOC-0020·0021 판독 확인·승인 (2026-12-08 보류, 12-09: 다른 직원 검수 후 Owner 진행)**: 운영 `be8947f` 기준 Hermes 재판독 완료(승인 대기). DOC-0020 검체 45·결과 389(둘 다 숫자 291, 원내 빈 칸 72, 원내 문자 26, 서버 검증 경고 검체 9), DOC-0021 검체 36·결과 499(둘 다 숫자 464, 원내 빈 칸 32, 경고 검체 3). 두 파일 모두 병원 미지정. 재개 시: ① 장비 비교검사 화면 → 병원 지정 '검체 전체에 저장' ② '확인 필요 검체만 보기'로 원본 대조 ③ DOC-0020 원내 빈 칸이 원본에 값이 있으면 해당 행 캡처 → 판독 지시 보정 ④ 전체 승인. 건수 확인: 운영 읽기 전용 조회 `comparison-read`.

진행표: `RECOVERY_WORK_LIST.md` · 결정: `05_DECISIONS.md` ADR-OWNER-20261207(및 같은 날 추가 확인 절) · 인터뷰: `OWNER_DECISION_INTERVIEWS.md` 11~16.

## 0. 1~4단계 완료 판정 (2026-11-28, 기획서 v2.2 §15·§16 기준)
**1~4단계: 완료(합성 데이터·로컬 환경 기준).** 릴리스 차단 테스트 6개 항목 실측 PASS(`docs/qa/release_gate.json`), E2E 24/24, pytest 45/45(연속 2회), 실제 kill -9 복구 PASS.
예외·한계: Docker Compose 전체 스택·임시 터널은 **BLOCKED**(사용자 PC 필요). 실제 스캔본 전량 DB화는 자료 제공·회사 승인 전이라 **미수행**(수입 시스템·표본 테스트까지 완료 — v2.2 §02). 모의 AI 응답은 모두 DEMO 표시, 5~7단계는 `09_후속계획_5-7단계.md`.

> 2026-11-28 Owner 시연: `docs/qa/OWNER_DEMO_REPORT.md` (시연 16/16, 로컬 실행 `deploy/local/start_local.ps1` · 접속 http://localhost:3000)

### 2026-11-28 추가 (4단계 마무리·실자료 대비)
- 업무 기록 추출기 rules-1.1(질문 문장 제외·조치/결과 분리·세션 내 모델 언급으로 장비 연결), 품질 평가 문제 유형 필터(R-QUAL-04 구현).
- 부하 실측(`docs/qa/load_result.json`, 이 환경 1대): 동시 10명 10/10 완료 p95 1.81초, 목록 API p95 57ms, QC 2,000행 Excel 약 85초. 발견·수정: DB 연결 고갈, 파일 내 중복 검사 O(n²), Excel 처리 중 점유 미갱신.
- '거래처+장비 통합 Master' 수입 유형(MASTER_COMBINED), 원본 추가 열 보존(attributes, migration 0007), 년월 정규화, 시리얼 손상 의심(ENT-08). migration 0006(인덱스)·0007.
- 검증: pytest 50, E2E 25/25(2026-11-28), 시연 화면 `docs/screenshots/demo/16~18`.
- 실자료(2026-02-06 Master) 사전 점검은 클라우드 임시 DB 에서만 수행 후 삭제. 승인 가능 거래처 386·장비 785, 보류 986(설치처 미식별 762·S/N 없음 189·S/N 중복 143·손상 의심 4). 운영 DB 반영은 Owner PC 에서 수행·결정 필요.
- 매출명세서(건별): Owner 확인(2026-11-28) — 참고 자료이며 개발 요청 아님(수입 유형 개발 안 함). 일부 기간만 보낸 파일이라 합계 행 불일치는 무시.
- **Master 초안 정정(A10)**: 채팅에서 "○○ 장비 시리얼 잘못됐어, 실제는 △△야" → 정정 요청 카드(대상·항목·새 값 자동 채움, 직원 확인 후 제출) → 관리자 '정보 정정 요청' 화면에서 승인 시 정본 반영(이전 값 보존·STALE 차단). 거래처·장비 이력 화면에 초안 안내·정정 버튼. 미연결 보류 장비는 그대로 두고 장비 추가 요청·검수로 연결. pytest 53, E2E 25/25.
- **운영 모드·실자료 적재(A11)**: `docs/handoff/11_운영모드_실자료_적재.md`. 시연 DB 와 분리된 운영 DB 에 Master·매출명세 적재(장비 승인 1,224/1,771), 실제 거래처 채팅 시연. 업무 기록 rules-1.2(‘~해서 점검했어’ 증상/조치 분리, 리셋·재시작 조치어). 실자료형 장비명(‘분류, 모델’) 인식. 임시 외부 AI 시험(테스트 계정 전용). pytest 60.
- **Railway 배포 준비(A13)**: `docs/handoff/12_Railway_배포.md`. 원본 장비구분·장비명 불일치 표시(SRC-CAT, 119대)·CSV, 거래처 목록 검색 우선·묶음 SQL, 괄호·회사 표시 거래처명 별칭(동명 거래처는 되묻기), AI 시험 계정 기본 Gemini. QC·Cal 이미지(png/jpg) 업로드 → OCR 표 → DB(합성 이미지 6행 중 4행 정확, 오독 2행은 검증 차단). pytest 69.
- **직원 계정(A15)**: 관리자 '직원 계정' 화면(생성·임시 비밀번호 1회 표시·AI 허용·비활성화·재설정), '내 계정' 비밀번호 변경, 직원 채팅 장비 등록 요청→관리자 승인. migration 0010. pytest 71.
- **채팅 이어받기·첨부(A16)**: 탭 전환·세션 이동·인터넷 끊김 후에도 진행 중 답변 자동 이어받기, 채팅 📎·붙여넣기·끌어놓기 첨부 → OCR·검수 대기. 운영 자료 적재 일괄 반려·전량 승인 모드. pytest 73.
- API 키 구매 준비: `docs/handoff/10_API키_구매_준비.md`(PROPOSED). 키를 사도 실제 연동은 5단계 구현 전까지 동작하지 않음.

## 1. 단계별 판정
| 단계·영역 | 판정 | 근거 |
|---|---|---|
| 1단계 수입·OCR (해시 중복 차단·원본 보존·lease/체크포인트 재개·실패/재시도·대사) | PASS | E13~E16, pytest(재개·손상 PDF·중복·사용승인), OCR 85.6% |
| 2단계 PostgreSQL 정본 (후보→검증→승인→SQL 조회, 필터·총건수·페이지·원본 열람·타임라인) | PASS | E06·E09, pytest, 릴리스 게이트(QC 59/59 원본 일치·전체 순회 누락·중복 0). 2026-11-28 결함 수정: Excel 수입 QC·Cal 이 조회 화면·에이전트 도구에서 누락(내부 조인) |
| 3단계 원본 비교 검수·규칙 검증·관리자 평가 (bbox 뷰어·정정 새 버전·차단·관리자 점수 분리·재검증) | PASS | E15·E17, `test_numeric_mismatch_blocks_approval` |
| 4단계 로그인·개인 에이전트·세션·Staging·웹 UI | PASS | E01~E12, pytest(격리·복원·Staging→승인→세션 전달). UI 는 모바일 우선 재구성(ADR-030, `docs/screenshots/20_ui_*`) |
| A1·A2 데이터 통합·기준 데이터 우선 | PASS | seed 파이프라인, 통합 화면, pytest(미연결 보존·동명 병합 금지) |
| A3 웹 검색 (Mock·정제·출처 등급·인젝션·설정) | PASS(Mock) | pytest 2건, 실제 검색은 5단계. **웹 원문 열람(Web Fetch)은 Mock 도 없음(5단계 설계만)** |
| A4 업무 기록 구조화 (Staging·JSON Schema·미확인·수정·제출·전달) | PASS | E07·E08, pytest |
| A5 CBR (사례 구축·SQL 통계·규칙 순위·총괄 규칙 엔진·도구 로그·재시도·채팅/관리자 UI) | PASS(규칙 엔진) | E04, pytest 13건, 기대값 일치 |
| A6 품질 (SQL/RAG 분리·분류 사전 버전·객관 검증·문서 유효성·회귀 데이터셋) | PASS(부분) | 회귀 재실행·전후 비교·롤백 구현(2026-11-27). 동일 모델 에이전트 간 공통 오류 검증은 5단계 |
| **업무 연속성(A9)**: 영속 업무 큐·재시도·격리·재개 인계 검증 | PASS | pytest `test_continuity.py` 11건, **실제 kill -9 → 재기동 복구** `docs/qa/kill_recovery.json` |
| **맥락 자동 관리(A9)**: 사용량(MOCK 추정)·자동 압축·체크포인트·인계 검증·관련 맥락 복원 | PASS(모의 모델) | pytest, E22(브라우저 장시간 대화). 실제 토큰·AI 요약은 5단계 |
| **하네스 버전·회귀·롤백(A6·A9·A18 F09)** | 부분 수정 / 대상 통합 PASS | 과거 PASS 판정 오류 재현; 격리 후보 19/19 단위 시험, 실제 로컬 worktree 패치 적용·문법 검사 성공. 실제 DB 대상 통합 3/3 PASS, 전체 QA 미완료 |
| **운영 모니터링 화면(A9)** | PASS | E21 |
| 모바일 업무 기록(좌측 상단 펼침·메뉴 우측 상단, Owner 결정) | PASS | E23 |
| 백업·복원 | PASS | `scripts.backup_restore roundtrip` (62 테이블, alembic 0005) |
| 임시 공개 검수(터널) | 부분 | 공개 모드·비밀번호 교체·실패 제한·프로덕션 빌드 PASS. 터널·Docker 기동은 사용자 PC 필요 → `07_임시공개_검수절차.md` |
| Docker Compose 전체 스택 | **BLOCKED** | 이 환경의 docker build 네트워크가 DNS 불가 — 사용자 PC(Docker Desktop)에서 확인 필요 |
| 5단계 Claude API·실제 웹 검색 / 6단계 총괄 Claude / 7단계 음성 | 미구현(설계·인터페이스만) | 승인 범위 밖 |

## 2. 실행 방법 (검증된 로컬 경로)
```bash
cp .env.example .env            # POSTGRES_PASSWORD, SECRET_KEY(openssl rand -hex 32) 입력
docker compose up -d db
cd backend && uv venv -p 3.12 .venv && uv pip install -p .venv -r requirements.txt
# 호스트 패키지: tesseract-ocr tesseract-ocr-kor poppler-utils fonts-nanum
.venv/bin/alembic upgrade head
.venv/bin/python -m scripts.seed --reset           # ⚠ 로컬 DB 초기화 + 합성 데이터 전체 파이프라인(약 1분)
.venv/bin/uvicorn app.main:app --port 8000         # 터미널 1 (API, /docs)
.venv/bin/python -m app.ingest.worker              # 터미널 2 (업로드 처리 worker)
# 에이전트 실행 업무 큐는 API 프로세스 안 job loop 가 처리(JOB_LOOP_IN_API=true 기본). 별도 실행: python -m app.jobs
cd ../frontend && npm ci && npm run dev            # 터미널 3 → http://127.0.0.1:3000
```
테스트: `cd backend && .venv/bin/python -m pytest tests -q`(73) · 강제 종료 복구: `python -m scripts.qa_kill_recovery` · E2E: `node e2e/run_e2e.cjs` (seed 직후 권장) · OCR 평가: `python -m scripts.eval_ocr` · 백업·복원: `python -m scripts.backup_restore roundtrip` · 문서 재생성: `python -m scripts.gen_docs`
데모 계정(합성): `admin@demo.local` / `staff.a@demo.local` / `staff.b@demo.local`(가람·다온만 접근) · 비밀번호 `Demo!2026`

## 3. 시연 순서 (약 10분)
1. 직원A 로그인 → 업무 현황(실제 집계)
2. AI 채팅 → “7180 장비 누수 문제가 반복되는데 타병원은 보통 어떻게 처리했어?” → 사례 분석 탭(통계·순위·금지 조치·한계·원본 행 링크)
3. 새 대화 → “A병원 DPH20-1001 QC가 또 이상하대. 시약 교체했고 정상이라고 연락 받았어.” → 근거·출처(SQL) / 업무 기록(Staging, 미확인) → 발생 일시 입력 → 제출(규칙 검증)
4. 직원B 로그인 → 직원A 세션 접근 불가·거래처 범위 확인
5. 관리자 → 데이터 통합(단계·파일별 통계·열 매핑) → 스캔 업로드(사용 승인 체크) → 원본 비교 검수(bbox·필드·검증 결과) → 승인 → 동일 파일 재업로드(중복 차단)
6. 품질 평가(후보·실행·분석 사례, 규칙/AI 미실행/관리자 점수) → 장애 분석 → 설정(분류 사전·기술자료 유효성·제안값)

## 4. 코드 지도
| 경로 | 역할 |
|---|---|
| `backend/app/models.py` · `alembic/versions/0001~0003` | 스키마 55 테이블 (ERD: `docs/ERD.md`) |
| `backend/app/ingest/` | OCR·서식 추출·Excel/PDF 표·worker·저장소 인터페이스 |
| `backend/app/candidates.py` · `integration.py` · `datatypes.py` · `identify.py` | 후보·검증·정정·승인, 데이터 통합, 식별(시점 기준 장비 위치) |
| `backend/app/validation/` | 규칙(rules-0.1.0)·점수(score-0.1.0-proposal) |
| `backend/app/cbr.py` · `harness/orchestrator.py` | CBR 엔진·총괄(규칙·SQL) 제한 도구 10종 |
| `backend/app/harness/` | planner·tools·runtime·verifier·websearch·work_records |
| `backend/app/providers/` | Gateway·Fixture(DEMO)·Manual·Anthropic(차단) |
| `backend/app/api/` · `main.py` | REST 69 경로 (`docs/API.md`) |
| `frontend/app/*` · `components/*` | Next.js 화면 15개 |
| `backend/tests/` · `e2e/` · `backend/scripts/` | pytest·브라우저 E2E·시드·fixture 생성·평가·백업·문서 생성 |

## 5. 알려진 문제·제약 (다음 작업자가 먼저 볼 것)
1. Docker Compose 전체 실행 미검증(BLOCKED). `frontend/Dockerfile`·`backend/Dockerfile` 작성됨 — 사용자 PC 에서 `docker compose up --build` 확인 필요.
2. (해결 2026-11-27) 에이전트 실행은 영속 업무 큐(ADR-032). 재시도 3회·lease 60초·타임아웃 300초는 제안값.
3. 총괄 분석은 에이전트 업무 안에서 실행(업무 단위 상태·체크포인트는 영속). 6단계에서 독립 비동기 업무로 분리.
4. 파일 내 중복 검사(DUP-03)·`excluded_counts` 는 후보 수에 비례해 느려짐 — 대량 자료 전 SQL 집계로 교체.
5. 매뉴얼 지침 추출은 문장 키워드 규칙(권장·금지·반드시·확인 후) — 실제 매뉴얼 형식에서 재검증 필요.
6. F09 미완료. 기록값 비교/빈 데이터셋/양쪽 오류 미검출/예외의 허위 PASS를 격리 후보에서 수정, 로컬 패치 적용. 실제 재현 불가능 과거 기록은 게이트 차단. 대상 PostgreSQL 통합 3/3 및 단위 19/19 PASS. 전체 회귀·독립 QA 필요. F06 대상 인계 검증/초과 차단 시험 PASS(아래 §9); 전체 QA 및 권한/복구 추가 검증 잔존.
11. 맥락 관리의 토큰 수는 모의 추정(MOCK). 모의 한도 12,000·압축 기준 75% 는 제안값. 실제 모델 한도·토큰 계수·AI 요약 품질은 5단계 전 미검증.
12. 개발 서버(uvicorn)는 자동 재시작이 없어 코드 수정 후 재기동해야 E2E 에 반영됨(이번 QA 중 실제로 혼동 발생).
13. pytest 와 개발 서버 job loop 가 같은 DB 를 쓰면 업무를 서로 가져갈 수 있음 — 관련 테스트는 이를 고려해 작성됨.
14. (2026-11-28) seed 직후 수입 worker 를 재기동한 직후의 첫 pytest 실행에서 1건 실패(44/45), 이어진 4회는 45/45 — 실패 테스트명 미기록. 재기동 직후 worker 와 업로드 테스트의 경합으로 추정(미확정). 재발 시 `pytest -q -rf` 로 이름 기록할 것.
15. Docker 실행에서 발견·수정: seed 의 저장소 구조 가정(`/backend` 경로), 원본 저장 볼륨(마운트 지점) 폴더째 삭제 — 사용자 PC 재실행 결과 대기.
7. `NEEDS_MORE`(보완 요청) 후 같은 버전 재검증 시 VERIFIED 로 돌아올 수 있음 — 상태 고정 여부 결정 필요.
8. E2E 는 seed 직후 기준(재실행 시 업로드 파일이 중복 차단되면 기존 문서로 진행하도록 처리됨).
9. 이 환경의 Playwright 는 한글 경로 `setInputFiles` 가 누락되어 버퍼로 전달함(앱 문제 아님).
10. OCR: 합성 스캔 기준 필드 85.6% — 단위·항목명 오인식은 자동 보정하지 않고 관리자 검수 대상.

## 6. 승인 경계 (변경 금지)
유료 Claude API 및 승인 없는 과금/운영 활성/배포 금지. A19: 기존 지정 Gemini 시험 계정의 무료 공개정보 실제 검색만 예외 허용(확인 전 MOCK 또는 UNAVAILABLE); 개발 QA는 합성 데이터·격리 DB·외부 호출 없는 fixture 기본. 실제 회사 자료·원본·자격 증명 커밋 금지, 구독 계정 중계/기능별 중앙 에이전트 금지, F01~F04 유지.

## 7. 2026-11-29 A18/A19 개발 체크포인트 — Owner 미검수
- 원격/감사 기준 09363bf72ec852e00dcee184290161b54db509fe, 기존 로컬 브랜치 HEAD 1976c1ac7e100042020f5ac38e039796013d2699 보존. 별도 C:/Users/USER/Labmediline-qa-f09, local/f09-stabilization-20261129. 기존 .env/.env.ops 및 운영 원본 미복사.
- F09 패치 SHA256 4d92d8f11edd9d7e7d1ba7fe0688da6a415b6a198184b68ab142a6a6dbceb350, 실제 git apply --check/apply/diff --check/py_compile 성공. 실 PostgreSQL 16.16 격리 DB(127.0.0.1:55439, labmediline_qa_f09) 마이그레이션 0001~0012 PASS. F09 단위 19/19·실 DB/API 3/3 PASS(22/22, 1.76s). 전체 회귀·독립 QA는 미완료. Docker 중지, 자동 재시작 위험으로 기동하지 않음.
- A19 신규 기능 승인/요구 등록만 완료, 실제 구현 PENDING. 공식 7단계 유지, 기존 안정화 우선. 메모리 H01/F06 다음 우선순위.
- 실제 웹: 기존 websearch.py는 mock/미구현 anthropic 분기, test_ai.py는 OpenAI 호환 채팅만. 실검색 없음. 3.8/3.6 무료 등급 Grounding 미지원에 따라 실호출 미실행; 별도 무료 가능 모델·Native 어댑터 검토 필요. 운영 활성/과금 없음.
- 신규 Owner 원문 A18 보존, A19 및 A20 채팅 표시 원문 전체 전사(바이트 대조 미실행). 과거 A17 이후 승인 원문 미확보 기능 UNKNOWN 유지.

## 8. A20 / H01 체크포인트
- A19 실제 개발 승인 재확인, A20 ADR-052~054 및 요구사항 추적표 §6. F01~F04/운영 경계 유지.
- H01 S-014 합성 거래처·장비 실제 PostgreSQL/API 재현: 수정 전 선택 후 최초 요청/업무 ID 유실 조건 FAIL, 수정 후 대상 테스트 PASS. 사용자 선택 복원, stale choice 검증, 최신 승인 ACTIVE 장비/정확한 모델·등록 별칭, 전체 후보 후 제한, 중복 거래처 ID 제거, 미승인 변경 배제, 검색 실패와 결과 없음 구분, 명확한 조회 전용 서비스 기록 미생성, 실제 거리 미지원은 미완료 표시.
- F09+H01 대상 26/26 PASS(8.07초). H01 전체 완료 아님: 일반 LLM 의도/다단계, 기존 회귀/독립 QA, 실제 Gemini, 장비 상태 정책 및 미확인 S/N 검토, mandatory gate 연계 잔존.
- H01 현재 동일 모델 경로는 결정론적 안전 SQL 처리(LLM 아님). 기준 거래처별 용도 통합 정책 미확정 시 자동 병합 없음. 장비 교체 기본 DISPOSED 및 실제 S/N 입력 필수 정책 미변경; 카테고리는 기존 승인값의 수정 가능한 초안만 제시.

## 9. F06 부분 안정화 체크포인트 (Owner 미검수)
- 원문 참조 및 SHA-256, 업무/정정요청/큐/총괄 요청의 실제 상태 스냅샷, 구조화 모델 요청 비교, 반복 압축, 인계/한도 오류 시 모델 미호출 및 QUARANTINED(관리자 검토). 총괄 결과 전달 및 재사용 시 요청/대상 세션/권한/결과/단계 스냅샷 검증.
- F06 수정 전: 2건 실패(극단적 한도에서 NUMERIC ratio overflow로 정상 실패 상태 전이 불가; 인계 pending 훼손에도 gateway 호출). 수정 후 개인 경로 3건 및 총괄 결과 검증 1건 PASS. 결합 F09 22 + H01 4 + F06 4 = 30/30 (13.46초), 실제 PostgreSQL/API, fixture. 전체 73개 기존 및 E2E/실모델/독립 QA 미실행.
- 중간 28/30 실패: 기존 symptom_codes.code 전역 PK 및 조직별 자동 seed가 다중 합성 조직에서 충돌. 테스트는 해당 테스트의 합성 사전만 unique/rollback 방식으로 격리하고, 격리 DB에서 직전 F06 테스트의 합성 seed/history 각 8개만 제거. 기존 제품 스키마 수정 아님. 다중 조직 사전 충돌은 별도 신규 발견(N10 후보), 재현/정본 마이그레이션 검토 필요.
- F06 전체 완료 아님: 장기 압축 용량/실모델 토큰, 비압축/다중 세션/권한 변경, 재시도 체크포인트·동시성, F10 메모리/첨부 권한, 과거 체크포인트 호환, 일정/능동 업무 ID는 추가 검증. 압축 이력의 수치/텍스트는 과거 맥락이지 승인 사실 근거가 아님(F05).
- F05/N01 다음. 기존 운영 및 배포 변경 없음.

## 10. F05/N01 첫 수정 범위 (Owner 미검수)
- QC Claim 행 단위 결합: 측정 거래처 ID(보고서/후보 출처), 장비 ID/현재 Master 모델/SN, 항목, 수치, 단위, 날짜, Lot/Level, 승인 상태, 원본 및 기록 ID. claims.py의 전체 행 비교 및 결정론적 렌더링; 승인 출처 누락/불일치 보류. 조회 SQL의 조직 및 원본 거래처 접근 범위 검사.
- 기존 verifier에서 과거 맥락·미승인 OCR·초안·inbox·웹·컨텍스트 사용량을 회사 사실 숫자 근거에서 제외. 일부 명확한 QC 측정 문장은 완전한 행 일치 없이 보류. 일반 기술 예시는 허용. 미검증 delta 본문 미표시(진행 상태 SSE 유지), 최종 검증 응답만 전달.
- 대상 F05 6 PASS; F09 22 + H01 4 + F06 4 + F05 6 = 36/36, 16.39초, exit 0. 실제 PG/API 및 fixture, 단위 검증 병행. 실제 OCR/외부 모델/브라우저/전체 QA 아님.
- F05 PARTIAL: LLM 구조화 Claim 생산/전달 및 전체 자연어 의미 검증, Cal/통계·분모·해결률·재발률/모델번호 구별/외부 검색/미승인 OCR 전체 검증과 정상 설명 회귀 잔존. QC 측정 문장 탐지에 제한적 패턴 사용, 모든 표현을 검출하지 못함. 실제 provider 토큰/전송 내용·silent truncation 추가 검증 필요. 일반 문장 단위 검증 스트리밍은 미구현. F09 활성화 필수 시나리오 연결 잔존.
- PHASE 전체는 미완료. F07~F12 및 신규 결함, 실제 웹/지도·LLM 다단계, 개인 UI/08:00 능동 브리핑/일정·업무 추적 PENDING(개발 승인 유지).

## 11. A21 기준점
5d8bc9414e84a0bdebbe9fc53e9a910106bf90ff / 대상 36 PASS 보존. A21 원문 LF 해시 일치, ADR-055~058/추적표 §7. F06 잔여 자동 복구 및 F05 잔여 우선, 전체 백엔드 시험 수행 필요. N10 OPEN. 공통 업무·팀장 요구 신규 승인(세부 팀 권한 미확정).

### A21 / N10 및 전체 QA 환경
- N10 재현: 동일한 기본 증상 코드 LEAK를 두 조직에서 생성하면 pk_symptom_codes UniqueViolation. 0013 복합 PK(code, org_id), API 사전 변경·excluded_counts 조직 조건, 동시 초기화 insert on conflict 및 실제 삽입 행에만 이력 생성. 테스트 DB 2개에 증분 적용 성공; test_n10_dictionary 1 PASS. 데이터 행 삭제/업데이트 없이 제약 변경; 다중 조직 코드 충돌 후 downgrade는 명시적으로 차단. 동시 초기화 및 기존 행/백업 복원 전체 QA 추가 필요.
- 전체 회귀 전용 labmediline_qa_full (기존 테스트 인스턴스 127.0.0.1:55439, 별도 DB/storage/fixture), 0001~0013 upgrade 성공. seed.py의 MASTER_COMBINED 폴더 None 결함 수정. 공식 릴리스에서 포터블 Tesseract 5.5.3, Poppler 26.09.0, 7-Zip 추출 도구 확보; 관리자 상승/기존 PATH 변경 없음. 한글/영어/OSD 인식 언어 확인. 합성 seed 성공(거래처 8, 장비 17, SR 18). Windows 맑은고딕 fixture 및 최신 OCR 버전은 기존 Linux Nanum/Tesseract와 다르므로 정확도 회귀는 별도로 확인.
- 전체 pytest 실행 증적 a21-full-backend-first.log; 결과는 후속 QA 보고에 기록.

### A21 / F06 자동 복구
- 실제 API/PG에서 최초 1회만 구조화 pending 훼손을 주입한 시험이 기존 FAILED. 현재 1회 원문/현재 DB 재구성 및 독립 재검증; 현재 사용자/세션/Agent 버전/거래처 권한 집합 재확인, 동일 run/session/task 유지, 모델은 검증 성공 뒤 1회 호출, 다음 대화 계속. INVALID/VALID 및 RECOVERY 이벤트 보존.
- 대상 F06 5개 + N10 1개 PASS. 영구 훼손, 원문 무결성 실패, 한도 초과는 계속 차단/격리. 자동 재구성 1회는 기존 retry 상한 내 안전한 제안값; 장기 운영·실제 모델 계수/직렬화·권한 회수/복구 전체는 미완료. F06 PARTIAL.
- 전체 회귀는 별도 QA DB에서 실행 중 시작된 수입 worker 필요 조건 누락이 확인됨. 별도 DB 전용 worker로 남은 시험을 수행; 전체 결과 및 환경 원인 별도 기록.

## A21 후속 개발 체크포인트 — 2026-11-29
- 최신 구현 커밋: 543f5a0 (F05 Cal/SQL), 4dbaed1 (fixture context/모델 토큰 및 기존 시험 수정), e3a26ab (F06 일시 장애 자동 복구), 596f691 (N10 및 seed), 6cbf1e1 (A21 원문·정본).
- 전체 backend pytest 119/119 PASS, 51.89초, 격리 PG/실 API/Worker/OCR, fixture/mock 모델, 독립 QA 아님. 초기 100/115 및 실패 원인/시험 변경/재검증 QA_REPORT 참조.
- F05 PARTIAL: QC/Cal/해결률/재발률 구조화 근거 및 결정론적 렌더링 시험 성공. 범용 모델 Claim 출력과 자연어 전체 의미 검증 잔여.
- F06 PARTIAL: 동일 실행·세션의 원문 재구성 후 재검증/재개 및 1회 응답; 실제 외부 provider 전송 직전 JSON/메모리 절단 및 실제 token cap, 장기/권한 회수/동시성 검증 잔여.
- N10: 조직별 PK 증분 수정, 독립 사전 시험 및 0013 새 설치 PASS. 운영 미적용, downgrade 중복 충돌 금지, 백업/복구·동시 초기화 검증 잔여.
- 다음: F05 모델 Claim/자연어 및 F06 provider payload 무결성 보완 → 범용 LLM Planner/다단계 도구 실행·완료판정 → 실제 웹/지도 → 공통 실무 업무·개인·팀장. 기존 F07/F10/복구 결함은 능동 예약 검증 전 처리. Owner 세부 팀 권한 미확정, 운영/유료 미승인.
- A21 통합 개발은 진행 중이며 운영 승인/독립 QA/전체 E2E 완료 아님.

## A22 체크포인트
기준 31aa8c1 보존. F06-WIRE 등록·수정, 모델별 0014 로컬 추정 예산 및 final HTTP body seal, MockTransport/실 PG 재조회 9 PASS. F05 구조화 Claim/provenance 및 UI, 신규 5 PASS. N10 기존 데이터가 존재하는 0012→0013 upgrade/참조/충돌 downgrade 차단 PASS. 전체 backend 133/133, tsc PASS. 세부 차이와 로그 QA_REPORT 참조. F06/F05는 실제 모델·토크나이저 및 범용 의미/동시성 미검증으로 PARTIAL. R-AGENT-01 범용 Planner/다단계 실행 다음. 기존 A21 및 운영 제한 유지.

### A22 / R-AGENT-01 Planner 첫 실행 단위
DEMO opt-in 실제 API 실행 루프, registry read 도구, 실제 PG 결과 다음 결정에 전달, 조회 참조/상한/권한 검사, 부분·없음·실패 표시. 신규 대상 9/9 PASS(7.77초); 합성 fixture/scripted response, 외부 API 0. 기본 비활성. 일반 LLM 실추론·다중 완료 기준·기존 필수 조회와 통합·F07/F10 및 독립 QA는 잔존(PARTIAL). ADR-062 참조. ce96dc7의 F06/F05/N10 기준점 보존.

- Planner 통합 후 새 full4 격리 PG(0001~0014 migration), 합성 seed/OCR/전용 worker 기반 전체 backend 142/142 PASS (40.22초, exit 0, 기존 Starlette warning 1). log a22-planner-full-backend.log. 실제 공급자 및 브라우저/독립 QA 아님.


## A23 Gemini Planner 연동 (Owner 미검수)

- 실제 Native HTTP 요청 경로 구현, 기본 비활성. DEMO/모의 HTTP/실제 무료 시험 구분. 실제 외부 시험 BLOCKED: 정확한 프로젝트 및 결제 비활성 증거 미확인. 별도 합성 시험 스크립트 작성(실제 미실행).
- F06: 최종 JSON bytes 및 countTokens 대상 비교, 원본 업무/근거 검증, 모델 메타데이터/토큰 예산/응답 usage 확인. 실제 공급자 계약 아직 실측하지 않음.
- F07 관련 부분 보강: 신규 외부 Planner 경로 lease fencing, durable dispatch/progress, 제한 초과 후속 차단, 로컬 HTTP timeout, 불명확 요청 격리 및 재전송 금지. 전체 F07/F10 및 잔여 결함은 미완료.
- A21 다음 순서인 웹/지도·공통 실무·개인·08:00·팀장 화면은 실제 모델 연동 시험 이후. F07~F12/N01~N10 잔여 검토 및 수정 의무 유지. 운영 변경/유료/푸시/배포 없음.

- A23 최종 전체 백엔드: a23-full-backend.log, 신규 격리 labmediline_qa_full5, 0001~0014 migration 및 합성 seed/전용 Worker/OCR, 159 PASS / 0 FAIL, 기존 Starlette 경고 1, 44.73초, exit 0. 기존 142 + 신규 17. 실제 외부 모델 NOT_TESTED (무료 조건 BLOCKED), 독립 QA 미실행.


## A25 복구 체크포인트 (부분 검증)
A24 16개 수정/신규 파일 보존(격리 runtime a25-pre-recovery/manifest.json). 누락 6개 후보를 SHA-256 대조하여 복원, 기존 소스 덮어쓰기 없음. 25/25 대상 시험 PASS(웹/거리12, 일정 독립9, 개인/실무4); 0014→0015 기존 합성 데이터 67개 테이블 3454행 내용 해시 동일; 신규 5개 테이블 비어 있음. UI 3개·사이드바 연결 tsc exit 0. 기존 root 데이터 현황 보존. 전체 통합 및 예약 장애·채팅 일정 연동은 후속 미검증. 실모델/운영 활성화 BLOCKED.


## A25 일정·예약·통합 체크포인트
신규 일정 API 6개 시험(조회/변경/취소/동시 stale/권한/정확시간/동일 Worker attempt), 개인/실무 6개(실제 프로세스 분리 재시작, QC/Cal/직원기록 근거 포함). 대상 50/50 PASS, 기존 159 + 신규 33 전체 192/192 PASS, 새 full6 격리 DB/합성 seed, 66.80초, exit 0. Next build 및 TypeScript PASS. 팀장 타인 권한, 공동담당 및 전체 집계 미확정/잔여. 개인 업무 보고 자동 연동, 복합 Planner, H01 거리 UI, 실제 검색 모델/임상 정책 잔여. 브라우저 QA 별도. F07~F12/N01~N10 전체 종결 아님.

### A25 브라우저 후속 체크포인트
신규 Chrome 브라우저 10개 고유 항목 최종 PASS(초기 3 PASS/선택기 timeout, 재개 7 PASS; 단일 전체 PASS로 기록하지 않음). 로그아웃 상태 당일 08시 이후 예약 브리핑 생성 및 읽음, 공통 task_id 및 SELF_ONLY 검증. 실제 정각 장기 운영, 기존 E2E 전체, 독립 QA 미실행. 실모델 BLOCKED, 팀 권한 PROPOSED 유지. 신규 QA worker/API/Next 종료, 기존 격리 PostgreSQL만 유지. 상세 QA_REPORT 및 증거 JSON/CJS 참조.

## A26 — 개발 브랜치 정책 변경
Owner A26 조건부 Push 승인 반영. 기존 local/f09-stabilization-20261129 이력 유지. 원격 Foonimon/Labmediline private, default wip/mvp-stage1-4, 원격 HEAD 09363bf72ec852e00dcee184290161b54db509fe; dev/agent-stabilization 미존재(ls-remote 실제 확인). Railway production API/web Online 확인했으나 연결 브랜치/자동 배포 및 외부 Webhook/Apps 전수 확인 불가. Push BLOCKED, 로컬 체크포인트 지속. 이전 A25 기능 코드 기준 aee722f, backend 192/192, 신규 브라우저 10개 고유 항목 최종 PASS, 기존 전체 브라우저/실모델/독립 QA 미완료. 다음 개발 F07/F10 등 잔여 및 업무보고/복합 도구/거리 UI 연동. 실제 운영 활성화 금지.


## A27 시작 체크포인트
실제 로컬 HEAD f49fd60eb7b6c4cf80c1ae3ea21a6e3455cc28c5, 원격 wip/mvp-stage1-4 09363bf72ec852e00dcee184290161b54db509fe, dev/agent-stabilization 미생성. 원격 Push BLOCKED. A25 192/192는 이전 기준. A27 직접 일정 변경 재현 2 FAIL/1 PASS→수정 후 A25 일정 포함 9/9 PASS. 명시 source/target 분리, 동일 ID, 전후 audit, 권한/같은 날짜 충돌, 조직 calendar advisory lock. 전체 미실행, 실제 외부 미호출. 다음 승인 제약 및 추천, 나머지 A27/A21 유지.


## A27 방문 제약/추천 통합 체크포인트
- 0016 신규 2테이블, 기존 72테이블 3454행의 upgrade 전후 해시 일치. synthetic full7. A27 direct 기준 8573fecdf713bf579c04290452e1ababd467c55f.
- 노송병원 고정 2026-11-30 시작, 승인 오전 제한, 오후 3일 점유→A 12/3 오후; 저긴급/기한/명시 이동가능 CONTACT→B 11/30 오후, 대체 12/1 오전. 조건 미충족 B 없음, 실제 소요/도로 미확인 REVIEW_REQUIRED. 채팅/대시보드 규칙 검사, 승인 출처 검증, 개인 브리핑/화면에 재검토 연결. 자동 이동 없음.
- 대상 18/18 PASS, 전체 198/198 PASS(192+6, 68.68초), tsc/Next build PASS. 0016 데이터 보존 증거 docs/qa. 브라우저 신규 검증 NOT_TESTED, 실제 외부 BLOCKED, 운영 활성/Push BLOCKED.
- R-SCHED-A27-01~07 전체 완료 아님. 임의 자연어/담당자 변경/실제 이동 경로/복수 원자적 재배치/개인 메모리 구조화/알림 이벤트/팀장 권한/전체 F,N 잔여 유지.


## A27 복수 변경 및 이동 검토 체크포인트
이전 783e1df75cdd6e27e1516a611fc624604d8be8c9 보존. 신규 API batch preview/apply: 명시 본인 CONTACT 2~10개, 서명/현재 상태/업무 기한/권한/시간 겹침/확정 약속 검사, 단일 transaction. stale/무승인/타 계정/롤백/재적용 시험 3 PASS. 지역/동일 고객 그룹 및 CONTACT 분리, DRIVE Mock 40분 vs 여유 30분 충돌, 직선 대체 금지, 업무 겹침 2 PASS. 최종 전체 backend 203/203 PASS(71.73초), tsc/build 이전 동일 UI 기준 PASS. 신규 브라우저 미검증. 실제 외부 및 A26 Push BLOCKED. 실방문 B안 원자 적용, 범용 LLM, 승인 메모리/업무 이벤트 영속 알림, 실제 위치/경로, 팀장, 기존 F/N 잔여 유지.


## A28 배포 준비
실제 시작 local d4035eae6e056bacbcec4a6f4d4e5440588cda5b, remote 09363bf72ec852e00dcee184290161b54db509fe, 20 commits/102 files, clean, remote ancestor verified. Railway production dashboard API/Web/Postgres Online 및 두 volume 존재; 기존 배포 문서 wip/mvp-stage1-4 auto deploy, 실제 source/trigger/SHA/revision/backup/restore/variable gate 미확인. 기존 웹 공개 GET /api/health 실제 status ok/db ok/app version 0.4.0-mvp; SHA 아님.
A27 미검증 브라우저: 격리 UI28 9/9 PASS, 실제 Chrome, local API/Next, 합성 고객/일정, 브리핑 test trigger 00:00 (기본 08:00 실벽시계 아님), 외부 차단. 기존 203 backend/tsc/build 유지. 새 앱 변경 없음.
A28 신규 history 255 blobs/5,560,112 bytes, 신규 binary 0/금지 경로 0/주요 비밀키 지표 0. 거래처 예시 식별 문자열 29 hit(반복된 이전 blob 포함), docs/handoff/03 current tip 4 occurrences. 원본 local history 그대로 Push 금지. 실제 DB backup/restore gate BLOCKED: Railway 연결 app 미연결, CLI/인증 config 확인되지 않음. 독립 합성 누적 백업 시험 실행 도구 요청 차단, NOT_TESTED. 원격/배포/DB 변경 0. A28 승인 상태 유지, 배포만 차단. 신규 외부/팀장/일정/하네스 잔여 계속.


### A28 로컬 배포 후보 확정 (미배포)
원본 누적 개발 checkpoint 4eef3bff1f965493c3e45847e9e25e8b1a12e241 및 모든 기존 커밋 보존. 별도 Worktree C:/Users/USER/Labmediline-demo-release-a28, branch local/demo-release-a28-v2, candidate SHA 58151d7d0dad4b1cb3a2b2febabca5ddb3cac90c, parent 실제 remote 09363bf72ec852e00dcee184290161b54db509fe. 첫 candidate 0291ddf53dfe7a727fa7bf2513d2e01a6ab293a4는 문서 내 시험계정 이메일 예시 지표로 제외, local 보존. 원본 history 및 v1을 v2에 merge 금지. A27 검증 소스와 backend/frontend 트리 동일. 신규 전송 106 blob/1,380,970 bytes, 검사 대상 지표/금지경로/신규 binary 0. 전수 개인정보 보장 아님. 실제 Railway 상세 source/SHA/revision/backup/restore 접근 미확보 → Push 및 배포 BLOCKED. 재승인 필요 없음, 인증된 Railway 접근과 안전 검증 필요. UI28 서버 정상 종료, 기존 격리 PostgreSQL/시험 DB 보존. 실제 외부/운영 변경 없음.


## A29 실제 Railway 조회 및 독립 일정 UI
(Railway 프로젝트) production API/Web source Foonimon/Labmediline wip/mvp-stage1-4, root /backend,/frontend, current deployed SHA 09363bf72ec852e00dcee184290161b54db509fe SUCCESS. PG18/PG 및 원본 API volume 각500MB, staged 없음. DB/volume backup 도구 응답: The database tools are not enabled for this account yet. PG TCP proxies 0, 인증된 로컬 Railway CLI 미확보. 실제 DB revision/백업/복원 BLOCKED; 기존 health/203 synthetic와 혼동 금지. PG16 pg_dump는 PG18 미지원, PG18 client/restore 권장. https://www.postgresql.org/docs/18/app-pgdump.html. enchanting-success 동일 repo/branch, 최근 5 FAILED, 최근24h CPU/MEM 0, 빌드 비용 미확인; 변경 없음.
EventPlanning 신규 일정 optional atomic 등록, 본인 전용 planning view/explicit PUT optimistic timestamp, 공통 task priority/due/id/device 읽기. 미입력/연결 없음 명시, 기존 업무 완료 처리 없음. 관련 26/26 PASS(최초25+1 fixture 오류, admin user ID로 수정), tsc/build PASS, Chrome 5/5 PASS. 전체 시험 별도 증적. A28 최초 release v2 58151d7 보존, 원본 DAG Push 금지. A27/A21/F/N 잔여 유지.


A29 final full regression: 206/206 PASS, 127.21초, isolated full9 fresh seed; code build PASS; Chrome P01~P05 PASS. A28 first release candidate preserved; new A29 source commit to be mapped separately. No deployment.


### A29 최종 인계
A29 code source c7bb8f61c64896de4de760881ccbd914142dce86 → local/demo-release-a29 2d20d876510b96e4eeaef802dcee4e4f0db08c96 (parent A28 first candidate 58151d7d0dad4b1cb3a2b2febabca5ddb3cac90c; first candidate ref unchanged). backend/frontend Git tree match, full outgoing range 126 blobs/1,844,243 bytes, defined indicators/binary/forbidden paths 0. Actual remote and API/Web deployment remain 09363bf72ec852e00dcee184290161b54db509fe. No push. Isolated Railway CLI 5.77.0 installed C:/Users/USER/Labmediline-qa-runtime/railway-cli-a29/node_modules/.bin/railway.cmd; whoami exit1 authentication required. Owner action: authenticate existing Railway account in local CLI (no new project/keys/plan or DB public proxy). Actual backup/restore/revision remains blocked; SSH availability/PG18 local restore not tested. QA worker/listeners stopped after idle counts 0; isolated PG/data retained. A29 original text in conversation; local 03 summary and trace updated. Independent QA not run for A29. Next: protected existing account DB access + backup/restore gate; independently B visit+move atomic execution and A21~A29 remaining.


### A29 CLI 인증 후속 및 PG18 복구 검증
Owner CLI 인증 완료, 실제 whoami exit0. Railway SSH는 로컬 키 없음 오류, 등록 personal SSH key 목록도 0. CLI API 원본 volume read 접근도 차단. 신규 SSH credential 등록은 기존 계정 보안 상태 변경이므로 별도 명시 승인 전 미수행; 기존 key/DB password/환경/공개 TCP/요금제 변경 없음. 실제 Railway DB revision/backup/restore 및 원본 volume 보호 gate BLOCKED 유지.
공식 EDB PG18.7 ZIP SHA256 publisher match ead0bbc27fb678fa24dcf86b738981323042abd073c744103bf7f3aed23f9a33. 별도 loopback 127.0.0.1:55440 pgdata18-a29, 기존 PG16과 분리, PostgreSQL/pg_dump/pg_restore/psql 18.7 실제 확인. 합성 최소 복원 2 tables/4 rows/1 FK PASS. 기존 배포 Git 09363bf의 0012 스키마/합성 seed → pg_dump/pg_restore exact snapshot → 최신 0013~0016 증분 시험 PASS: 기존 67 tables, 3450 rows, 167 FKs 보존, 4 신규 model_specs 추가, 7 신규 빈 tables. 기존 rows는 hash, model_specs 기존 row subset, FK definitions 비교. 첫 seed 시 기존 0012 seed의 folder=None 버그 FAIL; seed module에서 folder가 있는 유형만 일시 필터링 후 기존 DB가 빈 상태임을 확인하여 resume PASS, 원본 Git code/기대값 변경 없음. 이 시험은 합성만이며 실제 DB 보존 증명 아님. PG18 정상 종료, synthetic dump/DB 및 log는 runtime에 보존. 실제 운영 변경/Push/배포/유료 호출 0. A28 first release 58151d7 및 A29 candidate 2d20d87 유지.


## A30 최초 누적 배포 SUCCESS
- 실제 A29 code source c7bb8f61c64896de4de760881ccbd914142dce86, release 2d20d876510b96e4eeaef802dcee4e4f0db08c96. 기존 09363bf→2d20d87 FF Push, 원격 refs/heads/wip/mvp-stage1-4 일치. 원본 dev DAG 미전송. 신규 outgoing 126 blob 재검사 및 source tree match PASS.
- 기존 계정 personal SSH key labmediline-backup-20261129 등록 및 PG/API 접속 PASS. 키는 계정 권한 범위(서비스/프로젝트 전용 제한은 아님); 의도된 서비스 2개만 접속. private key/실제 dump/원본/manifest는 repo 외부 보호된 local에 저장, actual record data Git 금지.
- 실제 PG18.7 0012 backup dump, volume tar 및 파일 SHA256 비교 PASS. 실제 backup window/배포 직전 fingerprint 일치, pending documents/jobs 0, users present. 별도 PG18 loopback 보호 cluster에서 실제 dump 복원·0012→0016 migration PASS. 실제 배포 후 기존 row fingerprints/FK/원본 파일 hash 일치, actual revision 0016. 원본 ACL/role ownership 복원은 NOT_TESTED(--no-owner --no-privileges). 세부 수치/실제 파일 지문/증거는 protected local.
- Railway (Railway 프로젝트) production API (배포 ID 생략) SUCCESS, Web (배포 ID 생략) SUCCESS, both 2d20d87. Web public /api/health ok/db ok/version0.4.0-mvp. New migration logs all four transitions. API logs66/Web logs9 exception indicators0; Web HTTP128/5xx0, API HTTP stream empty. enchanting-success new SHA FAILED, no config changes; billing impact not measured.
- 실제 Chrome 기존 authenticated session, 새 chat nav, personal schedule issues, work SELF_ONLY, dashboard EventPlanning input, records, customer/device read API, read-only recommend REVIEW_REQUIRED/auto_applied false. 신규 password login 자동화 차단(자격증명 추출 미실행); 실제 live synthetic 일정 변경 NOT_TESTED, 기존 local 206/206/Chrome A28 9/9+A29 5/5 유지. 기존 paid false, fixture, mock web, designated test Gemini 1 account existing enabled unchanged, scheduler false. 실제 모델/지도 BLOCKED, 실외부 호출/운영 자료 임의수정/권한·env·요금제 변경 0. 신규 기능의 운영 전면 활성화 아님.
- Next: B안 방문+이동 원자적 실행, generic schedule tool calling, persistent alerts, team scope and all existing A21~A29/F/N obligations. 독립 QA 및 live mutation/credential fresh login verification pending.


## A31 첫 검증 단위: AI-first routing + single calendar proposal
기존 source 049d438/actual release 2d20d87, actual DB0016. 현재 opt-in native Gemini Planner/DEMO Planner 선점 방지; 모든 텍스트가 활성 route에서 먼저 Planner에 도달하며 불가능한 기존 기능은 제한 경로 또는 명확한 미지원/확인, 임의 fallback 없음. 새로운 get_team_members/get_schedule_event/get_schedule_recommendation/propose_schedule + get_schedule dept filter 및 실제 담당/거래처 표시, 조회된 일정 refs와 과거 scope/기간을 run 기록에서 복원, current access 확인. 단일 CREATE/UPDATE/CANCEL proposal + explicit UI/user confirmation, actual transaction/audit/receipt, no model-supplied approval. Existing legacy remains available and labeled; 실제 Gemini flags off, TEST_AI_ENABLED true existing trial config, paid/scheduler false (actual SSH flags-only read). No changes to cloud settings/external call.
QA 38 existing focused, 13 new, total219/219 PASS (106.14s fresh isolated full10); tsc/build PASS; actual local Chrome5/5 PASS (scripted fixture). First Chrome failed obsolete selector; retry corrected actual chat controls and reused same synthetic record, expectations unchanged. Old offline OQA01 failure reproduced (SELF); fixed in model-selected structured path, production off means not yet real NLP fix. OQA04 multiple clarifies only, existing batch API not yet planner-linked. Remaining generic write/CBR/working context/state and final prose, team timeline, Dot proactive and F/N QA. Live external still BLOCKED; no claim inference. Source safe candidate/deployment separate.


### A31 first slice actual demo deployment
Source checkpoint 487e4e2a1ac9845345399edacae56d8b438c49bc; non-identifying release b9a33becb14552a2e0a398cfd66911968077842b (parent actual remote 2d20d87). 24 outgoing blobs/653838 bytes, specified sensitive patterns/forbidden paths/binary0, app tree equality. FF push verified remote. API (배포 ID 생략) and Web (배포 ID 생략) SUCCESS same SHA. No new migration; actual revision0016. Fresh actual DB18 backup/restore exact and no-op head migration PASS (74 tables,89094 rows,195 FK); volume archive predeploy 10 files manifest equality PASS; prepush data stable and pending zero. Postdeploy full fingerprint equality FAIL due to changed six dynamic tables (agent_runs +1, audit_logs +2, chat_sessions +1, messages +2, run_events +3, work_jobs +1). Other table fingerprints and all FK definitions unchanged. This is consistent with concurrent chat activity, but individual old dynamic row preservation not established. Follow-up per-row comparison request safety-blocked; postdeploy volume equality not reached. Do not report full postdeploy preservation PASS. No rollback or production DB/volume mutation by this work. Fresh backup protected local; no secrets/records in Git. Existing health ok/db ok; live authenticated Chrome chat view/nav present, no new live message sent; new feature live inference and live write NOT_TESTED. API deploy log56/Web9, exception patterns0, Web HTTP79/5xx0, API HTTP stream empty. Duplicate enchanting-success new SHA FAILED, config unchanged. Actual Planner flags false, existing trial enabled, paid/scheduler false. No model activation or external calls. QA local worker/UI stopped, isolated DBs retained. Next continue local batch, typed business tools/claims and durable general context; reconcile postdeploy integrity before next release; team/Dot remain. No independent QA claimed.


## A32 1차 구현
실제 QC/Cal/SR 직접 등록 API, 0017 RecordRegistration, 원본 SHA/채팅 출처/현행 권한/후보 버전 및 기본 검증, 중복 방지, 승인자 null, PENDING_AI, 버전별 REVIEW WorkJob(실행 금지), 독립 검수 대기 자료 별도 UI/조회. 명시 유형 업로드 worker 자동 등록(정상 행만), 채팅 첨부 후보 직접 등록 UI, 업무 기록 direct submit. A31 첨부 조회 tool 추가. 기존 승인 자료/정책 유지(해당 세 종류 사전 승인만 부분 대체), 기존 대기 자동 전환 없음. 신규 5 및 전체 224 backend PASS, tsc/build PASS, 격리 populated 0016→0017 74 tables/12130 rows/195 FK 보존 PASS. 브라우저 실행 요청 안전 검사 BLOCKED. 실제 독립 AI, 관리자/팀장 알림 및 검수 화면, 검수 복구/정정, OQA PNG/동명 선택 업무 복귀, A31 general tool/context/batch/팀/Dot 잔여. 실제 Railway A31 b9a33be 유지: postdeploy 동적 테이블 보존 NOT_VERIFIED 및 실제 0017 검증 전 push/deploy 보류. 기존 QA 증거 local runtime.

## A33 초기 기준점 및 인수인계 상태 (2026-11-29)

### 출처 및 개발 주체
- A33 요구사항 분석, 원문 보존 및 초기 요구사항 매핑: ChatGPT 개발세션에서 수행.
- 보호된 Owner 원문: (보호된 로컬 경로 — 저장소 미포함)
- 원문 SHA-256: a0db64335a28dfdf81dbf33c293bda307d58b5b795a4e1d6d68c9405e351cf79
- 상세 실행 체크포인트: docs/handoff/A33_EXECUTION_CHECKPOINT.md
- 상세 요구사항 맵: docs/handoff/A33_REQUIREMENTS_MAP.md

### A32 기준 코드 및 시험
- Worktree: C:\Users\USER\Labmediline-qa-f09
- Branch: local/f09-stabilization-20261129
- Local HEAD: 684b9b61a2b12b99f077bae9fee59251d697098c
- GitHub wip/mvp-stage1-4 및 Railway API/Web SHA: b9a33becb14552a2e0a398cfd66911968077842b
- A32 신규 backend 시험: 5/5 PASS
- 전체 backend 회귀: 224/224 PASS
- TypeScript 및 Next.js Build: PASS
- migration 0017: 격리 QA DB에서만 검증. 실제 Railway DB revision은 0016.
- A32 Chrome E2E: BLOCKED; 실행 PASS로 보고하지 않는다.
- 총괄 AI 실제 독립 검수: NOT_RUN.

### A33 구현 상태
- A33 원문 보존 및 SHA 검증: PASS
- A33 초기 요구사항 맵/실행 체크포인트 작성: 완료
- A33 코드 구현/시험/커밋/Push/배포: 시작되지 않음
- A33 브라우저 및 Owner QA: NOT_TESTED
- 실제 Gemini Planner: NOT_RUN/BLOCKED
- A33 기준 로컬 코드 HEAD는 A32 baseline 684b9b61...; A33 기능 코드 변경 없음.

### 선행 데이터 보호 차단
- A31 postdeploy 동적 테이블 6개에 대한 row-level PK/fingerprint 보존 확인: NOT_VERIFIED.
- API 원본 저장 볼륨의 postdeploy manifest/hash 검증: NOT_TESTED.
- 실제 Railway DB는 0016. A32 migration 0017은 격리 QA에서만 확인.
- 위 항목을 합성 DB 시험이나 table-level count/hash로 대체하지 않는다. 해소 전 해당 배포를 차단하고 로컬 개발은 지속한다.

### A33 다음 실행 순서
1. A33 요구사항 맵과 공식 정본/STATUS/DECISIONS/QA/인수인계 문서 동기화.
2. WP01/WP02 잔여 구현을 실제 코드와 대조하고, 서비스 데이터 read-only 감사 및 A31 row-level/volume 보존 게이트의 해결 가능성을 확인한다.
3. 기존 CBR 엔진을 AI Planner에 연결하고 원본 근거 팝업 및 A32 자료 상태별 참조를 구현한다.
4. 독립적인 WP04 채팅 스크롤/레이아웃 기능은 안전한 범위에서 구현·시험한다.
5. 각 논리 단위마다 checkpoint, 요구사항 상태, 변경 파일, 시험 증거 및 잔여 차단을 갱신한다.

## A33 WP01/WP02 정적 코드 감사 (2026-11-29) — T01 이전 기준점(역사 기록; T01 갱신은 하단 참조)

WP01/WP02 소스 감사는 read-only로 완료했다. 기능 코드 변경이나 신규 시험 실행은 없었다. 상세 파일·경로·정책 충돌·잔여 조건은 A33_REQUIREMENTS_MAP.md의 WP01/WP02 audit section과 A33_EXECUTION_CHECKPOINT.md를 참조한다.

현재 로컬 HEAD는 A33 정본/인수인계 문서만 반영한 docs-only commit 5da68641b4215f8c76fbfe4b48edbf4f8658eb4a다. 기능 코드 기준 A32 baseline은 684b9b61a2b12b99f077bae9fee59251d697098c로 유지된다. GitHub/Railway에는 Push하지 않았다.

Railway (Railway 프로젝트) production의 API/Web deployment commit b9a33becb14552a2e0a398cfd66911968077842b, 모두 SUCCESS. API volume live 500MB mounted /data/storage, Postgres volume live 500MB mounted /var/lib/postgresql/data. STORAGE_DIR 변수명은 확인했으나 값은 읽지 않았다. 실제 storage_dir mount mapping과 API volume postdeploy hash는 NOT_VERIFIED/NOT_TESTED다.

A31 postdeploy dynamic six tables의 row count가 증가했으나 개별 기존 PK/fingerprint 보존을 확인하지 못했다. 실제 DB revision 0016, migration 0017은 격리 QA 전용. Production DB 행은 이번 감사에서 읽거나 변경하지 않았다. 배포 차단 유지.


## A33-T01 — WP01 Provider-native Tool Calling (2026-11-29)
구현 커밋: 92f54e27b0155dbf205b1da7b4b50682f1a72160; parent bd5c6c0be9041a50361c460bf2a0d2c1e93d0a4d. 기존 R-AI31-02/A33-AI-01/03/04/05에 연결된 실행 세부 태스크이며 새 기능 요구사항을 중복 생성하지 않는다. T01 로컬 구현·검증 COMPLETE, WP01 전체 및 실제 모델은 미완료.
- 기존 17개 서버 Registry 스키마를 정확한 Gemini functionDeclarations/parametersJsonSchema로 변환. 명시적 allowlist, AUTO functionCallingConfig. JSON_PLANNER 호환 경로 유지; GEMINI_NATIVE 별도 protocol, llm_planner_native_enabled 기본 false. Native 실제 호출은 NATIVE_LIVE_BLOCKED (MockTransport만).
- native functionCall 검증 및 기존 executor 연결, 동일 모델 응답 Part 순서/원본 thoughtSignature/선택적 provider ID 유지, 실제 SQL 결과를 functionResponse에 ref와 함께 반환. ID 없는 경우 round/part index/local ToolCall ref 연계. 복수 호출 최대2/round 순차 실행, 기존 최대4 rounds/6 calls/40s trial 상한 유지. DONE/CLARIFY는 기존 서버 계약; native 모드에서 CALL JSON 금지. 최종 READ prose 변경 없음.
- 기존 WorkJob/ToolCall/AgentRun 재사용. 로컬 checkpoint에 실제 모델 응답(이번 시험은 합성), 실행/오류/미실행/폐기 상태, 원본 call/result/ref, progress digest/receipt 기록. 권한 회수 시 user-facing 결과/결정/호출 audit 제거. 재시도 불확실성은 기존 marker/lease/quarantine, checkpoint 자체 지문 변조 검증 강화.
- F06 원본 첫 요청 및 전송된 native transcript 전체 보존, 기존 context.prepare와 exact countTokens/generateContent wire 검증 유지. 동일 실행 자신의 checkpoint digest 변화만 비교 예외(저장 digest는 별도 검증); 다른 현재 맥락 변화는 fail closed. 도구 실패/권한 거부/모호함은 기존 fail closed/NEEDS_INPUT 경로로 종료하고 후속 모델 호출 없음.
- PostgreSQL schema/API/UI/Registry 업무 종류 변경 없음. 승인되지 않은 쓰기/SQL/권한 확대 없음. 신규32/32 + 기존 Gemini17/17 = targeted49/49 PASS(23.38s); 전체 256/256 PASS(103.90s, exit0, dependency deprecation warning1). fresh isolated full12 PostgreSQL 0017/합성 fixtures/Worker. 실제 외부 모델/브라우저/운영 DB/Push/Railway 미실행. 기존 224개 기대값 변경 없음; test_h01_s014 격리 DB allowlist만 추가. QA Worker 종료, DB 보존.
- 실제 provider contract 및 한국어 의도/추론 성능 NOT_TESTED/BLOCKED; 장문 압축된 업무 맥락 복구 일반화, AI 최종 응답, CBR/Web/첨부 업무 전환, UI 및 나머지 WP는 기존 잔여. 신규 tool 등록 시 explicit native allowlist/contract 재검증 필요. 배포 안전 gate 유지. T01에서 후속 태스크 진행 금지.


## A33-T02 — WP01 AI 도구 결과 분석 및 근거 기반 최종 응답 (2026-11-29)
- 실행 주체: Claude Code 클라우드 세션(Owner 2026-11-29 지시로 재지정). 기존 체크포인트의 'ChatGPT 개발세션' 기록과 다르므로 이 단위 결과는 재검증 가능하도록 명령·수치를 남긴다.
- 입력: Owner PC `git archive HEAD`(01a1d01, docs/screenshots 제외, CRLF→LF 정규화) + 미커밋 T02 패치(UTF-8). 복원 후 패치 대상 blob 해시(claims c25c9ad→84b6054, final_response 9f9dd32, runtime e40ec94 등) 일치 확인.
- 환경: 격리 PostgreSQL 18(127.0.0.1:55439/labmediline_qa_f09, migration 0001~0017, 합성 seed), MODEL_PROVIDER=fixture, 실제 Gemini/운영 DB/Push/Railway 미실행. SECRET_KEY 는 시험 세션 환경변수로만 주입(코드·문서 미기록).
- 기준선 재현: T01 기준 전체 256/256 PASS(188.92s) — Owner PC 결과와 일치.
- 수정 1(결함): `llm_planner.Decision.final_response` 필드명이 모듈 `final_response` 를 클래스 범위에서 가려 import 시 AttributeError → 시험 수집 단계에서 Planner 관련 3개 시험 모듈 전체 실패. `FinalResponse` 직접 import 로 수정.
- 수정 2(설계 충돌): 실행 규칙상 실행된 결과는 모두 answer_refs 에 포함해야 하는데(숨김 금지), 검증기는 '서비스리포트만' 요청에서 answer_refs 에 식별 조회가 있으면 차단 → 거래처/장비 식별 후 항상 대체 응답. 인용 제한을 claim evidence_ref 단위로 이동(FINAL_RESPONSE_CLAIM_SOURCE_SCOPE_VIOLATION).
- 보완 3(출처 범위): 등록 도구 17개 전체에 출처 분류표 TOOL_SOURCE_CLASS. COMPANY_DB_ONLY 는 회사 DB 도구만 실행·인용(첨부 OCR 제외, 일정 제안은 실행만), SERVICE_REPORTS_ONLY 는 서비스리포트 인용 + 거래처·장비 식별 실행만. 분류되지 않은 신규 도구는 제한 범위에서 자동 차단(fail closed) — 신규 도구 등록 시 분류표 갱신 필수(T02-20 이 강제).
- 보완 4(비교 분석): COMPARISON 은 서로 다른 레코드여야 함(COMPARISON_SAME_RECORD). '다른 거래처/거래처 간' 서술은 실제 소유 거래처가 2곳 이상, '같은 거래처' 서술은 1곳일 때만 통과.
- 보완 5(A33-AI-05): 최종 응답 누락·검증 실패 시 결정론 응답 앞에 '[제한 모드 · AI 최종 응답 미검증(사유)]' 표시. ai_final_response_success=false 기록 유지.
- 시험: 신규 tests/test_a33_t02_final_response.py T02-01~20(21 실행) 21/21 PASS(31.00s). 전체 백엔드 277/277 PASS(223.11s, 기존 256 기대값 변경 없음, deprecation warning 1). git diff --check PASS, 지정 민감정보 패턴 0.
- 한계: 의미 검증은 구조화 필드·라벨·값·숫자/코드 결속 검사이며 임의 자연어 함의 증명이 아님. 실제 모델이 이 계약(claims/segments)을 얼마나 지키는지 = 대체 응답 비율은 실제 모델 시험 전까지 NOT_TESTED(모의 스크립트로는 측정 불가). 실제 Gemini 무료 등급 사용은 데이터 약관 결정 전 BLOCKED 유지.
- 커밋(세션 로컬): 7aeb492(결함 수정), 3214778(T02 보완·시험), 문서 커밋. Owner PC 반영은 format-patch 로 전달. Push/Railway 없음.
- 다음: Owner 확인 후 WP01 잔여(영속 업무 맥락 일반화, CBR/Web 도구 계약). T02 에서 후속 태스크 자동 진행 안 함.


## 2026-11-29 배포 전환 기록
- A32(0017)+A33 T01/T02 를 GitHub wip/mvp-stage1-4 에 직접 Push → Railway 자동 배포. 운영 DB 0016→0017 은 api 기동 시 자동 적용(백업 없이, ADR-A33-DEPLOY-01 위험 수용).
- 향후 총괄 AI 오케스트레이터를 통한 Owner DB 수정 요청 의도 기록: 05_DECISIONS OWNER-INTENT-A33-ORCH-01 (미구현).
- 운영 AI-first 실제 Gemini 실행 경로 추가(ADR-A33-LIVE-01, 스위치 2개 기본 꺼짐). 시험: 신규 4 + 전체 281/281 PASS(격리 PG18, 네트워크는 MockTransport).
- AI 업무 쓰기 도구 2종(A33-AI-03·A33-ROLE-05·R-DATA32-01): draft_master_change(장비·거래처 정정/교체/신규 장비 → 정정 요청 DRAFT, 정본 무변경, 채팅 카드 확인·관리자 승인), propose_record_registration(첨부 추출 QC·Cal·서비스리포트 후보 등록 가능 여부, 저장은 직원 'DB 직접 등록' 버튼). Native 허용 목록 19개로 갱신. 시험 신규 4 + 전체 285/285 PASS. 주의: 모의 모델(fixture-demo) 문맥 한도 12000 에 장시간 대화 시험이 근접 — 도구 추가 시 PLAN_CONTEXT_BUDGET 재발 가능.


## 2026-11-29 22시 실측(실제 Gemini, 합성 DB — Claude 세션) — Codex 최우선 과제
- 운영 첫 QA 실패 원인: gemini-3.8-flash 503(혼잡)·429(무료 할당량 초과) → AI-first 실패 후 규칙 엔진이 '표시 없이' 답함. 수정: 모든 대체 경로에 '[제한 모드 · AI-first 실행 실패(사유)]' + 화면 배지, 503/429 시 3.6-flash → 3.5-flash-lite 자동 전환(LLM_PLANNER_LIVE_FALLBACK), 운영 경로 thinkingLevel=low, HTTP 읽기 대기 10초 고정 해제, 계획 시간 55초, 서버 형식 보정(참조 누락·CALL 여분 필드, format_normalized 기록), 빈 결과의 결과 필드 인용 허용.
- 남은 핵심 문제(실측): gemini-3.6-flash(low)도 계획 1회 왕복 10~50초 → 2~3회 왕복 시 TIME_BUDGET 초과가 잦음. 3.5-flash-lite 는 1~3초로 빠르나 계획 형식 오류가 잦음(보정으로 일부 해결).
  권장 순서: ① planner_contract 축소(도구 스키마·calendar_state·current_state 중복 제거, 매 라운드 GET models·countTokens 캐시) ② 라운드 수 줄이기(첫 라운드에 필요한 조회를 2개까지 한 번에) ③ 작업 lease(60초) 연장 또는 계획 중 lease 갱신 후 LIVE_SECONDS 상향 ④ 그래도 느리면 운영 기본 모델을 3.5-flash-lite 로 두고 형식 보정 강화.
- 재현 방법: 격리 DB + JOB_LOOP_IN_API=true + LLM_PLANNER_GEMINI_ENABLED/LIVE_ENABLED=true + TEST_AI_ENABLED=true + TEST_AI_USERS=staff.a@demo.local + TEST_AI_GEMINI_API_KEY(키는 Owner 제공, 커밋 금지)로 /api/v1/agent/runs 에 provider=test_gemini 요청. 샌드박스에 HTTPS 프록시가 있으면 gemini_plan 클라이언트(trust_env=False)가 연결 못 함(PLAN_NETWORK_REMOTE_UNKNOWN) — 시험 스크립트에서만 trust_env/CA 패치.
- 로그인 안내 팝업(components/LoginNotice.tsx): 이미지 파일 frontend/public/demo-status.png 가 아직 없음(Owner 가 이미지 제공 예정). 파일이 없으면 팝업이 뜨지 않음.


## ★ 최우선 설계 과제 — 하네스 결합형 실행 구조 (Owner 2026-11-29 22:40 지시 요지)
Owner 원문 요지: "규칙 엔진은 다 AI 에이전트를 만들기 위한 하네스인데 규칙 엔진과 AI 가 따로 논다. Sonnet 이 규칙 엔진에 근거해서 움직이듯 Gemini 도 규칙 엔진에 근거해서 응답해야 한다. 지금은 서로 분리되어 있다. Gemini 응답이 너무 느리다."

문제(현재): 'AI-first 계획 루프(매 왕복 대형 계약 재전송, 2~3 왕복, 무료 Gemini 10~50초/회)' 또는 '실패 시 규칙 엔진 단독 응답'의 양자택일. 일정 처리기(schedule_runtime.handle)·특이사항·정정 등은 Gemini 를 거치지 않고 규칙 엔진이 최종 답을 낸다.

목표 구조:
1. 하네스 선처리(결정적·빠름): 권한, 거래처/장비/직원 식별(identify·planner), 날짜·기간·범위 해석(schedule_runtime 파서), 직전 대화 맥락(calendar_state·task·entities) 복원, 질문 유형별 필수 조회 실행(기존 tools 함수). 결과를 'harness_context'(식별 결과·조회 결과 ref·모호점·해석 근거)로 구성. 최종 답은 만들지 않는다.
2. AI 판단·응답 1회: Gemini 에 harness_context + 대화 + 짧은 도구 목록을 보내 판단·답 작성. 하네스 해석이 틀렸거나 부족할 때만 추가 도구 요청(최대 1 라운드). 응답은 T02 final_response 계약(또는 대화형 + verifier).
3. 하네스 후처리: final_response 검증(T02), 쓰기는 draft_master_change/propose_schedule/propose_record_registration 카드, 감사 기록. 검증 실패 시 하네스 조회 결과를 [제한 모드]로 표시.
- 규칙 엔진은 '해석 초안·근거·안전장치'이며 최종 판단자가 아니다(A33 §3 AI-first 와 정합: AI 가 하네스 결과를 보고 판단·수정).
- 인사·일반 질문은 하네스 조회 없이 Gemini 1회(현 GENERAL 경로) — 계획 루프에 넣지 말 것(캡처: 'gemini 대답해봐'가 REQUIRED_READ_NOT_COMPLETED 로 실패).
- 성능 목표: 일반 업무 질문 1 Gemini 호출, 3.6-flash 약 10초 / 3.5-flash-lite 2~3초. 매 라운드 GET models·countTokens 반복 제거(캐시), 계약에서 미사용 도구 스키마 제외.
- 재사용: llm_planner.run_loop(rule_plan·initial 인자가 이미 존재 — A31 에서 의도적으로 비워 둔 것을 하네스 결과로 채우는 방향), test_ai 대화 경로, schedule_runtime 파서(최종 응답 생성부만 분리), final_response 검증기.
- 완료 기준: 캡처 시나리오(다음주 전체 직원 일정 → '삼성탑내과와 신우내과는 누구 스케줄?' 같은 후속)에서 Gemini 가 직전 결과를 근거로 담당자를 답하고, 실행 경로 배지가 'Gemini(하네스 근거)'로 표시되며, 평균 응답 15초 이내(3.6-flash).
- 임시 운영: 느리면 Owner 가 LLM_PLANNER_LIVE_ENABLED=false 로 기존 Gemini 대화 경로(빠름) 사용 가능 — 단 일정 처리기는 여전히 Gemini 미경유.


### ★ 추가(Owner 2026-11-29 22:50): 일정 조회·등록도 Gemini 가 규칙을 파악해 직접 수행
Owner 원문 요지: "일정 조회 등록들도 gemini 가 자체적으로 규칙엔진의 룰을 파악해서 직접 해야 하는데."
- schedule_runtime.handle 이 자연어를 해석해 최종 답을 내는 경로를 AI 경로에서 제거한다. 날짜·기간·범위·부서·담당자 해석은 Gemini 가 하고 get_schedule / 일정 등록 도구를 직접 호출한다.
- 규칙(주 시작=월요일·KST, '다음주'=다음 월~일, VISIT 는 당일·거래처 필수, 유형 VISIT/CONTACT/ETC, 담당자는 team_members ID, 본인/팀/부서 범위, 권한 밖 일정 비노출)은 도구 설명·planner 계약의 짧은 규칙 요약으로 Gemini 에 제공한다. 기존 파서는 '해석 힌트'로만 제공 가능(최종 판단은 Gemini).
- 하네스는 도구 실행 시 검증만 하고 위반 사유를 Gemini 에 반환 → Gemini 가 재질문/수정(최대 1 라운드).
- 등록 정책(PROPOSED, Owner 확인 대기): 본인 신규 일정은 Gemini 가 바로 저장(확인 단계 없음, 답변에 등록 결과·되돌리기 제공 — 과거 Owner 지시 '일정 잡아달라면 대시보드에 바로 공유'와 일치). 타인 일정 변경·취소·일괄 변경은 기존 확인 절차 유지(A33 §18.2).
- 완료 기준: '다음주 전체 직원 일정 알려줘' → '그 두 일정은 누구 담당이야?' → '다음주 수요일 ○○병원 방문 잡아줘(담당 ○○)' 3문장을 Gemini 가 직전 맥락을 유지하며 처리하고, 배지가 'Gemini(하네스 근거)'.

## 2026-11-30 A33 하네스 근거 대화·일정 실행

- 허용된 Gemini JSON 경로가 장비 집계와 일정 후속 조회에 DB 근거를 준비한다. 추가 도구 요청은 한 라운드로 제한한다. 승인된 운영 실행에서 모델 사양을 재사용하며, 전송 본문이 달라지면 Gemini 토큰 수를 다시 확인한다.
- 장비 집계는 권한 범위의 활성 장비와 거래처를 각각 계산한다. `7180` 모델 표기와 근거 없는 수량은 검증에서 별개로 처리한다. 기존 장비 정본과 DB 스키마는 유지한다.
- 일정 등록·변경·취소를 감사 기록과 통지에 연결했다. 종료 일정·휴가 및 여러 담당자에게 영향을 미치는 일괄 요청은 확인 후 저장한다. 요청자와 관련 담당자의 원복은 최신 변경 이력 및 권한을 재확인한다.
- 실제 Gemini, 응답 시간 목표, Railway 상태 및 Owner 실사이트 시나리오 판정은 보류한다.
- 최종 회귀는 PostgreSQL 18 격리 합성 DB에서 309/309 통과했다. Gemini 네트워크 응답은 MockTransport로 대체했다. 장비 집계, 일정 후속 질의, 권한 회수 후 응답 차단, 저장 전후 취소 경합을 포함한다. 프런트엔드 타입 검사와 프로덕션 빌드도 통과했다.

## 2026-11-30 Claude Code 인계 재확인 (상세: `CLAUDE_EXECUTION_CHECKPOINT.md`)
- 기준 HEAD ebe56c8. 격리 PostgreSQL 18.7 합성 DB에서 기준선 309개 재현: 1차 304 PASS/5 FAIL(수입 worker 미기동 환경 원인), worker 기동 후 해당 5건 PASS → 309/309. 프런트엔드 tsc·next build PASS.
- 판정: T01/T02 = IMPLEMENTED·MOCK_PASS·LOCAL_PASS(실호출 LIVE 미검증). Codex 후속(하네스 근거 채팅·장비 맥락·일정 쓰기/알림/원복) = IMPLEMENTED·LOCAL_PASS, Railway SHA/DB revision은 이 세션에서 미확인. OWNER_ACCEPTED 없음.
- T03~T16: 저장소에 정의 없음(원문 미확보) — 추측 번호 생성 안 함, WP01~WP10 ID로 추적.
- C01(WP01 권한): 규칙 경로 과거 답변이 권한 회수 후 재노출되던 결함 수정.
- 신규 클라이언트 요구 A34(전 부서 업무 기록 구조화·KPI) 추적표 등록. 공통 활동 테이블 부재 → migration 0018 필요(배포 전 Owner 백업 gate).

## 2026-12-02 직접 AI 채팅(Gemini) 웹 검색 체크박스 불일치 수정 (로컬, 미배포)
- 원인: 체크박스는 세션 설정(`PATCH /api/sessions/{id}` → settings.web_enabled)으로 저장·서버 도달까지 정상이었으나, `direct_agent.run` 이 `provider == "claude"` 일 때만 웹 검색을 켰다. Gemini 경로에는 웹 검색 도구가 전혀 없었고 시스템 지침이 "웹 검색은 지금 연결되어 있지 않다"로 고정되어 모델이 그대로 답했다. 기존 `gemini_grounding.py` 는 MockTransport 전용(실호출 차단)이었다.
- 수정: `app/harness/gemini_web.py` — Gemini 경로에 `web_search` 도구(외부 공개 웹, 회사 DB 아님). 대화·DB 결과 없이 서버가 정제한 질의만 Gemini Native `generateContent` + `google_search` 로 별도 호출(OpenAI 호환 엔드포인트는 google_search 미지원 — 실제 400 확인). 결과는 "웹검색 결과"로 출처(제목·URL·근거 문장)와 함께 모델에 전달, `web_search_requests/web_sources` 기록, 외부 자료 탭·말풍선 상태 표시. 실패·결과 없음·민감정보 차단·상한은 "검색 실패/결과 없음"으로 명시. 체크박스 끔/내부 DB 전용/서버 미활성은 각각 다른 지침·표시.
- 활성 조건(기본 꺼짐, PROPOSED): `GEMINI_WEB_SEARCH_ENABLED=true` + 기존 Gemini 키. 검색 모델 `GEMINI_WEB_SEARCH_MODEL`(기본 gemini-2.5-flash-lite — 공식 요금표 2026-12-02: 3.x 무료 등급 grounding Not available, 2.5 Flash-Lite 무료 등급 500 RPD). 상한 `WEB_SEARCH_MAX_PER_RUN`(2), `GEMINI_WEB_SEARCH_DAILY_LIMIT`(100/조직/일).
- 검증: `tests/test_gemini_web_search.py` 8 PASS(MockTransport). 실제 grounding 호출은 이 클라우드 환경 프록시가 Native API 키 헤더를 주입하지 않아 NOT_TESTED. 운영 무료 등급 여부는 Owner 확인 필요.

## 2026-12-03~12-07 요약 (Claude Code, 운영 배포 `cfc5ab0`)

### 12-03~12-04 (배포 `146eb10`→`8703a89`)
- P1 안정화: SR 정본 중복 수정(R2), 칩 HTML 비영속·웹 결과 Raw 3개월 미리보기, 그라운딩 결과의 타인·검수·Hermes·기억 유입 차단(R3·R4), PG18 매일 논리 백업·해시 검사·주 1회 분리 복원 시험, S4 운영 읽기 전용 조사(충돌 0). Owner 결정 8건(ADR-OWNER-20261203-B).
- P2 Hermes: 작업별 선택 로딩 읽기 도구(검수·차단·직접등록·독립검수·CBR·일일 보고), 업무 채팅 검수, 제한된 자율 정정·되돌리기(기본 꺼짐, OD-09 게이트).
- 전수 감사(코드 수정 없음, `7010bc1`): 중단 이력·요구사항 완전성·회귀 범위·복구 목록 → `RECOVERY_WORK_LIST.md`.
- Owner 인터뷰 11~16 기록(Owner 커밋 `21586b4`..`e2c94a4`).

### 12-07 Owner 결정 반영 (`5a5d402`, `cfc5ab0`) — ADR-OWNER-20261207
| 결정 | 구현 | 상태 |
|---|---|---|
| 거래처 DB 권한 전 직원 허용, 변경 내역은 Hermes 가 Owner 에게 보고 | `security.allowed_customer_ids`(설정 `ALL_STAFF_ALL_CUSTOMERS`, 기존 범위 행 보존), Hermes `recent_db_changes`·일일 보고 `staff_db_changes` | LOCAL_PASS · DEPLOYED |
| 기억·맥락 최대(개수 제한 없음) | 대화 이력 전체(모델 입력 한도 초과 시 오래된 것부터 생략하고 안내 문구), 개인 기억 전체·Hermes 전달 요약, 확인한 거래처 이어짐, `save_personal_memory` | LOCAL_PASS · DEPLOYED |
| 도구 결과 글자 수 제한 없음 | `direct_agent._compact` 무절단 | LOCAL_PASS · DEPLOYED |
| 웹검색 결과 유입 허용(직원 승인) | 답변 끝 "사내 DB로 저장할까요?" → 승인 다음 차례에만 `save_web_finding` → 'Hermes 검수 대기'(거래처 특이사항 비활성 / 공용 지식 비검색) → Hermes `web_check` 재검색 OK 시 반영(특이사항은 팀장 승인 대기), 불일치 시 미반영, 결과를 직원 대화에 알림. `search_shared_knowledge` | LOCAL_PASS · DEPLOYED |
| 사실 검증 | (A·B·C 로 변경) 웹검색 답변만 Hermes 비동기 이중 검수(Gemini 출처 + web_check + Hermes 자체 검색, 배지 'Hermes 웹 이중 검수'). 내부 DB 답변 자동 검증은 설정으로만 | LOCAL_PASS |
| 직원 AI가 맥락을 못 찾으면 Hermes 가 대신 찾음 | `ask_hermes` → 작업 큐 `HERMES_DELEGATE` → 'Hermes 답변' 메시지 | LOCAL_PASS · DEPLOYED |
| S-014 복구 이유 설명·회귀 | 직접 에이전트 기준 회귀 시험(`test_owner_20261207.py`) — 서버 보장 범위만, 10개 조건 전체 추적은 미완 | PARTIAL |
- 시험: `tests/test_owner_20261207.py`(N1~N4·DB 답변 검증·web_check·S-014). Hermes·Gemini 응답은 fixture/MockTransport — 실제 Hermes 검증·위임 응답은 Owner 실사이트 확인 필요(NOT_TESTED).

### 알려진 위험·제약 (12-07)
1. Gemini 그라운딩 약관: 유료 등급도 검색 결과로 데이터베이스 구축 금지. 직원이 1건씩 승인한 결과만 저장하도록 제한했으나 허용 범위에 '가까운' 수준 — 저장량이 커지면 법무 확인 권장.
2. Hermes 검증·위임으로 Claude Pro 사용량 증가, Hermes 동시 처리 1건이라 결과가 늦게 붙을 수 있음. `HERMES_VERIFY_ENABLED=false` 로 끌 수 있음.
3. 대화 이력 전체 전달로 긴 대화에서 Gemini 지연·429 가능.
4. Hermes 답변·검수 결과는 화면 새로 고침 후 표시(실시간 아님).
5. 결정됐지만 미구현: 인터뷰 16(일정 추천·제안 도구 채팅 연결), 인터뷰 15(공동 수행자 KPI), S-014 10개 조건 전체 추적, AF-08(Owner 결정 필요). AF-01 은 전 직원 권한으로 생략.

## 2026-12-08 매뉴얼·지침서 수입 1단계 수정 (파일럿 한글 PDF 10건 기준선 → 수정) — 로컬 작업 트리, **미커밋·미Push·미배포**
배경: Owner 요청으로 한글 지침서·사용자 매뉴얼 파일럿(실자료 PDF 10건, 저장소 미포함·로컬 스크래치 전용)에 현재 수입·검색 파이프라인을 돌려 기준선 측정 후 1단계 수정(Owner "권장안대로 1단계 수정 진행" 승인). migration 없음.

| 항목 | 기준선(수정 전) | 수정 후 | 판정 |
|---|---|---|---|
| 처리 성공 | 10건 중 9건(빈 페이지 1쪽 때문에 57쪽 문서 전체 FAILED) | 10건 모두 처리, 빈 페이지 4쪽은 `text_source=BLANK`(오류 아님·검색 조각 미생성) | LOCAL_PASS |
| 자동 검증 통과 | 5건(4건은 잘못 잡힌 버전 문자열로 HAL-01 차단) | 10건 모두 VERIFIED·승인 10/10(버전칸 수동 비움 0건) | LOCAL_PASS |
| 모델 인식 | 0/9 | 승인된 Master 모델 기준 7건(본문 앞 5쪽, 경계 일치, 하이픈 변형 흡수). 놓친 3건은 원문 앞쪽에 모델명이 없는 경우(추측 안 함) | LOCAL_PASS · 한계 있음 |
| 문서 버전 | 쓰레기 값("No." 등) | 근거 쪽·줄과 함께 숫자 포함 토큰만(없으면 비움) | LOCAL_PASS |
| 구버전(SUPERSEDED) 오표시 | 9건 중 8건 | 0건(`cbr.recompute_validity` 근거 없는 대체 금지) | LOCAL_PASS |
| 검색 적중(같은 17질의, limit 3, 문서/쪽) | 문구 4·1 / 핵심어 11·7 / 자연어 2·0 | 문구 17·17 / 핵심어 15·12 / 자연어 15·13 | LOCAL_PASS · **낙관적 수치**(질의를 문서 본문에서 뽑음, 실제 직원 질문 적중률 아님) |

변경: `ingest/ocr.py`(`is_blank_image`, BLANK), `ingest/worker.py`(BLANK 허용·전 쪽 빈 문서는 재시도 없이 실패), `integration.py`(`detect_manual_models`·`detect_manual_version`·빈 조각 제외), `cbr.recompute_validity`(모델 없는 문서끼리 비교 금지·시점 근거 없는 문서는 대체 금지·같은 시점은 대체 금지), `harness/tools.py`(`search_manuals`: 검색어 일치 수 순위·모델 필터를 limit 이전에 SQL 로·LIKE 와일드카드 이스케이프·한국어 조사 변형·일치 위치 발췌·문서당 2쪽 우선·구버전 감점·모델 명시 일치 동점 우선·models/validity_status 반환), `frontend/components/SourceViewer.tsx`(BLANK 라벨).
시험: `tests/test_pilot_manual_stage1.py` 24건(합성 데이터, 별도 합성 org, 실제 worker·OCR 종단 포함). 기존 코드로 실행하면 모델 필터 시험이 EMPTY 로 실패함을 확인. 전체 회귀: seed 직후 격리 PG18(`labmediline_qa_full12`) backend **398 passed**, frontend `tsc --noEmit` 통과. **`next build` 는 이번 변경 범위가 작아 미실행** — Push 전 지침의 전체 시험+tsc+next build 요건에 따라 Push 직전 실행 필요.

알려진 한계·결정 필요(Owner 미승인 사항은 확정 아님):
1. **검색에서 SUPERSEDED 제외는 보류**하고 감점·표시로 대체했다. 문서 계보(같은 매뉴얼의 개정판) 정보가 없어서, 같은 모델의 다른 종류 문서가 구버전으로 오분류되면 검색에서 정상 문서가 사라질 수 있다. 제외하려면 계보 필드(예: 문서 시리즈 ID) 설계가 선행되어야 한다.
2. `recompute_validity` 는 합성 seed 의 "구버전 매뉴얼 ↔ 신규 SOP" 종류 간 대체를 그대로 유지한다(기존 시험 전제). 실데이터의 서로 다른 종류 문서(사용자 매뉴얼·서비스 매뉴얼)가 같은 모델·서로 다른 개정일이면 여전히 대체될 수 있다.
3. 모델명은 표지·앞 5쪽에서만 찾고 파일명은 쓰지 않는다. 앞쪽에 모델명이 없는 문서는 검수 화면에서 사람이 입력해야 한다. 제목 추출(1쪽 첫 줄)은 미개선 — 1쪽 첫 줄이 화면 캡처 설명·파일 번호·번역 안내 문구 같은 값이면 그대로 제목이 된다(승인은 되지만 검색 결과 제목이 부정확, 파일럿 10건 중 다수).
4. 미지원: doc·hwpx·pptx 수입 경로, 폴더 경로 보존 일괄 등록 도구, 50MB 초과 파일, 2단계 색인(pg_trgm/tsvector, migration 필요 → Railway 백업 선행). HWP·docx 는 아래 확장 절 참조.
5. 제조사 매뉴얼의 저작권·재배포 범위 확인 전에는 회사 자료로 적재·검색 제공을 운영에 열지 않는다(파일럿은 로컬 격리).

### 12-08 확장: HWP·DOCX 직접 텍스트 추출 (Owner "HWP·docx까지 파일럿 확장해줘") — 로컬 작업 트리, **미커밋·미Push·미배포·migration 없음**
설계: OCR·PDF 변환 없이 원문 텍스트를 직접 추출(운영 Docker 에 변환기 없음). 쪽 개념이 없으므로 문단 경계의 약 1800자 **구간**을 `pages` 행으로 저장(`text_source`=`DOCX_TEXT`/`HWP_TEXT`, `ocr_engine=office-extract`, 이미지 없음). 검색 결과는 `source_format`·`locator`("본문 N번째 구간(원본 쪽 번호 아님)")를 함께 줘 AI 가 "N쪽"으로 인용하지 않게 한다. 신규 의존성 없음: 표준 라이브러리 CFB 읽기(olefile 설치가 자동 모드 분류기에서 거부되어 직접 구현, 시험 환경 olefile 0.47 과 626개 스트림 바이트 단위 일치 확인) + `_safe_xml`(DTD/ENTITY·비 UTF-8 거부, defusedxml 대체).
변경: 신규 `ingest/office.py`, `ingest/worker.py`(`_extract_office_pages`/`_ocr_pages` 분리), `ingest/storage.py`·`datatypes.py`(MANUAL 형식에 docx·hwp)·`api/imports.py`(등록 시 내용 검사 `office.sniff`, 확장자만 바꾼 파일 REJECTED)·`api/attachments.py`(채팅 첨부는 docx·hwp 거부), `harness/tools.py`(`source_format`·`locator`), 프론트 `integration/page.tsx`(accept)·`SourceViewer.tsx`(텍스트 전용 표시).
시험(합성만): `tests/test_pilot_office_formats.py` 36건 + `tests/office_synth.py`(합성 CFB·HWP·DOCX 생성기, olefile 로 교차 검증) + `tests/test_pilot_manual_dup.py` 4건(DUP-01). 시험이 잡아 고친 결함 2건: HWP 이미지 수가 BinData 저장소 항목까지 세어 1개 많음, `_split_long` 이 3000자 초과 문장을 앞선 문장보다 먼저 내보내 본문 순서가 뒤바뀜. 전체 회귀 seed 직후 격리 PG18 **438 passed**(기존 398+36+4), `tsc --noEmit` 통과(DUP-01 수정 전 실행·프론트 무변경), `next build` 미실행. 시험 절차 주의: seed 직후 `git checkout -- fixtures` 를 먼저 하면 `test_rv01_audit` 중복 파일 시험이 실패한다 — 전체 시험을 끝낸 뒤 되돌린다.
실자료 파일럿(격리 DB·로컬 전용): HWP 21건·docx 6건 전체 파이프라인(.doc 1건은 범위 밖 제외) — **처리 27/27, 자동 검증 VERIFIED 27/27**(건당 0.1초 내외), 한자 잡음 2개 문서에서 합계 40자(약 56만 자 중). 모델 인식 16/27(본문에 모델이 없는 일반 지침은 비움, 추측 안 함). **문서 버전 0/27 은 추출 실패가 아니라 문서에 버전 표기가 없는 경우가 대부분**(앞 5개 구간 점검: "시행"·"Review" 같은 일반어만 일치, 개정 이력표 포함 문서 1건·"버전 정보" 표제 1건). docx 머리말·꼬리말·각주 파트는 6건 모두 비어 있어 누락 없음, HWP 머리말·꼬리말은 본문 레코드 평탄 스캔에 포함될 가능성이 있으나 미검증. 제목은 1행 그대로라 회사·부서명이나 "지침서" 같은 일반어가 되는 경우가 많음(PDF 와 같은 한계, 미개선).
**DUP-01 변경(Owner 2026-12-09 결정 "본문까지 비교")**: 이전 규칙(제목·버전 동일이면 차단, 버전 NULL 끼리도 동일)은 실자료 27건 중 12건을 오탐으로 막았다(막힌 문서들의 본문 유사도 0.00~0.23). 새 규칙: 제목·버전이 같고 본문 유사도(공백 제거 후 8자 조각 Jaccard, `integration.body_similarity`) `DUP_BODY_SIMILARITY=0.8` 이상일 때만 차단하며 이미 승인된 자기 자신은 제외한다(이전에는 승인된 문서마다 자기 자신을 중복으로 표시). **임계값 0.8 은 PROPOSED**: 실자료에서 서로 다른 문서 쌍의 최대 유사도 0.73, 실질 중복 쌍 0.95 이상. 결과: 승인 **25/27**, 남은 2건은 다른 문서와 본문이 95~96% 같은 실질 중복이라 새 규칙도 차단(사람이 같은 문서로 볼지 결정). 비교할 본문이 없으면(None) 이전처럼 제목·버전만으로 판정.
검색 적중(실자료 승인 HWP·docx, 같은 방식의 20질의 = 10문서×2구간, limit 3, `PYTHONHASHSEED=0` 고정·재현 확인; 질의를 같은 본문에서 뽑은 **낙관적 수치**): 본문 문구 그대로 문서·구간 20/20·20/20, 핵심어 2개 16/20·16/20, 자연어 질문 14/20·12/20. 자연어 미적중의 원인은 미규명.
**원격 병합 예행(미병합)**: `origin/wip/mvp-stage1-4` 가 17커밋 앞서 있고(운영 DB revision 0020), 임시 작업 폴더에서 3-way 적용 시 충돌은 `datatypes.py` 한 곳(원격이 바로 아래 줄에 COMPARISON 항목 추가)뿐이며 `tools.py`·`integration.py` 등은 자동 병합된다. 푸시 전 최신 원격과 병합하고 전체 시험을 다시 돌려야 한다.
알려진 한계: 문서 안 이미지의 글자 미추출(이미지 수는 stats 로 기록), docx 머리말·꼬리말·각주 미추출, 암호·배포용·DRM HWP 는 UNSUPPORTED_FILE 로 실패 처리, .hwpx·.doc 미지원, 제목 추출 미개선, 제조사 자료 저작권 확인 전 운영 적재 금지.

### 12-09 매뉴얼 제목 추출 개선 (Owner "제목 추출 개선부터 진행") — 매뉴얼 파일럿 세션 작성, 총괄 세션이 패치로 받아 병합·배포(migration 없음)
문제: 제목을 1쪽(DOCX·HWP 는 첫 구간) 첫 줄 그대로 썼다. 실자료에서 첫 줄이 회사·부서명, 양식 문구, 문장 조각, 여러 지침서가 공유하는 표지 문구가 되어 검색 결과를 제목으로 구분할 수 없었다.
변경 `integration.extract_manual_title`(PROPOSED·결정론, LLM 없음): 첫머리 14줄에서 회사·부서·연락처·양식 문구·문장은 건너뛰고, 목차·장·번호 항목·표·버전·날짜 줄에서 멈추며, 남은 줄을 최대 3개 ` · ` 로 합친다. 고를 줄이 없으면 이전처럼 첫 줄. 모든 조각은 원문 줄의 부분 문자열이라 HAL-01 근거 검증을 통과한다. `search_manuals` 결과에 원본 파일명 `source_file` 추가.
효과(실자료, 파일럿 세션 격리 DB): HWP·docx 27건에서 서로 다른 제목 15→21개, 같은 제목 최대 7→3건, 승인 25/27.
시험: `tests/test_pilot_manual_title.py` 12건(합성). 한계: 첫 쪽이 본문부터 시작하는 안내서·기계번역 표지·OCR 이 표지를 조각낸 문서는 여전히 부정확(실자료 37건 중 4건) — 검수자가 수정하거나 `source_file` 로 구분.

