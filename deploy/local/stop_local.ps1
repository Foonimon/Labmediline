# Labmediline 로컬 종료 — 컨테이너만 멈춘다(데이터·원본 파일은 Docker 볼륨에 그대로 보존).
# 사용: powershell -ExecutionPolicy Bypass -File deploy\local\stop_local.ps1
# ⚠ 'docker compose down -v' 는 DB·원본 볼륨을 삭제하므로 사용하지 말 것.
$ErrorActionPreference = "Continue"
Set-Location (Resolve-Path "$PSScriptRoot\..\..")
docker compose --profile tunnel stop
Write-Host "종료했습니다. 다시 시작: powershell -ExecutionPolicy Bypass -File deploy\local\start_local.ps1"
