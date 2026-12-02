# Hermes 중앙 오케스트레이터 — Railway 별도 서비스(PROPOSED, 미배포). 공식 이미지 고정 버전.
# 배포 전: digest 로 다시 고정(docker pull 후 nousresearch/hermes-agent@sha256:...), Owner 승인·모델 인증 결정 필요.
FROM nousresearch/hermes-agent:0.23.6
COPY config.yaml.template /opt/labmediline/config.yaml.template
COPY entrypoint.sh /opt/labmediline/entrypoint.sh
ENTRYPOINT ["/bin/sh", "/opt/labmediline/entrypoint.sh"]
