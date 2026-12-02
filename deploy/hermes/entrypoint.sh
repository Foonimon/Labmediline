#!/bin/sh
# 비밀값은 Railway 변수로만 받는다(이미지·저장소·로그에 남기지 않음).
set -eu
DATA=/opt/data
mkdir -p "$DATA"
umask 077
sed -e "s#__MODEL__#${HERMES_MODEL:-sonnet}#" -e "s#__PROVIDER__#${HERMES_PROVIDER:?}#" \
    -e "s#__SITE_MCP_URL__#${SITE_MCP_URL:?}#" -e "s#__MCP_TOKEN__#${HERMES_MCP_TOKEN:?}#" \
    /opt/labmediline/config.yaml.template > "$DATA/config.yaml"
export HERMES_HOME="$DATA" USER="${USER:-hermes}"
# 공식 카탈로그 고정 커밋의 DirectSDK 플러그인(없을 때만 설치, 볼륨에 유지)
if [ ! -d "$DATA/plugins/claude-subscription-directsdk" ] && [ ! -d "$DATA/plugins/claude-subscription-directsdk-experimental" ]; then
  hermes plugins install claude-subscription-directsdk || echo "[labmediline] plugin install failed — check network"
fi
export API_SERVER_ENABLED=true API_SERVER_HOST="${API_SERVER_HOST:-::}" API_SERVER_PORT="${PORT:-8642}"
: "${API_SERVER_KEY:?API_SERVER_KEY 필요}"
exec /opt/hermes/docker/entrypoint-dispatch.sh gateway run
