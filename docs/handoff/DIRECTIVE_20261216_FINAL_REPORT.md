# 통합 지시서(2026-12-16 03:00 KST 예약 실행) 결과 보고

작성: Claude Code 클라우드 세션 · 작업 브랜치 `claude/affectionate-thompson-s8tf4x` → 운영 `wip/mvp-stage1-4`(Railway 자동/수동 배포).
판정 표기는 지시서 §30 기준. **모든 자동 시험의 Gemini·Hermes 응답은 MockTransport(합성)이며 LIVE 결과가 아니다.** OWNER_ACCEPTED 는 아직 없음.
DB migration 없음(운영 revision 0020 유지) — 이번 작업은 표 구조를 바꾸지 않고 기존 표를 재사용했다.

## 1. 완료한 요구사항(요약 — 상세는 08 추적표 `FX-P1-*`·`FX-P2-*`·`FX-P3-*`·`FX-PD-*`·`FX-P4-*`)
| PHASE | 지시서 | 내용 | 판정 |
|---|---|---|---|
| 1 | §2 | 공용 지식·웹 결과 저장 = 제안(내용·해시·30분) → 버튼/엄격한 짧은 승인만, 다른 도구로 웹 우회 차단 | LOCAL_PASS · DEPLOYED |
| 1 | §3 | Gemini 비용 원자적 예약·정산·해제·만료(동시 12건에서 상한 초과 0) | LOCAL_PASS · DEPLOYED |
| 1 | §4·§5·§9.5 | 사후 검수 실행 보장·개정 일치(STALE 거절)·수정 시 재검수·근거 메시지 범위·24시간 초과 보고 | LOCAL_PASS · DEPLOYED |
| 1 | §6 | 직접 대화 답변 사실 대조(기록 번호·건수·완료 주장), 출처 유형 구분, 배지 | LOCAL_PASS · DEPLOYED |
| 1 | §7 | Next 15.5.29·postcss 8.5.34 → npm audit 0 | LOCAL_PASS · DEPLOYED |
| 1 | §8 | 요약 근거 연결·무효화·재구성, 전달된 공용 기억 최신 연결, 모델 키 통일·임베딩 캐시 v2·큐 색인·HYBRID·복합 검색 | LOCAL_PASS · DEPLOYED |
| 1 | §9 | 웹 이중 검수 단계 구분(독립 재검색 없으면 OK 불가), 배정 추천 직무·충돌·동선·재추천, 일정 노출 점검, QC/Cal 상태 분리 확인 | LOCAL_PASS · DEPLOYED (§9.4 Owner 확인 필요) |
| 2 | §11~§16 | 답변 피드백 → 원인 분류 → 회귀 사례, 도구 공백 신호 → 구조화 제안·단계·개발 명세, 스킬 버전·평가·Owner 활성·복구, 운영 기억, 사례 지식(가설/사실·적용 조건·빈도와 효과 분리), 사건 1건 전체 순환 시험 | LOCAL_PASS(MOCK Hermes) · DEPLOYED |
| 3 | §17 | Markdown(표·코드·목차·접기·복사·받기, 위험 HTML·링크·외부 이미지 차단), 답변 모드, 생성 중단(부분 답변·재실행 없음)·이어쓰기·재시도 | LOCAL_PASS(브라우저 확인) · DEPLOYED |
| 3 | §20·§21 | DB 계산 그래프(조건·표본·근거), XLSX·DOCX·PPTX·PDF·MD 파일(본인만·DB 미등록) | LOCAL_PASS · DEPLOYED |
| D | §23·§25·§26 | 메뉴 5묶음, 콜 접수·처리(종결≠해결·SR 연결·통계), 상태 표시 정합성(Hermes 배지·품질 평가 문구) | LOCAL_PASS · DEPLOYED |
| 4 | §19·§22 | 이미지 생성 연결(운영 미활성)·모델 비교 하네스(MOCK) | IMPLEMENTED·MOCK_PASS · 운영 BLOCKED |

## 2. 수정한 코드·파일(주요)
백엔드: `memory_tools.py`·`gemini_budget.py`·`post_review.py`·`harness/fact_check.py`·`harness/freshness.py`·`harness/compaction.py`·`semantic.py`·`kgraph.py`·`names.py`·`hermes_verify.py`·`assignment.py`·`hermes_learning.py`·`charts.py`·`docgen.py`·`calls.py`·`imagegen.py`·`api/calls.py`·`api/hermes.py`·`api/sessions.py`·`api/quality.py`·`harness/direct_agent.py`·`harness/runtime.py`·`harness/work_tools.py`·`harness/tools.py`·`hermes_bridge.py`·`hermes_owner_actions.py`·`hermes_tools.py`·`scripts/model_compare.py`.
프런트: `components/Markdown.tsx`·`DataChart.tsx`·`HermesLearning.tsx`·`ChatBubble.tsx`·`Shell.tsx`, `app/calls/page.tsx`·`chat/page.tsx`·`hermes/page.tsx`·`quality/page.tsx`·`personal-agent/page.tsx`, 의존성 next 15.5.29·react-markdown 10.1.0·remark-gfm 4.0.1(+postcss override). 백엔드 의존성 python-docx 1.1.2·python-pptx 1.0.2.

## 3. 관련 커밋(시간 순)
`66b1ddc` PHASE 1(저장 동의·예산 예약·사후 검수) · `fa6e6ed` PHASE 1(사실 대조·의미 검색·최신성·보안 패치) · `3842a55` PHASE 1 §9 · `4e290ad` PHASE 2 · `0e2a94d` PHASE 3 · `0353e24` PART D · `eb11925` 쓰기 도구 검토·UAT 표 · `a317d49` PHASE 4 · `4e02a0a`·`9c59ede`·`735204e` 운영 채팅 HTTP 400 수정(최종 근본 수정 `735204e`) · 보고서 커밋.

## 4. 추가·변경한 시험
추가: `test_save_consent.py`·`test_budget_reservation.py`·`test_hermes_learning.py`·`test_chat_ux.py`·`test_calls.py`·`test_imagegen.py`·`test_model_compare.py`.
보강: `test_post_review.py`·`test_compaction.py`·`test_semantic_search.py`·`test_direct_agent.py`·`test_assignment.py`·`test_owner_20261207/08.py`·`test_gemini_budget.py`.
기대값 변경(의도된 변경, 사유 기록): `test_hermes_tools.py` 도구 묶음 목록에 `learning` 추가 · `test_rec01_protection.py` 쓰기 도구 목록에 콜·문서·이미지 도구 추가(보호 검토 주석) · `test_rec07_briefing.py` 날짜 의존 실패 수정(+31일이 주말). 기존 시험 삭제·skip 없음.

## 5. 실제 시험 결과
백엔드 전체 회귀(격리 PG18 합성 DB): 588+1(날짜) → 594 → 595 → 598 → 604 → 605(+1 목록 갱신) → **609 passed(`a317d49`)**. 프런트 `tsc`·`next build` 매 단계 통과, `npm audit` 0건.
브라우저(로컬 운영 빌드, Chromium): rec09 21/21, v2.4 화면, Markdown 안전성(XSS 0·외부 이미지 차단·javascript 링크 제거), iPhone 13 가로 넘침 0px.
운영 확인: 배포 SHA api·web·hermes 일치, DB 0020, 웹 200, 새 API 비로그인 401(존재), Hermes health 200.

## 6. 미해결 결함·원인
- 실제 모델(LIVE) 검증 미실행: 새 기능 대부분이 실제 Gemini·Hermes 응답으로는 확인되지 않음(시험은 MOCK).
- §18 원본 이미지 직접 판독 vs OCR 정확도: 실자료 정답셋·외부 전송 범위 확인 필요 — 미착수.
- §24 역할별 전용 첫 화면: 기존 화면 조합(전용 화면 미구현).
- UAT-09 5·10명 동시 사용자 부하 시험 미실행.
- `e2e/run_e2e.cjs` E04 는 규칙 엔진 시절 시나리오 — 재작성 필요(이번 변경과 무관).

## 7. 기존 기능 회귀 여부
전체 회귀에서 기존 시험 실패 없음(날짜 의존 1건은 시험 결함으로 수정). 메뉴 재배치는 주소를 바꾸지 않음.
**운영 회귀 1건(복구됨)**: `eb11925` 배포(09:18 KST)부터 `9c59ede` 배포(10:06 KST)까지 약 48분간 모든 직원 AI 채팅이 `GEMINI_HTTP_400`.
- 실제 원인(운영 로그의 Gemini 거부 사유로 확인): `schema at top-level requires unspecified property 'title'`. 도구 스키마 축소 함수 `compact_schema` 가 메타데이터 `title` 을 지우면서 `title` 이라는 이름의 **필드**까지 지워, 새 도구 `register_call`·`make_document` 의 required 에만 `title` 이 남았다.
- 1차 수정 `4e02a0a`(표 스키마 anyOf 제거)는 원인을 잘못 짚어 **해결하지 못함**(이전 판의 '약 10분·4e02a0a 로 복구' 기록은 틀렸음).
- 2차 `9c59ede`: 400 이면 새 도구를 빼고 1회 재시도 + Gemini 거부 사유를 로그에 기록 → 10:18 KST 운영에서 재시도 후 200 연속 확인(채팅 복구, 단 새 도구는 그 대화에서 빠짐).
- 근본 수정 `735204e`: `compact_schema` 가 properties·$defs 의 필드 이름을 보존. 시험 2종(required ⊆ properties, 축소 전후 필드 이름 동일) — 수정 전 코드에서 실패 확인. 운영 `2e2682a` 에서 LIVE_PASS: 12-16 20:49~21:39 KST 실제 채팅 Gemini 호출 200 65건·503 4건·400 0건.
- 교훈: 모의 응답 시험은 실제 Gemini 스키마 검증을 대신하지 못함. 실패 시 외부 API 의 거부 본문을 처음부터 기록했어야 함.

## 8. 실제 운영 배포 SHA
`3842a55`(PHASE 1) → `4e290ad`(PHASE 2) → `eb11925`(PHASE 3·PART D) → `4e02a0a`(PHASE 4 + 1차 수정, 400 미해결) → `9c59ede`(400 시 재시도·원인 기록, 채팅 복구) → **`735204e`(근본 수정)** — 운영 반영 결과는 STATUS 에 기록.

## 9. Owner 승인·설정이 필요한 항목
1. **캘린더 상세 공개 범위(FX-P1-CAL)**: 지금 캘린더·AI 일정 도구는 거래처 범위 안 일정 상세를 모든 직원에게 보여 줌. 12-15 결정('팀원은 외근·휴가만')은 업무 현황 화면 — 캘린더에도 적용할지.
2. **이미지 생성 켜기(§19)**: 유료 이미지 모델 사용 승인 + `IMAGE_GEN_MODEL`·`IMAGE_GEN_PRICE_USD`(공식 문서 확인).
3. **Gemini 4 비교(§22)**: 실제 유료 호출로 비교 실행 승인(모델 이름·가격 공식 확인 후).
4. **K4 무료 전환 키**(책갈피 유지), **D10 저장소 비공개**(Owner 보류).
5. §18 실자료 판독 비교에 쓸 정답 자료·외부 모델 전송 범위.
6. 새 기능 실사이트 인수(OWNER_ACCEPTED): 채팅 Markdown·답변 모드·생성 중단, 콜 접수·처리, Hermes '학습·개선' 패널, 답변 피드백.

## 10. 다음 작업 위치
08 추적표 하단 `FX-*` 표 · `docs/qa/UAT_DIRECTIVE_20261216.md` · STATUS 책갈피. 우선순위: Owner 인수 피드백 반영 → §24 역할별 첫 화면 → UAT-09 부하 시험 → §18 판독 비교(승인 후).
