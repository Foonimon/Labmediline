# Labmediline 로컬 실행(Owner PC, 본인만 접속) — Windows PowerShell
# 사용: 저장소 루트에서  powershell -ExecutionPolicy Bypass -File deploy\local\start_local.ps1   [-Build]
#   -Build : 코드 변경(git pull) 후 이미지를 다시 빌드할 때
# 하는 일: Docker 점검 → .env 로컬 모드(HTTP 쿠키·계정 안내 표시) → 스택 기동 → (DB 가 비어 있으면) 합성 데이터 생성 → 기본 데모 비밀번호 복원 → 주소 안내
# 임시 터널(외부 공개)은 실행하지 않는다. 합성 데이터만 사용.
param([switch]$Build)
$ErrorActionPreference = "Continue"
Set-Location (Resolve-Path "$PSScriptRoot\..\..")

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { Write-Host "Docker 명령을 찾을 수 없습니다. Docker Desktop 설치·실행 후 새 PowerShell 창에서 다시 실행하세요." -ForegroundColor Red; exit 1 }
docker info *> $null
if ($LASTEXITCODE -ne 0) { Write-Host "Docker 엔진이 실행 중이 아닙니다. Docker Desktop 을 열고 'Engine running' 이 될 때까지 기다린 뒤 다시 실행하세요." -ForegroundColor Red; exit 1 }

function Set-EnvValue([string]$key, [string]$value) {
  $lines = @(Get-Content .env)
  if ($lines -match "^$key=") { $lines = $lines -replace "^$key=.*", "$key=$value" } else { $lines += "$key=$value" }
  [IO.File]::WriteAllLines((Join-Path (Get-Location) ".env"), [string[]]$lines)
}
function New-Secret([int]$bytes) { $b = New-Object byte[] $bytes; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); -join ($b | ForEach-Object { '{0:x2}' -f $_ }) }

if (-not (Test-Path .env)) {
  Copy-Item .env.example .env
  Set-EnvValue "POSTGRES_PASSWORD" (New-Secret 16)
  Set-EnvValue "SECRET_KEY" (New-Secret 32)
  Write-Host "[1/5] .env 생성"
} else { Write-Host "[1/5] 기존 .env 사용" }
Set-EnvValue "PUBLIC_DEMO" "false"
Set-EnvValue "COOKIE_SECURE" "false"
Set-EnvValue "MODEL_PROVIDER" "fixture"
Set-EnvValue "ALLOW_PAID_API" "false"
Set-EnvValue "WEB_SEARCH_PROVIDER" "mock"

Write-Host "[2/5] 스택 기동 (처음 또는 -Build 시 수 분 소요)"
docker compose --profile tunnel stop tunnel *> $null   # 임시 터널이 떠 있으면 내림(외부 주소 폐기)
if ($Build) { docker compose up -d --build db api worker web } else { docker compose up -d db api worker web }
if ($LASTEXITCODE -ne 0) { Write-Host "docker compose 기동 실패 — 위 오류를 확인하세요." -ForegroundColor Red; exit 1 }

Write-Host "[3/5] API 준비 대기"
$ok = $false
for ($i = 0; $i -lt 90; $i++) { try { Invoke-RestMethod http://127.0.0.1:8000/api/health -TimeoutSec 3 | Out-Null; $ok = $true; break } catch { Start-Sleep 2 } }
if (-not $ok) { docker compose logs --tail 50 api; Write-Host "API 가 응답하지 않습니다." -ForegroundColor Red; exit 1 }

$users = (docker compose exec -T db psql -U labmediline -d labmediline -Atc "select count(*) from users" 2>$null)
if (-not $users -or [int]$users -eq 0) {
  Write-Host "[4/5] DB 가 비어 있어 합성 데이터를 생성합니다 (1~3분)"
  docker compose exec -T api python -m scripts.seed --reset
} else { Write-Host "[4/5] 기존 데이터 유지 (사용자 $users 명)" }

Write-Host "[5/5] 데모 계정 기본 비밀번호 복원(로컬 전용)"
docker compose exec -T api python -m scripts.demo_passwords --default | Out-Null
Write-Host ""
Write-Host "접속 주소: http://localhost:3000" -ForegroundColor Green
Write-Host "  관리자  admin@demo.local    / Demo!2026"
Write-Host "  기술부  staff.a@demo.local  / Demo!2026"
Write-Host "  학술부  staff.b@demo.local  / Demo!2026 (가람내과의원·다온의원만 접근)"
Write-Host "종료: powershell -ExecutionPolicy Bypass -File deploy\local\stop_local.ps1"
Start-Process "http://localhost:3000"
