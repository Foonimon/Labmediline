# Labmediline 운영 모드 종료 — 컨테이너만 멈춘다(운영 DB·원본은 Docker 볼륨 labmediline-ops_* 에 보존)
# 사용: powershell -ExecutionPolicy Bypass -File deploy\local\stop_operational.ps1
# ⚠ 'docker compose -p labmediline-ops down -v' 는 운영 DB 를 삭제하므로 사용하지 말 것.
$ErrorActionPreference = "Continue"
Set-Location (Resolve-Path "$PSScriptRoot\..\..")
docker compose -p labmediline-ops --env-file .env.ops stop
Write-Host "운영 모드를 종료했습니다. 다시 시작: powershell -ExecutionPolicy Bypass -File deploy\local\start_operational.ps1"
