# A33 요구사항 추적 상세표 — Owner 원문 기준

- 기준일: 2026-11-29 KST
- 원문 보호 경로: (보호된 로컬 경로 — 저장소 미포함)
- 원문 SHA-256: a0db64335a28dfdf81dbf33c293bda307d58b5b795a4e1d6d68c9405e351cf79
- 원문 크기: 53,988 bytes / 1,956 lines / 본문 §0~§26
- 기준 코드 HEAD: 684b9b61a2b12b99f077bae9fee59251d697098c
- 실제 Railway API/Web SHA: b9a33becb14552a2e0a398cfd66911968077842b / DB revision 0016
- 원칙: 이 표는 원문을 대체하지 않는다. Owner 원문은 로컬 보호 경로에 보존하고, Git에는 비식별 정책 요약과 요구사항 ID만 반영한다.

## 상태 규칙

CONFIRMED = Owner 요구 확정. PARTIAL = 일부 구현/시험. NOT_IMPLEMENTED = 코드 미구현. NOT_TESTED = 요구 QA 미실행. BLOCKED = 안전·환경·권한 차단. OWNER_DECISION_REQUIRED = Owner가 세부를 확정하지 않은 권한/운영 정책. SUPERSEDED = A33이 명시적으로 대체한 범위만 변경한다.

모든 A33 항목은 baseline 기준 구현 커밋 없음, 배포 없음이다. 아래 테스트명은 PLANNED인 경우 미작성·미실행이며, 기존 테스트만 실제 증거로 인정한다.

## WP01 — AI-first Runtime 및 영속 업무 맥락

| ID | 원문 위치 | 기존 의존성 | 구현 대상 및 완료 조건 | 상태 / 시험 / 잔여 |
|---|---|---|---|---|
| R-AI31-01 | §3, lines 149-176 | A31, R-AGENT-01 | 자연어 업무 요청이 Planner에 먼저 진입하고 규칙은 하네스/도구로 사용 | PARTIAL; DEMO/MOCK 시험만, 실제 Planner 비활성 |
| R-AI31-02 | §3.1, 177-212 | R-AGENT-01, R-CHAT-01, R-PA-04 | 고객·장비·일정·메모리·Master·서비스·QC/Cal·CBR·OCR·업무·승인·웹/지도 도구를 기존 Registry에 연결 | PARTIAL; read tools와 일정 일부만 연결 |
| R-AI31-03 | §3.2, 213-248 | R-CTX-01~07, R-F06-01/02, R-WORK-01 | 목표·지시·거래처·장비·직원·부서·일정·리포트·첨부·범위·선택·실행·승인·다중 목표를 재접속/압축/재시작 후 복원, 최신 권한 재검증 | PARTIAL; 일반 복수 목표·장기 복원 QA 잔여 |
| A33-AI-01 | §3, 149-176 | R-AI31-01/02 | 인증→맥락→의도/계획→도구 선택→서버 검증→실행→결과 분석→완료 검증→AI 최종 응답, 각 단계 ID·근거·상태 연결 | CONFIRMED / PLANNED test_a33_ai_pipeline |
| A33-AI-02 | §3, 149-176 | R-AI31-01, R-QUAL-02 | 규칙 엔진 선응답으로 AI Planner 우회 금지, 기존 규칙/검증 기능 보존 | CONFIRMED / 라우팅 회귀 미실행 |
| A33-AI-03 | §3.1, 177-212 | R-AI31-02 | 기존 업무 Tool Registry 전체 typed schema·권한·결과·오류·추가 호출·최종 응답 연결 | CONFIRMED / 도구별 연결 PARTIAL |
| A33-AI-04 | §3.3, 249-280 | R-WEB-REAL-02, R-AGENT-01 | Gemini Planner는 모델/API·무료조건·약관·입력 데이터·예산·Tool Calling·한국어 품질 확인 후 활성화 | CONFIRMED / BLOCKED; 실제 호출 미실행 |
| A33-AI-05 | §3.3, 249-280 | R-AI31-04/08 | Mock/DEMO/제한/실제 추론을 구분하고 실제 추론 없이 성공 주장 금지 | CONFIRMED / PARTIAL |

## WP02 — A32 첨부 분석 및 직접 등록 완성

| ID | 원문 위치 | 기존 의존성 | 구현 대상 및 완료 조건 | 상태 / 시험 / 잔여 |
|---|---|---|---|---|
| R-DATA32-01 | §2.1-2.2, 81-148; §20.4, 1527-1564 | A32, migration 0017 | QC·Cal·서비스리포트 정상 자료 실제 업무 테이블 저장, 원본/출처/권한/중복/기본 검증 | PARTIAL; A32 5/5 신규·224/224 backend, Chrome 미실행 |
| R-DATA32-02 | §2.2, 115-148; §7, 673-744 | A32 | 등록/검수 상태 분리. 미검수는 상태표시 후 참고 검색/열람 가능하되 확정 통계/확정 기술 판단에는 무조건 사용 금지 | PARTIAL; A32는 CBR 전면 제외, A33 §7이 검색/참고 제외만 부분 대체 |
| R-DATA32-03 | §2.2, 115-148; §14, 1071-1090 | A32, WorkJob | 버전별 독립 검수 큐, dedupe·최신성·재시도·재시작·권한 재검증 | PARTIAL; 큐만 생성, reviewer claim 차단 |
| R-DATA32-04 | §2.2, 115-148; §14; §20.4 | A32 | 원본/채팅/OCR/개인 AI 해석/실DB/Master/이력 독립 대조, 이상 근거 알림, 업무 데이터 read-only | NOT_IMPLEMENTED; 총괄 AI 미연동 |
| R-DATA32-05 | §2.2, 115-148; §8, 745-788 | A32 | 기존 승인 대기 자료를 원본·등록자·이력·상태별 분류, 일괄 승인/삭제 금지 | NOT_TESTED; 소급 전환 없음 |
| R-DATA32-06 | §2.2, 115-148; §20.4; §22 | A32, A31 data gate | PNG→OCR→거래처 선택→Cal 등록 전체 E2E와 운영 migration gate | BLOCKED/NOT_TESTED; Chrome blocked, 실제 DB 0016 |
| A33-ATT-01 | §2.2, 115-148; §3.1, 177-212 | R-DATA32-01, R-CHAT-ATT-01 | PNG/JPG/PDF/Excel 첨부 우선 분석, OCR/표 추출 상태 실제 표시 | PARTIAL; get_session_attachments 존재, 전체 포맷 QA 잔여 |
| A33-ATT-02 | §2.2, 115-148; §19, 1389-1422 | R-H01-01, R-F06-01/02 | 동명 거래처 선택 후 최초 첨부 업무/목표/ID로 복귀, 장비 목록만 답하고 종료 금지 | NOT_TESTED; test_a33_attachment_context_resume 계획 |
| A33-ATT-03 | §2.2, 115-148; §20.4 | R-DATA32-01/02 | 원본·추출·DB 값 연결, 페이지/행/좌표/첨부/메시지/후보/업무 ID 보존, 미확인 추정/중복 금지 | PARTIAL; A32 기본 provenance 존재, OCR 위치 및 소비 경로 감사 잔여 |

## WP03 — 서비스리포트 감사, CBR 및 원본 근거

| ID | 원문 위치 | 기존 의존성 | 구현 대상 및 완료 조건 | 상태 / 시험 / 잔여 |
|---|---|---|---|---|
| A33-CBR-01 | §4.1-4.2, 283-336 | R-CBR-01, R-AI31-02 | “검색해” 지시 없이도 자연어 장애 상황을 파악해 실제 DB 검색 | PARTIAL; 규칙 CBR 경로, LLM Planner 연결 미완료 |
| A33-CBR-02 | §4.2-4.4, 295-424 | R-H01-01, R-DATA-02 | Master/별칭 기반 정확 거래처·장비·모델 ID, 동명 확인, 7180 측정값 오인 및 부분 번호 매칭 방지 | PARTIAL; resolver 검증 필요 |
| A33-CBR-03 | §4.4, 393-424 | R-CBR-01 | 동일 거래처/장비/증상→타 거래처 동일 모델/증상→동일 모델 유사→관련 모델 순 검색, 범위 확장 표시 | PARTIAL; 기존 SQL CBR, 우선순위 전체 미검증 |
| A33-CBR-04 | §4.4-4.5, 393-482 | R-CBR-01, R-QUAL-01 | 누수/물샘/액체 누출 등 동의어·유사 증상 검색, 특정 문장 regex에만 의존 금지 | PARTIAL; 사전/키워드 존재, semantic QA 미실행 |
| A33-CBR-05 | §4.5, 425-482 | R-CBR-01, R-QUAL-01 | 전체 통계/분모/해결률은 SQL 전체 조건, Top-K 결과를 통계 분모로 사용 금지 | PARTIAL; SQL aggregate 존재, 상태별 활용 필터 잔여 |
| A33-CBR-06 | §4.6, 483-530 | R-CBR-01, R-F05-01/02 | 서비스 완료≠문제 해결, 후속 기록 없음≠재발 없음, 복합 조치의 인과 귀속 금지, 미확인 표시 | PARTIAL; 모델 필드 존재, 전 유형 근거 QA 잔여 |
| A33-CBR-07 | §7, 673-744 | R-DATA32-02 | 직접 등록/검수 대기 자료를 상태표시 후 참고 검색·열람, 확정 통계/판단에서 분리, 이상/식별오류는 확정 근거 제외 | NOT_IMPLEMENTED; A32 CBR 전면 제외 정책을 이 범위에서 SUPERSEDED |
| A33-EVID-01 | §4.3, 337-392; §5.2, 585-600 | R-F05-01/02, R-CBR-01 | 실제 report_id/attachment_id 기반 근거, 주장-근거 일치, 허위 URL/ID 금지 | PARTIAL; Evidence 구조 존재, CBR mapping 잔여 |
| A33-EVID-02 | §5.1-5.2, 533-600 | R-CHAT-03, R-DATA-03 | 채팅 원본 모달에서 리포트 전체 필드·첨부·페이지/행·등록/검수 상태·이력 열람 | PARTIAL; SourceViewer/Evidence 존재, 모달 통합 미검증 |
| A33-EVID-03 | §5.2-5.3, 585-610 | R-ARCH-02, R-F10 | 매 클릭 서버 권한 재검증, 권한 회수 시 차단, 닫아도 채팅 위치/입력 유지, 모바일 | NOT_TESTED; test_a33_evidence_acl 계획 |
| A33-CBR-08 | §6.1, 613-640 | R-AI31-03, R-F06-01/02 | 사례 순번/ID 기반 후속 질문, 이전 리포트/장비/거래처/검색 범위 복원 | PARTIAL; 일반 영속 맥락 잔여 |
| A33-CBR-09 | §6.2, 641-672 | R-PA-02/03/05, R-WORK-01/02 | 방문 전 과거 리포트/QC/Cal/메모리/미완료/체크리스트 실제 조회 및 실행 근거 | NOT_IMPLEMENTED |
| A33-AUDIT-01 | §8, 745-788 | R-DATA32-05/06, R-DATA-01/03 | 원본/업로드/OCR/구조화/승인대기/승인/직접등록/검수대기/거래처·장비연결 수량 대사 | NOT_TESTED; 실제 source/DB count 필요 |
| A33-AUDIT-02 | §8, 745-788 | A33-AUDIT-01, R-CBR-01 | 실제 검색/CBR 활용 가능 수량 및 제외 사유 SQL 대사, 파일 존재만으로 등록 판정 금지 | NOT_TESTED |

## WP04 — 채팅 자동 스크롤 및 화면 크기 조절

| ID | 원문 위치 | 기존 의존성 | 구현 대상 및 완료 조건 | 상태 / 시험 / 잔여 |
|---|---|---|---|---|
| A33-UI-01 | §9, 789-816 | R-CHAT-RES-01 | 사용자 메시지 전송 직후 최신 위치, OCR/Tool/stream/첨부/세션 변화 follow | NOT_IMPLEMENTED; 현 send() optimistic update 후 즉시 scroll 없음 |
| A33-UI-02 | §9, 789-816 | A33-UI-01 | 과거 메시지 수동 열람 시 auto-follow pause, 새 내용 발생 시 최신 이동 버튼 | NOT_IMPLEMENTED; test_a33_chat_scroll_follow 계획 |
| A33-UI-03 | §9, 789-816; §20.2 | R-CHAT-RES-01 | 세션 전환, 전송 실패/재시도, PC/모바일 스크롤 | NOT_TESTED |
| A33-LAYOUT-01 | §10, 817-848 | R-UI-01/02 | 좌측 메뉴·중앙 채팅·우측 패널·입력창 드래그 resize, 최소/최대 범위 | NOT_IMPLEMENTED |
| A33-LAYOUT-02 | §10, 817-848 | A33-LAYOUT-01 | 사용자별 레이아웃 저장/복원/초기화 | NOT_IMPLEMENTED |
| A33-LAYOUT-03 | §10, 817-848; §20.2 | A33-LAYOUT-01 | PC/모바일 반응형, 설정 전파로 모바일 화면 깨짐 금지 | NOT_TESTED |

## WP05 — 실무 권한, Master 직접 등록, 공용 메모리 승인

| ID | 원문 위치 | 기존 의존성 | 구현 대상 및 완료 조건 | 상태 / 시험 / 잔여 |
|---|---|---|---|---|
| R-TEAM-01 | §11, 849-952 | A21, ADR-057 | ADMIN과 실무 팀장 별도 capability/role | PARTIAL; 기존 role model 검토 필요 |
| A33-ROLE-01 | §11.1-11.2, 851-892 | R-TEAM-01 | 시스템 관리자는 계정/웹/모델/API/서버/보안/백업/복구/로그/모니터링, 일상 실무 승인 의무 없음 | NOT_TESTED |
| A33-ROLE-02 | §11.3, 893-930 | R-TEAM-01 | Owner 지정 팀장 실제 사용자/TeamMember 정확 식별, 이름 hardcode 금지, 중복/미확인 시 지정 중단 | BLOCKED; synthetic DB에 실계정 보장 없음 |
| A33-ROLE-03 | §11.3, 893-930 | A33-ROLE-02 | 팀장 역할 지정/변경/회수 및 즉시 권한 재검증 UI | NOT_IMPLEMENTED |
| A33-ROLE-04 | §11.4; §12, 931-1018 | R-MASTER-01, R-USER-01 | 직원의 신규 거래처/장비 직접 등록, 기본 검증 통과 시 사전 관리자 승인 없이 저장 | NOT_IMPLEMENTED; 신규 생성 범위에서만 A15 승인 경로 SUPERSEDED |
| A33-ROLE-05 | §12.3, 1019-1028 | R-MASTER-01, A10 | 기존 Master 정정/병합/소속 변경/삭제 보호 및 참조/이력 보존 | CONFIRMED; 기존 승인 흐름 유지 |
| A33-MASTER-01 | §12.1-12.2, 967-1018 | R-DATA-02, R-MASTER-01 | 신규 Master 입력/중복/식별 검증 및 행별 업로드 상태 | NOT_IMPLEMENTED; test_a33_master_direct_create 계획 |
| A33-MEM-01 | §13, 1029-1070 | R-CHAT-05, R-REC-01 | 공용 메모리 제안→실무 팀장 승인/반려→공용 메모리 반영 | NOT_IMPLEMENTED; 기존 관리자 승인 경로 대체 |
| A33-MEM-02 | §13, 1029-1070 | A33-MEM-01, R-F10 | 원문/출처/제안자/시각/승인자/사유/범위/유효기간/이력 및 권한 회수 | PARTIAL; memory history 재사용 가능, team scope QA 잔여 |
| A33-REVIEW-01 | §14, 1071-1090 | R-DATA32-04, R-TEAM-01 | 실무 이상은 팀장, 시스템 무결성/보안/운영은 관리자; 공개·수정 권한 분리 | NOT_IMPLEMENTED |

## WP06 — QC·Cal 물질 제품명 및 Lot

| ID | 원문 위치 | 기존 의존성 | 구현 대상 및 완료 조건 | 상태 / 시험 / 잔여 |
|---|---|---|---|---|
| A33-QCLOT-01 | §16.1, 1153-1168 | R-DATA32-01 | Control 제조사/제품명/Control Lot/Level/검사 항목/유효기간/원본 | PARTIAL; QC lot/level 필드만 존재, product relation 검토 필요 |
| A33-QCLOT-02 | §16.2, 1169-1184 | R-DATA32-01 | Calibrator 제조사/제품명/Lot/Level·Point/검사 항목/유효기간/원본 | NOT_IMPLEMENTED |
| A33-QCLOT-03 | §16.3, 1185-1198 | R-DATA32-01 | Reagent 제조사/제품명/Reagent Lot/검사 항목/유효기간/원본 | NOT_IMPLEMENTED |
| A33-QCLOT-04 | §16.4, 1199-1210 | R-DATA32-01 | Control/Calibrator/Reagent Lot 분리, QC/Cal 기록과 다중 물질·Lot 관계 지원, 중복 구조 금지 | NOT_IMPLEMENTED; 기존 schema 선행 분석 |
| A33-QCLOT-05 | §16.5, 1211-1234 | A33-ATT-01, R-OCR-02 | OCR·수기 입력·기존 제품/Lot 검색, 원본 위치 연결, 미확인 추정 금지 | NOT_TESTED |
| A33-QCLOT-06 | §16.6, 1235-1254 | A33-QCLOT-01~05 | Lot 전후 비교 및 반복 장애 검색, 인과관계/임상 적합성 자동 확정 금지 | NOT_IMPLEMENTED |

## WP07 — 팀원별 일정 관제 및 실무 업무관리

| ID | 원문 위치 | 기존 의존성 | 구현 대상 및 완료 조건 | 상태 / 시험 / 잔여 |
|---|---|---|---|---|
| R-WORK-01/02/03 | §17, 1255-1298 | A21, R-WORK-01~03 | 동일 업무 ID, 업무/검증/실행 상태 분리, SQL 실적 집계 | PENDING/PARTIAL; A21 추적 유지 |
| R-TEAM-02/03 | §17; §11.3 | A21, ADR-057 | 기존 데이터 재사용, 팀장 업무 현황 및 추천/확정 분리 | PENDING |
| A33-TEAM-01 | §17, 1255-1298 | R-TEAM-02, R-WORK-01 | 팀원 세로축×날짜/시간 가로축 관제 | NOT_IMPLEMENTED |
| A33-TEAM-02 | §17, 1255-1298 | R-SCHED-A27-01~07 | 일/주/월, 학술부/기술부/직원 필터, 기존 일정 ID 재사용 | PARTIAL; 개인 일정 일부, 팀장 관제 미구현 |
| A33-TEAM-03 | §17, 1255-1298 | R-WORK-02 | 긴급/미완료/기한초과/충돌/방문지역 표시, 일정 미등록=방문 가능 추정 금지 | NOT_IMPLEMENTED |
| A33-TEAM-04 | §17, 1255-1298 | R-TEAM-03, R-MAP-01 | 근거·제약·가용성 검증 기반 담당자 추천, 승인 전 무변경 | NOT_IMPLEMENTED |
| A33-TEAM-05 | §17, 1255-1298 | R-TEAM-01, R-F10 | 개인/팀 권한 준수, 별도 일정 테이블 금지, 타인 변경 권한 확대 금지 | NOT_TESTED |

## WP08 — Dot 능동형 개인 AI

| ID | 원문 위치 | 기존 의존성 | 구현 대상 및 완료 조건 | 상태 / 시험 / 잔여 |
|---|---|---|---|---|
| R-PA-01~05 | §18, 1299-1388 | A19, A21, A27 | 기존 Agent ID/DB/스케줄러 재사용, 개인 UI/예약/브리핑/일정/추적 | PARTIAL; 일부 UI/일정만 존재 |
| A33-DOT-01 | §18.1, 1305-1334 | R-PA-01 | 상태/대화/오늘 브리핑/준비업무/진행/다음/승인/알림/메모리/실행이력/예약/설정 | NOT_IMPLEMENTED |
| A33-DOT-02 | §18.2, 1335-1388 | R-PA-02/03 | 08:00, 신규업무/긴급/일정/기한/미완료/승인 메모리/리포트 이벤트 기반 실행 | PARTIAL; 기존 예약 기반, 전체 이벤트 미연결 |
| A33-DOT-03 | §6.2; §18.2 | R-PA-05, A33-CBR-09 | 방문 전 과거 리포트/QC/Cal/메모리/미완료/체크리스트 실제 조회 | NOT_IMPLEMENTED |
| A33-DOT-04 | §18.2, 1335-1388 | R-CTX-05, R-PA-02 | 브라우저 종료 후에도 영속 업무 유지, dedupe/retry/budget/permission/recovery, LLM polling 금지 | PARTIAL; WorkJob/Scheduler 재사용, A33 통합 QA 잔여 |
| A33-DOT-05 | §18.2, 1335-1388 | R-PA-02/05, R-TEAM-03 | 타인 배정/일정 변경/외부 연락/승인 데이터 변경 무승인 금지 | CONFIRMED / NOT_TESTED |

## WP09 — 총괄 AI 독립 검수 기반 및 이상 안내

| ID | 원문 위치 | 기존 의존성 | 구현 대상 및 완료 조건 | 상태 / 시험 / 잔여 |
|---|---|---|---|---|
| R-DATA32-03/04 | §2.2; §14; §20.4 | A32, WorkJob | version queue, read-only reviewer, 알림, 재시작 복구 | PARTIAL; queue만 생성, reviewer 미연동 |
| A33-REV-01 | §14, 1071-1090; §20.4 | R-DATA32-04 | 원본/채팅/OCR/AI 해석/실DB/Master/이력 독립 비교, 결정론 검증 병행 | NOT_IMPLEMENTED |
| A33-REV-02 | §7.2; §14 | R-DATA32-04 | 업무 데이터 수정/삭제/재작업 지시/직원 자동 배정/승인 대행 금지 | CONFIRMED / NOT_TESTED |
| A33-REV-03 | §14; §20.4 | R-TEAM-01, R-DATA32-04 | 팀장/관리자 검토 UI·알림, 실무 이상/시스템 운영 문제 분리 | NOT_IMPLEMENTED |
| A33-REV-04 | §2.2; §14; §22 | R-DATA32-03 | queue dedupe, version 최신성, 권한 재확인, 재시도·재시작 복구, mock 검수 완료 위장 금지 | PARTIAL; claim 차단 중 |
| A33-REV-05 | §7, 673-744; §14 | R-DATA32-02 | 승인/검수완료/직원등록대기/이상/식별오류 상태별 검색·판단 활용 | NOT_IMPLEMENTED |

## WP10 — 잔여 결함·데이터 보호·통합 QA·독립 감사

| ID | 원문 위치 | 기존 의존성 | 구현 대상 및 완료 조건 | 상태 / 시험 / 잔여 |
|---|---|---|---|---|
| A33-REG-01 | §19, 1389-1422 | A21~A32, F05~F12, N01~N10 | 기존 13개 실패 사례 및 모든 기존 회귀를 합성 QA로 재현 | NOT_TESTED; inventory 필요 |
| A33-DATA-01 | §21, 1595-1624 | R-AI31-08, R-DEPLOY-A30-02 | A31 동적 테이블 6개 PK+row fingerprint 비교로 기존/신규/허용 업데이트/유실 구분 | BLOCKED/NOT_TESTED; 기존 table-level diff만 있음 |
| A33-DATA-02 | §21, 1595-1624 | R-DEPLOY-A30-03 | API 원본 저장 볼륨 배포 후 manifest/hash 검증 | NOT_TESTED; postdeploy volume verification 미완료 |
| A33-DEPLOY-01 | §22, 1625-1662 | R-DEPLOY-A30-02, R-DATA32-06 | 실제 PG18 백업→격리 복원→0017/후속 migration, 데이터/FK/권한/volume/호환/복구 검증 | BLOCKED; Railway DB 0016, 0017은 격리만 |
| A33-DEPLOY-02 | §24, 1767-1819 | R-DEPLOY-A28-01~07 | private dev DAG 직접 push 금지, 비식별 release 전체 객체/secret/PII/금지 경로 검사, FF only, force push 금지 | CONFIRMED; A28~A30 유지, A31 data gate로 release blocked |
| A33-QA-01 | §20, 1423-1594 | R-AI31-04/08, R-DATA32-06 | §20.1~20.5 모든 CBR/UI/권한/직접등록/Lot/팀/Dot 시나리오 추적 | NOT_TESTED; 아래 matrix 계획 |
| A33-QA-02 | §20; §26 | A33-QA-01 | Mock/실모델/로컬 DB/브라우저/실배포/Owner 검증 분리 | PARTIAL; A32 DB QA, Chrome blocked, real AI not run |
| A33-EXEC-01 | §3-6; §23-26 | A33-GOV-03 | WP별 상태·파일·시험·커밋·배포·다음 단계·차단 기록, 단위/오류/압축/인계 전 checkpoint | CONFIRMED; checkpoint 생성, 지속 갱신 필요 |

## §20 필수 QA 매트릭스 — 전 항목 PLANNED, 미실행

| QA ID | 원문 위치 | 필수 시나리오 |
|---|---|---|
| A33-QA-CBR-01~05 | §20.1 | 자연어 장애 탐지, 동일 모델/증상, 유사 표현, 다른 모델 오인 차단, 거래처별 사례 구분 |
| A33-QA-CBR-06~10 | §20.1 | 폐기 장비 이력, 실제 조치/결과, 완료≠해결, 재발 미확인, 허위 데이터 방지 |
| A33-QA-EVID-01~05 | §20.1 | 실제 리포트 ID, 원본 모달, 첨부, 원본 미등록, 모달 종료 후 채팅 위치 |
| A33-QA-CBR-11~15 | §20.1 | 사례 순번 후속, 새로고침 맥락, SQL 전체 통계, 접근 거부, A32 직접등록 참고 검색 |
| A33-QA-UI-01~10 | §20.2 | 즉시 스크롤, 스트리밍, 수동 pause, latest 버튼, resize, 저장/초기화, 모바일, 자동완성/키보드 |
| A33-QA-ROLE-01~10 | §20.3 | 직원 Master 직접등록, 채팅/파일 등록, 중복/오류, 조직격리, 기존 Master 보호, 팀장 role, 메모리 승인/반려, 권한 회수, ADMIN 분리 |
| A33-QA-LOT-01~08 | §20.4 | QC/Cal/SR 저장, OCR, Control/Calibrator/Reagent Lot 구분, 복수 물질, OCR 오독/미확인, 과거 자료 보존, 확정 통계 오염 방지 |
| A33-QA-REV-01~06 | §20.4 | 검수 큐 dedupe, worker 재시작, read-only, 이상 알림, 정정 이력, 권한 회수 |
| A33-QA-TEAM-01~08 | §20.5 | 팀원 세로 일정, 일/주/월, 부서, 단일 task ID, 미완료/긴급, 방문 전 사례 준비, 근거 |
| A33-QA-DOT-01~08 | §20.5 | 브라우저 종료/서버 재시작 복구, event dedupe, 08:00 예약, 실제 자료 준비, 무승인 재배치 차단, 예산/비활성 계정 |
| A33-QA-REG-01~10 | §19-20 | A21~A32 실패 회귀, 전체 backend, tsc/build, browser, independent review |

## 정책 충돌 및 SUPERSEDED 범위

| 기존 정책 | A33 변경 | 유지할 보호 범위 |
|---|---|---|
| A15/R-USER-01 신규 거래처·장비 직원 요청 후 관리자 승인 | 신규 Master의 기본 검증 통과 직접 등록만 SUPERSEDED | 기존 Master 정정·병합·소속 변경·삭제 승인 유지 |
| A32/R-DATA32-02 직원 직접 등록 자료 CBR 전면 제외 | 참고 검색/열람 전면 제외만 SUPERSEDED | 검수 대기 상태표시, 확정 통계/기술 판단 제외, 이상/식별 오류 확정 근거 제외 |
| 관리자 중심 공용 메모리 승인 | 실무 팀장 승인으로 SUPERSEDED | 승인 이력, 개인/공용 분리, 출처/권한/범위 보존 |
| ADMIN이 시스템/실무를 겸임 | 시스템 관리자와 실무 팀장 분리 | 팀장에게 ADMIN 자동 부여 금지 |
| A28~A30 데모 자동 배포 정책 | 유지 및 A33 재확인 | 데이터/보안/백업/복원 gate 미충족 시 해당 배포만 차단 |

## 원문 대조 누락 및 제약

1. A33 원문 전체는 위 보호 경로에 byte-exact 보존, SHA-256 일치 확인.
2. A0~A30 원문은 docs/handoff/03_Owner_추가요구사항_원문.md에 기록되어 있다. A31은 현재 해당 파일에 짧은 요약만 있고 정확한 전문은 현재 개인 맥락 검색에서 회수되지 않았다. A31 추적표/결정/QA는 유지하되 요약을 원문으로 취급하지 않는다.
3. A32 전문은 현재 대화의 Owner 원문으로 확인 가능하며, 03의 A32 내용은 요약이다.
4. A33이 세부 권한을 확정하지 않은 타인 채팅/개인 메모리/일정/업무 변경은 자동 확대하지 않는다.
5. A33 원문 및 직원 식별정보는 보호된 로컬 경로에만 보관한다. GitHub에는 비식별 정책 요약만 허용한다.

## 배포·커밋 상태

- A33 원문 보존: PASS, exact SHA-256
- A33 문서/추적표: 초기 매핑 및 A33 관련 정본 동기화 완료; 이후 논리 단위마다 갱신
- A33 코드 커밋/Push/배포: 없음
- Actual Railway DB: 0016; production 0017 verification BLOCKED
- A31 postdeploy dynamic row-level preservation: NOT_VERIFIED
- API source volume postdeploy verification: NOT_TESTED
- Actual Gemini Planner: NOT_RUN
- A33 browser/Owner QA: NOT_TESTED

## WP01/WP02 및 데이터 보호 정적 코드 감사 결과 (2026-11-29)

이번 감사는 현재 로컬 A32 Worktree의 코드·시험·문서와 Railway 서비스 메타데이터만 읽었다. 실제 Railway DB 행, 실제 첨부 파일 및 비밀 환경변수 값은 조회하지 않았고 운영 데이터를 변경하지 않았다.

### WP01 — AI-first Runtime / Planner — T01 이전 기준점(역사 기록; T01 갱신은 하단 참조)

- runtime.py의 외부 Planner 경로는 llm_planner_gemini_enabled와 provider=test_gemini가 모두 충족될 때만 진입한다. DEMO도 별도 설정이 필요하며 기본값은 모두 false다. 현재 기본 경로는 RESTRICTED_LEGACY다.
- llm_planner.py는 Tool Registry 스키마를 planner_contract JSON 데이터로 전달하고 CALL/args JSON을 받아 서버에서 실행한다. ModelRequest.tools는 빈 배열이며 providers/gemini_plan.py의 _body는 req.tools가 비어 있지 않으면 거부한다. 현재 provider-native function/tool calling은 구현되어 있지 않다. AnthropicProvider도 실제 Tool Use 실행 루프가 비활성/미구현이다.
- READ 완료 시 render_read()가 서버 결정적 문장을 만든다. Planner는 READ 응답에 d.answer를 제출하면 UNVERIFIED_READ_ANSWER로 실패한다. 따라서 A33의 AI 도구 결과 분석 및 AI 최종 응답은 미완료다.
- 현재 Tool Registry는 17개 도구다. CBR 전용 호출, web_search, 일반 업무기록 등록/제출, 공용 메모리 승인 및 완성된 업무 쓰기 도구가 등록되어 있지 않다. 일정 도구는 proposal 수준이며 실제 변경은 별도 확인 경로다.
- restore_related()는 runtime.py의 RESTRICTED_LEGACY 후속 흐름에서만 호출된다. 외부 Planner 경로는 먼저 return하므로 이 복원 호출에 도달하지 않는다. restore_related() 자체도 동일 직원·조직·권한 내 customer_id가 있어야 하며 일반 목표/복수 업무 목표를 독립 복원하지 않는다.
- CBR과 web search는 현재 legacy runtime의 별도 경로다. websearch provider 기본값은 mock이고 GeminiGrounding은 MockTransport 외 실제 네트워크를 차단한다. Planner Tool Registry에는 web_search가 없다.
- 기존 CBR은 승인 ServiceReport를 기반으로 규칙/SQL 사례를 재생성한다. 증상 분류는 승인된 동의어 사전 기반이고 search_service_history는 SQL ILIKE 키워드 검색이다. backend/app 전체에서 vector/embedding/pgvector/semantic retrieval 구현을 찾지 못했다. A33의 SQL+의미 기반 검색은 미완료다.
- 별도 privacy gate: TestAIProvider의 일반 Gemini 채팅 경로는 EVIDENCE와 메모리를 외부 Gemini 요청에 포함하며 코드 주석은 무료 등급의 학습 활용 가능성을 경고한다. 실제 Gemini Planner와 기존 Gemini 채팅은 별도 경로다. 약관/보관/학습/입력 범위를 확인하기 전 사용자 범위를 확대하거나 Planner를 활성화하지 않는다.

### WP02 — 첨부 분석 / 직접 등록

- LocalStorage와 worker는 PDF/PNG/JPG/XLS/XLSX 형식을 지원한다. PDF는 페이지별 텍스트/OCR 처리, 이미지 파일은 OCR, Excel은 표 추출 경로를 사용한다.
- A32 direct_records 서비스는 원본 SHA-256, 출처, 후보 버전, 현재 사용자/거래처/장비 권한 및 기본 검증을 거쳐 QC·Cal·서비스리포트를 실제 업무 테이블에 등록하고 RecordRegistration.review_status=PENDING_AI를 기록한다. 직접 등록 UI와 채팅 DirectSourcePanel은 실제 등록 버튼을 제공한다.
- 기존 A32 테스트 5개는 Excel QC/Cal, 서비스리포트 후보, 잘못된 출처/권한, 정상 행만 등록 및 허용되지 않은 유형 거부를 다룬다. PNG/PDF OCR 시험은 기존 QA에 있으나 OCR→Cal PNG→직접 등록→DB 확인 전체 E2E는 확인되지 않았다.
- RecordRegistration에는 review_status와 source_digest가 있으나 독립 검수 결과/검수자/검수시각을 완성한 경로는 확인되지 않았다. RECORD_REVIEW WorkJob은 생성되지만 jobs.claim()에서 명시적으로 제외되며 /api/direct-records/eligible 응답은 independent_review_enabled=false다. 독립 검수 Worker는 연결되어 있지 않다.
- direct_records.trusted()는 RecordRegistration 존재 여부만으로 직접 등록 자료를 제외한다. review_status를 구분하지 않으므로 미검수 자료의 참고 검색 경로가 없고, 향후 검수 완료된 자료도 현재 필터에서는 계속 제외될 수 있다. 이 함수를 전역 제거하지 않는다. 참고용/검수완료/확정 근거를 별도 경로와 상태로 분리해야 한다.
- trusted() 호출 소비자는 cbr.py, integration.py, api/records.py, harness/personal.py, harness/tools.py다. 즉 CBR, 서비스/QC/Cal 검색, 대시보드·통계 및 개인 AI 증거 수집에서 직접 등록 자료가 제외된다.
- session_attachments_evidence()는 최근 첨부 기본 5건(최대 10), 문서당 후보 최대 5건, 측정 행 최대 30건만 반환한다. measurement row truncation 표시는 있지만 candidate/attachment truncation을 완전히 드러내지 않는다. ExtractedField는 normalized_value만 제공하며 원시값·페이지·source_text 등 원본 대조에 필요한 필드 근거가 부족하다.
- DirectSourcePanel은 추출 필드와 등록 버튼만 표시하고 원본 미리보기를 제공하지 않는다. /api/sources/documents/{id}/original은 ADMIN 전용이다. 직원의 page image/text 열람은 ServiceReport에 연결된 문서와 허용 거래처 범위로 제한되어 QC/Cal 원본에는 적용되지 않는다. 채팅 내 A33 원본 근거 팝업은 미완료다.
- test_ai.py의 기존 Gemini 대화 지침은 DB 반영을 관리자 원본 비교 검수 승인 후로 안내한다. 이는 A32 직원 직접 등록 정책과 충돌한다. attachments.py의 상단 주석도 관리자 승인만을 설명하므로 구현 정책에 맞게 수정해야 한다.

### A31 운영 보존 게이트 — 읽기 전용 메타데이터 확인

- Railway (Railway 프로젝트) production의 API/Web 최근 배포는 모두 SUCCESS이며 source commit은 b9a33becb14552a2e0a398cfd66911968077842b다.
- API volume은 live 500MB, mount path /data/storage로 확인했다. Postgres volume은 live 500MB, /var/lib/postgresql/data로 확인했다. API 서비스에 STORAGE_DIR 변수명은 있으나 값은 읽지 않았다. 실제 애플리케이션 storage_dir가 /data/storage를 사용하고 있는지와 postdeploy manifest/hash는 아직 검증되지 않았다.
- A31 postdeploy 당시 agent_runs(+1), audit_logs(+2), chat_sessions(+1), messages(+2), run_events(+3), work_jobs(+1)의 행 수 변화가 기록되어 있다. 동시 채팅 활동일 가능성은 있으나 기존 행의 PK/fingerprint 보존을 row-level로 입증하지 못했다. 다른 테이블 fingerprint와 FK 정의가 일치했다는 사실만으로 전체 보존 PASS를 선언하지 않는다.
- 실제 Railway DB revision은 0016이며 migration 0017은 격리 QA에서만 검증됐다.
- 실제 production DB row-level query, API volume postdeploy manifest/hash 비교는 이번 감사에서 실행하지 않았다. 이 gate는 NOT_VERIFIED/BLOCKED 유지. Push/배포 금지, 로컬 독립 개발은 계속한다.


## A33-T01 — WP01 Provider-native Tool Calling (2026-11-29)
구현 커밋: 92f54e27b0155dbf205b1da7b4b50682f1a72160; parent bd5c6c0be9041a50361c460bf2a0d2c1e93d0a4d. 기존 R-AI31-02/A33-AI-01/03/04/05에 연결된 실행 세부 태스크이며 새 기능 요구사항을 중복 생성하지 않는다. T01 로컬 구현·검증 COMPLETE, WP01 전체 및 실제 모델은 미완료.
- 기존 17개 서버 Registry 스키마를 정확한 Gemini functionDeclarations/parametersJsonSchema로 변환. 명시적 allowlist, AUTO functionCallingConfig. JSON_PLANNER 호환 경로 유지; GEMINI_NATIVE 별도 protocol, llm_planner_native_enabled 기본 false. Native 실제 호출은 NATIVE_LIVE_BLOCKED (MockTransport만).
- native functionCall 검증 및 기존 executor 연결, 동일 모델 응답 Part 순서/원본 thoughtSignature/선택적 provider ID 유지, 실제 SQL 결과를 functionResponse에 ref와 함께 반환. ID 없는 경우 round/part index/local ToolCall ref 연계. 복수 호출 최대2/round 순차 실행, 기존 최대4 rounds/6 calls/40s trial 상한 유지. DONE/CLARIFY는 기존 서버 계약; native 모드에서 CALL JSON 금지. 최종 READ prose 변경 없음.
- 기존 WorkJob/ToolCall/AgentRun 재사용. 로컬 checkpoint에 실제 모델 응답(이번 시험은 합성), 실행/오류/미실행/폐기 상태, 원본 call/result/ref, progress digest/receipt 기록. 권한 회수 시 user-facing 결과/결정/호출 audit 제거. 재시도 불확실성은 기존 marker/lease/quarantine, checkpoint 자체 지문 변조 검증 강화.
- F06 원본 첫 요청 및 전송된 native transcript 전체 보존, 기존 context.prepare와 exact countTokens/generateContent wire 검증 유지. 동일 실행 자신의 checkpoint digest 변화만 비교 예외(저장 digest는 별도 검증); 다른 현재 맥락 변화는 fail closed. 도구 실패/권한 거부/모호함은 기존 fail closed/NEEDS_INPUT 경로로 종료하고 후속 모델 호출 없음.
- PostgreSQL schema/API/UI/Registry 업무 종류 변경 없음. 승인되지 않은 쓰기/SQL/권한 확대 없음. 신규32/32 + 기존 Gemini17/17 = targeted49/49 PASS(23.38s); 전체 256/256 PASS(103.90s, exit0, dependency deprecation warning1). fresh isolated full12 PostgreSQL 0017/합성 fixtures/Worker. 실제 외부 모델/브라우저/운영 DB/Push/Railway 미실행. 기존 224개 기대값 변경 없음; test_h01_s014 격리 DB allowlist만 추가. QA Worker 종료, DB 보존.
- 실제 provider contract 및 한국어 의도/추론 성능 NOT_TESTED/BLOCKED; 장문 압축된 업무 맥락 복구 일반화, AI 최종 응답, CBR/Web/첨부 업무 전환, UI 및 나머지 WP는 기존 잔여. 신규 tool 등록 시 explicit native allowlist/contract 재검증 필요. 배포 안전 gate 유지. T01에서 후속 태스크 진행 금지.
### T01 매핑 갱신 (기존 ID 유지)
| 요구사항 ID | 원문 위치 | 선행/구현 대상 | 현재 상태 / 완료 조건 | 시험 / 커밋 / 배포 / 잔여 |
|---|---|---|---|---|
| R-AI31-02 / A33-AI-03 | §3.1 L177-212 | Tool Registry/Gateway/Planner | T01 native 실행 부분 완료; 기존 17개 등록 도구; 전체 업무 tool 확장은 PARTIAL | T01-01~12; 92f54e2; 로컬만; 실제 모델 및 나머지 tool 연결 미완료 |
| A33-AI-01 / A33-AI-02 | §3 L149-176 | 기존 AI-first Runtime/executor | native 선택→검증→실행→결과→후속 선택 Mock+DB PASS, AI 최종 prose/전체 pipeline PARTIAL | T01-01~04,07~10,12; 92f54e2; 배포 없음 |
| R-AI31-03 / R-F06-01/02 | §3.2 L213-248 | Context Manager/WorkJob | T01 단일 run native 원본/결과/지문/복구 보호 확인; 일반 영속 복수 목표/압축/재접속 PARTIAL | T01-08~10; 92f54e2; 배포 없음 |
| A33-AI-04/05 | §3.3 L249-280 | 기존 무료/보안/비용 gate | Mock native protocol 구분 PASS, 실제 native 사용 BLOCKED | T01-11/12; 92f54e2; 실제 추론 및 Provider 실제 API 호환 NOT_TESTED |
| A33-EXEC-01 / A33-QA-01/02 | §25/26 | 실행 체크포인트/QA | T01 local code/trace/QA/commit; 전체 A33 및 independent/actual deployment QA PARTIAL | T01-12 256/256; 92f54e2; Push/배포 금지 |
이전 WP01 정적 감사의 native 미구현/req.tools=[]/functionCall 거부 서술은 T01 이전 기준점의 기록이며, 신규 native 경로에 대해서만 위 결과로 갱신한다. 기본 JSON 경로 tools=[] 유지. 다른 감사 항목과 WP01~WP10 잔여 사항 변경 없음.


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
