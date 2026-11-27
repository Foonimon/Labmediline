#!/bin/bash
# SessionStart(startup|resume|clear|compact): 새 세션·압축 직후 정본 재참조 안내 + 현재 상태 요약을 컨텍스트에 넣는다.
# 설치 작업 없음(가벼움). 출력(stdout)이 세션 컨텍스트에 추가된다.
set -uo pipefail
cd "${CLAUDE_PROJECT_DIR:-.}" || exit 0
src="$(cat 2>/dev/null | sed -n 's/.*"source"[[:space:]]*:[[:space:]]*"\([a-z]*\)".*/\1/p')"
echo "## Labmediline 작업 재개 안내 (SessionStart: ${src:-unknown})"
echo "압축·새 세션 이후에는 요약을 정본으로 간주하지 말고 아래를 순서대로 다시 확인한 뒤 작업한다."
echo "1) CLAUDE.md  2) docs/handoff/04_구현현황_STATUS.md  3) docs/handoff/08_REQUIREMENTS_TRACEABILITY.md(PENDING·CONFLICT)"
echo "4) 필요 시 docs/spec/PROJECT_SPEC_v2.3.md · docs/handoff/03(Owner 원문 A0~A9) · 05_DECISIONS.md · graphify-out/GRAPH_REPORT.md"
echo "현재 브랜치: $(git branch --show-current 2>/dev/null) · HEAD: $(git log --oneline -1 2>/dev/null)"
dirty="$(git status --short 2>/dev/null | wc -l | tr -d ' ')"
echo "미커밋 변경: ${dirty}건"
if [ -f docs/handoff/08_REQUIREMENTS_TRACEABILITY.md ]; then
  echo "추적표 PENDING 행: $(grep -c '| PENDING\|\*\*PENDING\*\*' docs/handoff/08_REQUIREMENTS_TRACEABILITY.md) · CONFLICT 언급: $(grep -c 'CONFLICT' docs/handoff/08_REQUIREMENTS_TRACEABILITY.md)"
fi
if [ -f .claude/state/precompact.md ]; then
  echo "직전 압축 전 상태 기록: .claude/state/precompact.md (먼저 읽을 것)"
fi
exit 0
