# 요구사항 완전성 매트릭스 (REQUIREMENTS_COMPLETENESS_MATRIX)

- 감사 2026-12-04, HEAD `1b29267` / 운영 배포 `8703a89` / 운영 DB 0019. 정본: `PROJECT_SPEC_v2.3.md`, `03`(A0~A34 원문), `05_DECISIONS`(ADR·OD·B), `08` 추적표, `A33_REQUIREMENTS_MAP`, `OWNER_APPROVED_PLAN_2026-12-03`, `NEXT_WORK_LIST`, 체크포인트·QA 보고서.
- 판정: COMPLETE · PARTIAL · MISSING · INTERRUPTED · REGRESSION · NOT_TESTED · BLOCKED · SUPERSEDED · UNKNOWN.
- 열: **구현**(코드 경로 끝까지) / **시험**(LOCAL=격리 실DB, MOCK=외부 모의, LIVE=운영 실사용 확인) / **배포**(운영 코드 포함 여부·활성 여부) / **Owner**(OWNER_ACCEPTED=Owner 화면 확인, 대기=미확인).
- "파일이 있다"만으로 COMPLETE 로 보지 않았다. 발견 번호(AF-xx)는 `docs/handoff/RECOVERY_WORK_LIST.md`.

## 1. 기본 기획(v2.2/v2.3)·A0~A16
| ID | 요구 | 판정 | 구현 | 시험 | 배포 | Owner | 근거·발견 |
|---|---|---|---|---|---|---|---|
| R-ARCH-01 | 단일 AI 제공자 구성·모의 어댑터 | SUPERSEDED/PARTIAL | Gemini 무료·Claude(유료 키 필요) 직접 경로 | MOCK | 운영 Gemini 활성 | 대기 | ADR-DIRECT-CHAT. 직원 Claude 는 유료 승인 전 BLOCKED |
| R-ARCH-02 | 직원별 로그인·에이전트·세션·권한·개인 메모리 격리 | PARTIAL | 로그인·세션·권한 격리 유지 / **개인 메모리 AI 미사용** | LOCAL(`test_qa` 격리·범위) | O | — | AF-02 |
| R-ARCH-03 | 총괄 오케스트레이터·개별 분리 | PARTIAL | 총괄 분석은 관리자 API(`api/cbr.py`)만, 개별 에이전트 요청 경로 호출자 0. Hermes 가 총괄 역할 일부 | LOCAL | O | 대기 | `orchestrator.request_analysis` 미사용 |
| R-ARCH-04 | 기능별 중앙 에이전트 추가 금지 | COMPLETE | 구조 유지(Hermes=Owner 결정 OD) | 코드 확인 | — | — | |
| R-DATA-01~05 | 데이터 통합·Master 우선·원본 보존·고객사 Master 만·저장소 인터페이스 | COMPLETE(05 local 만) | integration·identify·storage | LOCAL | O | — | R-DATA-05 Supabase NOT_TESTED |
| R-CHAT-01 | 자연어 의도·식별·선제 내부 검색 | PARTIAL | AI 직접 에이전트 도구 호출(규칙 경로 SUPERSEDED) | MOCK | O | 대기 | 실제 모델 품질 미시험 |
| R-CHAT-02 | 웹 검색 설정·출처·인젝션·정제·이력 | PARTIAL | Gemini grounding 실검색·정제·인젝션 차단·출처 / **Web Fetch(원문 열람)·URL Context 없음** | MOCK(+운영 활성) | O | 대기(P1-T2) | AF-05 |
| R-CHAT-03 | 내부·외부 구분·근거·모순 | PARTIAL | 구분·근거 표시 / 모순 자동 검출 없음 | MOCK | O | — | |
| R-CHAT-04 | 업무 기록 구조화 패널 | COMPLETE | `update_work_record` 도구 이관 | LOCAL | O | — | |
| R-CHAT-05 | 관련 과거 메모리 자동 활용·승인 메모리 전달 | **REGRESSION** | `context.select_memories`·`restore_related` 호출자 0, `session_inbox` AI 미소비 | 시험 소실 | O(비작동) | — | **AF-02 (I-07)** |
| R-REC-01 | 대화→기록→검증→승인→정본→공용 메모리 | PARTIAL | 정본까지 작동, 공용 메모리 AI 소비 끊김 | 전달 시험 소실 | O | — | AF-02 |
| R-CBR-01 | CBR 동의어·통계·우선순위·출처 | PARTIAL | `search_failure_cases` 도구·Hermes CBR 8종 | LOCAL | O | 대기 | 개정 시 CBR 미갱신 AF-14 |
| R-QUAL-01 | SQL 집계/RAG 분리·사전 버전 | COMPLETE | | LOCAL | O | — | 의미 검색 없음(정책 수용) |
| R-QUAL-02 / R-HAR-01 | 회귀 데이터셋·하네스 버전·롤백 | **PARTIAL/REGRESSION** | F09 게이트는 후보 검증·CBR 만, AI 채팅(프롬프트·도구) 버전·회귀 대상 아님 | LOCAL(f09 시험) | O | — | AF-09 |
| R-QUAL-03 | 모델 간 공통 오류 검증 | MISSING | — | — | — | — | 5단계 설계만 |
| R-QUAL-04 | 품질 대시보드 사례 검토 | COMPLETE | 유형 필터·중복 삭제 | LOCAL | O | — | |
| R-UI-01/02 | 관리자 전 화면·모바일 우선 | COMPLETE | | E2E 일부(화면 단위 PASS) | O | 부분 | 주 E2E 갱신 필요 AF-12 |
| R-OPS-01/02 | 임시 공개·개발 맥락 보존(graphify) | PARTIAL | graphify 갱신 중단 후 감사에서 갱신 | — | — | — | AF-19 (I-06) |
| R-CTX-01 | Context Manager(사용량·한도) | **REGRESSION** | AI 경로에서 `context.measure/prepare` 미사용 | 소실 | — | — | AF-02 |
| R-CTX-02/07 | 자동 압축·인계·한도 초과 시 호출 금지 | **REGRESSION** | AI 경로 최근 12턴만 전송, 압축·한도 검사 없음 | 소실 | — | — | AF-02 |
| R-CTX-03 | 새 세션 관련 맥락만 복원 | **REGRESSION** | 호출자 0 | 소실 | — | — | AF-02 |
| R-CTX-04 | 로그인·채팅·모델 컨텍스트 구분 | COMPLETE | | 코드 확인 | O | — | |
| R-CTX-05/06 | 영속 큐·Outbox | COMPLETE | jobs·outbox | LOCAL(continuity) | O | — | |
| R-MON-01 | 모니터링 | COMPLETE | | LOCAL | O | — | |
| R-SPEC-01 / R-DEV-01 | 기획서 v2.3·문서 체계·Hook | PARTIAL | 문서 다수 갱신 지연 | — | — | 대기 | AF-16 |
| R-MASTER-01 | 채팅 Master 정정 | PARTIAL | 초안 카드·제출 / stale·권한 시험 소실 | MOCK | O | — | AF-21 |
| R-OPS-01(A11)·R-DEPLOY-01·R-DATA-QA-01 | 운영 적재·Railway 배포·장비명 점검 | COMPLETE | | LOCAL/LIVE | O | O(운영 사용 중) | |
| R-TESTAI-01 | 무료 AI 시험 계정 | SUPERSEDED | 전 직원 AI(ADR-DIRECT-CHAT) | — | O | O | |
| R-OCR-02 | 이미지 OCR→표 DB | PARTIAL | | LOCAL(합성) | O | — | 실제 양식 정확도 미측정 |
| R-USER-01 | 팀원 계정·채팅 장비 등록 | COMPLETE | A33 직접 등록으로 갱신 | LOCAL | O | — | |
| R-CHAT-RES-01 / R-CHAT-ATT-01 | 끊김에도 답변 유지·채팅 첨부 | COMPLETE | 미리보기 포함 | LOCAL | O | 부분 | |

## 2. A18~A23 결함·Planner (F05~F12, H01, N01~N10)
| ID | 요구 | 판정 | 근거·발견 |
|---|---|---|---|
| H01 / S-014 | 거래처 선택 후 원래 요청 복원·최신 승인 모델 동일 장비 병원 검색, **필수 회귀** | **REGRESSION** | 시험 3건 삭제·대체 없음, `h01.lookup` 호출자 0. AI 가 도구로 할 수는 있으나 보장·시험 없음(AF-03) |
| 업무 완료 검증(A18 §2.7) | 검색 미실행을 완료로 표시 금지 | MISSING(직접 경로) | AI 경로는 쓰기 허위 보고만 확인(`unbacked_write_claim`) — 요청 조건 충족 판정 없음(AF-03) |
| F05 / R-F05-01/02 / N01 | 사실·수치 근거 검증·스트리밍 노출 차단 | **INTERRUPTED** | Owner 지시로 검증기 제거, "총괄 AI 하네스로 이관" 미구현(I-04, AF-09) |
| F06 / R-F06-01~03 | 인계·압축·전송 무결성 | REGRESSION(AI 경로)/PARTIAL(나머지) | `test_f06_wire_payload` 일부 유지, AI 경로 미적용(AF-02) |
| F07 | 동시 실행·장애 복구 | PARTIAL | 큐 lease·fencing 시험 유지, 전 경로 종결 증거 없음 |
| F08 | 운영 자료 적재 복구 | UNKNOWN | 종결 기록 없음 |
| F09 | 회귀 판정 | PARTIAL | AF-09 |
| F10 / N02 | 권한 변경 | **REGRESSION** | API 는 숨기지만 `direct_agent.history()` 가 권한 회수 답변을 모델에 재전송 — **감사 중 재현**(AF-01) |
| F11 / N04 | 동명 거래처 정합성 | PARTIAL | 동명 확인 절차 존재, 종결 증거 없음 |
| F12 | 안전한 개발 환경·백업·배포 통제 | PARTIAL | 논리 백업 운영 PASS(P1-T7), 볼륨 백업 Pro 전용 BLOCKED |
| N03 / N07 | 일정 멱등·자연어 날짜 | PARTIAL | `test_schedule_contract_isolated` 유지 |
| N05 | 정확한 장비 모델 검색 | PARTIAL | `test_model_token_not_substring` 유지 |
| N06 | 공용 특이사항 DB 중복 방지 | PARTIAL | 같은 메시지 중복만 방지 |
| N08 | 첨부 재분류 세션 간 영향 | UNKNOWN | 종결 증거 없음 |
| N09 | 정본 동기화 | PARTIAL | AF-16 |
| N10 | 증상 코드 조직별 PK | COMPLETE | 0013 |
| R-AGENT-01 / R-AI31-01~08 / A33-AI-01~05 | AI-first·Tool Registry·영속 목표 | SUPERSEDED(planner) → PARTIAL(direct) | 직접 에이전트 33개 Registry 중 30개 노출(일정 추천·제안 미노출 AF-18). 복수 목표·장기 복원은 AF-02 |

## 3. A19~A21·A24~A27·A29 (웹·지도·개인 에이전트·실무·일정)
| ID | 판정 | 구현 / 시험 / 배포 / Owner | 근거·발견 |
|---|---|---|---|
| R-WEB-REAL-01 | PARTIAL | 실제 Google 검색·출처 / MOCK+운영 활성 / O / 화면 확인 대기(P1-T2) | URL Context 없음(AF-05) |
| R-WEB-REAL-02 | COMPLETE(무료·칩 표시 정책) | R2 응답 시점 칩 / MOCK / O / 대기 | |
| **R-MAP-01** | **PARTIAL** | `distance.py` 모듈·시험만 / 채팅 도구·API 없음 / — / — | **AF-05** |
| R-PA-01 | COMPLETE | 에이전트 화면 / LOCAL / O / 대기 | |
| R-PA-02/03 (예약·08:00 브리핑) | **BLOCKED** | 코드 있음, `PERSONAL_AGENT_SCHEDULER_ENABLED` 기본 꺼짐(운영 값 미확인) / LOCAL / 비활성 / 미승인 | AF-08 |
| R-PA-04 | PARTIAL | 일정 조회·변경 도구 / LOCAL / O | |
| R-PA-05 | PARTIAL | Dot 미완료 추적 / LOCAL | |
| R-WORK-01~03 | PARTIAL | PracticalTask·work_activities / LOCAL / O | 활동↔업무 ID·공동 수행 없음(AF-07) |
| R-TEAM-01~03 | PARTIAL | 0018 팀장 역할·업무 현황 / LOCAL / O(0018 적용) | 팀장 지정 메뉴 P4(OD-08) |
| R-SCHED-A27-01~07 | PARTIAL | 직접 변경·조건·A/B 추천 API / LOCAL / O | AI 채팅에 추천·제안 도구 미노출(AF-18), 실제 도로 Routes BLOCKED |
| R-SCHED-A29-01 | COMPLETE(LOCAL) | EventPlanning | |
| A24 복구 9항목 | DEVELOPMENT_INTERRUPTION_AUDIT §4 | | A25 복구 manifest UNKNOWN |

## 4. A26~A32 배포·직접 등록
| ID | 판정 | 근거 |
|---|---|---|
| R-DEV-A26-01~04 / R-DEPLOY-A28~A30 | SUPERSEDED/COMPLETE | A33 이후 직접 개발·배포 방식(CLAUDE.md), 배포 SHA·health 확인 반복 |
| A31 postdeploy row-level 보존 / A33-DATA-01/02 | SUPERSEDED(부분) | P1-T7 논리 백업·분리 복원·원본 파일 해시 운영 PASS(2026-12-03)로 현재 시점 보존 검증 수단 확보. 과거 A31 시점 검증은 소급 불가 |
| R-DATA32-01 | PARTIAL | AI 직접 등록·버튼 / LOCAL / O — PNG→OCR→Cal 등록 E2E 미실행 |
| R-DATA32-02 / **A33-CBR-07** | **MISSING(참고 검색)** | `direct_records.trusted()` 가 검수 상태 구분 없이 직접 등록 전부 제외(AF-06) |
| R-DATA32-03/04 / A33-REV-01~05 / A34-ORCH-01 | PARTIAL/BLOCKED | 독립 검수 읽기 전용(C18) 기본 꺼짐 |
| R-DATA32-05/06 | NOT_TESTED | |

## 5. A33 Work Package (A33_REQUIREMENTS_MAP 의 초기 판정을 현재 코드로 갱신)
| WP | 대표 ID | 판정 | 현재 근거 |
|---|---|---|---|
| WP01 | R-AI31·A33-AI | SUPERSEDED→PARTIAL | 직접 에이전트. 영속 맥락 AF-02, 권한 회수 재전송 AF-01 |
| WP02 | A33-ATT-01~03 | PARTIAL | 첨부 OCR·Excel 열람(FX-04), 첨부 업무 복귀 시험 소실(AF-21) |
| WP03 | A33-CBR-01~09, EVID-01~03, AUDIT-01/02 | PARTIAL | CBR 도구·사례 순번·원본 모달 LOCAL. CBR-07 MISSING(AF-06), CBR-05 잘림 계약(AF-04), CBR-06 근거 검증 INTERRUPTED(AF-09), CBR-09 방문 준비 LOCAL, AUDIT 운영 실행 미실시 |
| WP04 | A33-UI-01~03, LAYOUT-01~03 | COMPLETE(LOCAL 브라우저 PASS, 이번 감사 재실행 PASS) | |
| WP05 | A33-ROLE-01~05, MASTER-01, MEM-01/02, REVIEW-01 | PARTIAL | 0018 팀장·공용 메모 승인 구현, 지정 메뉴 P4. Master Excel 일괄(§12.2) 잔여 |
| WP06 | A33-QCLOT-01~06 | PARTIAL | 0018 물질·Lot 모델·도구 `link_record_material`. Lot 전후 비교(QCLOT-06) MISSING |
| WP07 | A33-TEAM-01~05 | PARTIAL | D-1/D/D+1 업무 현황·팀장 범위. 세로 관제·담당자 추천(TEAM-04) MISSING |
| WP08 | A33-DOT-01~05 | PARTIAL/BLOCKED | 화면·방문 준비, 예약 비활성(AF-08) |
| WP09 | A33-REV-01~05 | PARTIAL/BLOCKED | C18 기본 꺼짐 |
| WP10 | A33-REG/DATA/DEPLOY/QA/EXEC | PARTIAL | 이 감사가 REG-01 일부. 주 E2E 갱신 필요(AF-12) |
| A33 §15 검색형 선택 | | **PARTIAL** | 대시보드·리포트·Master 카드만 — 기록·검수·직접 등록·활동·캘린더 미적용(AF-10) |

## 6. A34 (전 부서 업무 기록·KPI)
| ID | 판정 | 근거 |
|---|---|---|
| A34-ACT-01~06 | PARTIAL | `record_activity` 도구·중복 방지(FX-01)·처리시간. 업무/콜/일정 ID 연결(ACT-06) 미흡(AF-07) |
| A34-DATA-01 | PARTIAL | work_activities(0018). `co_performer_ids` 기록 경로 0, `incident_ref_*` 미사용(AF-07) |
| A34-DATA-02/03/04 | PARTIAL/NOT_TESTED | 감사 스크립트 합성만 |
| A34-KPI-01/03 | COMPLETE(LOCAL) | `get_activity_kpi`·KPI 화면 |
| **A34-KPI-02** | **MISSING** | 콜 접수→배정→대면/비대면→해결 흐름 없음(활동 유형 CALL 만)(AF-20) |
| A34-KPI-04/05 | OWNER_DECISION_REQUIRED / 정책 | |
| A34-ORCH-01 | PARTIAL/BLOCKED | C18 기본 꺼짐 |
| **A34-ORCH-02** | **MISSING** | 경영진 보고(사실/해석 분리) 코드 없음(AF-20) |
| A34-ORCH-03 | SUPERSEDED→Hermes | OD-01~04 |

## 7. Owner 확정 결정 OD-01~10 · ADR-OWNER-20261203-B · P1/P2
| ID | 판정 | 구현 / 시험 / 배포 / Owner | 비고 |
|---|---|---|---|
| OD-01 | COMPLETE | Hermes Pro·직원 위임 없음 / LIVE / O / O | |
| OD-02/04 | PARTIAL/BLOCKED | 정정 도구 3종(기본 꺼짐) / LOCAL 7 / O(꺼짐) / 활성 미지시 | OD-09 게이트 |
| OD-03 | PARTIAL/BLOCKED | 채팅 검수 도구(기본 꺼짐) / LOCAL 2 / O(꺼짐) / 직원 고지 대기 | |
| OD-05 | SUPERSEDED(반려) | | |
| OD-06 | PARTIAL | Raw 미리보기 조회(웹 편입) / 기억·스킬·평가 분리 설계만 | RQ-01·RQ-03 MISSING |
| OD-07 | COMPLETE(LOCAL·배포) | R2·D-6 S1~S3 / LOCAL / O | S4 migration BLOCKED |
| OD-08 | MISSING | P4 | |
| OD-09 | PARTIAL | Pro·동시1·토큰 절감 LIVE, 논리 백업·분리 복원 운영 PASS, 볼륨 백업 Pro 전용 BLOCKED, 일일 보고 도구 | 자율 쓰기 비활성 유지 |
| OD-10 | CONFIRMED | 로드맵 유지 | |
| B-1~8 | B1 BLOCKED(Pro), B2·B3·B4 COMPLETE(LOCAL·배포), B5 BLOCKED(Trial→Hobby 전환 후), B6 COMPLETE(LIVE 첫 실행 PASS), B7 PARTIAL(운영 조사 완료·0020 승인 대기), B8 COMPLETE | | |
| P1-T2/T4/T5 | NOT_TESTED(Owner QA) | | |
| P1-T7/T8/T9 | COMPLETE(범위 내) / BLOCKED(볼륨 백업·0020) | | |
| P2-C1·REPORT | COMPLETE(LOCAL·배포) | Owner 화면 확인 대기 | |
| P2-REST | MISSING | 검증 기준·기억/스킬 승격·재시작 복구·지침 버전 | |
| P3~P5 | 계획 | | |

## 8. 집계 (주요 판정만)
- REGRESSION: R-CHAT-05, R-CTX-01/02/03/07, H01/S-014, F10(권한 회수 재전송), R-QUAL-02/R-HAR-01(AI 경로) — 모두 R1 전환(`b6248f8`) 이후.
- INTERRUPTED: F05 사실 검증(검증기 제거 후 대체 미구현), graphify 상시 갱신.
- MISSING: R-MAP-01 채팅 연결, Web Fetch/URL Context, A33-CBR-07, 공동 수행·업무 ID 연결, A34-KPI-02 콜 흐름, A34-ORCH-02 경영진 보고, A33-QCLOT-06, A33-TEAM-04, OD-08, RQ-01/RQ-03, P2-REST.
- BLOCKED: 08:00 예약, 독립 검수·채팅 검수·자율 정정 활성, 볼륨 백업, 0020, 직원 Claude(유료).
