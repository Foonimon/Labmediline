# RQ-01 AI 구조화 기억 설계 (PROPOSED — Owner 확인 전 구현·migration 없음)

- 작성: 2026-12-01, Claude Code. 근거: Owner 신규 요구 "대화는 AI 가 의미를 판단하고 구조화하여 기억한다", 아키텍처 그림의 'AI 기억 영역: 구조화 맥락(업무 목표·개인 기억·미완료 과제)', RV-01 감사 5절.
- 범위: 직원별 AI 에이전트의 **기억**. 업무 정본(SR·QC·Cal·거래처·장비·활동)은 PostgreSQL 업무 테이블이 계속 정본이고, 기억은 정본을 대신하지 않는다. Raw Data 3개월(RQ-02)·평가 저장소(RQ-03)는 별도 설계.

## 1. 현재 상태 (코드 기준)

| 저장소 | 쓰는 곳 | AI 가 읽는가 | 한계 |
|---|---|---|---|
| `messages` (대화 원문) | 모든 대화 | 최근 12턴 원문만 | 세션이 길어지거나 새 세션이면 앞 내용 소실, 구조 없음 |
| `chat_sessions.context` (JSONB) | 서버(현재 업무, CBR 사례 순번, 확정 대기 일정) | 간접(도구 결과) | 세션 안에서만, 의미 판단 없음 |
| `agent_memories` | 수동 API(`/api/sessions/.../memories`)만 | **안 읽음** | 내용 1줄, 종류·대상·상태 없음, AI 쓰기 경로 없음 |
| `customer_notes` | AI `save_customer_note`·화면 | 도구로 읽음 | 공용(팀장 승인) — 개인 기억 아님 |
| `session_work_records` | AI `update_work_record` | 패널 | 업무 기록 초안 — 기억 아님 |
| `session_inbox`·`memory_versions` | 승인된 공용 지식 전달 | 안 읽음 | 레거시 규칙 경로용 |
| `context_checkpoints`·`context.py` 압축 | 레거시(R1 이후 채팅 미사용) | — | `digest` 만 다른 화면에서 사용 |

결론: AI 가 대화에서 의미를 뽑아 **장기·구조화**해 두고 다음 대화에서 다시 쓰는 경로가 없다.

## 2. 설계 원칙

1. **판단은 AI, 보장은 서버.** 무엇을 기억할지·언제 갱신·완료할지는 AI 가 도구로 결정한다. 서버는 스키마·권한·크기·중복·감사만 강제한다(정규식 판단 없음).
2. **기억은 정본이 아니다.** 수량·S/N·이력 같은 업무 사실은 기억이 아니라 업무 테이블에서 조회한다. 기억에는 "무엇을 하려는지·무엇이 남았는지·직원의 선호" 같은 맥락만 둔다.
3. **개인 기억은 본인 에이전트만.** 팀 공유가 필요한 거래처 특이사항은 기존 `customer_notes`(팀장 승인)로 분리 유지.
4. **원문과 연결, 원문과 독립.** 각 기억은 근거 메시지 ID 를 가진다. 원문이 3개월 후 만료돼도(RQ-02) 구조화된 기억은 남고 "원문 만료"로 표시된다.
5. **권한은 읽을 때마다 재확인.** 기억이 가리키는 거래처 권한이 회수되면 그 기억은 보이지 않는다(WP01 과 같은 규칙).
6. **사용자가 보고 고칠 수 있다.** Dot 화면에서 기억 목록·수정·삭제(비활성).

## 3. 데이터 모델 (0019 제안, 추가형)

기존 `agent_memories` 를 확장한다(새 테이블 대신 — 기존 행 보존, 같은 의미 계열).

| 열 | 형식 | 설명 |
|---|---|---|
| memory_id, agent_id, content, source_message_id, active, created_at | 기존 | 그대로 |
| kind | varchar(20) | `GOAL`(진행 중 업무 목표) · `OPEN_ITEM`(미완료 과제) · `FACT`(개인 사실·선호) · `SESSION_SUMMARY`(대화 요지) · 기존 행은 `FACT` |
| status | varchar(20) | `ACTIVE` · `DONE` · `SUPERSEDED` · `EXPIRED` |
| title | varchar(200) | 한 줄 요약(목록·프롬프트용) |
| payload | JSONB | 종류별 구조화 필드(아래) |
| customer_id, device_id, task_id, activity_id | uuid null | 대상 참조(권한 재확인·관련 기억 검색용) |
| source_message_ids | JSONB | 근거 원문 메시지 ID 목록(원문 만료 후에도 ID 유지) |
| origin | varchar(10) | `AI` · `USER` |
| version, updated_at | int, ts | 갱신 시 증가, 변경 이력은 `agent_memory_revisions`(전/후) |
| due_on, valid_until | date null | 미완료 과제 기한, 기억 유효기간 |
| dedupe_key | varchar(200) | (kind, 대상, 정규화 제목) — 같은 기억 중복 생성 방지 |

`payload` 예:
- GOAL: `{"objective": "다온의원 LX-7180 누수 원인 확정", "next_step": "실링 교체 후 1주 모니터링", "related": ["SR-0010"]}`
- OPEN_ITEM: `{"what": "가람내과 견적서 재발송", "waiting_for": "원장 확인", "promised_to": "가람내과"}`
- FACT: `{"statement": "화요일 오전은 학술 세미나로 방문 불가", "category": "schedule_preference"}`
- SESSION_SUMMARY: `{"topics": [...], "decisions": [...], "unresolved": [...], "session_id": "..."}`

## 4. 쓰기 경로 (AI 도구)

| 도구 | 동작 | 서버 강제 |
|---|---|---|
| `remember` | kind·title·payload·대상 참조로 기억 생성 또는 같은 dedupe_key 기억 갱신 | 스키마 검증, 대상 거래처·장비 권한, 본인 에이전트만, 크기(제목 200·payload 4KB), 활성 기억 상한(예: 300건 — 넘으면 오래된 SESSION_SUMMARY 부터 EXPIRED), 감사 기록 |
| `update_memory` | 상태(DONE·SUPERSEDED)·내용 갱신 | 본인 기억만, 버전 증가·이력 |
| `recall_memory` | 질의·대상·종류로 검색 | 권한 재확인 후 반환 |

- 업무 기록과의 경계: 실제 업무(활동·일정·장비 등록)는 기존 업무 도구로 저장하고, 기억에는 "남은 일·목표·선호"만. OPEN_ITEM 이 실무 업무(practical_tasks)로 등록되면 `task_id` 를 연결하고 업무 상태를 따른다(중복 관리 방지).
- 시스템 지침에 추가: "대화에서 앞으로도 필요한 목표·남은 일·직원 선호가 나오면 remember 로 남기고, 해결되면 update_memory 로 닫는다. 업무 사실(수량·S/N·이력)은 기억하지 말고 DB 를 조회한다."

## 5. 읽기 경로 (다음 대화에서 쓰기)

1. **기억 요약(memory brief)** 을 매 턴 시스템 지침 뒤에 붙인다(약 1,500자 상한):
   - ACTIVE GOAL·OPEN_ITEM(기한 가까운 순, 최대 10), FACT(최대 10), 직전 세션 SESSION_SUMMARY 1건.
   - 이번 메시지·최근 대화에 나온 거래처와 연결된 기억을 우선.
   - 권한 밖 거래처 기억 제외. 이 요약은 "참고 맥락"으로 표시하고 정본 수치는 도구로 다시 조회하라고 지시.
2. 더 필요하면 AI 가 `recall_memory` 로 검색(제목·payload ILIKE + 대상 일치 + 최신순; 벡터 검색은 규모가 커지면 2단계 검토).
3. **긴 세션·새 세션**: 대화 이력 12턴을 넘으면 AI 가 SESSION_SUMMARY 를 갱신하도록 지시(서버가 "이력 잘림" 신호를 지침에 넣음). 새 세션은 직전 요약을 brief 로 이어받는다.

## 6. 화면

- Dot '메모리' 영역: 활성 목표·남은 일·사실 목록, 근거 원문 링크(만료 시 '원문 만료'), 수정·완료·삭제(비활성).
- 채팅: AI 가 기억을 남기거나 닫으면 작은 표시("기억함: …")로 알림.

## 7. 보안·품질

- 개인 기억은 본인 에이전트만 읽기·쓰기. 관리자·팀장도 열람하지 않는다(현 정책과 동일 — 변경은 Owner 결정).
- 잘못 기억(오인·주입) 대응: 사용자 수정·삭제, 출처 메시지 표시, AI 생성분 `origin=AI` 구분.
- 외부 전송: 기억 요약도 AI 제공자(Gemini/Claude)로 전송된다 — 대화 원문과 같은 등급의 데이터로 취급.
- 평가 사용 금지: 기억은 직원 평가(RQ-03)에 쓰지 않는다.

## 8. 시험 계획

- 도구 단위: 생성·중복 갱신·완료·권한 밖 대상 거부·상한 초과 만료·감사 기록.
- 대화 흐름(Mock): 1턴에서 목표 기억 → 새 세션에서 brief 로 이어받아 답 / 권한 회수 후 해당 기억 숨김 / 실무 업무 등록 시 OPEN_ITEM 연결.
- 실제 Gemini(합성 DB): "다음 주에 가람내과 견적 다시 보내야 해" → OPEN_ITEM 생성 → 다른 세션에서 "내가 해야 할 일 뭐 있지?" → 기억 기반 답.

## 9. 단계

| 단계 | 내용 | migration |
|---|---|---|
| M1 | `agent_memories` 확장(0019), `remember`·`update_memory`·`recall_memory`, brief 주입, Dot 메모리 목록 | 0019(추가형) |
| M2 | SESSION_SUMMARY 자동 갱신 지시·새 세션 이어받기, 원문 만료 표시(RQ-02 연동) | 없음 |
| M3 | 총괄 AI 가 OPEN_ITEM·GOAL 을 팀 관점으로 요약(개인 열람 정책 결정 후) | 결정 후 |

## 10. Owner 결정 필요

1. 저장 위치: 같은 PostgreSQL 의 `agent_memories` 확장(권장 — 새 서비스·비용 없음) vs 별도 저장소.
2. 개인 기억 열람 범위: 본인만(권장) / 팀장 일부 허용.
3. 기억 보관 기간: 원문 3개월과 무관하게 활성 동안 유지(권장), 완료·만료 기억은 N개월 후 삭제 여부.
4. M1 착수 시 0019 migration 배포 승인(백업 정책 포함).
