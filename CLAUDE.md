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
- 유료 Claude API·실제 웹 검색 금지: `MODEL_PROVIDER=fixture`, `ALLOW_PAID_API=false`, `WEB_SEARCH_PROVIDER=mock`. Mock 결과는 DEMO/MOCK 표시.
- 합성 데이터만(예외: Owner 승인 운영 모드 `start_operational.ps1`·별도 DB — `docs/handoff/11`). `.env`·`.env.ops`·`storage/`·`backups/`·`data_import/`·`data_import_ops/` 커밋 금지. 실자료·실자료 화면은 저장소에 넣지 않는다. 원본·이력 덮어쓰기 금지, migration 은 증분(0004~)만.
- 외부 배포·결제·자격 증명 변경 금지. 거래처 Master 는 고객사 등록 자료만(자동 생성 금지).
- 에이전트 구조: 직원별 개인 에이전트 1 + 총괄 1. 모델은 DB 직접 접근·임의 SQL 금지.
- Owner 미승인 운영 기준은 PROPOSED. 커밋 메시지에 모델 ID 금지. 실행 확인 없이 PASS 금지.

## 실행 (로컬, 컨테이너 재시작 시) — 빠른 복구: `./scripts/dev_up.sh`
```bash
(dockerd >/tmp/dockerd.log 2>&1 &) ; docker compose up -d db
cd backend && .venv/bin/alembic upgrade head && .venv/bin/python -m scripts.seed --reset
.venv/bin/uvicorn app.main:app --port 8000 &  .venv/bin/python -m app.ingest.worker &
cd ../frontend && npm run dev   # http://127.0.0.1:3000  · 계정 admin@demo.local / staff.a@demo.local / staff.b@demo.local · Demo!2026
```
검증: `cd backend && .venv/bin/python -m pytest tests -q`(71) · 시연 `node e2e/demo_walkthrough.cjs <pdf> <xlsx>` · `python -m scripts.release_gate`(§15) · `python -m scripts.qa_kill_recovery` · `node e2e/run_e2e.cjs`(seed 직후) · `cd frontend && npx tsc --noEmit`

## 세션 Hook
`.claude/settings.json`: SessionStart(시작·재개·압축 후)가 재참조 순서·현재 상태를 출력, PreCompact 가 `.claude/state/precompact.md` 에 압축 직전 상태 저장. 코드 수정 후에는 개발 API(uvicorn)를 재기동해야 반영된다.

## 임시 공개 검수 (Owner 승인됨)
사용자 PC 에서 `deploy/review/start_review.ps1` → `docs/handoff/07_임시공개_검수절차.md`. 상시 배포는 여전히 금지.

## 작업 브랜치
`wip/mvp-stage1-4` — 작업 단위마다 커밋·푸시(컨테이너 회수 대비).
