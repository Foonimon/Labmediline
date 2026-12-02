#!/bin/sh
# 비밀값은 Railway 변수로만 받는다(이미지·저장소·로그에 남기지 않음). 실행 계정은 공식 이미지의 hermes.
set -eu
DATA=/opt/data
mkdir -p "$DATA"
asH() { if command -v s6-setuidgid >/dev/null 2>&1; then s6-setuidgid hermes "$@"; elif [ -x /command/s6-setuidgid ]; then /command/s6-setuidgid hermes "$@"; else runuser -u hermes -- "$@"; fi; }
umask 077
sed -e "s#__MODEL__#${HERMES_MODEL:-sonnet}#" -e "s#__PROVIDER__#${HERMES_PROVIDER:?}#" \
    -e "s#__SITE_MCP_URL__#${SITE_MCP_URL:?}#" -e "s#__MCP_TOKEN__#${HERMES_MCP_TOKEN:?}#" \
    /opt/labmediline/config.yaml.template > "$DATA/config.yaml"
# Claude 로그인 토큰: 게이트웨이는 프로필 비밀 파일($HERMES_HOME/.env)의 값만 하위 Claude Code 에 넘긴다(플러그인 apply_profile_credential).
# Railway 변수 → 볼륨 .env(600, hermes 소유)로 옮겨 적는다. 값은 출력하지 않는다.
touch "$DATA/.env"
grep -v '^CLAUDE_CODE_OAUTH_TOKEN=' "$DATA/.env" > "$DATA/.env.tmp" || true
if [ -n "${CLAUDE_CODE_OAUTH_TOKEN:-}" ]; then printf 'CLAUDE_CODE_OAUTH_TOKEN=%s\n' "$CLAUDE_CODE_OAUTH_TOKEN" >> "$DATA/.env.tmp"; fi
mv "$DATA/.env.tmp" "$DATA/.env"; chmod 600 "$DATA/.env"
chown -R hermes:hermes "$DATA" 2>/dev/null || chown hermes "$DATA" "$DATA/config.yaml" "$DATA/.env"
export HERMES_HOME="$DATA" USER="${USER:-hermes}"
# 공식 카탈로그 고정 커밋의 DirectSDK 플러그인(없을 때만, hermes 계정으로 볼륨에 설치)
if [ ! -d "$DATA/plugins/claude-subscription-directsdk" ] && [ ! -d "$DATA/plugins/claude-subscription-directsdk-experimental" ]; then
  asH env HOME=/home/hermes HERMES_HOME="$DATA" hermes plugins install claude-subscription-directsdk || echo "[labmediline] plugin install failed"
fi
export API_SERVER_ENABLED=true API_SERVER_HOST="${API_SERVER_HOST:-::}" API_SERVER_PORT="${PORT:-8642}"
: "${API_SERVER_KEY:?API_SERVER_KEY 필요}"
exec /opt/hermes/docker/entrypoint-dispatch.sh gateway run
