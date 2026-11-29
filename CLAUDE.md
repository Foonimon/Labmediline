# CLAUDE.md — Labmediline MVP 재개 가이드 (짧게 유지할 것)

답변·보고는 한국어. 보고는 **된 것 / 검증한 것 / 남은 문제**. 중대 문제는 `[선제 제안]` 형식.

## 컨텍스트 절약 순서 (전체 파일을 먼저 읽지 말 것)
1. `docs/handoff/04_구현현황_STATUS.md` — 판정표·실행법·알려진 문제 (먼저)
2. `graphify-out/GRAPH_REPORT.md` — 코드 지도(커뮤니티·허브 노드). 심볼 위치는 그래프로 찾는다:
   - `graphify query "<질문>"` · `graphify explain "<심볼>"` · `graphify path "A" "B"` (graph.json BFS, LLM 호출 없음)
   - 코드 변경 후 `GRAPHIFY_BACKEND=none graphify update .` (로컬 AST, **API 비용 0**). `cluster-only`/라벨링은 LLM 을 호출하므로 실행 전 확인.
   - graphify 미설치 시: `uv venv /tmp/gv && uv pip install -p /tmp/gv graphifyy` (선택 사항, 없어도 개발 가능)
3. `docs/handoff/08_REQUIREMENTS_TRACEABILITY.md` — 요구사항별 구현·테스트 상태와 PENDING 목록(문서 역할 매핑 §3)
4. 필요할 때만: `docs/handoff/03`(Owner 원문 A0~A9, 최우선) · `05_DECISIONS`(ADR) · `docs/API.md` · `docs/ERD.md` · `docs/qa/QA_REPORT.md`
5. 기획서: **v2.3 개발 정본 `docs/spec/PROJECT_SPEC_v2.3.md`**(유일한 편집 원본, docx 는 pandoc 생성물). v2.2 원본 docx 는 `docs/spec/original/`(수정 금지). v1.1 등 다른 버전은 참조하지 않는다.

## 절대 경계
- 격리 QA 기본: MODEL_PROVIDER=fixture, ALLOW_PAID_API=false, WEB_SEARCH_PROVIDER=mock. A19 예외는 지정 Gemini 시험 계정의 실제 무료 공개정보 검색만(요금제/출처 검증 선행). 유료/실직원 신규기능 무단 활성 금지. A28 데모 배포 승인(아래 작업 브랜치 참조). A26 배포 격리/개발 전용 Push 제한은 데모 단계 한정 SUPERSEDED. MOCK은 명시, 미실행은 실검색으로 표시하지 않음.
- 합성 데이터만(예외: Owner 승인 운영 모드 `start_operational.ps1`·별도 DB — `docs/handoff/11`). `.env`·`.env.ops`·`storage/`·`backups/`·`data_import/`·`data_import_ops/` 커밋 금지. 실자료·실자료 화면은 저장소에 넣지 않는다. 원본·이력 덮어쓰기 금지, migration 은 증분(0004~)만.
- 기존 Railway 데모의 검증된 코드 배포/증분 migration만 A28 승인. 신규 유료 서비스·결제·요금제·자격 증명 변경 금지. 거래처 Master 는 고객사 등록 자료만(자동 생성 금지).
- 에이전트 구조: 직원별 개인 에이전트 1 + 총괄 1. 모델은 DB 직접 접근·임의 SQL 금지.
- Owner 미승인 운영 기준은 PROPOSED. 커밋 메시지에 모델 ID 금지. 실행 확인 없이 PASS 금지.

## 실행 (로컬, 컨테이너 재시작 시) — 빠른 복구: `./scripts/dev_up.sh`
```bash
(dockerd >/tmp/dockerd.log 2>&1 &) ; docker compose up -d db
cd backend && .venv/bin/alembic upgrade head && .venv/bin/python -m scripts.seed --reset
.venv/bin/uvicorn app.main:app --port 8000 &  .venv/bin/python -m app.ingest.worker &
cd ../frontend && npm run dev   # http://127.0.0.1:3000  · 계정 admin@demo.local / staff.a@demo.local / staff.b@demo.local · [격리 합성 seed 비밀번호]
```
검증: `cd backend && .venv/bin/python -m pytest tests -q`(73) · 시연 `node e2e/demo_walkthrough.cjs <pdf> <xlsx>` · `python -m scripts.release_gate`(§15) · `python -m scripts.qa_kill_recovery` · `node e2e/run_e2e.cjs`(seed 직후) · `cd frontend && npx tsc --noEmit`

## 세션 Hook
`.claude/settings.json`: SessionStart(시작·재개·압축 후)가 재참조 순서·현재 상태를 출력, PreCompact 가 `.claude/state/precompact.md` 에 압축 직전 상태 저장. 코드 수정 후에는 개발 API(uvicorn)를 재기동해야 반영된다.

## 임시 공개 검수 (Owner 승인됨)
사용자 PC 에서 `deploy/review/start_review.ps1` → `docs/handoff/07_임시공개_검수절차.md`. A28의 기존 Railway 데모 배포만 승인. 실제 직원 정식 운영/신규 서비스 활성화는 별도 결정.

## 작업 브랜치
기존 wip/mvp-stage1-4 이력 보존. A18/A19 격리 worktree에서 작업.
**A28 데모 단계 자동 Commit/Push/배포 승인:** 기존 A26의 개발 전용 브랜치 제한·운영 배포 격리·자동 배포 금지 부분은 데모 단계 SUPERSEDED. A26 보안/이력/검수 의무 유지.
논리 단위별 실제 시험→diff/신규 전송 전체 Git 객체 보안검사→STATUS/추적표→conventional commit→실제 Railway API/Web 연결 저장소·브랜치·배포 SHA·DB revision·백업/복원 및 데이터/참조 보존·API/Web 호환 확인→안전한 일반 Push(명시 refspec, fast-forward/안전 merge)→Railway 배포 결과/실사이트 검증→다음 개발. 매번 Owner 재승인 불필요. WIP/FAIL은 배포 제외. 운영 DB 초기화/삭제, 원본·볼륨 변경, 직원 계정/권한 임의 변경, 비밀/회사 데이터 전송, force push/강제 이력 삭제, 유료 API·신규 결제·요금제 변경 금지.
실제 백업/복원 또는 보안/필수 QA 미입증이면 그 배포만 BLOCKED, 독립 개발·로컬 커밋 지속. 실제 외부 모델/지도 차단 유지. 배포 후 local/remote/Railway SHA 및 실제 웹 결과 구분, 코드 롤백≠DB 롤백.
현재 A28: d4035ea 코드 backend 203 PASS/tsc/build, A27 신규 로컬 Chrome 9 PASS. 실제 Railway DB revision/백업·복원·source/deploy SHA 미확인. 기존 원격 이후 전송 역사에 거래처 식별 사례 문구 발견: 원본 로컬 이력 보존, 무단 전송 금지. 개인정보 제거 별도 배포 후보만 고려. 원격 Push/배포 아직 BLOCKED.
위 기존 실행 예시는 운영과 DB/원본/비밀/볼륨이 분리된 합성 환경임을 증명하기 전 실행 금지. Docker 자동 재시작 위험 확인 전 기동 금지. GPT/Codex에서 Claude Hook 자동 실행을 가정하지 않는다.


## A29 배포 이력 계승
원본 local/f09-stabilization-20261129을 remote에 직접 push/merge하지 않는다. 마지막 비식별 release (A28 v2 58151d7) 또는 실제 원격 SHA를 부모로 다음 안전 후보를 만들고, backend/frontend tree와 검증된 소스 checkpoint 일치/신규 전송 전체 history 검사/민감정보 제거/manifest 보존. 기존 remote fast-forward만 안전 확인 후 수행. 실제 PG18 DB backup/restore/revision 및 원본 volume gate 유지. A28 첫 release 별도 보존, 이후 코드 변경은 새 후보로 관리. DB 공개 설정/새 서비스/결제/직원 권한 임의 변경 금지.


## A31
AI-first enabled route before natural-language rule handlers, no hidden legacy fallback. Rule engine as server tools/validators; existing offline restricted mode distinct. All actual writes require appropriate server authorization, proposal not completion, current DB/permissions and audit. Existing A30 release/data gates; no external activation or team privilege change. A31 remaining tracked in STATUS/TRACE/QA; mock is not live AI.
