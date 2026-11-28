# Labmediline 임시 공개 검수 — Windows(PowerShell) 실행 스크립트
# 사용: 저장소 루트에서  powershell -ExecutionPolicy Bypass -File deploy\review\start_review.ps1
#   -SkipSeed : 합성 데이터 재생성을 건너뜀(이미 검수 중인 데이터를 유지할 때)
# 하는 일: .env 준비 → 전체 스택 빌드·기동 → 합성 데이터 seed → 데모 비밀번호 무작위화 → Cloudflare 임시 터널 → 주소 출력
# 합성 데이터만 사용한다. 실제 회사 자료를 올리지 말 것.
param([switch]$SkipSeed)
$ErrorActionPreference = "Continue"  # docker 의 stderr 진행 출력이 PowerShell 5.1 에서 오류로 처리되지 않도록. 실패는 $LASTEXITCODE 로 판정
Set-Location (Resolve-Path "$PSScriptRoot\..\..")

function Set-EnvValue([string]$key, [string]$value) {
  $lines = Get-Content .env
  if ($lines -match "^$key=") { $lines = $lines -replace "^$key=.*", "$key=$value" } else { $lines += "$key=$value" }
  [IO.File]::WriteAllLines((Join-Path (Get-Location) ".env"), [string[]]$lines)  # BOM 없는 UTF-8
}
function New-Secret([int]$bytes) { $b = New-Object byte[] $bytes; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); -join ($b | ForEach-Object { '{0:x2}' -f $_ }) }

# 0) Docker 사전 점검 — 설치·엔진 실행 여부를 먼저 확인해 원인을 바로 안내
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
  Write-Host "Docker 명령을 찾을 수 없습니다." -ForegroundColor Red
  Write-Host " - Docker Desktop 을 설치(WSL 2 사용)하고 실행한 뒤, PowerShell 창을 새로 열어 다시 실행하세요."
  Write-Host " - 설치 직후라면 기존 PowerShell 창에는 경로가 반영되지 않습니다(새 창 필요)."
  exit 1
}
docker info *> $null
if ($LASTEXITCODE -ne 0) {
  Write-Host "Docker 엔진이 실행 중이 아닙니다." -ForegroundColor Red
  Write-Host " - Docker Desktop 을 실행하고 왼쪽 아래가 'Engine running' 이 될 때까지 기다린 뒤 다시 실행하세요."
  Write-Host " - 'WSL 2 installation is incomplete' 가 보이면 관리자 PowerShell 에서 'wsl --install' 후 재부팅."
  exit 1
}

if (-not (Test-Path .env)) {
  Copy-Item .env.example .env
  Set-EnvValue "POSTGRES_PASSWORD" (New-Secret 16)
  Set-EnvValue "SECRET_KEY" (New-Secret 32)
  Write-Host "[1/6] .env 생성 (DB 비밀번호·서명 키 무작위 생성)"
} else { Write-Host "[1/6] 기존 .env 사용" }
# 공개 검수 모드: 계정 안내 숨김 + HTTPS 전용 쿠키 + 유료 API·실검색 차단 유지
Set-EnvValue "PUBLIC_DEMO" "true"
Set-EnvValue "COOKIE_SECURE" "true"
Set-EnvValue "MODEL_PROVIDER" "fixture"
Set-EnvValue "ALLOW_PAID_API" "false"
Set-EnvValue "WEB_SEARCH_PROVIDER" "mock"

Write-Host "[2/6] 전체 스택 빌드·기동 (처음에는 수 분 소요)"
docker compose up -d --build db api worker web
if ($LASTEXITCODE -ne 0) { throw "docker compose 기동 실패 — Docker Desktop 실행 여부 확인" }

Write-Host "[3/6] API 준비 대기"
$ok = $false
for ($i = 0; $i -lt 90; $i++) {
  try { Invoke-RestMethod http://127.0.0.1:8000/api/auth/config -TimeoutSec 3 | Out-Null; $ok = $true; break } catch { Start-Sleep 2 }
}
if (-not $ok) { docker compose logs --tail 50 api; throw "API 가 응답하지 않습니다" }

if (-not $SkipSeed) {
  Write-Host "[4/6] 합성 데이터 생성·처리 (로컬 DB 초기화, 약 1~3분)"
  docker compose exec -T api python -m scripts.seed --reset
  if ($LASTEXITCODE -ne 0) { throw "seed 실패" }
} else { Write-Host "[4/6] seed 건너뜀" }

Write-Host "[5/6] 데모 계정 비밀번호 무작위화 — 아래 계정을 검수자에게만 전달"
docker compose exec -T api python -m scripts.demo_passwords
if ($LASTEXITCODE -ne 0) { throw "비밀번호 교체 실패" }

Write-Host "[6/6] Cloudflare 임시 터널 시작"
docker compose --profile tunnel up -d tunnel
$url = $null
for ($i = 0; $i -lt 45 -and -not $url; $i++) {
  Start-Sleep 2
  $m = (docker compose --profile tunnel logs tunnel | Select-String -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' | Select-Object -Last 1)
  if ($m) { $url = $m.Matches[0].Value }
}
if (-not $url) { docker compose --profile tunnel logs --tail 30 tunnel; throw "터널 주소를 얻지 못했습니다 (회사 방화벽이 Cloudflare 7844 포트를 막는지 확인)" }
Write-Host ""
Write-Host "검수 주소: $url" -ForegroundColor Green
Write-Host "종료: powershell -File deploy\review\stop_review.ps1  (터널만 내리면 주소는 즉시 폐기됨)"
