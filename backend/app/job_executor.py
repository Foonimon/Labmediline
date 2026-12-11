"""채팅(AGENT_RUN) 전용 실행기.

문제: 채팅 업무를 FastAPI 요청 스레드풀(BackgroundTasks)에서 실행하면, 왕복·시간 상한이 없는 긴 대화 여러 개가 풀(기본 약 40)과 DB 연결 풀을
다 차지해 /api/health 를 포함한 모든 동기 엔드포인트가 멈춘다(→ 헬스체크 실패·재시작 반복).
해법: 동시 실행 수를 chat_executor_workers 로 제한한 전용 스레드풀에서만 채팅을 돌린다. 초과분은 DB 큐(QUEUED)에 그대로 남고,
job loop 가 빈 자리가 생길 때 점유해 넘긴다(점유는 빈 자리를 확보한 뒤에만 하므로 대기 중 lease 가 만료되지 않는다).
chat_executor_workers=0 이면 사용하지 않고 기존 방식(요청 후처리)으로 실행한다(시험·단일 스레드 환경).
"""
import threading
from concurrent.futures import ThreadPoolExecutor

from . import jobs
from .config import get_settings

KIND = "AGENT_RUN"
_lock = threading.Lock()
_pool: ThreadPoolExecutor | None = None
_sem: threading.BoundedSemaphore | None = None
_n = 0


def enabled() -> bool:
    return get_settings().chat_executor_workers > 0


def _ensure() -> None:
    global _pool, _sem, _n
    n = get_settings().chat_executor_workers
    with _lock:
        if _pool is None or n != _n:
            _pool, _sem, _n = ThreadPoolExecutor(max_workers=n, thread_name_prefix="chat-run"), threading.BoundedSemaphore(n), n


def active() -> int:
    """현재 실행 중인 채팅 업무 수."""
    return (_n - _sem._value) if _sem is not None else 0   # noqa: SLF001 — BoundedSemaphore 에 공개 조회가 없다


def _run_claimed(claimed) -> None:
    try:
        jobs.process(*claimed)
    finally:
        _sem.release()


def _run_by_id(job_id) -> None:
    try:
        jobs.claim_and_process(job_id)
    finally:
        _sem.release()


def submit_chat(job_id) -> bool:
    """요청 직후 호출. 전용 실행기를 쓰지 않으면 False(호출자가 기존 방식으로 처리). 빈 자리가 없으면 큐에 남기고 True."""
    if not enabled():
        return False
    _ensure()
    if _sem.acquire(blocking=False):
        _pool.submit(_run_by_id, job_id)
    return True


def pump() -> int:
    """job loop 가 호출: 빈 자리 수만큼 대기·회수 대상 채팅 업무를 점유해 실행기로 넘긴다. 반환: 넘긴 수."""
    if not enabled():
        return 0
    _ensure()
    started = 0
    while _sem.acquire(blocking=False):
        claimed = jobs.claim_kind(KIND)
        if not claimed:
            _sem.release()
            break
        _pool.submit(_run_claimed, claimed)
        started += 1
    return started


def shutdown() -> None:
    global _pool, _sem, _n
    with _lock:
        if _pool is not None:
            _pool.shutdown(wait=False, cancel_futures=True)
        _pool, _sem, _n = None, None, 0
