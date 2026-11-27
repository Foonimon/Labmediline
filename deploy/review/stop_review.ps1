# 임시 공개 검수 종료 — 터널을 내려 공개 주소를 폐기하고, 로컬 개발 설정(HTTP 쿠키)으로 되돌린다.
# 사용: powershell -ExecutionPolicy Bypass -File deploy\review\stop_review.ps1   [-All : 전체 스택도 중지]
param([switch]$All)
$ErrorActionPreference = "Continue"  # docker 의 stderr 진행 출력이 PowerShell 5.1 에서 오류로 처리되지 않도록. 실패는 $LASTEXITCODE 로 판정
Set-Location (Resolve-Path "$PSScriptRoot\..\..")
docker compose --profile tunnel stop tunnel
docker compose --profile tunnel rm -f tunnel | Out-Null
Write-Host "터널 종료 — 공개 주소 폐기됨"
$lines = Get-Content .env
$lines = $lines -replace '^PUBLIC_DEMO=.*', 'PUBLIC_DEMO=false' -replace '^COOKIE_SECURE=.*', 'COOKIE_SECURE=false'
[IO.File]::WriteAllLines((Join-Path (Get-Location) ".env"), [string[]]$lines)  # BOM 없는 UTF-8
if ($All) { docker compose down; Write-Host "전체 스택 중지(데이터 볼륨은 유지)" }
else { docker compose up -d api; Write-Host "api 재시작 — http://127.0.0.1:3000 로컬 접속 가능 (비밀번호는 무작위 값 유지: seed --reset 시 기본값 복귀)" }
