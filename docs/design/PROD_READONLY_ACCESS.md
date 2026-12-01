# 운영 DB 읽기 전용 확인 경로 (PROPOSED — Owner 승인 방식: railway ssh + 읽기 전용 역할)

- 작성: 2026-12-01, Claude Code. 목적: SR Backfill 사전 조사(§13.1) 같은 **고정된 읽기 전용 조회**를 운영 DB 에서 실행하고 결과(건수·분류)만 보고.
- 금지 그대로: 운영 데이터 쓰기·스키마 변경·migration·DB 공개 설정·새 비밀/결제. 임의 SQL 금지 — 이 문서에 적힌 조회만.

## 1. 현재 상태 [확인 2026-12-01]

| 항목 | 상태 |
|---|---|
| 운영 Postgres 외부 주소 | **없음**(TCP 프록시 0개, 내부망 전용) — 공개 설정은 하지 않는다 |
| 이 세션의 Railway 계정 토큰 | 프록시 주입으로 동작(`railway whoami` 성공, Railway CLI 4.68 설치). 토큰 값은 세션에서 볼 수 없음 |
| `railway ssh` | 명령 사용 가능 확인. **운영 컨테이너에는 아직 접속하지 않음**. SSH 키 등록이 필요한지는 첫 접속 시 확인(UNKNOWN) |
| 운영 api 컨테이너 | `DATABASE_URL` 로 내부망 DB 접속 가능, Python·psycopg 포함 |

## 2. 방식

1. **연결 확인(무해)**: `railway ssh -p <project> -s api -e production -- echo ok`
   - 키를 요구하면: 이 세션에서 ed25519 키를 만들어 `railway ssh keys add` 로 등록하고, 작업 후 `railway ssh keys remove` 로 삭제(계정 자격 증명 변경이므로 Owner 승인 후에만).
2. **읽기 전용 역할 1회 생성**(운영 DB 변경 1회 — Owner 승인 후):
   ```sql
   DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='lml_readonly') THEN CREATE ROLE lml_readonly NOLOGIN; END IF; END $$;
   GRANT USAGE ON SCHEMA public TO lml_readonly;
   GRANT SELECT ON ALL TABLES IN SCHEMA public TO lml_readonly;
   REVOKE SELECT ON users FROM lml_readonly;
   GRANT SELECT (user_id, org_id, name, role, active, department) ON users TO lml_readonly;   -- 비밀번호 해시 제외
   GRANT lml_readonly TO CURRENT_USER;
   ```
   - `NOLOGIN`: 새 비밀번호·새 자격 증명 없음. 기존 접속에서 역할만 전환.
   - 데이터·스키마는 바꾸지 않는다(역할·권한 메타데이터만). 제거: `DROP OWNED BY lml_readonly; DROP ROLE lml_readonly;`
3. **조회 실행**: 매번 `BEGIN READ ONLY; SET LOCAL ROLE lml_readonly; <고정 조회>; ROLLBACK;` — 읽기 전용 트랜잭션 + 역할 권한 두 겹. 결과는 건수·분류만 가져오고 실데이터 행(거래처명·내용)은 출력하지 않는다.
4. **기록**: 실행 시각·조회 이름·결과 건수를 체크포인트에 남김. 실자료 값은 저장소에 넣지 않음.

## 3. 격리 QA 검증 (PostgreSQL 18, 합성 DB)

| 시험 | 결과 |
|---|---|
| 역할 생성 SQL(멱등) | 통과 |
| 역할 전환 후 SELECT | 통과 |
| 역할 전환 후 UPDATE(일반 트랜잭션) | `permission denied for table service_reports` — 역할 권한으로 거부 |
| SR 중복·앵커 조사 SQL(SR_PIPELINE_DESIGN §13.1) | 통과, 앵커 충돌 = 재현 시험 데이터만 검출 |

## 4. 첫 조회 목록(승인 후)
1. `alembic_version`(운영 revision 확인 — 현재 로그 근거만 있음)
2. SR 중복·앵커 조사(분류별 건수)
3. 테이블별 행 수(RQ-02 Raw 대상 규모 추정: messages, agent_runs, run_events, pages, documents)
