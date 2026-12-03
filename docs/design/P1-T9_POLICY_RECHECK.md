# P1-T9 정책 정합성 재점검 — Google 검색 그라운딩 (보고, 정책 변경 없음)

- 작성 2026-12-03. 상태: **Owner 결정(ADR-OWNER-20261203-B 2·3·4) → R1·R2·R3·R4 구현(`146eb10`)**. 기존 저장 칩 HTML 삭제는 범위 보고 후 별도 승인.
- 대조 기준: Gemini API 추가 약관 https://aistudio.google.com/docs/terms ("Effective March 23, 2026", 2026-12-03 재조회) · Google 검색 문서 https://aistudio.google.com/docs/google-search · Owner 정본: Raw 3개월(RAW_DATA_RETENTION_DESIGN §8 Owner 결정: 달력 3개월·연장 없음), OD-03(업무 채팅 검수 허용, 개인 기억·업무 외·인증정보 제외).

## 1. 약관 확인 결과 (원문 인용 요지)
| 항목 | 약관 | 결론 |
|---|---|---|
| 2년 | "You may copy and store, **for up to two (2) years**, the text of the Grounded Result(s)" — 허용 목적 3가지: 표시 평가·최적화 / **최종 사용자 본인의 대화 이력 열람** / 함수 호출 재제출(조건부) | **최대 허용 기간이지 의무가 아님**. 더 짧게 보관해도 됨. 삭제 의무 기간은 없음 |
| 검색 제안(칩) HTML | 저장 예외는 법령 준수 목적뿐: "copy and store the Grounded Result and Search Suggestions solely for the purpose of and for the minimum time necessary to comply with applicable law" | **대화 이력용 저장 허용 목록에 칩이 없음** |
| 링크(출처 URL) | 저장 예외 목록에 명시 없음. 링크로 색인 구축·자동 수집 금지 | 그라운딩 결과 표시의 일부로 보관하는 것은 해석 여지 |
| 검색어·프롬프트 | 그라운딩 제한 조항은 결과·제안·링크만 다룸(검색어 저장 제한 없음). Google 측은 프롬프트·출력 30일 보관 | 우리 검색어 저장은 약관상 제한 없음 → **Raw 정책(3개월)만 적용** |
| 다른 사용자 표시 | "will only display the Grounded Results with the associated Search Suggestion(s) **to the end user who submitted the prompt**" — 관리자·검토자 예외 없음 | 관리자·Hermes 검수 열람은 예외 조항 없음 |
| 분석·학습 | "cache, frame, syndicate, resell, **analyze, train on, or otherwise learn from** Grounded Results or Search Suggestions" 금지(최종 사용자·제3자에게 허용도 금지) | 기억·스킬 축적, 분석 집계에 쓰면 위반 소지 |

## 2. 현재 구현과의 차이 (코드 확인)
| # | 경로 | 상태 | 판정 |
|---|---|---|---|
| P1 | **칩 HTML 을 대화 메시지(`content_blocks.evidence.web.search_suggestions`)에 저장**(2년 정리 대상) | 95f4059 구현 | **약관과 충돌 가능** — 칩은 대화 이력 목적 저장 허용 목록에 없음. 반면 표시 의무("결과는 제안과 함께")와 이력 저장 허용("본인 대화 이력")이 같이 있어, 이력 재표시 때 칩을 어떻게 할지 약관이 명확하지 않음 |
| P2 | 2년 정리(`web_retention.py`, 730일) | 구현 | Owner Raw 3개월 정책(WEB_RAW·CHAT_TEXT·AI_RUN = 3개월, 연장 없음)보다 **김** → Owner 정본과 불일치. 단 Raw 정책은 아직 ACTIVE 아님(DRY_RUN 전) |
| P3 | 관리자 품질 화면 웹 출처 | 도메인만(95f4059) | 대체로 정합 |
| P4 | 관리자 품질 화면 '관련 채팅 원문'(AI 답변 본문) | 그대로 표시 | 답변 본문에 그라운딩 내용이 섞임 → **다른 사용자 표시** 해당 소지 |
| P5 | Hermes 업무 채팅 검수(OD-03, P2 미구현) | 현재 Hermes 도구는 상태·건수만(채팅·웹 결과 접근 없음) — 확인 | 구현 시 웹 근거 답변을 Hermes 가 읽고 **기억·스킬에 남기면 "learn from" 위반 소지** |
| P6 | 총괄 AI 독립 검수(`reviewer.py`) | 업무 활동의 `source_message_ids`(직원 발화) 원문을 모델에 전달 | 직원 발화 위주라 위험 낮음. AI 답변이 근거로 들어가는 경우만 해당 |
| P7 | 본인 대화 문맥 재사용(`context.py`, 같은 사용자·같은 에이전트) | 구현 | 본인 대화 이력 목적 범위 — 정합 |
| P8 | 백업(볼륨·덤프) | 백업 0건 | 백업 도입 시 그라운딩 결과가 백업에 남는 기간 = 백업 보관 기간(Raw 정책: 백업 ≤ 3개월) |
| P9 | 운영 읽기 전용 조회(`ops_readonly` table-counts) | 건수만 | 정합 |

## 3. 조정안 (Owner 결정 전 미적용)
| 안 | 내용 |
|---|---|
| **R1 (권장) 보관 기간** | 그라운딩 결과·출처·검색어 = **Raw 공통 정책의 WEB_RAW 3개월**에 편입(별도 2년 작업은 Raw 정책 ACTIVE 전까지 상한 안전장치로만 유지 → ACTIVE 시 제거). 2년은 약관 최대치일 뿐 |
| **R2 (권장) 칩 저장** | 칩 HTML 은 **응답 시점 표시만 하고 저장하지 않음**(이력 재표시 때는 출처 링크만, 또는 "검색 제안은 응답 시점에만 표시" 안내). 대안: 현행 유지(이력에서도 칩 표시, 2년/3개월 정리) — 약관 해석 위험 남음 |
| **R3 (권장) OD-03 예외** | OD-03 권한은 그대로. 예외만 추가: 다른 사람(관리자·팀장·Hermes)이 직원 대화를 볼 때 **웹검색 근거가 붙은 AI 답변은 본문 대신 "웹검색 근거 답변(질문 직원만 열람)" + 도메인 수만** 표시. 직원 발화·회사 DB 근거 답변은 기존대로 검수 가능 |
| **R4 (권장) Hermes** | Hermes 채팅 검수 도구(P2) 설계에 웹 근거 답변 제외 필터 + Hermes 기억·스킬에 그라운딩 내용 저장 금지 규칙(스킬 문서·도구 응답 표시) |
| R5 | 백업 보관 기간 ≤ 3개월(Raw 정책과 동일)로 백업 일정 설계(P1-T7 Daily 6일·Weekly 27일은 충족) |

## 4. Owner 결정 필요
1. 웹검색 결과 보관: R1(Raw 3개월 편입) / 현행 2년 상한 유지.
2. 칩 HTML: R2(저장 안 함, 응답 시점만 표시) / 현행(저장·이력 표시).
3. OD-03 예외 R3·R4 적용 여부(검수 권한 자체는 유지).


## 5. 적용 결과 (2026-12-03, `146eb10`)
- R2: 칩은 `harness/live` 메모리(질문 본인·30분)로만 전달, 실행 조회 API(본인 전용)가 응답 시점에 내려줌. DB 어디에도 저장 안 함(시험: messages·run_events·agent_runs 검색 0). 과거 대화 재표시: 그라운딩 답변 본문·출처 링크는 본인 대화 이력(약관 허용 목적)으로 표시, 칩 자리에는 "Google 검색 제안은 답변 시점에만 표시(약관상 저장하지 않음)" 안내. 약관이 이력 재표시 때 칩을 요구하는지는 명시가 없음 → 남은 해석 위험으로 기록.
- R1: 별도 2년 정리 작업 삭제. Raw 공통 미리보기(`ops/readonly/raw-age`)에 web_sources·검색어·메시지 웹 결과·실행 기록 웹 결과 편입(달력 3개월, 삭제 없음).
- R3·R4: `harness/grounding_guard` — 질문자 외(관리자 품질 화면, 독립 검수 AI 입력, Hermes MCP 출구 전체)에는 웹 근거 AI 답변 본문을 표지로, 웹 결과 묶음 키 제거. 회귀 사례(평가 저장소)는 직원 질문만 저장 — 확인. Hermes 는 현재 채팅 열람 도구 없음, 향후 OD-03 도구도 같은 출구를 지남.
- 기존 저장 칩 HTML: 95f4059~146eb10 사이 응답에서 저장된 것만 해당. 범위는 `ops/readonly/search-suggestion-stored`(건수·크기·기간)로 조사 → 보고.
