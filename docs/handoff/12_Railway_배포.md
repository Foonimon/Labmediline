# Railway 배포 절차 (Owner 2026-11-28 승인: "railway로 배포부터 해보자")

목적: 내부 직원에게 웹 주소를 보내 실제 거래처 자료로 시연·시험한다.
- 상태: **임시 시연 배포 (PROPOSED 운영 기준)**.
- 실제 회사 자료가 Railway(해외 리전) 서버에 저장된다. 아래 [보안·주의]를 먼저 읽을 것.

## 0. 구성
```
[브라우저] ──https──▶ web (Next.js, 공개 도메인)
                          │  /api/* 를 내부망으로 전달
                          ▼
                       api (FastAPI + 원본 처리 worker, 한 서비스) ── volume /data/storage (원본 파일)
                          │
                          ▼
                       Postgres (Railway 관리형)
```
- api 서비스는 공개 도메인을 만들지 않는다. 브라우저는 web 을 통해서만 api 에 접근한다.
- api 와 worker 를 한 서비스로 묶는 이유: Railway 볼륨은 한 서비스에만 붙는데, 둘이 같은 원본 저장소를 써야 한다.
- 시작 순서(`backend/start.sh`): DB 마이그레이션 → 관리자 계정 생성(처음 1회) → worker → API.
- 합성(가짜) 데이터는 만들지 않는다.

## 1. 프로젝트 만들기 (Railway 대시보드)
> Railway 화면의 메뉴 이름은 바뀔 수 있다. 아래는 2026-11 기준 일반적인 흐름이다.
1. **New Project → Deploy from GitHub repo** → `Foonimon/Labmediline` 선택.
   - 저장소가 안 보이면 Railway GitHub 앱에 이 저장소 접근 권한을 준다.
2. 처음 만들어진 서비스를 **api** 로 쓴다.
   - Settings → Source:
     - **Root Directory** = `backend`
     - **Branch** = `wip/mvp-stage1-4`
   - Settings → Service Name = `api`
3. **+ New → Database → PostgreSQL** 을 추가한다. 서비스 이름은 `Postgres` 로 둔다.
4. **+ New → GitHub Repo** 로 같은 저장소를 한 번 더 추가해 **web** 으로 쓴다.
   - Root Directory = `frontend`
   - Branch = `wip/mvp-stage1-4`
   - Service Name = `web`
5. **리전**: 각 서비스 Settings → Region 에서 가능한 가장 가까운 아시아 리전(예: Singapore)을 고른다. Postgres 도 같은 리전으로 둔다.

## 2. api 서비스 설정
**Volume**: api 서비스에 볼륨을 추가하고 Mount path 를 `/data/storage` 로 한다(원본 파일 보존용).

**Variables** (Raw Editor 에 붙여넣고 `<…>` 부분만 채운다):
```
DATABASE_URL=${{Postgres.DATABASE_URL}}
PORT=8000
STORAGE_DIR=/data/storage
SECRET_KEY=<무작위 64자 — 아래 생성 방법>
COOKIE_SECURE=true
PUBLIC_DEMO=true
MODEL_PROVIDER=fixture
ALLOW_PAID_API=false
WEB_SEARCH_PROVIDER=mock
OPS_ORG_NAME=Labmediline
OPS_ADMIN_EMAIL=<관리자 로그인 이메일>
OPS_ADMIN_PASSWORD=<관리자 비밀번호 10자 이상>
OPS_ADMIN_NAME=<관리자 이름>
```
- `SECRET_KEY` 는 로그인 토큰 서명용이다. PC PowerShell 에서 아래로 만들어 붙여넣는다(채팅에 쓰지 말 것):
  `-join ((1..32) | % { '{0:x2}' -f (Get-Random -Max 256) })`
- `OPS_ADMIN_*` 는 DB 가 비어 있는 첫 기동 때만 쓰인다. 계정이 생긴 뒤에는 지워도 된다(이후 기동에서 무시됨).
- 외부 AI 시험(선택, 테스트 계정 전용):
  - 변수 `TEST_AI_ENABLED=true`, `TEST_AI_GEMINI_API_KEY=<키>`, `TEST_AI_USERS=test.ai@labmediline.local` 를 넣는다.
  - 테스트 계정은 아래 §5 의 `scripts.test_account` 로 만든다.
- **Networking**: api 에는 Public Domain 을 만들지 않는다. 내부 주소(`api.railway.internal`)만 쓴다.

## 3. web 서비스 설정
**Variables**:
```
API_INTERNAL_URL=http://${{api.RAILWAY_PRIVATE_DOMAIN}}:8000
```
- 이 값은 **빌드할 때 고정**된다. 값을 바꾸면 web 을 다시 배포(Redeploy)해야 한다.

**Networking → Generate Domain**: 생성된 `https://○○.up.railway.app` 이 직원에게 보낼 주소다.

## 4. 첫 배포 확인
1. api Deploy Logs 에 다음이 차례로 보여야 한다.
   - `Running upgrade … 0009`
   - `[ops_init] 조직·관리자 계정 생성`
   - `Uvicorn running`
2. web 주소로 접속해 OPS_ADMIN_EMAIL·비밀번호로 로그인한다.
3. 좌측 메뉴 **운영 자료 적재** 에서 아래 두 파일을 올리고 **적재 시작** 을 누른다.
   - 거래처·장비 Master(2026-02-06 Excel)
   - 매출명세서(선택)
4. 3~6분 뒤 '완료'와 집계가 나온다.
   - 클라우드 세션 실측 기준: 거래처 386, 장비 1,224, 매출 5,766행.
   - 보류된 장비(설치처 미식별 등)는 **원본 비교 검수** 에 남는다.

## 4-1. 업로드용 정리본 (권장, 2026-11-28)
원본 Master 대신 `scripts/clean_master.py` 로 만든 **정리본 1개 파일**을 올리는 것을 권장한다.
- 거래처 시트: 원본 병원리스트 그대로.
- 장비 시트(DB 테이블 열 이름):
  - 병원명은 표시(*·연도_·(서진) 등)만 다를 때 Master 이름으로 맞춘다.
  - 제조사·장비구분은 같은 모델의 일관된 행 다수결로 보정한다. 원본과 사유는 오른쪽 열에 남긴다.
- 실측: 원본 장비 1,770행 중 병원명 표기 보정 497행, 제조사·장비구분 보정 194행, 근거 부족 81행은 원본 유지.
  - 빈 DB 적재 결과: 거래처 386, 장비 1,259(한 번에 승인), 원본 확인 필요 142 → 76.
- 함께 만드는 '검토목록' 파일: 설치처 미일치·S/N 없음·근거 부족 장비(537행). Owner 가 확인한 뒤 정정 요청이나 원본 수정에 쓴다.

## 4-2. 일괄 반려 → 정리본 전량 승인 (A16)
1. '운영 자료 적재' → **미승인 후보 일괄 반려**에서 확인 문구 `전체 반려`를 입력하고 반려한다. 승인된 정본은 유지된다.
2. **업로드용 정리본**을 Master 칸에 넣고 **전량 승인 모드**를 체크한 뒤 적재한다.
   - 같은 원본 파일을 다시 올리면 거부된다. 수정한 파일을 올려야 한다.
3. 실측(빈 DB): 원본 2,158 후보 반려 → 정리본 전량 승인 결과
   - 거래처 429(장비 시트 병원명 등록 43 포함), 장비 1,754
   - 같은 병원·같은 S/N 16건은 건너뜀, 남은 미승인 0
   - 임시 S/N 187, 중복 접미사 92, 관리자 일괄 승인 319
4. 보완된 장비와 거래처는 '확인 필요'로 표시된다. 이후 정정 요청으로 바로잡는다.

## 5. 직원 계정
- 공용 계정을 돌려 쓰지 말고 **사람별 계정**을 만든다.
  - api 서비스에서 일회성 명령으로 실행한다(Railway CLI `railway ssh` 또는 대시보드 셸):
    `python -m scripts.test_account --email 이름@회사 --name "이름"`
  - 임시 비밀번호가 한 번 출력된다. 역할은 STAFF.
- 외부 AI 시험 계정: `python -m scripts.test_account --email test.ai@labmediline.local --name "AI 시험 계정"`.
- (다음 작업 후보) 관리자 화면에서 직원 계정을 만들고 비활성화하는 기능.

## 6. 비용·운영
- Railway 는 사용량 기반 월 과금이다(서비스 3개 + 볼륨 + Postgres). 정확한 금액은 Railway 요금 화면에서 확인한다.
  - 시연이 끝나면 프로젝트를 일시 정지하거나 삭제한다.
- 백업: Railway Postgres 백업 기능, 또는 주기적인 `pg_dump` 를 검토한다. 이번 범위에서는 설정하지 않았다.
- 코드 업데이트: `wip/mvp-stage1-4` 에 푸시하면 Railway 가 자동으로 다시 배포한다. 배포마다 마이그레이션이 자동 적용된다.

## 7. 보안·주의
- **실제 거래처명·장비 S/N·담당자 이름(개인정보)이 해외 리전 서버에 저장된다.** 국외 이전 해당 여부는 사내 보안·법무 확인을 권장한다.
- 주소를 아는 누구나 로그인 화면까지 들어올 수 있다.
  - 사람별 계정을 쓴다. 로그인 실패 제한과 데모 계정 안내 숨김(`PUBLIC_DEMO=true`)이 적용된다.
  - 퇴사·종료 시 계정을 비활성화한다.
- 유료 Claude API·실제 웹 검색은 여전히 꺼져 있다(DEMO/MOCK 표시).
- `.env`·키·실제 Excel 은 저장소에 커밋하지 않는다. 키는 Railway Variables 에만 둔다.

## 8. 검증 기록
- 2026-11-28 클라우드 세션에서 Railway 와 같은 조건으로 실행해 확인했다(§9).
- **실제 Railway 배포 확인은 Owner 계정 생성 후 진행**한다.

## 9. Railway 유사 로컬 검증 (2026-11-28)
이 세션은 Docker 이미지 빌드가 네트워크 제한(apt·npm 차단)으로 실패했다. 그래서 같은 코드를 Railway 와 같은 조건으로 직접 실행해 확인했다.
- 조건:
  - 빈 DB, `DATABASE_URL=postgresql://…`(관리형 형식 → 자동으로 psycopg 드라이버 사용)
  - `PORT`, `start.sh`
  - web 은 운영 빌드(standalone)에 `API_INTERNAL_URL` 을 빌드 시 고정
- 결과:
  - 마이그레이션 0001~0009 적용
  - `[ops_init] 조직·관리자 계정 생성`. 재기동 시에는 '이미 있어 건너뜀'(멱등)
  - IPv6 가 없는 환경에서는 0.0.0.0 으로 수신(`/proc/net/if_inet6` 확인)
  - web → api 프록시 `/api/health` 200(db ok), 로그인 화면 데모 계정 안내 숨김
- 브라우저 '운영 자료 적재' 화면에서 실제 Excel 2개를 올려 **337초에 완료**했다.
  - 결과는 CLI 적재와 같다: 거래처 386 · 장비 1,224 · 매출 5,766 · 별칭 516. 콘솔 오류 0.
  - 이후 이름 규칙 보강(괄호 표시·회사 밑줄 표시)으로 재적재하면 장비 1,259.
- Dockerfile 변경은 마지막 `CMD ["sh","start.sh"]` 한 줄뿐이다(기존 이미지는 Owner PC 에서 빌드 확인됨).
  - 실제 Railway 빌드 결과는 첫 배포 로그로 확인한다.


## A28 데모 단계 최신 정책 (이전 배포 금지/격리 요구만 SUPERSEDED)
기존 API/Web/Postgres와 volume 사용, 새로운 서비스/요금제 금지. 배포 전 실제 source/branch/deployed SHA/revision/backup 및 복원 가능성, 원본/참조 보존, 기존 env 활성 범위, 신규 전송 history 보안 확인. 기존 start.sh가 시작 시 alembic upgrade head를 실행하므로 Push 이전 검증 필수. 기존 사이트 /api/health ok/db ok/0.4.0-mvp 실제 확인, 배포 SHA 아님. 현재 actual DB revision 및 backup/restore 미확인, 최초 A28 배포 BLOCKED. 과거 문서의 백업 미설정은 당시 상태이며 현재 미확인. 실모델/지도 BLOCKED 유지. 코드 복구 시 DB 호환 검증; 자동 downgrade 금지.


### A29 실제 DB 접근 gate
실제 service source API/Web /backend,/frontend, 기존 remote SHA SUCCESS. PG postgres-ssl:18, api-volume /data/storage 및 PG volume 500MB. actual backups/revision/restore 미확인: DB/volume backup tool account disabled, PG TCP proxy 0, existing authenticated CLI 미확보. 공개 DB 설정/요금제 변경 금지. 정상적인 기존 계정 CLI 인증 및 Railway SSH/보호된 local PG18 검증 접근이 필요; credentials/dump는 chat/GitHub로 가져오지 않음. 기존 PG16 client로 PG18 dump 불가, 다운버전 restore 미보장. PG18 복원 환경 별도 준비 및 DB/원본 volume의 복구 가능성 확인 전 Push 금지. enchanting-success 동일 source/branch의 failed build 자동 실행 영향 가능, 변경 금지.


### A30 실제 첫 배포 및 SSH 백업
실제 API/Web 2d20d876510b96e4eeaef802dcee4e4f0db08c96 SUCCESS, wip/mvp-stage1-4, actual DB0016. 전용 개인 Ed25519 SSH public key 등록 성공; PG/API only verified, account scope not project-limited. Protected local dump and volume tar, actual PG18 restore/migration, postdeploy row/FK/volume hash PASS. Key metadata/revoke instructions and sensitive backup evidence kept outside repo. 원래 role/ACL 복원 미시험; no live rollback executed. 이후 실제 remote를 parent로 비식별 후보 생성, backup/restore/compatibility/data gate, FF push, verify. No public DB/TCP, env/password/plan changes. enchanting-success failed duplicate deploy unchanged.


A31 release b9a33be API/Web SUCCESS actual DB0016, fresh PG18 actual restore PASS; postdeploy concurrent dynamic row change unresolved as QA_REPORT, no full preservation PASS. Next release parent b9a33be; retain original private source DAG separation.
