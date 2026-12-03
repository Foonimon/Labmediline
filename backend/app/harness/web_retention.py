"""Google 검색 그라운딩 결과 보관 기한 정리 (P1-T9 A안, Gemini API 약관: 허용 목적 저장 최대 2년).

삭제 대상(작성 후 730일 경과): web_sources 행(제목·링크·발췌), 대화 메시지·실행 기록에 복사된 웹 결과 묶음
(messages.content_blocks.evidence.web / web_sources, agent_runs.retrieval.web).
검색 요청 메타(web_search_requests: 상태·건수·시각)는 사용량 감사용으로 남기되 정제 검색어는 지운다.
대화 본문(답변 텍스트)은 사용자 본인의 대화 이력이라 지우지 않는다.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

RETENTION_DAYS = 730


def purge_expired(db, now: datetime | None = None) -> dict:
    cut = (now or datetime.now(timezone.utc)) - timedelta(days=RETENTION_DAYS)
    p = {"cut": cut}
    out = {
        "web_sources": db.execute(text("DELETE FROM web_sources WHERE retrieved_at < :cut"), p).rowcount,
        "search_queries": db.execute(text("UPDATE web_search_requests SET sanitized_query = NULL WHERE created_at < :cut AND sanitized_query IS NOT NULL"), p).rowcount,
        "messages": db.execute(text("""UPDATE messages SET content_blocks = (content_blocks #- '{evidence,web}') #- '{evidence,web_sources}'
                                        WHERE created_at < :cut AND (content_blocks #> '{evidence,web}' IS NOT NULL OR content_blocks #> '{evidence,web_sources}' IS NOT NULL)"""), p).rowcount,
        "runs": db.execute(text("UPDATE agent_runs SET retrieval = retrieval - 'web' WHERE created_at < :cut AND retrieval ? 'web'"), p).rowcount,
    }
    db.commit()
    return out
