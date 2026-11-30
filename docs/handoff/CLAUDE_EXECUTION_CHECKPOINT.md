# Claude Code 실행 체크포인트 (2026-11-30~)

> 세션 압축·종료 후 재개 시 이 파일 → `A33_EXECUTION_CHECKPOINT.md` → `08_REQUIREMENTS_TRACEABILITY.md` 순으로 읽는다.
> 이 파일은 비식별 요약이다. Owner 원문(A33 원문, 2026-11-30 최종 개발지시 원문)을 대체하지 않는다.

## 1. 인계 기준
- 개발 담당: Codex/ChatGPT → Claude Code (Owner 2026-11-30 지시: "Labmediline Claude 최종 개발지시" — 원문은 Owner 보관, 저장소에는 요약만).
- 정본 브랜치 `wip/mvp-stage1-4` HEAD `ebe56c81362b2b05b9f84977a7248beba1e08ffb` = 세션 시작 시 작업 브랜치 HEAD (작업 트리 clean).
- 작업 브랜치: 클라우드 세션 지정 `claude/affectionate-thompson-s8tf4x`. `wip/mvp-stage1-4` 로의 Push(=Railway 자동 배포)는 Owner 확인 후 fast-forward 로만 수행한다.
- 시험 환경: 클라우드 컨테이너 격리 PostgreSQL 18.7(Docker, 127.0.0.1:55439, DB `labmediline_qa_full12`, 재시작 정책 없음), 합성 seed, MODEL_PROVIDER=fixture, ALLOW_PAID_API=false, WEB_SEARCH_PROVIDER=mock, Gemini 플래그 off. 운영 DB·Railway 접속 없음. 비밀값은 세션 환경변수로만 주입.
- 주의: 기존 시험 픽스처는 DB 이름 allowlist(`labmediline_qa_f09`, `labmediline_qa_full~full12`)를 강제한다. 다른 이름이면 H01/A33 계열 시험이 실패한다.

## 2. 상태 판정 (2026-11-30 Claude 재확인)
판정 어휘: IMPLEMENTED / MOCK_PASS / LOCAL_PASS / DEPLOYED / LIVE_PASS / OWNER_ACCEPTED / PARTIAL / BLOCKED / NOT_TESTED.

| 항목 | 판정 | 근거·한계 |
|---|---|---|
| A33-T01 Native Tool Calling | IMPLEMENTED · MOCK_PASS · LOCAL_PASS(이번 세션 전체 시험 포함) · DEPLOYED(코드만, 실호출 차단) | 실제 Gemini Native 호출 `NATIVE_LIVE_BLOCKED`. LIVE_PASS 아님 |
| A33-T02 근거 기반 최종 응답 | IMPLEMENTED · MOCK_PASS · LOCAL_PASS | 실제 모델의 claims/segments 준수율 NOT_TESTED. 의미 검증은 구조화 필드 결속 수준(자연어 함의 증명 아님) |
| Codex 후속(하네스 근거 채팅·장비 모델 맥락·일정 쓰기/알림/원복) | IMPLEMENTED · LOCAL_PASS | Railway 배포 SHA·운영 DB revision·실제 Gemini 응답 시간 미확인(이 세션은 Railway 접근 없음) → DEPLOYED/LIVE_PASS 미판정 |
| Owner 실사이트 검수 | 전 항목 OWNER_ACCEPTED 없음 | |
| T03~T16 | 정의 원문 미확보 | 저장소 문서에 A33-T03~T16 정의가 없다(T01/T02만 존재). 번호를 추측해 만들지 않는다. 잔여 업무는 WP01~WP10 및 기존 요구사항 ID로 추적한다. Owner가 T03~T16 목록을 제공하면 매핑한다. |

## 3. 신규 클라이언트 요구 (2026-11-30) — 요구사항 ID 등록
기존 ID 충돌 검사: `A34`, `R-ACT`, `R-KPI` 접두사 사용 이력 없음 → 아래 ID로 등록(08 추적표 하단 참조).
- A34-ACT-01~06 공통 업무 기록 흐름(보고→추출→질문→표→직원 승인→서버 재검증→저장→연결→집계)
- A34-DATA-01~04 공통 활동 데이터 모델·기존 자료 source inventory 대사
- A34-KPI-01~05 활동 SQL 집계·부서별 KPI 후보(가중치/목표/평가 산식 PROPOSED)
- A34-ORCH-01~03 총괄 AI A(독립 검수)/B(KPI 분석)/C(Owner 요청형 변경, OWNER-INTENT-A33-ORCH-01 보존, 활성화 금지)

## 4. 진행 로그
### C01 — WP01 권한 회수 후 과거 채팅 근거 재노출 차단 (A33 §4.5 / R-AI31-03 / A33-EVID-03 관련)
- 결함(재현): 규칙·제한 모드 경로 답변의 `content_blocks`에는 거래처/장비 행이 저장되는데, `historical_visible` 은 LLM 계획·일정 블록만 검사 → 거래처 권한 회수 후에도 `/api/sessions/{id}/messages`·`/api/v1/agent/runs/{id}` 가 이전 답변(거래처명·장비·S/N)을 그대로 재노출.
- 수정: 답변 블록 전체를 순회해 `customer_id`/`customer_ids`/`customer_options` 참조를 수집, 하나라도 현재 권한 밖이면 `scope_revoked` 로 대체(경로 무관 공통). 메시지 목록은 권한 범위를 요청당 1회 계산. 빈 scope(=조직 전체) 의미 변경 없음. 사용자 본인 질문 원문은 유지.
- 1차 수정은 거부된 호출의 요청 인수(args)에 남은 권한 밖 ID까지 차단해 기존 시험 3건(T01 거부 호출·LLM planner 거부) 실패 → 요청 전용 키(args/arguments/rejected_calls)는 반환 데이터가 아니므로 검사 제외로 보정(성공 호출은 결과 행에 같은 ID가 있어 여전히 검사).
- 시험: `tests/test_wp01_scope_history.py` 2건(회수 시 차단 / 무관 거래처 회수 시 유지). 수정 전 1 FAIL(재현) → 수정 후 2/2 PASS.
- 전체: 새 seed + 수입 worker 기동 상태에서 backend **311/311 PASS**(208s, 기존 309 + 신규 2), frontend tsc·next build PASS, git diff --check PASS.
- 참고(기존 결함, 미수정): `test_continuity::test_harness_change_requires_regression_and_rollback` 은 같은 DB에서 전체 시험을 반복하면 NOT_REPRODUCIBLE 로 실패(변경 전 코드도 동일) → 시험 격리 문제. 전체 시험은 새 seed 직후 1회 실행 기준. 수입 worker(`python -m app.ingest.worker`) 미기동 시 업로드 대기 시험 5건 실패.

## 5. 다음 단독 태스크 (순서)
1. C02 WP01: 세션 업무 맥락 영속 항목(목적·원 요청·ID·기간·직전 결과·사례 순번·첨부·승인 대기·영수증) 감사 및 재접속/Worker 재시작 복원 시험 보강.
2. C03 A34-DATA: 공통 활동 스키마 확정안(기존 SessionWorkRecord/ServiceReport/Consultation/TeamEvent/PracticalTask 연결) 문서 → Owner 확인 → migration 0018(배포 전 Owner 백업 필요).
3. C04 A34-ACT: 기술부 자연어 보고 → 활동 초안 표 → 직원 승인 → 저장 E2E(합성).
