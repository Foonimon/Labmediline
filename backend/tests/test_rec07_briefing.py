"""REC-07(AF-08, 인터뷰 17 옵션 1) 08:00 자동 브리핑 — 운영 활성화 전 격리 검증(합성 데이터, 모델 호출 없음).
기존 test_practical_personal(생성·계정 비활성·프로세스 재시작 복구)에 더해: KST 날짜 경계, 중복·동시 예약, 직원별 기본 OFF,
지난 날짜 소급 생성 금지, 예약 시각 변경, 전체 스위치."""
import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app import jobs
from app.config import get_settings
from app.db import SessionLocal
from app.harness import personal, practical
from app.models import PersonalAgentSetting, PersonalBriefing, WorkJob
from tests.test_h01_s014 import scenario  # noqa: F401
from tests.test_practical_personal import schedule, users


def _key(aid, day):
    return f"personal-briefing:{aid}:{day.isoformat()}"


def _jobs(aid, day):
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(WorkJob).where(WorkJob.idempotency_key == _key(aid, day)))


def test_kst_boundary_default_off_and_single_job(scenario, monkeypatch):
    d, staff, _ = scenario
    monkeypatch.setattr(get_settings(), "personal_agent_scheduler_enabled", True)
    # Owner 2026-12-14: 회사 정책(모든 직원 브리핑)을 끈 '개인 선택' 모드를 시험(개인 기본 OFF·개인이 켜야 예약) — 정책 켠 동작은 test_briefing_badges
    monkeypatch.setattr(get_settings(), 'personal_briefing_all_staff', False)
    monkeypatch.setattr(get_settings(), 'personal_briefing_weekdays_only', False)
    uid, aid, _ = users(d)
    day = practical.today() + timedelta(days=30)                       # 다른 시험과 겹치지 않는 날
    before = datetime.combine(day, datetime.min.time(), tzinfo=practical.KST).replace(hour=7, minute=59).astimezone(timezone.utc)
    at = before + timedelta(minutes=1)                                 # KST 08:00 = 전날 UTC 23:00
    assert at.date() == day - timedelta(days=1)
    with SessionLocal() as db:
        personal.enqueue_due(db, at)
    assert _jobs(aid, day) == 0                                        # 직원별 기본 OFF → 예약 없음
    schedule(staff)
    with SessionLocal() as db:
        personal.enqueue_due(db, before)
    assert _jobs(aid, day) == 0                                        # 07:59 KST 전에는 없음
    with SessionLocal() as db:
        personal.enqueue_due(db, at)
        personal.enqueue_due(db, at + timedelta(minutes=30))
    assert _jobs(aid, day) == 1                                        # 재실행해도 1건
    with SessionLocal() as db:
        j = db.scalar(select(WorkJob).where(WorkJob.idempotency_key == _key(aid, day)))
        assert j.checkpoint["briefing_date"] == day.isoformat() and j.checkpoint["scheduled_at"].endswith("+09:00")   # KST 날짜·시각


def test_parallel_schedulers_create_one_job(scenario, monkeypatch):
    d, staff, _ = scenario
    monkeypatch.setattr(get_settings(), "personal_agent_scheduler_enabled", True)
    uid, aid, _ = users(d)
    schedule(staff)
    monkeypatch.setattr(get_settings(), "personal_briefing_weekdays_only", False)   # +31일이 주말이면 예약이 없어 날짜 의존 실패하던 문제
    day = practical.today() + timedelta(days=31)
    at = personal.slot(day, "08:05")
    errors = []

    def run():
        try:
            with SessionLocal() as db:
                personal.enqueue_due(db, at)
        except Exception as e:  # noqa: BLE001
            errors.append(e)
    ts = [threading.Thread(target=run) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errors and _jobs(aid, day) == 1                         # API·워커 여러 개가 동시에 돌아도 1건


def test_past_day_not_backfilled_and_schedule_change_skipped(scenario, monkeypatch):
    d, staff, _ = scenario
    monkeypatch.setattr(get_settings(), "personal_agent_scheduler_enabled", True)
    monkeypatch.setattr(get_settings(), "personal_briefing_weekdays_only", False)   # '어제'가 주말(월·일요일 실행)이면 예약이 없어 날짜 의존 실패하던 문제
    uid, aid, _ = users(d)
    schedule(staff)
    yday = practical.today() - timedelta(days=1)
    with SessionLocal() as db:   # 재시작 등으로 어제 처리 못 한 작업
        personal.enqueue_due(db, personal.slot(yday, "08:00"))
        jid = db.scalar(select(WorkJob.job_id).where(WorkJob.idempotency_key == _key(aid, yday)))
    assert jobs.claim_and_process(jid) == "SUCCEEDED"
    with SessionLocal() as db:
        assert db.get(WorkJob, jid).checkpoint["briefing_outcome"] == "SKIPPED_STALE_DAY"
        assert not db.scalar(select(PersonalBriefing).where(PersonalBriefing.agent_id == aid, PersonalBriefing.briefing_date == yday))
    today = practical.today()
    with SessionLocal() as db:
        personal.enqueue_due(db, personal.slot(today, "08:00"))
        jid2 = db.scalar(select(WorkJob.job_id).where(WorkJob.idempotency_key == _key(aid, today)))
        db.scalar(select(PersonalAgentSetting).where(PersonalAgentSetting.agent_id == aid)).briefing_time = "09:30"   # 예약 뒤 시각 변경
        db.commit()
    assert jobs.claim_and_process(jid2) == "SUCCEEDED"
    with SessionLocal() as db:
        assert db.get(WorkJob, jid2).checkpoint["briefing_outcome"] == "SKIPPED_SCHEDULE_CHANGED"


def test_global_switch_off_stops_enqueue_and_execution(scenario, monkeypatch):
    d, staff, _ = scenario
    uid, aid, _ = users(d)
    schedule(staff)
    day = practical.today() + timedelta(days=32)
    monkeypatch.setattr(get_settings(), "personal_briefing_weekdays_only", False)   # 주말에 돌려도 같은 결과(평일 규칙은 따로 시험)
    monkeypatch.setattr(get_settings(), "personal_agent_scheduler_enabled", False)
    with SessionLocal() as db:
        assert personal.enqueue_due(db, personal.slot(day, "08:00")) == 0
    assert _jobs(aid, day) == 0
    monkeypatch.setattr(get_settings(), "personal_agent_scheduler_enabled", True)
    today = practical.today()
    with SessionLocal() as db:
        personal.enqueue_due(db, personal.slot(today, "08:00"))
        jid = db.scalar(select(WorkJob.job_id).where(WorkJob.idempotency_key == _key(aid, today)))
    monkeypatch.setattr(get_settings(), "personal_agent_scheduler_enabled", False)     # 예약 뒤 운영 스위치를 끔
    assert jobs.claim_and_process(jid) == "SUCCEEDED"
    with SessionLocal() as db:
        assert db.get(WorkJob, jid).checkpoint["briefing_outcome"] == "SKIPPED_DISABLED_OR_REVOKED"


def test_hermes_has_no_briefing_scheduler_path():
    """Hermes 예약과 서버 스케줄러 중복 방지: 브리핑은 서버 작업 큐만 만든다(Hermes 도구에 브리핑 생성 경로 없음)."""
    from app import hermes_bridge, hermes_tools
    names = set(hermes_bridge.MCP_TOOLS) | {t for g in hermes_tools.GROUPS.values() for t in g["tools"]}
    assert not [n for n in names if "brief" in n.lower() and n != "daily_report"]
