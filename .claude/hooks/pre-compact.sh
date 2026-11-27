#!/bin/bash
# PreCompact: 컨텍스트 압축 직전 개발 상태를 파일로 남긴다(.claude/state/, Git 제외). 압축 후 SessionStart(compact)가 이 파일을 안내한다.
set -uo pipefail
cd "${CLAUDE_PROJECT_DIR:-.}" || exit 0
mkdir -p .claude/state
{
  echo "# 압축 직전 개발 상태 ($(date -u +%Y-%m-%dT%H:%M:%SZ))"
  echo "- 브랜치: $(git branch --show-current 2>/dev/null) · HEAD: $(git log --oneline -1 2>/dev/null)"
  echo "- 최근 커밋:"; git log --oneline -8 2>/dev/null | sed 's/^/  - /'
  echo "- 미커밋 변경:"; git status --short 2>/dev/null | sed 's/^/  - /' | head -40
  echo "- 지침: 미커밋 변경이 있으면 내용을 확인하고 이어서 커밋할 것. 요약이 아니라 docs/handoff/04·08 과 실제 코드가 기준."
} > .claude/state/precompact.md
exit 0
