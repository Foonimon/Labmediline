"""서버 전용 설정. 비밀값은 환경변수/.env 에서만 읽고 브라우저로 내보내지 않는다."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(REPO_DIR / ".env", BACKEND_DIR / ".env"), extra="ignore")

    database_url: str = ""
    postgres_user: str = "labmediline"
    postgres_password: str = ""
    postgres_db: str = "labmediline"
    postgres_port: int = 5432
    postgres_host: str = "127.0.0.1"

    storage_dir: Path = REPO_DIR / "storage"
    storage_backend: str = "local"  # local | supabase(배포 승인 후)
    data_import_dir: Path = REPO_DIR / "data_import"
    fixtures_dir: Path = REPO_DIR / "fixtures" / "synthetic"  # 합성 fixture 생성 위치(컨테이너에서는 FIXTURES_DIR 로 지정)
    secret_key: str = ""
    ops_readonly_token: str = ""
    # Hermes 중앙 오케스트레이터(PROPOSED, 기본 꺼짐) — 키·토큰은 Railway 비밀 변수로만
    hermes_enabled: bool = False
    hermes_base_url: str = ""          # 내부망 주소 예: http://hermes.railway.internal:8642
    hermes_api_key: str = ""           # Hermes API_SERVER_KEY
    hermes_mcp_token: str = ""         # Hermes → 사이트 MCP 호출 토큰(32자 이상)
    hermes_agent_email: str = ""       # Hermes 도구 호출을 기록할 서비스 계정
    hermes_autonomous_enabled: bool = True     # Owner 2026-12-14: Hermes 가 지시 없이 스스로 판단·검증해 DB 적재(자동 점검)
    hermes_auto_interval_minutes: int = 30     # 자동 점검 최소 간격(대기 자료가 바뀌었을 때만 실행)
    dealer_names: str = "에이엔바이오,지티바이오"   # Owner 2026-12-11: 대리점 거래처는 '대리점명(병원명)' 형식으로 등록(쉼표 구분, Railway 변수로 추가)
    hermes_owner_email: str = ""       # Hermes 지휘는 이 Owner 계정 1명만(비우면 지휘 API 전부 차단)
    hermes_timeout_seconds: int = 60  # 운영 DB 읽기 전용 조회 토큰(32자 이상, 비우면 기능 꺼짐)
    hermes_read_enabled: bool = True     # Owner 2026-12-14 K3 해제(볼륨 5GB): 업로드 자료 Hermes 판독·구조화(자동·요청). 끄려면 HERMES_READ_ENABLED=false
    hermes_auto_read: bool = True        # Owner 2026-12-09: 업로드 후보 중 자동 추출 부족분을 Hermes 가 판독(hermes_reader) — hermes_read_enabled 가 켜져야 함
    hermes_vision_enabled: bool = True   # 판독 때 쪽 이미지(손글씨) 함께 전송 — 끄면 OCR 글자만
    hermes_owner_actions_enabled: bool = True   # Owner 2026-12-09: Owner 지시 처리 중에만 Hermes 실행 도구 허용(끄면 즉시 차단)
    token_ttl_minutes: int = 60 * 12
    cookie_secure: bool = False  # 로컬 http 개발용. 운영(HTTPS)에서는 true
    # 임시 공개 검수(터널) 모드: 로그인 화면 데모 계정 안내 숨김. 비밀번호는 scripts.demo_passwords 로 무작위화
    public_demo: bool = False
    # 영속 업무 큐 (jobs-0.1.0)
    # DB 연결 풀(프로세스당). 동시 10명 실측에서 5+5 고갈 확인(2026-11-28) → 10+20. PostgreSQL 기본 max_connections=100 범위 내
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_timeout: int = 30
    all_staff_all_customers: bool = False  # Owner 2026-12-07 결정 — 운영은 Railway 변수로 켬(시험은 기존 범위 규칙 유지)
    staff_data_integration: bool = False  # Owner 2026-12-21: 전 직원 데이터 통합 관리(업로드·매핑·검수·승인) — 운영은 Railway 변수로 켬
    manual_auto_register: bool = False    # Owner 2026-12-21: 자동 검수 통과 매뉴얼·SOP·파라미터 자동 등록(Gemini 매뉴얼 검색 대상) — 운영은 Railway 변수로 켬
    public_request_enabled: bool = False  # Owner 2026-12-23: 거래처 온라인 점검 신청(로그인 없는 공개 화면) — 운영은 Railway 변수로 켬
    public_request_contact: str = ""      # 신청 화면에 보일 긴급 연락처(비우면 표시 안 함)
    public_request_retention_days: int = 365   # 신청 연락처·사진 보유 기간(PROPOSED) — 화면 안내 문구와 실제 삭제가 이 값을 함께 쓴다
    public_request_per_ip_hour: int = 20  # 같은 접속지 시간당 신청 시도
    request_precheck_per_day: int = 50    # 온라인 접수 Hermes 사전 검토 하루 한도(0 = 끔). Hermes 가 켜져 있을 때만 동작
    public_request_per_day: int = 200     # 하루 전체 신청(스팸으로 저장 공간이 차는 것 방지)
    sheet_image_docs: str = ""            # Owner 2026-12-23: 시트별 이미지로 저장·공유할 엑셀 문서 번호("65,67") — worker 시작 때 1회
    hermes_autonomous_writes_enabled: bool = False  # OD-02/04 자율 정정 — OD-09 게이트(백업·복원·권한·감사·롤백 검증) 통과 + Owner 지시 전 금지
    hermes_verify_enabled: bool = False
    hermes_verify_db_answers: bool = False  # Owner 2026-12-07 C: 자동 검수는 웹검색 답변만. 내부 DB 답변 자동 검증은 이 값으로만 다시 켬  # Hermes 검증(내부 DB 근거 답변 사후 검증 + 웹 자료 사내 DB 반영 전 검수, Owner 2026-12-07) — 운영 Railway 변수로 켬
    hermes_staff_delegation_enabled: bool = False  # 직원 → Hermes 위임(Owner 2026-12-07 OD-01 변경) — 운영은 Railway 변수로 켬
    hermes_coach_per_day: int = 6              # 직원↔Gemini 대화에서 배우는 답변 개선 검토 하루 횟수(Owner 2026-12-25, 0=끔). hermes_chat_review_enabled 도 켜져야 함
    hermes_coach_interval_minutes: int = 180   # 검토 사이 최소 간격
    hermes_chat_review_enabled: bool = False  # OD-03 업무 채팅 원문 검수 — 직원 고지 확인(Owner) 후에만 켬
    backup_enabled: bool = False       # 매일 논리 덤프·주기 복원 시험(P1-T7). 운영 api 서비스에서만 켬
    pg_bin_dir: str = "/usr/lib/postgresql/18/bin"  # PostgreSQL 18 도구(서버와 같은 메이저 버전)
    chat_executor_workers: int = 6     # 채팅(AGENT_RUN) 동시 실행 상한(전용 스레드풀). 0=사용 안 함(요청 후처리 방식). 초과분은 DB 큐에서 대기
    job_loop_in_api: bool = True       # API 프로세스 안에서 job loop 실행(별도 worker 없이도 재시작 복구)
    job_max_attempts: int = 3
    job_timeout_seconds: int = 300
    job_lease_seconds: int = 60
    job_retry_backoff_seconds: int = 2
    job_poll_seconds: float = 1.0
    job_inline_grace_seconds: int = 2   # 요청을 받은 프로세스가 먼저 즉시 처리할 유예(그 안에 시작 안 되면 다른 worker 가 회수) — PROPOSED
    harness_version: str = "harness-0.2.0"  # 실행 시 harness_versions 의 ACTIVE 가 우선
    login_max_failures: int = 5      # 같은 이메일 또는 같은 접속지에서 연속 실패 허용 횟수
    login_lock_minutes: int = 10

    # 서비스 리포트 PDF 메일 발송(Owner 2026-12-08). 기본 꺼짐 — 회사 SMTP 계정을 Railway 변수로만 연결(비밀번호 커밋 금지)
    report_email_enabled: bool = False
    mail_provider: str = "smtp"        # smtp | resend (Owner 2026-12-09 B: Railway Hobby 는 SMTP 포트 차단 → HTTPS 메일 API)
    resend_api_key: str = ""           # Resend API 키(Railway 변수에만)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""                # 보내는 주소(예: service@회사도메인)
    smtp_starttls: bool = True         # 587 STARTTLS. 465 직접 TLS 는 SMTP_SSL=true
    smtp_ssl: bool = False
    smtp_timeout_seconds: int = 20
    report_email_per_minute: int = 3   # 직원 1명당 분당 발송 상한(남용 방지)
    report_email_per_day: int = 50     # 직원 1명당 일일 발송 상한

    # 저장 공간(api-volume) 보호
    storage_min_free_mb: int = 100          # 원본 저장 뒤에도 이만큼은 남아야 한다(백업·열람 이미지·서명본 여유) — 부족하면 507
    storage_warn_percent: int = 80
    storage_crit_percent: int = 90
    view_image_max_width: int = 1654        # 열람용 쪽 이미지 최대 가로(px, A4 200dpi). OCR 은 원해상도로 하고 저장본만 줄인다(좌표는 쪽 가로·세로 비율 사용)
    stale_tmp_minutes: int = 60

    # OCR
    ocr_langs: str = "kor+eng"
    ocr_dpi: int = 300
    ocr_upscale: float = 1.0
    ocr_reprocess_dpi: int = 400           # 관리자 SR OCR 재분석(강화 모드) 렌더링 DPI — 업로드 기본 경로는 ocr_dpi 유지
    ocr_osd_min_confidence: float = 2.0    # 방향(OSD) 판정 신뢰도 하한 — 미만이면 회전하지 않음
    sr_reprocess_job_timeout_seconds: int = 3600
    text_layer_min_chars: int = 40
    worker_max_attempts: int = 3
    worker_lease_seconds: int = 120
    worker_poll_seconds: float = 1.0

    # 모델 어댑터: fixture(DEMO) | manual | anthropic(후속 5단계, 기본 차단)
    model_provider: str = "fixture"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-5-5"
    allow_paid_api: bool = False
    # 임시 외부 AI 시험(Owner 2026-11-28): 무료 키 1개를 지정 테스트 계정에서만 사용. 기본 비활성. 키는 .env/환경변수에만.
    test_ai_enabled: bool = False
    test_ai_gemini_api_key: str = ""
    test_ai_gemini_model: str = ""  # 비우면 gemini-3.8-flash (Owner 지정)
    test_ai_gemini_fallback_model: str = ""  # 쉼표로 여러 개(순서대로 시도). 비우면 gemini-3.6-flash,gemini-3.5-flash-lite,gemini-flash-lite-latest
    test_ai_primary_first_response_s: int = 10  # 기본 모델 첫 응답 대기 상한(초, Owner 지정)
    test_ai_api_key: str = ""  # (이전 단일 키 — 호환용, Gemini 로 간주)
    test_ai_provider: str = ""
    test_ai_users: str = ""  # 허용 계정 이메일(쉼표 구분)
    test_ai_max_calls_per_day: int = 200

    # DEMO-only planner QA flag; external planning remains disabled.
    llm_planner_demo_enabled: bool = False
    # This flag selects the trial route; it does NOT authorize any external request.
    llm_planner_gemini_enabled: bool = False
    llm_planner_native_enabled: bool = False  # T01 mock-only opt-in; not a live permit
    # Owner 2026-11-29 A33 §3.3 예외(ADR-A33-LIVE-01): 외부 AI 시험 허용 계정에 한해 운영 DB 로 실제 Gemini AI-first 실행.
    # llm_planner_gemini_enabled 와 함께 켜야 하며, 실패 시 기존 Gemini 채팅으로 [제한 모드] 표시 후 응답한다.
    llm_planner_live_enabled: bool = False
    llm_planner_live_model: str = "gemini-3.8-flash"  # FREE_MODELS 중 하나(정확한 이름)
    llm_planner_live_fallback: str = "gemini-3.6-flash,gemini-3.5-flash-lite"  # 503/429 거절 시 순서대로(운영 승인 경로만)
    personal_agent_scheduler_enabled: bool = True   # Owner 2026-12-14: 아침 브리핑 자동 발송 켬(이전: 코드 승인·활성 별도)
    personal_briefing_all_staff: bool = True        # Owner 2026-12-14: 회사 정책 — 모든 활성 직원에게 브리핑(개인 설정은 시각만)
    personal_briefing_weekdays_only: bool = True    # 토·일은 보내지 않음

    # 하네스 정책 (제안값, policy_version 으로 버전 관리)
    policy_version: str = "harness-policy-0.1.0"
    retrieval_days: int = 90
    retrieval_max_rows: int = 50

    # 외부 웹 검색: mock(MVP, 명시적 모의) | anthropic(5단계, Web Search/Fetch Tool — 기본 차단)
    web_search_provider: str = "mock"
    # 직접 대화형 에이전트(Owner 2026-11-30: 일반 Claude·Gemini 웹 채팅처럼, 회사 DB는 도구로 조회)
    ai_review_enabled: bool = False          # C18 총괄 AI 독립 검수(읽기 전용). Owner 활성화 전 꺼짐(A32)
    chat_ai_all_staff: bool = True           # Owner 2026-12-01: 전 직원 AI 대화(개별 허용 목록 불필요). 연결(키·활성화)은 별도
    chat_agent_mode: str = "direct"          # direct | planner(기존 JSON 계획 경로)
    chat_agent_max_rounds: int = 0           # 도구 왕복 상한(0=무제한, Owner 2026-12-08). 같은 조회 반복은 반복 감지로 답변 유도
    chat_agent_history_turns: int = 0        # 세션 대화 이력 전송 범위(0=전체, Owner 2026-12-07 최대화)
    chat_agent_tool_result_max_chars: int = 300_000  # REC-03: 도구 결과 1건의 모델 입력 안전 한도(넘으면 앞 기록만 보내고 잘림·전체 건수·다음 페이지를 명시)
    # Owner 2026-12-15 D14 "더 길게(모델 최대치)": 3.5 Flash-Lite 공식 입력 1,048,576 토큰(2026-12-15 확인). 한국어는 글자≈토큰으로 보수 계산,
    # 시스템 지침·도구·도구 결과 여유를 빼고 80만 자. 넘으면 오래된 대화를 요약 압축(compaction). 모델을 바꾸면 그 모델 공식 한도로 다시 정한다.
    chat_agent_history_max_chars: int = 800_000
    chat_agent_deadline_seconds: int = 0     # 전체 응답 시간 상한(0=무제한, Owner 2026-12-08). 모델 1회 호출 상한·작업 lease 갱신은 유지
    chat_agent_job_timeout_seconds: int = 3600  # 무제한일 때 작업 큐 비정상 정지 감지용(죽은 작업 회수), 정상 진행 중에는 lease 갱신
    # 직접 에이전트 Gemini 모델 체인(Owner 2026-11-30: Sonnet 전환 전까지 flash-lite 고정). 앞에서부터 시도,
    # 429/5xx/호출 시간 초과 시 다음 모델. 비우면 TEST_AI_GEMINI_MODEL + 기존 대체 체인을 쓴다.
    chat_agent_gemini_models: str = "gemini-3.5-flash-lite,gemini-flash-lite-latest"
    chat_agent_call_timeout_seconds: int = 20  # 모델 1회 호출 상한(넘으면 다음 모델로)
    # Claude(Anthropic) 직접 대화 — 유료. ALLOW_PAID_API=true + ANTHROPIC_API_KEY + ANTHROPIC_CHAT_ENABLED=true 일 때만 노출
    anthropic_chat_enabled: bool = False
    anthropic_chat_model: str = "claude-sonnet-5-5"
    anthropic_chat_effort: str = "low"               # 빠른 응답 우선(정확도 필요 시 medium/high)
    anthropic_chat_users: str = ""                   # 비우면 AI 허용(직원 계정 'AI 허용') 계정만, '*' 전체
    anthropic_web_search_max_uses: int = 3
    gemini_grounding_model: str = "gemini-3.6-flash"  # independent of chat model; proposed
    web_search_max_per_run: int = 2
    # 직접 에이전트(Gemini) 실제 웹 검색 — Gemini Native generateContent + google_search grounding(A19 무료 공개정보 검색).
    # v2.4(Owner 2026-12-15): 항상 켜짐(기본 ON). 비용은 하루 비용 상한(gemini_budget)에 합산. 끄기: GEMINI_WEB_SEARCH_ENABLED=false.
    # 검색 모델은 채팅 모델과 별도: 공식 요금표(2026-12-02)상 Gemini 3.x 무료 등급 grounding 'Not available',
    # 2.5 Flash-Lite 무료 등급 'Free of charge, up to 500 RPD'.
    gemini_web_search_enabled: bool = True
    gemini_web_search_model: str = "gemini-2.5-flash-lite"
    gemini_web_search_daily_limit: int = 1500  # 조직 일일 실제 검색 상한 — Owner 2026-12-15 D9: 무료 한도(하루 1,500건)까지
    web_search_policy_version: str = "web-policy-0.1.0"
    # Gemini 하루 비용 상한(v2.4 §2, Owner 2026-12-15): 조직 전체 KST 하루 10달러. 앱이 호출마다 비용(웹 검색 포함)을 합산,
    # 상한에 닿으면 유료 호출을 막고 무료 API 키(별도 무료 등급 프로젝트 키)로 그날 남은 전체 Gemini 호출을 처리. 0 이하 = 상한 없음.
    gemini_daily_budget_usd: float = 10.0
    gemini_free_api_key: str = ""                    # 비밀 — Railway 변수로만. 없으면 상한 후 유료 호출 차단(계속 과금하지 않음)
    gemini_free_models: str = "gemini-3.5-flash-lite"   # 상한 후 쓸 무료 모델(쉼표, 순서대로). 공식 요금표에 'Gemini 3.5 Flash' 없음 → K4 에서 Owner 확정
    gemini_prices_json: str = ""                     # 단가 덮어쓰기 {"3.5-flash-lite": [in, out], ...} USD/1M tokens (기본값 = 공식 요금표 2026-12-15)
    # 엔지니어 배정 추천(v2.4 §18.6): 받는 사람 = 배정 담당 관리자(역할, 계정은 설정 — 실명 저장소 미기록). 비우면 실무 팀장, 그것도 없으면 보내지 않음.
    assignment_managers: str = ""          # 이름 또는 이메일(쉼표). 실명은 운영 변수에만 — 저장소에 적지 않음
    assignment_manager_emails: str = ""    # (이전 이름, 호환)
    assign_avg_speed_kmh: float = 40.0   # 이동 시간 추정 평균 속도(PROPOSED, §19-D12 유료 지도 API 미결정)
    assign_detour_factor: float = 1.3    # 직선거리 → 도로 거리 우회계수(PROPOSED)
    # 지시서 §19 이미지 생성 — Owner 승인 전 운영 미활성. 켜려면 셋 다 필요(모델 이름·장당 단가는 공식 문서 확인 후 Owner 가 정함).
    image_gen_enabled: bool = False
    image_gen_model: str = ""
    image_gen_price_usd: float = 0.0
    assign_engineer_keywords: str = "엔지니어,기술,서비스,설치,engineer,field,CS,AS"   # 팀원 직함·직원 부서에 이 말이 있으면 엔지니어(지시서 §9.3)
    assign_conflict_minutes: int = 90    # 같은 날 이 시간 안에 다른 일정이 있으면 '일정 충돌' 표시
    gemini_embedding_model: str = "gemini-embedding-001"   # v2.4 의미 기반 사례 검색(OpenAI 호환 /embeddings). 비우면 글자·사전 유사도만
    gemini_web_search_cost_usd: float = 0.035        # 웹 검색 무료 구간을 넘은 1회 비용(공식: 2.5 Flash-Lite 1,000건당 35달러)
    gemini_web_search_free_per_day: int = 1500       # 공식: 2.5 Flash-Lite 유료 등급 하루 1,500건 무료(Flash 와 공유) — 그 안은 0달러로 셈

    def db_url(self) -> str:
        if self.database_url:
            u = self.database_url  # Railway 등 관리형 PostgreSQL 은 postgresql:// 또는 postgres:// 로 준다 → psycopg3 드라이버 지정
            for pre in ("postgresql://", "postgres://"):
                if u.startswith(pre):
                    return "postgresql+psycopg://" + u[len(pre):]
            return u
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if not s.secret_key:
        raise RuntimeError("SECRET_KEY 가 설정되지 않았습니다. .env.example 을 참고해 .env 를 만드세요.")
    s.storage_dir = Path(s.storage_dir)
    return s
