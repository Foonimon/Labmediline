# Labmediline 운영 모드(실제 회사 자료) — Windows PowerShell, Owner PC 전용
# 사용: 저장소 루트에서  powershell -ExecutionPolicy Bypass -File deploy\local\start_operational.ps1  [-Build] [-Load] [-EnableTestAI]
#   -Build        : git pull 후 이미지 재빌드
#   -Load         : data_import_ops 폴더의 Master·매출명세 Excel 을 운영 DB 에 적재(처음 1회, 재실행해도 중복 적재 안 됨)
#   -EnableTestAI : 임시 외부 AI 시험(무료 키) 켜기 — 키 입력, 테스트 계정 생성. 테스트 계정에서만 동작
#     (LG EXAONE k-exaone_v2.5 · Google Gemini gemini-2.5-flash — 각각 키 입력, 빈 칸이면 해당 제공자 사용 안 함)
# 시연 모드(start_local.ps1, 합성 데이터)와 DB·원본 저장소가 완전히 분리된다(Docker 프로젝트 labmediline-ops, .env.ops).
# 합성 데이터는 만들지 않는다. 데모 계정·데모 비밀번호 없음. 외부 공개(터널) 하지 않음.
param([switch]$Build, [switch]$Load, [switch]$EnableTestAI)
$ErrorActionPreference = "Continue"
Set-Location (Resolve-Path "$PSScriptRoot\..\..")
$P = @("-p", "labmediline-ops", "--env-file", ".env.ops")

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { Write-Host "Docker 명령을 찾을 수 없습니다. Docker Desktop 실행 후 새 PowerShell 창에서 다시 실행하세요." -ForegroundColor Red; exit 1 }
docker info *> $null
if ($LASTEXITCODE -ne 0) { Write-Host "Docker 엔진이 실행 중이 아닙니다. Docker Desktop 에서 'Engine running' 확인 후 다시 실행하세요." -ForegroundColor Red; exit 1 }

function New-Secret([int]$bytes) { $b = New-Object byte[] $bytes; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); -join ($b | ForEach-Object { '{0:x2}' -f $_ }) }
function Set-OpsValue([string]$key, [string]$value) {
  $lines = @(Get-Content .env.ops)
  if ($lines -match "^$key=") { $lines = $lines -replace "^$key=.*", "$key=$value" } else { $lines += "$key=$value" }
  [IO.File]::WriteAllLines((Join-Path (Get-Location) ".env.ops"), [string[]]$lines)
}
function Read-Plain([string]$prompt) { $s = Read-Host $prompt -AsSecureString; [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)) }

if (-not (Test-Path .env.ops)) {
  Copy-Item .env.example .env.ops
  Set-OpsValue "POSTGRES_PASSWORD" (New-Secret 16)
  Set-OpsValue "SECRET_KEY" (New-Secret 32)
  Write-Host "[1/5] .env.ops 생성(운영 전용 비밀값 — 커밋 금지)"
} else { Write-Host "[1/5] 기존 .env.ops 사용" }
Set-OpsValue "APP_ENV_FILE" ".env.ops"
Set-OpsValue "DATA_IMPORT_HOST" "./data_import_ops"
Set-OpsValue "PUBLIC_DEMO" "false"
Set-OpsValue "COOKIE_SECURE" "false"
Set-OpsValue "MODEL_PROVIDER" "fixture"
Set-OpsValue "ALLOW_PAID_API" "false"
Set-OpsValue "WEB_SEARCH_PROVIDER" "mock"
New-Item -ItemType Directory -Force data_import_ops | Out-Null

if ($EnableTestAI) {
  Write-Host "임시 외부 AI 시험: 제공자별 무료 API 키를 입력하세요(화면에 표시되지 않음, .env.ops 에만 저장, 빈 칸 = 사용 안 함)."
  $ex = Read-Plain "LG EXAONE API 키"
  $ge = Read-Plain "Google Gemini API 키"
  if ($ex) { Set-OpsValue "TEST_AI_EXAONE_API_KEY" $ex }
  if ($ge) { Set-OpsValue "TEST_AI_GEMINI_API_KEY" $ge }
  if ($ex -or $ge) { Set-OpsValue "TEST_AI_ENABLED" "true"; Set-OpsValue "TEST_AI_USERS" "test.ai@labmediline.local" }
}

Write-Host "[2/5] 시연 모드 스택 정지(포트 공유) → 운영 스택 기동"
docker compose -p labmediline stop *> $null
if ($Build) { docker compose @P up -d --build db api worker web } else { docker compose @P up -d db api worker web }
if ($LASTEXITCODE -ne 0) { Write-Host "docker compose 기동 실패 — 위 오류를 확인하세요." -ForegroundColor Red; exit 1 }

Write-Host "[3/5] API 준비 대기"
$ok = $false
for ($i = 0; $i -lt 90; $i++) { try { Invoke-RestMethod http://127.0.0.1:8000/api/health -TimeoutSec 3 | Out-Null; $ok = $true; break } catch { Start-Sleep 2 } }
if (-not $ok) { docker compose @P logs --tail 50 api; Write-Host "API 가 응답하지 않습니다." -ForegroundColor Red; exit 1 }

if ($Load) {
  $master = Get-ChildItem data_import_ops -Filter *.xlsx | Where-Object { $_.Name -notmatch "매출" } | Select-Object -First 1
  $sales = Get-ChildItem data_import_ops -Filter *.xlsx | Where-Object { $_.Name -match "매출" } | Select-Object -First 1
  if (-not $master) {
    $dir = (Resolve-Path data_import_ops).Path
    Write-Host "다음 폴더에 Excel 2개(.xlsx)를 넣고 같은 명령을 다시 실행하세요: $dir" -ForegroundColor Yellow
    Write-Host "  - 거래처·장비 Master 파일 (파일 이름에 '매출' 없이)"
    Write-Host "  - 매출명세서 파일 (파일 이름에 '매출' 포함, 선택)"
    Start-Process explorer.exe $dir
    exit 1
  }
  Write-Host "적재 파일: Master = $($master.Name)$(if ($sales) { ' / 매출명세 = ' + $sales.Name } else { ' / 매출명세 없음' })"
  $users = (docker compose @P exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "select count(*) from users"' 2>$null)
  if (-not $users -or [int]$users -eq 0) {
    $env:OPS_ADMIN_EMAIL = Read-Host "[4/5] 운영 관리자 이메일(로그인 아이디)"
    $env:OPS_ADMIN_PASSWORD = Read-Plain "운영 관리자 비밀번호(10자 이상)"
  } else {
    $env:OPS_ADMIN_EMAIL = Read-Host "[4/5] 기존 운영 관리자 이메일"
    $env:OPS_ADMIN_PASSWORD = Read-Plain "비밀번호"
  }
  $cmd = @("python", "-m", "scripts.ops_load", "--org", "Labmediline", "--master", "/data/import/$($master.Name)")
  if ($sales) { $cmd += @("--sales", "/data/import/$($sales.Name)") }
  Write-Host "적재 중(수 분 소요) — 집계만 표시됩니다"
  docker compose @P exec -T -e OPS_ADMIN_EMAIL -e OPS_ADMIN_PASSWORD api @cmd
  Remove-Item Env:OPS_ADMIN_PASSWORD
} else { Write-Host "[4/5] 적재 생략(-Load 로 실행하면 적재)" }

if ($EnableTestAI) {
  Write-Host "[5/5] 외부 AI 시험 계정 생성/비밀번호 재설정"
  docker compose @P exec -T api python -m scripts.test_account --email test.ai@labmediline.local --name "AI 시험 계정"
} else { Write-Host "[5/5] 외부 AI 시험 꺼짐(DEMO 응답)" }

Write-Host ""
Write-Host "운영 모드 접속: http://localhost:3000  (실제 회사 자료 — 외부 공유·공개 금지)" -ForegroundColor Green
Write-Host "종료: powershell -ExecutionPolicy Bypass -File deploy\local\stop_operational.ps1"
Write-Host "시연 모드로 돌아가기: stop_operational.ps1 후 start_local.ps1"
Start-Process "http://localhost:3000"
