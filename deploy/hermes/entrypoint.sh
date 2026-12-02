#!/bin/sh
# 비밀값은 Railway 변수로만 받는다(이미지·저장소에 넣지 않음). 설정 파일은 볼륨에 없을 때만 생성.
set -eu
DATA=/opt/data
mkdir -p "$DATA"
if [ ! -f "$DATA/config.yaml" ]; then
  sed -e "s#__MODEL__#${HERMES_MODEL:?}#" -e "s#__PROVIDER__#${HERMES_PROVIDER:?}#" -e "s#__BASE_URL__#${HERMES_PROVIDER_BASE_URL:-}#" \
      -e "s#__SITE_MCP_URL__#${SITE_MCP_URL:?}#" /opt/labmediline/config.yaml.template > "$DATA/config.yaml"
fi
export API_SERVER_ENABLED=true API_SERVER_HOST="${API_SERVER_HOST:-::}" API_SERVER_PORT="${API_SERVER_PORT:-8642}"
: "${API_SERVER_KEY:?API_SERVER_KEY 필요}"
exec /opt/hermes/docker/entrypoint-dispatch.sh gateway run   # 공식 이미지 진입점(고정 커밋 Dockerfile 591행 확인). s6-overlay 감독
