"""영속 업무 큐 (jobs-0.1.0, A9 PHASE 4).

- 업무 = work_jobs 행. 요청 트랜잭션 안에서 생성(idempotency_key UNIQUE)되므로 API 응답이 끊겨도 업무는 남는다.
- 점유: FOR UPDATE SKIP LOCKED + lease. 프로세스가 죽으면 lease 만료 후 다른 worker(또는 재시작한 API)가 회수한다.
- 완료 표시는 업무 결과와 **같은 트랜잭션**에서 한다(complete_in_tx) → "DB 커밋 직후 장애"에도 재실행되지 않는다.
- 실패: 제한된 재시도(backoff) → 한도 초과 시 QUARANTINED + needs_admin(관리자 검토 대상).
- 실행: API 프로세스 내 job loop(기본) 또는 `python -m app.jobs` 별도 worker. 둘이 동시에 떠도 SKIP LOCKED 로 안전.
"""
import os
import socket
import sys
import threading
import time
import traceback
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .audit import audit
from .config import get_settings
from .db import SessionLocal
from .models import WorkJob

JOBS_VERSION = "jobs-0.1.0"
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"
current_job: ContextVar[uuid.UUID | None] = ContextVar("current_job", default=None)
current_attempt: ContextVar[int | None] = ContextVar("current_attempt", default=None)
_stop = threading.Event()


# ------------------------------------------------------------------ 장애 주입 (테스트 전용)
class SimulatedCrash(BaseException):
    """프로세스 강제 종료 모의. BaseException 이라 일반 except Exception 에 잡히지 않고, 업무는 RUNNING(lease 보유)으로 남는다."""


_faults: dict[str, int] = {}


def inject_fault(point: str, times: int = 1) -> None:
    _faults[point] = times


def clear_faults() -> None:
    _faults.clear()


def fault(point: str) -> None:
    n = _faults.get(point, 0)
    if n > 0:
        _faults[point] = n - 1
        raise SimulatedCrash(point)


# ------------------------------------------------------------------ 생성·점유
def enqueue(db: Session, *, org_id, kind: str, ref_id, key: str, user_id=None, session_id=None, harness_version=None,
            max_attempts: int | None = None, timeout_seconds: int | None = None) -> WorkJob:
    """호출자 트랜잭션 안에서 업무 생성(커밋은 호출자). 같은 key 가 있으면 기존 업무를 반환(중복 생성 없음)."""
    s = get_settings()
    db.execute(insert(WorkJob).values(
        job_id=uuid.uuid4(), org_id=org_id, kind=kind, ref_id=ref_id, idempotency_key=key, user_id=user_id, session_id=session_id,
        harness_version=harness_version, status="QUEUED", attempts=0, max_attempts=max_attempts or s.job_max_attempts,
        timeout_seconds=timeout_seconds or s.job_timeout_seconds, needs_admin=False, history=[], checkpoint={"steps_done": []},
        lease_until=datetime.now(timezone.utc) + timedelta(seconds=s.job_inline_grace_seconds),  # 요청 수신 프로세스 우선 처리 유예
    ).on_conflict_do_nothing(index_elements=["idempotency_key"]))
    return db.scalar(select(WorkJob).where(WorkJob.idempotency_key == key))


def claim(db: Session, job_id=None, *, receipt=False, only_kind: str | None = None, exclude_kind: str | None = None):
    s = get_settings()
    row = db.execute(text(f"""
        UPDATE work_jobs SET status='RUNNING', locked_by=:w, attempts=attempts+1, started_at=now(), updated_at=now(),
               lease_until=now() + make_interval(secs => :lease)
        WHERE job_id = (
            SELECT job_id FROM work_jobs
            WHERE kind <> 'RECORD_REVIEW' AND ((status='QUEUED' AND (lease_until IS NULL OR lease_until < now() {"OR attempts = 0" if job_id else ""}))
                   OR (status='RUNNING' AND lease_until < now()))
              {"AND job_id = :jid" if job_id else ""}
              {"AND kind = :only" if only_kind else ""} {"AND kind <> :excl" if exclude_kind else ""}
            ORDER BY (kind = 'SR_REPROCESS'), job_no FOR UPDATE SKIP LOCKED LIMIT 1)  -- 대량 OCR 재분석은 다른 업무 뒤로(브리핑·검증 지연 방지)
        RETURNING job_id, attempts"""), {"w": WORKER_ID, "lease": s.job_lease_seconds, "jid": job_id,
                                                           **({"only": only_kind} if only_kind else {}), **({"excl": exclude_kind} if exclude_kind else {})}).first()
    db.commit()
    return (row[0],row[1]) if row and receipt else row[0] if row else None


def fenced_job(db: Session, *, lock=True, check_deadline=True):
    """Current worker AND claim attempt, not merely host/PID. Lock only for local transactions."""
    jid=current_job.get()
    if not jid:return None
    db.flush()
    q=select(WorkJob).where(WorkJob.job_id==jid).execution_options(populate_existing=True)
    if lock:q=q.with_for_update()
    j=db.scalar(q)
    now=datetime.now(timezone.utc)
    if (not j or j.status!="RUNNING" or j.locked_by!=WORKER_ID or j.attempts!=current_attempt.get()
            or not j.lease_until or j.lease_until<=now):
        raise PlannerLeaseLost()
    if check_deadline and j.started_at and j.timeout_seconds and (now-j.started_at).total_seconds()>=j.timeout_seconds:
        raise JobDeadlineExceeded()
    return j


def renew(db: Session) -> None:
    jid = current_job.get()
    if jid:
        j=fenced_job(db)
        j.lease_until=datetime.now(timezone.utc)+timedelta(seconds=get_settings().job_lease_seconds)


@contextmanager
def heartbeat(interval: float | None = None):
    """오래 걸리는 동기 외부 호출(Hermes 등) 동안 별도 스레드가 lease 를 주기적으로 연장한다.
    연장 조건은 점유자·시도 번호가 모두 같을 때뿐이라, 이미 다른 시도가 가져갔으면 연장하지 않고 lost 를 세운다.
    업무 밖(current_job 없음)에서는 아무 일도 하지 않는다. yield 값: 임대를 잃으면 set 되는 Event."""
    jid, att, worker = current_job.get(), current_attempt.get(), WORKER_ID
    lost = threading.Event()
    if not jid or att is None:
        yield lost
        return
    s = get_settings()
    every = interval or max(1.0, s.job_lease_seconds / 3)
    stop = threading.Event()

    def beat():
        while not stop.wait(every):
            try:
                with SessionLocal() as bdb:
                    n = bdb.execute(text("UPDATE work_jobs SET lease_until = now() + make_interval(secs => :l), updated_at = now() "
                                         "WHERE job_id = :j AND status = 'RUNNING' AND locked_by = :w AND attempts = :a"),
                                    {"l": s.job_lease_seconds, "j": jid, "w": worker, "a": att}).rowcount
                    bdb.commit()
                if not n:
                    lost.set()
                    return
            except Exception:  # noqa: BLE001 — DB 일시 장애: 다음 주기에 다시 시도(lease 가 남아 있는 동안은 유효)
                pass

    t = threading.Thread(target=beat, name="job-heartbeat", daemon=True)
    t.start()
    try:
        yield lost
    finally:
        stop.set()
        t.join(timeout=5)


def checkpoint(db: Session, step: str, data: dict | None = None) -> None:
    """현재 업무의 단계 완료 기록(호출자 트랜잭션). 재시도 시 완료 단계의 외부 호출 결과를 재사용한다."""
    jid = current_job.get()
    if not jid:
        return
    j = fenced_job(db)
    cp = dict(j.checkpoint or {})
    steps = list(cp.get("steps_done") or [])
    if step not in steps:
        steps.append(step)
    cp["steps_done"] = steps
    if data is not None:
        cp[step] = data
    j.checkpoint = cp


def checkpoint_data(db: Session, step: str):
    jid = current_job.get()
    if not jid:
        return None
    j = db.get(WorkJob, jid)
    return (j.checkpoint or {}).get(step)


def _hist(j: WorkJob, outcome: str, detail: str | None = None) -> None:
    j.history = list(j.history or []) + [{"attempt": j.attempts, "worker": WORKER_ID, "outcome": outcome,
                                          "detail": (detail or "")[:300], "at": datetime.now(timezone.utc).isoformat()}]


def complete_in_tx(db: Session, outcome: str = "SUCCEEDED", *, error: str | None = None) -> None:
    """업무 결과와 같은 트랜잭션에서 완료 표시(커밋은 호출자)."""
    jid = current_job.get()
    if not jid:
        return
    j=fenced_job(db)
    j.status, j.finished_at, j.lease_until, j.locked_by = outcome, datetime.now(timezone.utc), None, None
    if outcome == "QUARANTINED":
        j.needs_admin = True
        j.last_error = error
    _hist(j, outcome, error)


def _fail(job_id, err: str, retryable: bool) -> str:
    """재시도 예약 또는 격리. 별도 세션(업무 트랜잭션은 이미 롤백됨)."""
    db = SessionLocal()
    try:
        try:
            j=fenced_job(db,check_deadline=False)
        except PlannerLeaseLost:
            db.rollback()
            return "CRASHED"
        if not j or j.job_id!=job_id:
            return "CRASHED"
        j.last_error = err[:2000]
        j.locked_by = None
        if retryable and j.attempts < j.max_attempts:
            j.status = "QUEUED"
            j.lease_until = datetime.now(timezone.utc) + timedelta(seconds=get_settings().job_retry_backoff_seconds * j.attempts)
            _hist(j, "RETRY_SCHEDULED", err)
            outcome = "RETRY"
        else:
            j.status, j.needs_admin, j.lease_until, j.finished_at = "QUARANTINED" if retryable else "FAILED", retryable, None, datetime.now(timezone.utc)
            _hist(j, j.status, err)
            audit(db, org_id=j.org_id, actor_id=None, action="job.quarantined" if retryable else "job.failed", target_type="job",
                  target_id=j.job_id, status="FAILED", detail={"kind": j.kind, "attempts": j.attempts, "error": err[:300]})
            outcome = j.status
        db.commit()
        if j.kind == "AGENT_RUN":
            from .harness import runtime
            runtime.on_job_failure(j.ref_id, outcome, err)
        return outcome
    finally:
        db.close()


# ------------------------------------------------------------------ 실행
def _dispatch(db: Session, j: WorkJob) -> None:
    if j.kind == "AGENT_RUN":
        from .harness import runtime
        db.rollback()  # 실행 동안 큐 쪽 DB 연결을 풀에 반환(실행기가 자체 세션 사용) — 동시 실행 시 연결 고갈 방지
        runtime.execute_run(j.ref_id)
    elif j.kind == "PERSONAL_BRIEFING":
        from .harness.personal import execute
        execute(db,j)
    elif j.kind == "AI_REVIEW":
        from .reviewer import execute
        execute(db, j)
    elif j.kind == "HERMES_VERIFY":
        from .hermes_verify import execute as verify
        verify(db, j)
    elif j.kind == "HERMES_DELEGATE":
        from .harness.memory_tools import execute_delegate
        execute_delegate(db, j)
    elif j.kind == "HERMES_READ":
        from .hermes_reader import execute as hermes_read
        hermes_read(db, j)
    elif j.kind == "HERMES_INSTRUCT":
        from .hermes_bridge import execute_instruct
        execute_instruct(db, j)
    elif j.kind == "HERMES_REQUEST":
        from .request_precheck import execute as request_precheck
        request_precheck(db, j)
    elif j.kind == "HERMES_COACH":
        from .answer_coach import execute as answer_coach
        answer_coach(db, j)
    elif j.kind == "HERMES_COMPARISON":
        from .comparison_hermes import execute as comparison_read
        comparison_read(db, j)
    elif j.kind == "SR_REPROCESS":
        from .sr_reprocess import execute as sr_reprocess
        sr_reprocess(db, j)
    elif j.kind == "SEMANTIC_REFRESH":   # 지시서 §8.3: 밀린 의미 검색 색인(검색 응답을 기다리게 하지 않음)
        from .semantic import execute_refresh
        execute_refresh(db, j)
    elif j.kind == "OUTBOX_SWEEP":
        from .memory_delivery import sweep
        sweep(db)
        complete_in_tx(db)
        db.commit()
    else:
        raise ValueError(f"알 수 없는 업무 종류: {j.kind}")


class PlannerLeaseLost(Exception):
    """Stale worker must not finalize or fail another attempt."""


class JobDeadlineExceeded(Exception):
    """Local execution deadline passed; subsequent side effects must stop."""


def process(job_id, attempt=None) -> str:
    """점유된 업무 1건 실행. 반환: SUCCEEDED | RETRY | QUARANTINED | FAILED | CRASHED(모의)."""
    token = current_job.set(job_id)
    attempt_token=current_attempt.set(attempt)
    db = SessionLocal()
    try:
        j = db.get(WorkJob, job_id)
        if attempt is None or not j or j.attempts!=attempt or j.locked_by!=WORKER_ID or j.status!="RUNNING":
            return "CRASHED"
        fenced_job(db,lock=False,check_deadline=False)
        if j.attempts > j.max_attempts:
            return _fail(job_id, f"최대 재시도 초과({j.max_attempts})", retryable=True)
        started = j.started_at
        if started and j.timeout_seconds and (datetime.now(timezone.utc) - started).total_seconds() > j.timeout_seconds:
            return _fail(job_id, "TIMEOUT", retryable=True)
        _dispatch(db, j)
        fault("after_final_commit")  # 결과 커밋 직후 프로세스 종료 모의 — 완료 표시가 같은 트랜잭션이라 재실행되지 않아야 함
        db.expire_all()
        j = db.get(WorkJob, job_id)
        if j.status == "RUNNING":  # 실행기가 완료 표시를 하지 않고 반환한 경우(이미 종료된 실행 등)
            complete_in_tx(db)
            db.commit()
        return j.status
    except (SimulatedCrash, PlannerLeaseLost):
        db.rollback()
        return "CRASHED"
    except Exception as e:  # noqa: BLE001
        db.rollback()
        return _fail(job_id, f"{type(e).__name__}: {e}\n{traceback.format_exc()[-600:]}", retryable=True)
    finally:
        db.close()
        current_attempt.reset(attempt_token)
        current_job.reset(token)


def claim_kind(kind: str):
    """특정 종류 업무 1건 점유 → (job_id, attempt) 또는 None. 전용 실행기가 빈 자리가 있을 때 사용."""
    db = SessionLocal()
    try:
        return claim(db, receipt=True, only_kind=kind)
    finally:
        db.close()


def claim_and_process(job_id=None, *, exclude_kind: str | None = None) -> str | None:
    db = SessionLocal()
    try:
        claimed = claim(db, job_id, receipt=True, exclude_kind=exclude_kind)
    finally:
        db.close()
    return process(*claimed) if claimed else None


def drain(max_jobs: int = 100) -> list[str]:
    """대기 업무를 모두 처리(테스트·관리용)."""
    out = []
    for _ in range(max_jobs):
        r = claim_and_process()
        if r is None:
            break
        out.append(r)
    return out


def release_dead_local_locks() -> int:
    """같은 호스트에서 이미 죽은 프로세스가 잡고 있던 업무의 lease 를 즉시 만료시켜 바로 회수되게 한다(재시작 복구 가속)."""
    db = SessionLocal()
    n = 0
    try:
        host = socket.gethostname()
        for j in db.scalars(select(WorkJob).where(WorkJob.status == "RUNNING", WorkJob.locked_by.like(f"{host}:%"))):
            try:
                pid = int(j.locked_by.split(":")[1])
                os.kill(pid, 0)
                continue  # 살아 있는 프로세스
            except (ProcessLookupError, ValueError):
                j.lease_until = datetime.now(timezone.utc) - timedelta(seconds=1)
                _hist(j, "LEASE_RELEASED_DEAD_WORKER", j.locked_by)
                n += 1
            except PermissionError:
                continue
        db.commit()
        return n
    finally:
        db.close()


def loop(poll: float | None = None, stop: threading.Event | None = None) -> None:
    stop = stop or _stop
    poll = poll or get_settings().job_poll_seconds
    last_sweep = 0.0
    while not stop.is_set():
        try:
            if time.time() - last_sweep > 30:
                _enqueue_sweep()
                _maybe_backup()
                _maybe_hermes_auto()
                if get_settings().personal_agent_scheduler_enabled:
                    from .harness.personal import enqueue_due
                    with SessionLocal() as db:
                        enqueue_due(db)
                last_sweep = time.time()
            from . import job_executor
            moved = job_executor.pump()   # 채팅은 전용 실행기(빈 자리만큼)로 — 루프 스레드를 점유하지 않는다
            if claim_and_process(exclude_kind="AGENT_RUN" if job_executor.enabled() else None) is None and not moved:
                stop.wait(poll)
        except Exception as e:  # noqa: BLE001 — DB 일시 장애 시 종료하지 않고 대기
            print(f"[jobs] 오류 — {type(e).__name__}: {str(e)[:150]} · 5초 후 재시도", flush=True)
            stop.wait(5)


def _maybe_hermes_auto() -> None:
    """Owner 2026-12-14: Hermes 자율 점검 — 대기 자료가 바뀌었으면 주기적으로 Hermes 가 스스로 검증·적재."""
    try:
        from . import hermes_bridge as hb
        with SessionLocal() as db:
            hb.maybe_auto(db)
    except Exception as e:  # noqa: BLE001 — 점검 실패가 작업 루프를 멈추지 않게
        print(f"[jobs] hermes auto skip — {type(e).__name__}: {str(e)[:120]}", flush=True)
    try:   # Owner 2026-12-25: 직원↔Gemini 대화에서 배우는 답변 개선 검토
        from . import answer_coach
        with SessionLocal() as db:
            answer_coach.maybe_run(db)
    except Exception as e:  # noqa: BLE001
        print(f"[jobs] answer coach skip — {type(e).__name__}: {str(e)[:120]}", flush=True)


    try:   # Owner 2026-12-30: 이미 들어온 온라인 접수에도 설치·AS 구분을 채운다
        from . import request_precheck
        with SessionLocal() as db:
            request_precheck.fill_types(db)
    except Exception as e:  # noqa: BLE001
        print(f"[jobs] request type skip — {type(e).__name__}: {str(e)[:120]}", flush=True)


def _maybe_backup() -> None:
    """매일 KST 03시 이후 1회 논리 백업(필요 시 복원 시험). 별도 스레드 — 채팅·업무 처리를 막지 않는다."""
    if not get_settings().backup_enabled:
        return
    from . import backup
    if not backup.available():
        return
    with SessionLocal() as db:
        if not backup.due(db):
            return
    threading.Thread(target=backup.run, kwargs={"reason": "daily"}, name="backup", daemon=True).start()


def _enqueue_sweep() -> None:
    """미처리 outbox 가 있으면 정리 업무 1건 생성(분 단위 키로 중복 방지)."""
    db = SessionLocal()
    try:
        row = db.execute(text("SELECT org_id FROM outbox WHERE status='PENDING' LIMIT 1")).first()
        if row:
            enqueue(db, org_id=row[0], kind="OUTBOX_SWEEP", ref_id=None, key=f"outbox-sweep:{datetime.now(timezone.utc):%Y%m%d%H%M}")
            db.commit()
    finally:
        db.close()


def start_background_loop() -> threading.Thread:
    release_dead_local_locks()
    t = threading.Thread(target=loop, name="job-loop", daemon=True)
    t.start()
    return t


if __name__ == "__main__":
    print(f"[jobs {WORKER_ID}] started ({JOBS_VERSION})", flush=True)
    release_dead_local_locks()
    if "--once" in sys.argv:
        print(drain())
    else:
        loop()
