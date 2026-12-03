# P1-T9 Google 검색 제안 칩 — 공식 조건·현재 구현 차이·영향 보고 (결정 대기)

- 작성 2026-12-03. 상태: **Owner A안 결정(2026-12-03) → 구현 LOCAL_PASS**. 남은 위험: 관리자 품질 화면의 '관련 채팅 원문'(AI 답변 본문)에 그라운딩 내용이 섞일 수 있음(OD-03 업무 채팅 검수 범위) — 필요 시 별도 결정.
- 출처(2026-12-03 조회): Gemini API 약관 https://aistudio.google.com/docs/terms ("Effective March 23, 2026" — 이후 개정 여부 미확인), Google 검색 그라운딩 문서 https://aistudio.google.com/docs/google-search (ai.google.dev 주소에서 이동, 갱신일 표시 없음). generateContent 응답 필드명(`searchEntryPoint.renderedContent`)은 이번에 공식 문서로 재확인하지 않음 → 구현 시 실제 응답으로 확인.

## 1. 공식 조건 (요지 — 원문 인용)
| 항목 | 조건 |
|---|---|
| 칩 표시 | 그라운딩 결과는 "the associated Search Suggestion(s)" 와 함께, 질문한 최종 사용자에게만 표시("will only display the Grounded Results with the associated Search Suggestion(s) to the end user who submitted the prompt"). 문서: 검색 제안은 UI 렌더링용 HTML, 사용 조건은 약관 참조. **예외 조항 없음** → 웹검색 결과를 보여주면 칩도 보여야 하는 것으로 해석 |
| 변경 금지 | 서면 허락 없이 그라운딩 결과·검색 제안을 "modify, or intersperse any other content with" 금지 → 칩 HTML/CSS 임의 변경 금지 |
| 링크 | 링크·칩과 목적지 사이 중간 페이지·리디렉션 금지 |
| 추적·분석 | 그라운딩 결과·제안의 캐시·분석·학습("cache, frame, syndicate, resell, analyze, train on") 금지, 클릭/링크 추적 금지 |
| 저장 | 그라운딩 결과 텍스트는 **최대 2년**, 허용 목적만: 표시 평가, **그 사용자 본인의 대화 이력 표시**, 짧은 기능 호출 재사용. 그 외는 법적 최소 기간 |
| 다른 사용자 | 결과는 질문한 사용자에게만. 사용자가 개별 결과를 복사하는 것은 허용, 자동 수집은 금지 |
| 무료 등급 | 입력·응답이 Google 제품 개선에 쓰이고 **사람 검토자가 읽을 수 있음**. 유료는 개선에 쓰지 않음. 그라운딩용 질문·출력은 두 등급 모두 30일 보관 |
| 사내 전용 앱 | 별도 예외 없음(앱은 개발자가 소유·운영, 업무용) |

## 2. 현재 구현과의 차이 (코드 확인)
| # | 현재 | 조건과의 관계 |
|---|---|---|
| G1 | `harness/gemini_web.py` 가 `webSearchQueries`·`groundingChunks`·`groundingSupports` 만 읽고 **검색 제안(칩) HTML 은 버림**. 화면(`components/Evidence.tsx`)은 출처 링크만 표시 | **미충족** — 웹검색 결과를 보여주면서 칩 없음 |
| G2 | 출처 제목·링크·발췌를 `web_sources` 테이블에 저장(기한 없음) | 본인 대화 이력 표시 목적이면 2년 안 허용. **보관 기한 미설정** |
| G3 | 관리자 품질 화면(`api/quality.py` 사례 상세, 관리자 전용)이 다른 직원 대화의 웹 출처를 표시 | "질문한 사용자에게만" 과 **충돌 가능** |
| G4 | 출처에 등급(tier)·검증 상태 분류, 인젝션 의심 발췌는 "[차단]" 문구로 대체 | "analyze"·"modify" 금지와 **해석 여지**(보안 목적 차단은 유지 권장, 대체 문구 대신 미표시가 더 안전) |
| G5 | 검색어는 민감정보 제거 후 전송. 단 무료 등급이라 대화 내용 자체가 사람 검토 대상 | 기존 Owner 결정(무료 등급 사용) 범위. 회사 정보 입력 주의 안내는 별도 |

## 3. 선택지
| 안 | 내용 | 영향 |
|---|---|---|
| **A (권장)** | 칩 표시 구현: 응답의 검색 제안 HTML 을 **수정 없이** 격리된 iframe(sandbox)으로 웹검색 결과 바로 아래 표시 + `web_sources` 보관 2년 기한·만료 정리 + 관리자 품질 화면의 웹 출처는 건수·도메인만(내용 비표시) + 인젝션 의심 출처는 대체 문구 대신 비표시 | 코드 변경(백엔드 저장 필드 1개 — JSON 기존 열 활용, migration 불필요 예상) · 칩 HTML 이 대화마다 수 KB 저장(용량 영향 작음) · 화면에 Google 칩이 보임 |
| B | 웹검색 결과는 AI 답변 작성에만 쓰고 화면에 출처·결과를 표시하지 않음 | 칩 의무 회피 해석은 **불확실**(답변 자체가 그라운딩 결과) — 권장 안 함 |
| C | 웹검색 끄기(`GEMINI_WEB_SEARCH_ENABLED=false`) | 조건 위반 위험 0, 웹검색 기능 상실(A1/P1-T2 무의미) |
| D | 현행 유지 | 약관 미충족(G1·G3) 상태로 운영 |

## 4. Owner 결정 필요
1. A / B / C / D 중 선택(권장 A). A 선택 시 구현·격리 시험·배포는 기존 P1 범위로 진행.
2. 관리자 품질 화면에서 다른 직원 대화의 웹 출처 내용을 숨기는 것(G3) 동의 여부.
