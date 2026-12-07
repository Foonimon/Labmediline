"""REC-05(AF-07, 인터뷰 15 옵션 1) 공동 수행·업무 연결.

- 공동 수행자는 work_activities.co_performer_ids(JSONB, 0018 기존 칸)에 {user_id, name, department} 스냅샷으로 저장한다
  (기록 당시 부서 기준 — 이후 부서 이동이 과거 집계를 바꾸지 않음). 옛 형식(문자열 ID 목록)도 읽는다.
- 개인 실적: 주담당자·공동 수행자 각자 1건. 팀·전사 실적: 고유 activity_id 1건(개인 합계 ≥ 팀 고유 건수 가능).
- 참여자 정정은 새 버전 + work_activity_revisions 이력(이전 참여자 보존). 가중치·목표·평가 산식은 만들지 않는다.
"""
import uuid

from sqlalchemy import or_

from .models import User, WorkActivity

LINK_TYPES = {"REPORT": "ServiceReport", "EVENT": "TeamEvent", "CONSULT": "Consultation", "TASK": "PracticalTask", "SALE": "SalesLine"}
INCIDENT_TYPES = {"SERVICE_REPORT": "ServiceReport", "FAILURE_CASE": "FailureCase", "CONSULT": "Consultation", "TASK": "PracticalTask"}
MAX_CO = 10


def co_list(a: WorkActivity) -> list[dict]:
    out = []
    for x in a.co_performer_ids or []:
        out.append(x if isinstance(x, dict) else {"user_id": str(x), "name": None, "department": None})
    return out


def co_ids(a: WorkActivity) -> list[str]:
    return [x["user_id"] for x in co_list(a)]


def resolve(db, performer: User, ids) -> tuple[list[dict] | None, str | None]:
    """공동 수행자 검증·스냅샷. 같은 조직·활성 계정, 주담당자 제외, 중복 제거(순서 유지)."""
    seen, out = set(), []
    for i in ids or []:
        sid = str(i)
        if sid in seen or sid == str(performer.user_id):
            continue
        u = db.get(User, uuid.UUID(sid))
        if not u or u.org_id != performer.org_id or not u.active:
            return None, "CO_PERFORMER_INVALID"
        seen.add(sid)
        out.append({"user_id": sid, "name": u.name, "department": u.department or None})
    if len(out) > MAX_CO:
        return None, "TOO_MANY_CO_PERFORMERS"
    return out, None


def participant_clause(user_id):
    """이 직원이 주담당자 또는 공동 수행자인 활동."""
    uid = str(user_id)
    return or_(WorkActivity.performer_user_id == user_id, WorkActivity.co_performer_ids.contains([{"user_id": uid}]),
               WorkActivity.co_performer_ids.contains([uid]))


def department_clause(dept: str):
    """기록 당시 부서 기준: 주담당자 또는 공동 수행자 중 한 명이라도 이 부서면 그 팀의 활동(팀 집계는 활동당 1건)."""
    return or_(WorkActivity.performer_department == dept, WorkActivity.co_performer_ids.contains([{"department": dept}]))


def participants(a: WorkActivity) -> list[dict]:
    """주담당자 + 공동 수행자(개인 실적 귀속 단위)."""
    return [{"user_id": str(a.performer_user_id), "department": a.performer_department, "role": "PRIMARY"}] + \
           [{"user_id": x["user_id"], "department": x.get("department"), "role": "CO"} for x in co_list(a)]


def check_target(db, org_id, kind: str, target_id, table: dict) -> bool:
    from . import models
    m = getattr(models, table[kind])
    obj = db.get(m, target_id)
    return bool(obj is not None and getattr(obj, "org_id", org_id) == org_id)
