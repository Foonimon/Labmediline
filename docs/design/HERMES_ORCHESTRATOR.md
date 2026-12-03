# Hermes Agent 중앙 오케스트레이터 전환 — Phase 0~5 검증·구현 기록

- 상태: **PROPOSED / 개발 브랜치 전용**. 운영 브랜치·운영 DB·운영 배포는 변경하지 않음. 작성 2026-12-02, Claude Code.
- 표기: [확인] 코드·공식 자료·실행으로 확인 · [제안] · **UNKNOWN** · **[판정]**.

## 1. 결론 요약

| 항목 | 결과 |
|---|---|
| Hermes 자체(MIT, v0.23.6 고정) | [확인] 격리 환경 설치·게이트웨이·API 서버·MCP 연동·관리자 지시→점검→승인 대기 제안까지 **실제 동작** |
| 회사 Claude **구독**으로 중앙 Hermes 운영 | **[판정] FAIL** (현재 구조). 기술적으로는 가능, 약관상 허용 근거 없음 — §4 |
| 대안 | Claude **API 키**(Console 조직 키, Commercial Terms) — 기존 정본 v2.3 의 "단일 Claude API Key" 결정과 일치. **유료, Owner 승인 전 활성화 안 함**. 개발 검증은 기존 Gemini 무료 키(합성 데이터만) |
| 운영 연결(실제 직원 요청 처리) | **보류**(지시대로) |

## 2. 기존 정본·코드 조사 (Phase 0)

| 항목 | 근거 | 상태 |
|---|---|---|
| Google Drive 정본 | 세션에 연결 없음 | **UNKNOWN** |
| 총괄 오케스트레이터 정의 | `PROJECT_SPEC_v2.3.md` 18·25·54·65행: 직원별 에이전트 1 + **총괄 1**, 검증·평가·복합 분석·승인된 공용 메모리 갱신, **기능별 중앙 에이전트 금지**, 업무 데이터 read-only, 승인 대행·자동 배정 금지(224·251행) | [확인] 확정 |
| 모델 인증 정본 | 25행 "단일 Claude API Key(운영 목표 Opus 5.5)" | [확인] 확정 — 구독 인증은 정본에 없음 |
| 총괄 구현 | `backend/app/harness/orchestrator.py`: 규칙·SQL 엔진(`cbr-rules-0.1.0`), 도구 10종(장비 모델 식별·증상 확장·유사 사례·장비 이력·조치 결과 집계·재발 분석·조치 정렬·출처 검증·분석 요청·세션 전달), `orchestrator_requests` 영속 상태·체크포인트 | [확인] 구현(규칙 엔진, 자연어 Claude 미연결) |
| 독립 검수 | `app/reviewer.py` AI_REVIEW(기본 꺼짐), `RECORD_REVIEW` 큐 미수거 | [확인] 보류 중 |
| 작업 큐 | `app/jobs.py` work_jobs: 멱등 키 UNIQUE, 리스·재시도·격리(AGENT_RUN·PERSONAL_BRIEFING·AI_REVIEW·OUTBOX_SWEEP) | [확인] |
| 인프라 | Railway 프로젝트(api·web·Postgres), web 이 `/api` 를 내부망 api 로 프록시, api 외부 도메인 없음, Postgres 외부 주소 없음, 운영 DB revision 0019 | [확인] |
| SR·Raw 정책 | `docs/design/SR_PIPELINE_DESIGN.md`, `RAW_DATA_RETENTION_DESIGN.md` (PROPOSED + Owner 결정 기록) | [확인] |

## 3. 기능 대응표 (기존 총괄 ↔ Hermes)

| 기존 총괄 책임 | Hermes 대응 | 판단 |
|---|---|---|
| 자연어 요청 이해·계획 | Hermes 에이전트 루프 | **대체**(모델 인증 결정 후) |
| 하위 에이전트 위임 | `delegate_task`(병렬 서브에이전트) | 대체 가능 — 단, 정본 "기능별 중앙 에이전트 금지" 와 충돌하지 않게 **직원별 에이전트는 기존 유지**, Hermes 는 총괄 1개 |
| 도구 10종(CBR 분석) | 기존 코드 유지, Hermes 에 **MCP 도구로 노출**(다음 단계) | **추가 구현** — 결정론 계산은 기존 코드 |
| 업무 데이터 read-only | MCP 도구를 읽기 전용 + `propose_task` 만으로 제한 | [확인] 구현 |
| 승인 대행 금지 | 제안은 `AWAITING_APPROVAL`, 큐 미수거, 관리자만 승인 | [확인] 구현·시험 |
| 작업 상태·체크포인트 | Hermes runs/sessions + 사이트 `work_jobs`(HERMES_TASK)·감사 | 병행 |
| 장기 기억·스킬 | Hermes `memories/`·`skills/`(볼륨) | **추가 구현 필요**: 공식 지식과 분리, 스킬 승격 승인 절차 — Hermes 자체 승인 기능 **UNKNOWN** |
| 예약 작업 | Hermes cron(`allow_agent_scheduling: false`) | 기존 스케줄러(work_jobs 루프·08:00 브리핑)와 **중복 방지 규칙 필요** — 초기에는 Hermes cron 비활성 |

## 4. Claude 인증 호환성 검증 보고서

### 4.1 Hermes 내장 Anthropic OAuth (provider `anthropic`)
- [확인 소스 `agent/anthropic_adapter.py`, `agent/credential_pool_bound_refresh.py`] Claude Code 자격증명 파일을 **Hermes 가 직접 읽고 갱신 동기화**, OAuth 전용 beta 헤더·Claude Code 식별자를 붙여 호출.
- [확인 공식 문서] "developers may not collect, store, or intermediate Claude.ai credentials or session tokens." (code.claude.com legal-and-compliance)
- **[판정] FAIL** — 제3자 도구가 구독 자격증명을 직접 다룸.

### 4.2 `claude-subscription-directsdk` 플러그인 (별도 구현, 내장 OAuth 와 다름)
| 검증 항목 | 결과 |
|---|---|
| 1. 공식 저장소·최신 버전 | [확인] Hermes 카탈로그 `plugin-catalog/claude-subscription-directsdk.yaml`: 저장소 `NousResearch/hermes-official-plugins`, 고정 sha `6620f7ca295d86cc622e9dc4d5817fd5a695297f`, v0.5.0, tier official, **Experimental** |
| 2. 고정 Hermes 호환 | [확인 실행] `requires_hermes >=0.21.4`; 0.23.6 격리 홈에 카탈로그 설치·로드 성공 |
| 3. 회사 플랜 지원 | 플러그인 문서는 "Claude Pro/Max" 기준. 회사 계정의 실제 플랜(Team/Enterprise/Max) **UNKNOWN** — 이 세션에서 확인 불가, Owner 확인 필요 |
| 4. 자격증명 처리 방식 | [확인 소스] 플러그인은 자격증명 파일을 **열지·복사하지 않음**(README·`directsdk_setup.py`; 예외: 오래된 빈 `.oauth_refresh.lock` 삭제). 인증은 **공식 Claude Code CLI 가 처리**. 단, `admission.py` 의 **요청 중계기(loopback relay)** 가 CLI→Anthropic 요청을 가로채 첫 요청만 통과시키며 구독 Bearer 가 담긴 요청을 **전달(중계)** 함("credentials are forwarded, never persisted"). 또 요청 호출자 이름을 `hermes-agent` 로 바꿔 5시간 사용량 계측을 약 1.7배 덜 쓰게 함(README "Subscription usage") |
| 5. 독립 클라우드 컨테이너 | [확인 실행] npm 으로 Claude Code CLI 2.1.334 설치·실행 가능. 무인 인증은 `claude setup-token`(1년 토큰, Pro/Max/Ultra/Team/Enterprise) 또는 영구 볼륨의 `CLAUDE_CONFIG_DIR` 로 유지 가능(공식 문서). 프로세스당 약 250MB(README) → Railway 메모리 추가 필요 |
| 6. 중앙 1계정으로 여러 직원 처리의 약관 | 아래 근거로 **허용 근거 없음**. Anthropic 서면 확인은 이 세션에서 받을 수 없음 — **Owner 가 Anthropic 영업/지원에 서면 문의 필요** |
| 7. 실험 플러그인 위험 | "review build, not a full-parity or production-readiness claim"(README Status), 네이티브 CLI 버전 민감(replay·extra-body 비공개 인터페이스), 동시 실행 기본 4·전부 한 구독 한도 공유(버스트 시 함께 제한), 비용 추정은 "list-price equivalent, not a verified subscription charge", 계정 전환으로 한도 넘기는 것은 플러그인 스스로 "grey area" |

**약관 근거(공식 원문 발췌)**
- "OAuth authentication is intended exclusively for purchasers of Claude Free, Pro, Max, Ultra, Team, and Enterprise subscription plans and is designed to support ordinary use of Claude Code and other native Anthropic applications." (legal-and-compliance)
- "Anthropic does not permit third-party developers to offer Claude.ai login into their own applications, or to route requests through Free, Pro, Max, or Ultra plan credentials on behalf of their users." (같은 곳)
- "Developers building products or services that interact with Claude's capabilities, including those using the Agent SDK, should use API key authentication through Claude Console or a supported cloud provider." (같은 곳)
- "Advertised usage limits for Pro, Max, and Ultra plans assume ordinary, individual usage of Claude Code and the Agent SDK." (같은 곳)
- Agent SDK overview: "Unless previously approved, Anthropic does not allow third party developers to offer claude.ai login or rate limits for their products, including agents built on the Claude Agent SDK."
- Consumer Terms: 계정 로그인 정보 공유 금지, API 키 외 자동화 접근 제한.

**[판정] FAIL** — 중앙 Hermes 가 여러 직원의 업무 요청을 한 회사 구독 로그인으로 처리하는 구조는 (a) 개인의 일반적 사용 전제를 벗어나고, (b) 사내 다수 사용자를 위한 서비스(제품)로서 Agent SDK 경로를 구독 자격증명으로 운영하는 것이며, (c) 플러그인의 중계기가 구독 Bearer 요청을 중계한다. Anthropic 의 **사전 서면 승인**("Unless previously approved")이 있으면 재검토 가능(→ CONDITIONAL 후보). 기술 작동 여부와 무관.

**보안 발견** [확인 실행]: 이 클라우드 개발 세션 안에서 Claude Code CLI 를 빈 설정 폴더로 실행해도 `loggedIn: true` — 세션 호스트의 인증을 물려받음. 플러그인은 "logged in 된 계정을 그대로 상속"하므로, 같은 환경에서 켜면 **의도하지 않은 계정으로 과금·호출**될 수 있다. 시험 폴더는 즉시 삭제했고 어떤 모델 요청도 보내지 않았다. 운영 컨테이너에서는 계정 고정(전용 `CLAUDE_CONFIG_DIR`)·환경 변수 정리가 필수.

### 4.3 권장 경로
1. **Claude API 키(Console 조직, Commercial Terms)** → Hermes provider `anthropic` 에 `ANTHROPIC_API_KEY` 만 사용(OAuth 경로 비활성). 비용·한도 정책 후 Owner 승인.
2. 승인 전 개발: 기존 Gemini 무료 키, 합성 데이터만.

## 5. 구현 (이번 단계, 개발 브랜치)

| 구성 | 파일 | 내용 |
|---|---|---|
| 연결 계층 | `backend/app/hermes_bridge.py` | 기본 꺼짐(`HERMES_ENABLED=false`), 비상 중지(감사 로그 기반, 재시작 후 유지), 회로 차단기(연속 3회 실패→60초 차단), 시간 제한, 외부 전송 전 민감정보 가림(주민번호·전화·이메일·키), 관리자별 Hermes 세션 키 |
| MCP 서버 | `backend/app/api/hermes.py` `POST /api/hermes/mcp` | JSON-RPC(initialize·ping·tools/list·tools/call), 32자 이상 Bearer 토큰, 도구 4종: `get_system_status`·`list_failed_jobs`·`list_failed_documents`(읽기 전용, 오류문 가림) + `propose_task`(승인 대기만, 같은 날 같은 제안 멱등) |
| 관리자 API | `/api/admin/hermes/{status,instruct,tasks,tasks/{id}/decide,kill}` | 관리자 전용, 직원 403 |
| 작업 추적 | `work_jobs(kind=HERMES_TASK)` | 새 테이블·migration 없음. `AWAITING_APPROVAL→APPROVED|REJECTED`, `APPROVED→CANCELLED`, 이력(history)+감사 로그. 큐 미수거 |
| 관리자 화면 | `frontend/app/hermes/page.tsx` | 상태·회로·비상 중지·지시·제안 승인/거절/중지 |
| 배포 구성 | `deploy/hermes/` | 공식 이미지 0.23.6 기반, 볼륨 `/opt/data`, 내부망 MCP, 비밀값은 Railway 변수만. **미배포**, 이미지 digest 고정은 Docker Hub 429 로 **UNKNOWN**(배포 전 고정) |

## 6. 검증 결과

| 시험 | 결과 |
|---|---|
| Hermes v0.23.6(`a6d60ed`) 설치·게이트웨이·`/health` | PASS(격리) |
| API 인증 없는 요청 | 401 |
| 관리자 지시 → Hermes(Gemini 개발 엔진) → MCP 도구 호출 → 승인 대기 제안 1건 생성 | PASS(합성 QA DB, MCP 호출 16회) |
| 직원 계정 지시 | 403 |
| `tests/test_hermes_bridge.py` 6건(인증·도구 목록에 쓰기 도구 없음·멱등·큐 미수거·승인 권한·전이 규칙·감사·민감정보 가림·비상 중지·회로 차단·기본 꺼짐) | 6 PASS |
| 플러그인 호환(설치·로드) | PASS, **모델 호출은 하지 않음** |
| 실제 Claude 연결 | **미실행**(인증 판정 FAIL, API 키 미승인) |

## 7. 비용·사용량

- Hermes 기본 설정은 요청 1회 입력 약 **4.9만~9.7만 토큰**(도구·시스템 지침 포함, 실측). API 키 운영 시 이 크기로 비용이 커진다 → 도구 집합 축소(`platform_toolsets`), 캐시, 요청 상한 필요.
- Railway: Hermes 서비스 1개 추가(메모리 수백 MB~1GB 예상, **UNKNOWN**), 볼륨 1개.

## 8. 남은 작업 (다음 단계)
- Owner 결정: 모델 인증(API 키 승인 여부·예산 상한), Anthropic 서면 문의 여부, Railway 서비스 추가 승인.
- 기존 도구 10종(CBR 분석)을 MCP 로 노출(읽기 전용), 승인된 작업 유형별 실행 연결(결정론 코드), Hermes 도구 집합 최소화, 기억·스킬 분리·승인 절차, 기존 스케줄러와 cron 중복 방지, 장애·롤백 시험, 운영 매뉴얼.

## 9. 수정 지시 반영(2026-12-02 2차) — 실제 아키텍처와 항목별 판정

### 9.1 수정된 실제 아키텍처
```
직원·사용자 ──(기존 사이트 로그인)──▶ Gemini 업무 채팅(변경 없음, 직원별 에이전트)
                                         │  ※ Gemini → Hermes 위임 도구: 만들지 않음/비활성(B 판정 FAIL)
Owner(1명) ──(관리자 로그인 + HERMES_OWNER_EMAIL 일치)──▶ /hermes 지휘 화면 ──▶ 사이트 API(문지기: 꺼짐 기본·비상중지·회로차단·가림)
                                                                     │ 내부망
                                                                     ▼
                                                    Hermes 게이트웨이(별도 서비스, 외부 미공개, API 키)
                                                      ├─ 추론 엔진: Claude(인증 방식 미확정, §9.3) / 개발: Gemini 합성
                                                      └─ MCP ──▶ 사이트 /api/hermes/mcp (읽기 전용 점검 + 승인 대기 제안만)
                                                                     ▼
                                                    PostgreSQL·저장소(Hermes 는 DB 자격증명을 갖지 않음 — 사이트 코드가 최소 범위로 조회)
```
- 구현 반영: 지휘 API 전체를 **Owner 1명 전용**(`require_owner`, `HERMES_OWNER_EMAIL` 미설정 시 전부 차단)으로 변경, 시험 7건 PASS. Gemini 쪽에 Hermes 위임 도구는 없음(확인: 직원 에이전트 도구 목록에 Hermes 호출 없음).
- Hermes 는 DB 접속 정보를 받지 않는다 — 최소 권한은 "MCP 도구로 정해진 조회만"으로 강제(운영 DB 의 읽기 전용 역할 `lml_readonly` 는 조회 API 용으로 이미 존재).

### 9.2 DirectSDK 최신 재검증 (소스 기준)
| 항목 | 결과 |
|---|---|
| 마켓플레이스 0.5.0 ↔ 실제 소스 | [확인] `hermes-official-plugins` main 최신 커밋 = 카탈로그 고정 `6620f7c` (차이 없음) |
| Hermes 최소 버전·호환 | `>=0.21.4`; [확인 실행] 고정 0.23.6 에 설치·로드 성공 |
| Claude Code CLI 요구 | 모델별: Sonnet 5.5 ≥2.1.284, Opus 5.5 ≥2.1.280, Haiku 5.5 ≥2.1.293, Fable 5.2 ≥2.1.321; [확인 실행] npm 최신 2.1.334 설치·실행 |
| Pro 로그인·지속성 | 인증은 공식 CLI 가 처리(플러그인은 파일 미열람). 무인: `claude setup-token`(1년, 공식 문서) 또는 영구 볼륨 `CLAUDE_CONFIG_DIR`. **실제 Owner 로그인은 미실행**(자격증명 없음·비용 금지) |
| Docker/Railway | CLI·플러그인 모두 리눅스 컨테이너에서 실행 가능, 프로세스당 약 250MB, 컨테이너에서는 `USER` 환경 필요(플러그인이 자동 보정). 재시작 후 복원: 볼륨 보관 시 가능(미실행) |
| 인증 보관 | Railway 비밀 변수(`CLAUDE_CODE_OAUTH_TOKEN`) 또는 전용 볼륨 디렉터리(권한 600) — 저장소·로그 금지. Hermes 기본 볼륨과 분리 권장 |
| 사용량 차감 | 플러그인: "every turn is billed against your Claude subscription's Agent SDK allowance"(제3자 진술). **플러그인 소스가 Anthropic 의 거절 응답 "Third-party apps now draw from your extra usage" 를 처리** — 제3자 앱(`hermes-agent` 호출자) 요청이 구독 한도가 아니라 **유료 추가 사용량에서 차감**될 수 있음을 시사. 공식 문서 확인 **UNKNOWN** |
| 모델별 추가 과금 | Pro 의 Opus·Fable 사용 가능 여부·크레딧 필요 여부: 공식 확인 **UNKNOWN**(마켓플레이스 요약에 "Fable 은 usage credits 필요" 제3자 진술만) → Sonnet 우선, Opus·Fable 비활성 |
| 동시·타임아웃·취소·복구 | `max_concurrent` 기본 4(전부 한 구독 한도 공유), 요청 타임아웃 기본 1800초(Hermes), 취소 시 프로세스 트리 종료, 401 시 1회 토큰 갱신 재시도, 그 외 실패는 실패로 보고(조용한 대체 없음) |

### 9.3 비용 통제안 (구독료 ↔ 추가 사용량 분리)
1. **계정 수준(필수, Owner 조치)**: claude.ai 설정에서 Extra usage **끄기** 또는 월 상한 0 — 이것만이 실제 과금 차단. 플러그인 설정은 보조.
2. 플러그인 `extra_usage: stop` + `extra_usage_reserve_percent`(예: 90) — 한도 근처에서 미리 거절. 단 **"한도를 처음 넘는 요청은 이미 과금"**(플러그인 원문), 확인 불가 시 거절(fail-closed).
3. 모델 고정 `sonnet`, Opus·Fable 목록에서 제외. `max_concurrent: 1`, 사이트 쪽 회로 차단·요청 상한.
4. 위험: "Third-party apps now draw from your extra usage" 정책이 적용되면 추가 사용량을 끈 상태에서는 Hermes 요청이 **거절되어 동작하지 않을 수 있음**(과금은 막히지만 기능 불가).

### 9.4 항목별 판정 (기술 ≠ 약관)
| # | 항목 | 판정 | 근거·조건 |
|---|---|---|---|
| 1 | Claude Pro + DirectSDK 기술적 연결 | **CONDITIONAL** | 설치·로드·CLI 실행은 확인. 실제 Pro 로그인·호출은 미실행(Owner 자격증명 필요). 제3자 앱 추가 사용량 차감 정책이 적용되면 Pro 한도로는 동작 불가 가능 |
| 2 | Owner 단독 사용(A)의 약관 적합성 | **CONDITIONAL** | 본인 구독으로 공식 CLI 를 쓰는 개인 사용은 문서상 상정됨("ordinary, individual usage"; "end user signing in to the unmodified Claude Code binary with their own Claude subscription"). 그러나 ① 제3자 앱(Hermes)이 Agent SDK 경로로 구독을 쓰는 것은 "Unless previously approved" 대상, ② 플러그인 중계기가 구독 Bearer 요청을 중계, ③ 회사 내부 운영 업무에 개인(소비자) Pro 를 쓰는 범위 — **Anthropic 서면 확인 없음** |
| 3 | 클라우드 상시 실행의 인증·운영 | **CONDITIONAL** | setup-token(1년)·볼륨 보관은 공식 방법 있음. 실험 플러그인("not production-readiness"), CLI 버전 민감, 토큰 만료 1년 갱신 절차 필요, 실제 재시작 복원 미시험 |
| 4 | Gemini → Hermes 위임(B)의 약관 적합성 | **FAIL** | 직원 요청을 대신 처리 = "on behalf of their users", "intermediate Claude usage on their end users' behalf"(legal-and-compliance). 직원은 각자 자기 Claude 로그인이 없음. 서면 승인 전 **비활성 유지**(현재 위임 도구 없음) |
| 5 | 추가 사용량 과금 방지 | **CONDITIONAL** | 계정 Extra usage 끄기(Owner) + 플러그인 `stop` 으로 차단 가능. 단 첫 초과 요청은 과금, 제3자 앱 차감 정책 시 기능 불가 |
| 6 | 기존 워크플로우와의 호환 | **PASS(기술)** | 기존 Gemini 채팅·DB·파이프라인 무변경, 연결 계층·MCP·Owner 전용 지휘·승인 게이트 구현·시험 통과(개발 엔진 Gemini 합성) |

Anthropic 서면 확인: **받지 않음**(이 세션에서 불가). 2·4번 확정에는 Owner 가 Anthropic 에 서면 문의 필요. 판정과 무관한 안정 대안: Console API 키(Commercial Terms) — 유료, Owner 승인 필요.

### 9.5 다음 단계와 차단 사항
- 차단: (1) Owner 의 Claude 플랜 실제 종류(Pro 확인)·Extra usage 설정 상태, (2) Anthropic 서면 확인(A·B), (3) Railway 서비스 추가 승인(비용), (4) 공식 이미지 digest 고정(Docker Hub 429 로 미확인).
- 다음 개발(격리): 기존 총괄 도구 10종의 읽기 전용 MCP 노출, 승인된 작업 유형의 결정론 실행 연결, Hermes 도구 집합 축소(입력 토큰 4.9만~9.7만 → 절감), 기억·스킬 분리와 승인, cron 중복 방지, 재시작·장애 복구 시험.

## 10. 2026-12-03 Owner 확정 결정 반영 (대체 관계)
- §4·§9.4 의 약관 판정 작업은 OD-01 로 **종료**(재검증 없음). 직원 요청 자동 위임은 계속 비활성.
- §5 "읽기 전용 + propose_task 만" 원칙은 OD-02/04 로 **대체 예정** — 자율 데이터 운영 후 보고. 단 OD-09 백업·복구·권한 검증 전에는 현재 상태(읽기 3종 + 제안) 유지.
- 직원 업무 채팅 원문 열람은 OD-03 로 허용(Hermes 한정).

## 11. P1-T6 토큰 기준선·절감 (2026-12-03, 격리 실측 — Hermes 0.23.6, 개발 엔진 Gemini, 합성 QA DB)
- 원인: API 서버 플랫폼 기본 도구 묶음 14개(web·browser·terminal·file·code_execution·vision·image_gen·skills·todo·memory·session_search·connections·delegation·cronjob)의 도구 정의가 **매 호출** 입력에 포함. 도구를 쓰는 질문은 호출이 여러 번(도구 반복) 돌며 매번 전체 맥락을 다시 보냄 → 운영 관찰 4.9만~9.7만.
- 조치: `platform_toolsets.api_server = [memory, session_search, skills, todo]` + 사이트 MCP. 터미널·파일·코드 실행·브라우저 제거로 Hermes 볼륨의 인증 파일 접근 경로도 제거(OD-04 최소 권한).

| 시나리오 | 이전 | 축소 후 |
|---|---|---|
| 인사(1회 호출) | 입력 10,417 · 6.6초 | 5,211(-50%) · 5.1초 |
| 시스템 점검(3회 호출) | 합계 34,255 · 25.1초 | 18,876(-45%) · 6.2초 |

- 남은 고정분 약 5.2천: 시스템 지침·기억·스킬 목록. 추가 절감은 스킬·기억 정리(P2) 시 재측정. Claude(운영)의 실제 토큰은 모델별 토크나이저 차이로 다를 수 있음 — 운영 값은 Owner 화면의 토큰 표시로 확인.
