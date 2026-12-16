# 통합 지시서(2026-12-16) 최종 인수시험(UAT-01~12) 대응표

판정 기준(지시서 §30): IMPLEMENTED · MOCK_PASS · LOCAL_PASS · LIVE_PASS · DEPLOYED · OWNER_ACCEPTED · BLOCKED · DEFERRED.
이 표의 시험은 모두 **격리 PostgreSQL 18 합성 DB**에서 실행했다. Gemini·Hermes 응답은 MockTransport/합성 호출이며 **실제 모델 결과(LIVE)가 아니다**.
OWNER_ACCEPTED 는 Owner 실사이트 확인 전이므로 아직 없음.

| UAT | 내용 | 판정 | 근거(시험·화면) | 남은 것 |
|---|---|---|---|---|
| UAT-01 전사 지식 전달 | A 등록 SR → Hermes 검수 → B·C 질문 시 원본 근거·최신 지식 | LOCAL_PASS(MOCK Hermes) | `test_hermes_learning.py::test_one_case_through_the_whole_learning_cycle` — 사후 검수 통과 리포트 → 사례 지식(가설·적용 조건·근거 개정) → 다른 직원 `search_shared_knowledge` 결과 | 실제 Gemini 가 그 지식을 골라 답하는지는 LIVE 미시험 |
| UAT-02 지식 정정 | 리포트 수정 후 기존·신규 대화 모두 최신 정보 | LOCAL_PASS | 리포트 수정 → 재검수 대기(`test_post_review`), 근거 리포트 수정 시 지식 '최신 확인' 표시, 이전 답에 서버 표지·요약 재구성(`test_compaction.py` 3건, 학습 순환 시험) | LIVE 미시험 |
| UAT-03 Hermes 자율 개선 | 도구 공백 분석 → 제안 → Owner 협의 → 개발 요청서 | LOCAL_PASS(MOCK Hermes) | `tool_gap_signals`·`propose_task(NEW_TOOL)`·단계·`dev-spec`(`test_hermes_learning.py::test_proposal_lifecycle_*`) | 개발 시스템 자동 전달 없음(명세 복사) — 설계상 |
| UAT-04 Hermes 독립 검수 | 잘못된 SR → 확인 요청 → 수정 → 최신 개정 재검수, 미검수는 완료 표시 안 함 | LOCAL_PASS(MOCK Hermes) · 운영에서 실제 검수 1건 AI_REVIEWED 확인(2026-12-15) | `test_post_review.py`(개정 불일치 거절·재검수·근거 메시지 범위) | — |
| UAT-05 학습·재발 방지 | 오답 교정 → 평가·개선 이력 → 회귀 재확인 | LOCAL_PASS | 피드백 → 원인 분류 → `regression_cases` → `regression_result`(Hermes 재평가 기록), 반복 원인 집계 | 같은 질문을 실제 모델로 자동 재실행하는 하네스는 없음(Hermes 재평가 기록) |
| UAT-06 채팅 가독성 | 장문·제목·표·목차·출처·코드·차트, PC·모바일, 스트리밍·중단·이어쓰기·복원 | LOCAL_PASS | 브라우저(로컬 운영 빌드): Markdown 표·코드·복사·그래프·파일 카드, `<script>`·`javascript:`·외부 이미지 차단, iPhone 13 가로 넘침 0px. 중단·이어쓰기 `test_chat_ux.py` | 이미지 생성 표시는 §19 BLOCKED |
| UAT-07 이미지·OCR | OCR vs 원본 판독 정확도 비교 | NOT_RUN / BLOCKED | — | 실자료 정답셋 필요, 외부 모델 전송 범위 Owner 확인 필요 |
| UAT-08 파일 생성 | 보고서·그래프·문서·이미지 생성·열기 | LOCAL_PASS(이미지 제외) | XLSX·DOCX·PPTX·PDF·MD 생성 후 실제 열기(openpyxl·python-docx·python-pptx·%PDF), 본인만 다운로드 (`test_chat_ux.py`) | 이미지 생성 BLOCKED(유료 모델 승인 전) |
| UAT-09 비용·동시 처리 | 동시 사용자·예산 예약·정산·상한·KST 자정 | PARTIAL | 동시 12건 예약 경합에서 상한 초과 0(`test_budget_reservation.py`), 어제 사용분 미포함·만료 예약 정리 | 5·10명 이상 실제 동시 사용자 부하 시험 미실행, K4(무료 키) 보류 |
| UAT-10 권한·데이터 보호 | 개인 기억·공용 지식·웹·Hermes 범위·팀 일정 | LOCAL_PASS(일부 CONFLICT) | 저장 동의(`test_save_consent.py`), 웹 내용 우회 차단, 권한 회수 후 요약 재구성, 피드백은 본인 대화만, 스킬·운영 기억 직원 검색 제외, 생성 파일 본인만 | 캘린더 상세 공개 범위 Owner 확인 필요(FX-P1-CAL) |
| UAT-11 실제 업무 전체 흐름 | 콜 → 배정 → 처리 → SR → 검수 → 공용 지식 → 다른 직원 AI | LOCAL_PASS(구간별) | 콜·배정·SR 연결·종결(`test_calls.py`) + SR 검수 → 사례 지식 → 다른 직원 검색(학습 순환 시험) | 한 시험으로 전 구간 연결은 아님(구간 시험 조합) |
| UAT-12 장애 복구 | Gemini 오류·Hermes timeout·재시작·중단 | LOCAL_PASS | 기존 복구 시험(작업 lease·재시작·quarantine), 생성 중단 시 CANCELLED 유지·재실행 없음(`test_chat_ux.py`) | 실제 네트워크 장애 주입은 미실행 |

전체 회귀: `0353e24` 백엔드 전체(결과는 08 추적표·STATUS 최신 줄), 프런트 `tsc`·`next build` 통과, `npm audit` 0건.
