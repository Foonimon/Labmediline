# Hermes 중앙 오케스트레이터 — Railway 별도 서비스(Owner 1:1 전용, 내부망). 공식 이미지 고정 버전.
FROM nousresearch/hermes-agent:v0.23.6@sha256:0baca7f8fc79c3cac0b06d3537e8d2e98b5ee1283f2d7d73a763d42cabfa579b
USER root
# 공식 Claude Code CLI(고정 버전) — 인증은 CLI 가 처리, 토큰은 Railway 변수 CLAUDE_CODE_OAUTH_TOKEN(Owner 가 직접 입력)
RUN (command -v npm >/dev/null 2>&1 || (apt-get update && apt-get install -y --no-install-recommends nodejs npm && rm -rf /var/lib/apt/lists/*)) \
 && npm install -g @anthropic-ai/claude-code@2.1.334 \
 && cd "$(npm root -g)/@anthropic-ai/claude-code" && node install.cjs \
 && (command -v claude >/dev/null 2>&1 || ln -sf "$(npm prefix -g)/bin/claude" /usr/local/bin/claude) \
 && npm cache clean --force && claude --version
COPY config.yaml.template /opt/labmediline/config.yaml.template
COPY entrypoint.sh /opt/labmediline/entrypoint.sh
ENTRYPOINT ["/bin/sh", "/opt/labmediline/entrypoint.sh"]
