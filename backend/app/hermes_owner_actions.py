"""Owner 지시 실행 도구(Owner 2026-12-09: "모든 권한을 헤르메스에게 주고 스스로 하지 않고 내가 요청하는 것들 전부 처리").

- 실행 조건(매 호출 확인): ① Owner 가 Hermes 화면에서 보낸 지시가 지금 처리 중(HERMES_INSTRUCT RUNNING, 15분 이내)일 때만
  → Hermes 가 스스로(정기 점검·검수 중) 실행할 수 없다. ② 비상 중지 아님. ③ HERMES_OWNER_ACTIONS_ENABLED(기본 켜짐, 끄면 즉시 차단).
- 실행 주체는 Owner 계정: 기존 화면 버튼과 같은 서버 경로(승인 재검증·중복 차단·권한·감사)를 그대로 거친다. 임의 SQL·스키마 변경·
  영구 삭제·계정/권한/과금/배포 변경은 도구가 없다(삭제는 보존형 'Owner 승인 삭제'만).
- 모든 실행은 감사 기록 'hermes.owner_action'(지시 작업 번호·도구·대상 수·결과)을 남긴다.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from .audit import audit
from .config import get_settings
from .models import RecordCandidate, User, WorkJob


class NotAllowed(Exception):
    pass


def _owner(db, org_id) -> User:
    email = (get_settings().hermes_owner_email or "").strip().lower()
    u = db.scalar(select(User).where(User.org_id == org_id, User.email == email)) if email else None
    if not u or not u.active or u.role != "ADMIN":
        raise NotAllowed("Owner 계정(HERMES_OWNER_EMAIL) 확인 불가")
    return u


def active_instruct(db, org_id):
    since = datetime.now(timezone.utc) - timedelta(minutes=15)
    return db.scalar(select(WorkJob).where(WorkJob.org_id == org_id, WorkJob.kind == "HERMES_INSTRUCT", WorkJob.status == "RUNNING",
                                          WorkJob.started_at >= since).order_by(WorkJob.started_at.desc()).limit(1))


def gate(db, org_id):
    from . import hermes_bridge as hb
    if not get_settings().hermes_owner_actions_enabled:
        raise NotAllowed("Owner 지시 실행 도구가 꺼져 있습니다(HERMES_OWNER_ACTIONS_ENABLED)")
    if hb.killed(db, org_id):
        raise NotAllowed("비상 중지 중")
    j = active_instruct(db, org_id)
    if not j:
        raise NotAllowed("Owner 가 Hermes 화면에서 보낸 지시를 처리하는 중에만 실행할 수 있습니다(스스로 실행 불가) — propose_task 로 제안하세요")
    return j, _owner(db, org_id)


def _ids(v, cap=500):
    if not v:
        return []
    if not isinstance(v, list):
        raise ValueError("목록(list)으로 주세요")
    return [str(x) for x in v][:cap]


# ------------------------------------------------------------------ 도구
def approve_verified(db, owner, a):
    """검수 통과(VERIFIED) 후보 일괄 승인. record_types 생략 = 전 유형. 건마다 기존 승인 경로(재검증·중복 차단)."""
    from . import candidates as svc
    types = a.get("record_types")
    q = select(RecordCandidate.candidate_id).where(RecordCandidate.org_id == owner.org_id, RecordCandidate.status == "VERIFIED")
    if types:
        q = q.where(RecordCandidate.record_type.in_([str(t) for t in types]))
    ids = db.scalars(q.order_by(RecordCandidate.created_at).limit(min(int(a.get("limit") or 500), 500))).all()
    return _approve_many(db, owner, ids, svc)


def approve_candidates(db, owner, a):
    from . import candidates as svc
    import uuid
    return _approve_many(db, owner, [uuid.UUID(x) for x in _ids(a.get("candidate_ids"))], svc)


def _approve_many(db, owner, ids, svc):
    done, skipped = [], []
    for cid in ids:
        try:
            svc.approve(db, cid, user=owner)
            db.commit()
            done.append(str(cid))
        except svc.CandidateError as e:
            db.rollback()
            if e.code == "VALIDATION_BLOCKED":
                svc.record_block(db, cid, owner); db.commit()
            skipped.append({"candidate_id": str(cid), "code": e.code, "message": e.message})
    codes = {}
    for s in skipped:
        codes[s["code"]] = codes.get(s["code"], 0) + 1
    return {"approved": len(done), "skipped": len(skipped), "skipped_by_code": codes, "skipped_items": skipped[:30]}


def reject_candidates(db, owner, a):
    from . import candidates as svc
    import uuid
    reason = str(a.get("reason") or "").strip()
    if not reason:
        raise ValueError("reason(반려 사유)이 필요합니다")
    done, skipped = 0, []
    for x in _ids(a.get("candidate_ids")):
        c = db.get(RecordCandidate, uuid.UUID(x))
        if not c or c.org_id != owner.org_id:
            skipped.append({"candidate_id": x, "code": "NOT_FOUND"}); continue
        try:
            svc.reject(db, c, user=owner, reason=reason); db.commit(); done += 1
        except svc.CandidateError as e:
            db.rollback(); skipped.append({"candidate_id": x, "code": e.code})
    return {"rejected": done, "skipped": skipped[:30]}


def retry_failed_documents(db, owner, a):
    """처리 실패 문서 재시도. document_ids 또는 all=true(저장 공간 부족 실패는 include_storage_full=true 일 때만)."""
    from .api.imports import retry
    from .models import Document
    import uuid
    if a.get("all"):
        docs = db.scalars(select(Document).where(Document.org_id == owner.org_id, Document.status == "FAILED")).all()
        if not a.get("include_storage_full"):
            docs = [d for d in docs if "No space left" not in (d.last_error or "")]
        ids = [str(d.document_id) for d in docs]
    else:
        ids = _ids(a.get("document_ids"))
    done, skipped = [], []
    for x in ids:
        try:
            r = retry(x, user=owner, db=db); done.append(r["code"])
        except Exception as e:   # noqa: BLE001 — 건별 결과 보고
            db.rollback(); skipped.append({"document_id": x, "error": getattr(e, "detail", None) or type(e).__name__})
    return {"requeued": done, "skipped": skipped[:30]}


def cleanup_failed(db, owner, a):
    """처리 실패 문서·격리 작업 'Owner 승인 삭제'(보존형). all_failed=true 면 전부(keep_storage_full 기본 true). 자동 점검 중 불가(삭제는 지시 중에만)."""
    if autonomous_job(db, owner.org_id):
        return {"error": "OWNER_INSTRUCTION_ONLY", "message": "삭제는 사장님 지시 처리 중에만 합니다(Owner 2026-12-15)"}
    from .api.hermes import CleanupIn, cleanup
    from .models import Document
    dids, jids = _ids(a.get("document_ids")), _ids(a.get("job_ids"))
    if a.get("all_failed"):
        docs = db.scalars(select(Document).where(Document.org_id == owner.org_id, Document.status == "FAILED")).all()
        if a.get("keep_storage_full", True):
            docs = [d for d in docs if "No space left" not in (d.last_error or "")]
        dids = [str(d.document_id) for d in docs]
        jids = [str(j.job_id) for j in db.scalars(select(WorkJob).where(WorkJob.org_id == owner.org_id,
                                                                        WorkJob.status.in_(("FAILED", "DEAD", "QUARANTINED"))))]
    return cleanup(CleanupIn(document_ids=dids, job_ids=jids, note=str(a.get("note") or "Hermes 대화 지시")[:200]), admin=owner, db=db)


def decide_task(db, owner, a):
    from .api.hermes import DecideIn, decide
    return decide(str(a.get("task_id")), DecideIn(decision=str(a.get("decision") or ""), note=a.get("note")), admin=owner, db=db)


def comparison_document(db, owner, a):
    """비교검사 원본 단위: op=link(customer_id·external_lab·study_date) | approve | reject(note) | reread."""
    from .api import comparisons as cp
    did, op = str(a.get("document_id") or ""), str(a.get("op") or "")
    if op == "link":
        body = cp.DocLinkIn(**{k: a[k] for k in ("customer_id", "external_lab", "study_date") if k in a})
        return cp.link_document(did, body, user=owner, db=db)
    if op == "approve":
        return cp.approve_document(did, cp.ReviewIn(note=a.get("note")), admin=owner, db=db)
    if op == "reject":
        return cp.reject_document(did, cp.ReviewIn(note=a.get("note") or "Hermes 대화 지시 반려"), admin=owner, db=db)
    if op == "reread":
        return cp.reread(did, admin=owner, db=db)
    raise ValueError("op 는 link|approve|reject|reread")


def hermes_read(db, owner, a):
    """업로드 자료 Hermes 판독 대기열 등록 {document_ids? | candidate_ids? | all_pending: true, record_types?}. 결과는 후보 새 버전(원본 확인 전)."""
    from . import hermes_reader as hr
    from .models import Document
    import uuid
    if not get_settings().hermes_read_enabled:
        return {"queued": 0, "held": True, "note": "Hermes 판독은 Owner 지시로 보류 중입니다(K3: 운영 저장 공간 부족). HERMES_READ_ENABLED 를 켠 뒤 다시 요청하세요."}
    n, seen = 0, 0
    if a.get("all_pending"):
        q = select(RecordCandidate).where(RecordCandidate.org_id == owner.org_id, RecordCandidate.status.in_(hr.PENDING),
                                          RecordCandidate.document_id.is_not(None))
        if a.get("record_types"):
            q = q.where(RecordCandidate.record_type.in_([str(t) for t in a["record_types"]]))
        for c in db.scalars(q.limit(500)):
            seen += 1; n += hr.enqueue(db, c, owner.user_id)
    for x in _ids(a.get("candidate_ids")):
        c = db.get(RecordCandidate, uuid.UUID(x))
        if c and c.org_id == owner.org_id:
            seen += 1; n += hr.enqueue(db, c, owner.user_id)
    for x in _ids(a.get("document_ids")):
        d = db.get(Document, uuid.UUID(x))
        if d and d.org_id == owner.org_id:
            seen += 1; n += hr.enqueue_document(db, d, owner.user_id)
    db.commit()
    return {"queued": n, "considered": seen, "note": "판독은 순서대로 진행됩니다. 결과는 후보 새 버전(원본 확인 전)으로 들어갑니다."}


def confirm_hermes_values(db, owner, a):
    """Owner 가 원본과 대조한 뒤 Hermes 판독값 '확인' {candidate_ids | all: true} → 원본 확인 표시 후 재검증(승인 가능해짐)."""
    from . import hermes_reader as hr
    from .models import Correction
    ids = _ids(a.get("candidate_ids"))
    if a.get("all"):
        sub = select(Correction.to_candidate_id).where(Correction.reason.like("Hermes 판독%"))
        lineages = select(RecordCandidate.lineage_id).where(RecordCandidate.candidate_id.in_(sub))
        ids = [str(c) for c in db.scalars(select(RecordCandidate.candidate_id).where(
            RecordCandidate.org_id == owner.org_id, RecordCandidate.lineage_id.in_(lineages),
            RecordCandidate.status.in_(("NEEDS_INPUT", "VERIFIED", "FAILED"))).limit(500))]
    return hr.confirm(db, owner, ids)


def force_approve_sr(db, owner, a):
    """보완 필요(NEEDS_INPUT)·검증 통과 서비스리포트 후보 Owner 강제 승인(Owner 2026-12-11 결정과 같은 규칙: 거래처·방문일 필수, 치명 소견 제외).
    {candidate_ids? | document_id? | all_pending: true, reason}"""
    import uuid
    from . import candidates as svc
    ids = [uuid.UUID(x) for x in _ids(a.get("candidate_ids"))]
    q = select(RecordCandidate.candidate_id).where(RecordCandidate.org_id == owner.org_id, RecordCandidate.record_type == "SERVICE_REPORT",
                                                   RecordCandidate.status.in_(svc.FORCEABLE))
    if a.get("document_id"):
        ids += list(db.scalars(q.where(RecordCandidate.document_id == uuid.UUID(str(a["document_id"]))).order_by(RecordCandidate.created_at)))
    elif a.get("all_pending"):
        ids += list(db.scalars(q.order_by(RecordCandidate.created_at).limit(500)))
    reason = str(a.get("reason") or "Owner 지시 — Hermes 일괄 강제 승인")
    done, skipped = [], []
    for cid in dict.fromkeys(ids):
        try:
            res = svc.force_approve(db, cid, user=owner, reason=reason)
            db.commit()
            done.append({"candidate_id": str(cid), "code": res.get("code"), "device_linked": res.get("device_linked")})
        except svc.CandidateError as e:
            db.rollback()
            skipped.append({"candidate_id": str(cid), "code": e.code, "message": e.message})
    return {"approved": len(done), "skipped": skipped, "items": done}


def link_pending_sr(db, owner, a):
    from . import sr_link
    return sr_link.run(db, owner, a, allow_new=not autonomous_job(db, owner.org_id))


def _performer(db, owner, a):
    """(업무를 한 직원, 정할 수 없을 때 돌려줄 답). 추측하지 않는다."""
    import uuid
    who = str(a.get("performer") or "").strip()
    if not who:
        return None, {"error": "NEED_PERFORMER", "message": "누가 한 일인지 performer(직원 이름·이메일, 사장님 본인이면 'OWNER')를 넣으세요. 모르면 추측하지 말고 Owner 에게 물으세요"}
    from .service_requests import staff
    people = staff(db, owner.org_id)
    if who.upper() == "OWNER":
        found = [owner]
    else:
        users = [db.get(User, uuid.UUID(p["user_id"])) for p in people]
        found = [u for u in users if who.lower() in (u.email.lower(), str(u.user_id))] or [u for u in users if u.name.replace(" ", "") == who.replace(" ", "")] \
            or [u for u in users if len(who) >= 2 and who.replace(" ", "") in u.name.replace(" ", "")]
    if len(found) != 1:
        return None, {"error": "NEED_PERFORMER", "message": f"'{who}' 직원을 한 명으로 정할 수 없습니다", "staff": people}
    return found[0], None


def record_activity(db, owner, a):
    """빠진 업무 활동을 직원 이름으로 기록(초안). 직원이 확인해야 확정된다. 신규 거래처 세팅은 setup_customer."""
    import uuid
    from datetime import date

    from . import setup_activity as sa
    from .api.practice import activity_dict
    from .harness.work_tools import ACTIVITY_TYPES
    from .models import Customer, WorkActivity
    if autonomous_job(db, owner.org_id):
        return {"error": "OWNER_INSTRUCTION_ONLY", "message": "업무 활동 기록은 사장님 지시 처리 중에만 합니다"}
    kind = str(a.get("activity_type") or "")
    if kind == "SETUP":
        return {"error": "USE_SETUP_CUSTOMER", "message": "신규 거래처 세팅은 setup_customer 를 쓰세요(customer_id 로 기존 거래처도 가능)"}
    if kind not in ACTIVITY_TYPES:
        return {"error": "BAD_TYPE", "message": "activity_type: " + ", ".join(ACTIVITY_TYPES)}
    performer, need = _performer(db, owner, a)
    if need:
        return need
    try:
        info = sa.SetupInfo(**{k: a[k] for k in ("occurred_on", "start_time", "end_time", "detail", "result", "follow_up") if a.get(k)})
        day = date.fromisoformat(info.occurred_on or "")
        cid = uuid.UUID(str(a["customer_id"])) if a.get("customer_id") else None
    except ValueError:
        return {"error": "BAD_INPUT", "message": "occurred_on(필수) 은 YYYY-MM-DD, start_time·end_time 은 HH:MM, customer_id 는 거래처 ID, 글은 2000자 이하"}
    c = db.get(Customer, cid) if cid else None
    if cid and (not c or c.org_id != owner.org_id):
        return {"error": "NOT_FOUND", "message": "customer_id 거래처가 없습니다"}
    act = WorkActivity(org_id=owner.org_id, request_key=f"owner:{uuid.uuid4().hex}", performer_user_id=performer.user_id, performer_department=performer.department, occurred_on=day,
                       customer_id=cid, activity_type=kind, purpose=str(a.get("purpose") or "")[:500] or None, action=str(a.get("action") or "")[:2000] or None,
                       source_message_ids=[], detail=info.detail, result=info.result, follow_up=info.follow_up)
    try:
        sa._times(act, info)
    except sa.SetupError as e:
        return {"error": "BAD_TIME", "message": str(e)}
    same = [x for x in db.scalars(select(WorkActivity).where(WorkActivity.org_id == owner.org_id, WorkActivity.performer_user_id == performer.user_id, WorkActivity.occurred_on == day,
                                                           WorkActivity.customer_id == cid if cid else WorkActivity.customer_id.is_(None), WorkActivity.confirmation_status != "CANCELLED"))
            if x.start_at == act.start_at or x.start_at is None or act.start_at is None]
    if same and not a.get("allow_duplicate"):
        return {"error": "DUPLICATE_SUSPECT", "message": "같은 날 같은 거래처의 활동이 이미 있습니다. 별개 활동이면 allow_duplicate:true", "existing": [activity_dict(db, x) for x in same[:5]]}
    db.add(act)
    sa._revise(db, act, owner, None, "Owner 지시로 Hermes 가 기록한 초안")
    return {"activity": activity_dict(db, act), "next": f"{performer.name} 직원이 '업무 활동' 화면에서 내용을 확인하면 확정됩니다"}


def setup_customer(db, owner, a):
    """신규 거래처 등록 + '신규 거래처 세팅' 업무 활동을 한 번에(Owner 2026-12-30). 이미 등록된 거래처면 활동만 만든다."""
    import uuid

    from . import setup_activity as sa, sr_link
    from .api.practice import activity_dict
    from .models import Customer
    if autonomous_job(db, owner.org_id):
        return {"error": "OWNER_INSTRUCTION_ONLY", "message": "거래처 등록·업무 활동 기록은 사장님 지시 처리 중에만 합니다"}
    performer, need = _performer(db, owner, a)
    if need:
        return need
    try:
        info = sa.SetupInfo(**{k: a[k] for k in ("occurred_on", "start_time", "end_time", "detail", "result", "follow_up") if a.get(k)})
    except ValueError:
        return {"error": "BAD_SETUP", "message": "occurred_on 은 YYYY-MM-DD, start_time·end_time 은 HH:MM, 글은 2000자 이하"}
    registered = False
    if a.get("customer_id"):
        c = db.get(Customer, uuid.UUID(str(a["customer_id"])))
        if not c or c.org_id != owner.org_id:
            return {"error": "NOT_FOUND", "message": "customer_id 거래처가 없습니다"}
    else:
        name = " ".join(str(a.get("name") or "").split())
        if not name:
            return {"error": "NEED_NAME", "message": "새 거래처 name(과 region) 또는 등록된 거래처 customer_id 가 필요합니다"}
        near = sr_link.similar(db, owner.org_id, name)
        if near and not a.get("confirm_new"):
            return {"error": "CHOOSE_CUSTOMER", "message": "비슷한 거래처가 이미 있음 — 같은 곳이면 customer_id, 다른 곳이면 confirm_new:true 로 다시 호출", "similar": near}
        c = sr_link.register_customer(db, owner, name, a.get("region"), str(a.get("reason") or "Owner 지시 — 신규 거래처 세팅"), "Hermes 등록(신규 거래처 세팅)")
        registered = True
    before = sa.find(db, c.customer_id)
    if before and before.performer_user_id == performer.user_id and before.confirmation_status == "DRAFT":
        act, done = sa.fill(db, before, owner, info), "세팅 초안에 보충함"
    elif before:
        act, done = before, "이미 있는 세팅 활동이라 바꾸지 않음"
    else:
        act = sa.create(db, c, performer, owner, info, fact=f"거래처 {'등록' if registered else '확인'}: {c.canonical_name}" + (f" ({c.region})" if c.region else ""))
        done = "세팅 활동 초안을 만듦"
    db.flush()
    return {"customer_registered": registered, "customer_id": str(c.customer_id), "customer": c.canonical_name, "activity_result": done, "activity": activity_dict(db, act),
            "next": f"{performer.name} 직원이 '업무 활동' 화면에서 내용을 확인하면 확정됩니다"}


# Owner 2026-12-14: "헤르메스가 모든 오너의 요청사항을 전부 수행할 수 있는 도구를 허용 — 막은 건 자체적으로 하려 할 때"
# Owner 2026-12-15 D3: "헤르메스는 사실상 모든 권한을 갖고 나에게 보고만 — 웹페이지 안 모든 사항을 수정·등록·삭제" → 사이트 전체 허용.
# 남기는 안전장치(Owner 확인): Hermes 자기 제어(비상 중지·자기 지시·MCP)와 사장님 본인 로그인·비밀번호.
SITE_API_BLOCK = ("/api/auth", "/api/hermes", "/api/admin/hermes", "/api/ops")
# D3 확인(Owner 2026-12-15 "사장님 지시 중에만 열기"): 직원 계정·역할은 Owner 지시 처리 중에만(자동 점검·자료 판독 중 불가)
SITE_API_OWNER_ONLY = ("/api/admin/users", "/api/admin/practice-roles")


def autonomous_job(db, org_id) -> bool:
    """지금 실행 중인 Hermes 작업이 Owner 지시가 아닌 서버 자동 작업(30분 자동 점검·자료 판독)인가."""
    j = active_instruct(db, org_id)
    ck = (j.checkpoint or {}) if j else {}
    return bool(ck.get("auto") or ck.get("document_id"))


def site_api(db, owner, a):
    """{method: GET|POST|PUT|PATCH|DELETE, path: '/api/...', body?: {...}, query?: {...}} — Owner 가 화면에서 할 수 있는 일을 같은 API 로 실행."""
    import re as _re
    from fastapi.testclient import TestClient
    from .main import app
    from .security import COOKIE, issue_token
    method = str(a.get("method") or "GET").upper()
    path = str(a.get("path") or "")
    query = dict(a.get("query") or {})
    if "?" in path:   # Hermes 가 경로에 조회 조건을 붙여 보내는 경우(/api/...?limit=5)
        from urllib.parse import parse_qsl
        path, qs = path.split("?", 1)
        query = {**dict(parse_qsl(qs)), **query}
    if method not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
        return {"error": "BAD_METHOD"}
    # v2.4 §19-D3 보완: 인코딩(%61uth → auth)·겹 슬래시(//)·점 구간(/./, /..)으로 차단 경로를 우회하지 못하게
    # 퍼센트 인코딩은 받지 않고, 정규화한 경로를 대소문자 무시로 검사한다.
    if not _re.match(r"^/api/[A-Za-z0-9_\-/.{}]*$", path) or ".." in path or "//" in path or _re.search(r"/\.(/|$)", path):
        return {"error": "BAD_PATH", "message": "/api/ 로 시작하는 사이트 경로만(인코딩·// · /./ 없이)"}
    low = path.lower().rstrip("/")
    auto = autonomous_job(db, owner.org_id)
    if auto and any(low == b or low.startswith(b + "/") for b in SITE_API_OWNER_ONLY):
        return {"error": "OWNER_INSTRUCTION_ONLY", "message": "직원 계정·역할 변경은 사장님 지시 처리 중에만 합니다(자동 점검 중 불가, Owner 2026-12-15)"}
    if auto and method == "DELETE":
        return {"error": "OWNER_INSTRUCTION_ONLY", "message": "삭제는 사장님 지시 처리 중에만 합니다(자동 점검 중 불가, Owner 2026-12-15)"}
    if any(low == b or low.startswith(b + "/") for b in SITE_API_BLOCK):
        return {"error": "BLOCKED_PATH", "message": "Hermes 자기 제어(비상 중지·지시)·사장님 본인 로그인/비밀번호 경로는 안전장치로 막혀 있습니다(화면에서 Owner 가 직접)"}
    c = TestClient(app, base_url="http://hermes.internal")   # with 블록 없이: 앱 기동 훅(작업자·예약)을 다시 실행하지 않음
    c.cookies.set(COOKIE, issue_token(owner))
    r = c.request(method, path, json=a.get("body") if method != "GET" else None, params=query or None,
                  headers={"X-Requested-With": "labmediline", "X-Hermes-Owner-Action": "site_api",
                           "X-Hermes-Internal": __import__("app.audit", fromlist=["INTERNAL_TOKEN"]).INTERNAL_TOKEN,
                           "X-Hermes-Job": str((active_instruct(db, owner.org_id) or type("J", (), {"job_no": ""})).job_no)})
    ctype = r.headers.get("content-type", "")
    out = {"status": r.status_code}
    if "json" in ctype:
        txt = r.text
        out["json"] = r.json() if len(txt) <= 60000 else {"truncated": True, "chars": len(txt), "head": txt[:60000]}
    else:
        out["content_type"] = ctype; out["bytes"] = len(r.content)
    return out


# ------------------------------------------------------------------ 업로드 자료 자가 판단·구조화(Owner 2026-12-14, K3 해제)
# "매번 올리는 데이터가 구조화돼 있지 않고 손글씨도 있고 작업 내용·종류가 방대해서 헤르메스가 전체적으로 자가 판단 후 구조화"
# DB 구조 변경 없이 기존 경로로만 저장: 유형 지정(retype_document → 서버가 후보 생성), 비교검사(comparison_store), 공용 지식(save_knowledge).
RETYPE_OK = ("SERVICE_REPORT", "QC_CAL", "CONSULTATION", "MANUAL")


def _doc(db, owner, document_id):
    import uuid
    from .models import Document
    d = db.get(Document, uuid.UUID(str(document_id)))
    if not d or d.org_id != owner.org_id:
        raise ValueError("문서 없음")
    return d


def retype_document(db, owner, a):
    """채팅 첨부·업로드 문서의 자료 유형 지정 {document_id, data_type: SERVICE_REPORT|QC_CAL|CONSULTATION|MANUAL, reason}
    → 서버가 그 유형으로 다시 처리해 검수 후보를 만든다(이미 판독한 쪽은 재사용)."""
    from .api.attachments import _retype
    from .models import ChatSession, Message
    from fastapi import HTTPException
    dt = str(a.get("data_type") or "").upper()
    if dt not in RETYPE_OK:
        return {"error": "BAD_TYPE", "allowed": list(RETYPE_OK)}
    d = _doc(db, owner, a.get("document_id"))
    m = db.scalar(select(Message).where(Message.content_blocks["kind"].astext == "attachment",
                                        Message.content_blocks["document_id"].astext == str(d.document_id)).limit(1))
    s = db.get(ChatSession, m.session_id) if m else None
    if not s:
        return {"error": "NOT_CHAT_ATTACHMENT", "message": "채팅 첨부가 아닌 문서는 자료 통합 화면에서 유형을 지정하세요"}
    try:
        out = _retype(db, owner, s, d, dt, auto=True)
    except HTTPException as e:
        db.rollback()
        return {"error": (e.detail or {}).get("code") if isinstance(e.detail, dict) else "ERROR",
                "message": (e.detail or {}).get("message") if isinstance(e.detail, dict) else str(e.detail)}
    _mark(db, owner, d, f"유형 지정 → {dt}: {str(a.get('reason') or '')[:200]}")
    db.commit()
    return {"document": f"DOC-{d.doc_no:04d}", "data_type": dt, "status": out.get("status")}


def make_sheet_images(db, owner, a):
    """엑셀 문서의 시트마다 서식 그대로 PNG 저장 + 전 직원 AI 가 꺼내 쓰게 공유(Owner 2026-12-23) {document_id | document_code: 'DOC-0065'}
    자료 유형·후보·원본 파일은 바꾸지 않는다. 처리에 실패했던 엑셀 매뉴얼은 정상 등록 경로로 다시 처리한다."""
    import re
    from .ingest import sheet_render, storage, worker
    from .models import Document, Page
    if a.get("document_code"):
        d = db.scalar(select(Document).where(Document.org_id == owner.org_id, Document.doc_no == int(re.sub(r"\D", "", str(a["document_code"])) or 0)))
        if not d:
            raise ValueError("문서 없음")
    else:
        d = _doc(db, owner, a.get("document_id"))
    code = f"DOC-{d.doc_no:04d}"
    if d.mime not in storage.EXCEL_MIMES:
        return {"error": "NOT_EXCEL", "message": f"{code} 는 엑셀이 아닙니다(PDF·사진은 쪽 이미지가 이미 저장되어 있음)"}
    if d.data_type == "MANUAL" and d.status == "FAILED":
        d.status, d.attempts, d.last_error, d.lease_until, d.locked_by = "QUEUED", 0, None, None, None
        audit(db, org_id=owner.org_id, actor_id=owner.user_id, action="import.retry", target_type="document", target_id=d.document_id)
        _mark(db, owner, d, "공용 지식 시트 이미지(Owner 지정, 다시 처리)")   # 등록 검수에서 보류돼도 이미지는 직원이 꺼내 볼 수 있게
        db.commit()
        return {"document": code, "status": "QUEUED", "note": "매뉴얼로 다시 처리합니다. 1~2분 뒤 시트 이미지와 검색 등록이 끝납니다"}
    done = db.scalars(select(Page.engine_version).where(Page.document_id == d.document_id, Page.text_source == "EXCEL_SHEET")).all()
    if not done or any(v != sheet_render.VERSION for v in done):
        try:
            res = sheet_render.render_workbook(storage.original_path(d.storage_key), d.mime, d.filename)
        except Exception as e:  # noqa: BLE001 — 손상·암호화 통합 문서
            return {"error": "RENDER_FAILED", "message": f"{code} 시트를 읽지 못했습니다({type(e).__name__})"}
        if not res:
            return {"error": "NO_SHEETS", "message": f"{code} 에 내용이 있는 시트가 없습니다"}
        worker.store_sheet_pages(db, d, res)
    pages = list(db.scalars(select(Page).where(Page.document_id == d.document_id).order_by(Page.page_no)))
    _mark(db, owner, d, f"공용 지식 시트 이미지 {len(pages)}장")
    db.commit()
    names = [(re.search(r"^\[엑셀 시트 \d+/\d+: (.*)\]$", p.ocr_text or "", re.M) or [None, "?"])[1] for p in pages]
    return {"document": code, "document_id": str(d.document_id), "images": len(pages), "sheets": [{"page": p.page_no, "sheet": n} for p, n in zip(pages, names)],
            "note": "직원 AI 는 show_source_pages(query=검사명) 으로 이 이미지를 채팅에 바로 띄운다"}


def comparison_store(db, owner, a):
    """문서(PDF·사진·손글씨 포함)에서 Hermes 가 읽은 장비 비교검사 표 저장 → 검증 후 확정(Owner 2026-12-14 'Hermes 검증 후 바로 확정').
    {document_id, hospital | customer_id, title?, ref_label(기준 장비·기관), comp_label(비교 장비), study_date? YYYY-MM-DD,
     samples: [{results: [{analyte, ref, comp, unit?, reference?, instrument?}]}], approve: true, note?}
    ref = 기준(X, 병원 원본) → 외부값, comp = 비교 대상(Y) → 원내값. 차이·차이율은 서버가 계산(Y−X, %Bias)."""
    import uuid
    from datetime import date as _date, datetime, timezone
    from . import comparison as cmp
    from . import comparison_hermes as ch
    from .ingest.extract import parse_date
    from .models import ComparisonStudy
    d = _doc(db, owner, a.get("document_id"))
    samples = a.get("samples") or []
    if not samples:
        return {"error": "EMPTY", "message": "samples 가 비어 있습니다"}
    sheet = "HERMES-DOC"
    cmp.void_pending(db, d.document_id, sheet)
    data = {"hospital": a.get("hospital"), "title": a.get("title") or f"{a.get('ref_label') or '기준'} vs {a.get('comp_label') or '비교'}",
            "external_lab": a.get("ref_label"), "note": a.get("note"),
            "samples": [{"instrument": a.get("comp_label"),
                         "results": [{"analyte": r.get("analyte"), "external": r.get("ref"), "internal": r.get("comp"), "unit": r.get("unit"),
                                      "reference": r.get("reference"), "instrument": r.get("instrument") or a.get("comp_label"), "source_row": None}
                                     for r in (smp.get("results") or []) if isinstance(r, dict)]} for smp in samples if isinstance(smp, dict)]}
    n = ch.store(db, d, sheet, data, set(), owner.user_id)
    rows = list(db.scalars(select(ComparisonStudy).where(ComparisonStudy.document_id == d.document_id, ComparisonStudy.sheet_name == sheet,
                                                         ComparisonStudy.status == "PROPOSED")))
    cust = uuid.UUID(str(a["customer_id"])) if a.get("customer_id") else None
    if not cust and a.get("hospital") and not any(st.customer_id for st in rows):
        from .candidates import guess_customer   # 정확 일치가 없으면 부르는 이름(…_시약 등)·유사 1곳까지(서비스리포트 강제 승인과 같은 규칙)
        cust, _how = guess_customer(db, owner.org_id, str(a["hospital"]), str(a.get("comp_label") or "") or None)
    sd = parse_date(str(a.get("study_date") or "")) if a.get("study_date") else None
    for st in rows:
        if cust:
            st.customer_id = cust
        if sd and sd <= _date.today():
            st.study_date = sd
    approved = 0
    linked = all(st.customer_id for st in rows) and rows
    if a.get("approve", True) and linked:
        now = datetime.now(timezone.utc)
        for st in rows:
            st.status, st.approved_by, st.approved_at = "ACTIVE", owner.user_id, now
            st.review_note = "Hermes 원본 대조 검증 후 확정(Owner 2026-12-14 결정)"
            approved += 1
    db.flush()
    audit(db, org_id=owner.org_id, actor_id=owner.user_id, action="comparison.hermes_store", target_type="document", target_id=d.document_id,
          detail={"samples": len(rows), "results": n, "approved": approved})
    _mark(db, owner, d, f"비교검사 {len(rows)}검체·{n}결과 저장, 확정 {approved}")
    db.commit()
    return {"document": f"DOC-{d.doc_no:04d}", "samples": len(rows), "results": n, "approved": approved,
            "customer_linked": bool(linked), "next": None if linked else "병원(거래처)을 못 정했습니다 — customer_id 로 다시 저장하거나 Owner 에게 물어보세요"}


def save_knowledge(db, owner, a):
    """자료에서 읽은 학술·원리·결론을 사내 공용 지식으로 저장(Owner 2026-12-14 '사내 공용 지식으로 바로 저장').
    {document_id?, cards: [{title, content, page?}]} 최대 20 — 원문 근거 내용만. Gemini(search_shared_knowledge)·Hermes 가 찾아 쓴다."""
    from . import chat_knowledge
    d = _doc(db, owner, a["document_id"]) if a.get("document_id") else None
    saved = []
    for i, c in enumerate(list(a.get("cards") or [])[:20], 1):
        title, content = str(c.get("title") or "").strip()[:200], str(c.get("content") or "").strip()[:6000]
        if not content:
            continue
        src = f"\n[출처] DOC-{d.doc_no:04d} {d.filename}" + (f" p.{c.get('page')}" if c.get("page") else "") if d else ""
        mv = chat_knowledge.save(db, owner, f"[{title}] {content}{src}" if title else content + src,
                                 source_message_id=f"doc:{d.document_id if d else 'none'}:{i}")
        saved.append({"knowledge_id": str(mv.subject_id), "title": title})
    if d:
        _mark(db, owner, d, f"공용 지식 {len(saved)}건 저장")
    db.commit()
    return {"saved": len(saved), "items": saved}


def document_done(db, owner, a):
    """자료 판독 마무리 기록 {document_id, result} — 같은 자료를 자동 판독이 다시 잡지 않게."""
    d = _doc(db, owner, a.get("document_id"))
    _mark(db, owner, d, str(a.get("result") or "처리 완료")[:500])
    db.commit()
    return {"document": f"DOC-{d.doc_no:04d}", "done": True}


def _mark(db, owner, d, result: str):
    audit(db, org_id=owner.org_id, actor_id=owner.user_id, action="hermes.doc_structured", target_type="document", target_id=d.document_id,
          detail={"result": result})


def ask_staff(db, owner, a):
    """직원 개인 에이전트에게 질문·확인 요청 보내기(Owner 2026-12-14) {to: 직원 이름|이메일, question, context?, document_id?}
    → 그 직원이 에이전트를 열면 먼저 묻고, 답은 사내 DB 에 남는다(대화 원문은 공유되지 않음). 답은 questions_asked 로 확인."""
    from . import staff_questions as sq
    ref = f"document:{a['document_id']}" if a.get("document_id") else None
    try:
        t = sq.ask(db, owner, sq.find_staff(db, owner.org_id, str(a.get("to") or "")), str(a.get("question") or ""), str(a.get("context") or ""), ref)
    except sq.QuestionError as e:
        return {"error": "QUESTION", "message": str(e)}
    db.commit()
    return sq.as_dict(db, t)


def post_review(db, owner, a):
    """v2.4 사후 검수 판정 {candidate_id, verdict: OK|ISSUES, issues?: [{field, problem, suggestion}], note?}.
    OK → 검수 완료. ISSUES → 등록한 담당 직원 에이전트 탭에 확인 요청(직원이 고침). Hermes 는 승인·수정하지 않는다."""
    from . import post_review as pr
    try:
        out = pr.record(db, owner, a.get("candidate_id"), str(a.get("verdict") or ""), a.get("issues") or [], str(a.get("note") or ""),
                        report_revision=a.get("report_revision"), pages=a.get("pages"))
    except (pr.ReviewError, ValueError) as e:
        db.rollback()
        return {"error": "POST_REVIEW", "message": str(e)}
    db.commit()
    return out


def recommend_assignment(db, owner, a):
    """엔지니어 배정 추천(v2.4 §18.6) {event_id? | all_pending: true} — 담당자 없는 방문 일정마다 전원을 가까운 순으로 정렬해
    배정 담당 관리자 에이전트 탭으로 보낸다(Owner 에게는 보내지 않음). 일정·배정은 바꾸지 않는다."""
    from . import assignment as asg
    try:
        evs = [asg.get_event(db, owner.org_id, a["event_id"])] if a.get("event_id") else (asg.pending(db, owner.org_id) if a.get("all_pending") else [])
        if not evs:
            return {"sent": [], "message": "추천할 일정이 없습니다(event_id 또는 all_pending: true)"}
        out = [asg.deliver(db, owner, e) for e in evs]
    except (asg.AssignError, ValueError) as e:
        db.rollback()
        return {"error": "ASSIGN", "message": str(e)}
    db.commit()
    return {"sent": out}


def questions_asked(db, owner, a):
    """Hermes(Owner)가 보낸 질문과 받은 답 {open_only?}."""
    from . import staff_questions as sq
    return {"items": [sq.as_dict(db, t) for t in sq.asked(db, owner, bool(a.get("open_only")))]}


def show_to_owner(db, owner, a):
    """Owner 에게 원본 쪽 이미지를 대화 응답에 첨부해 검수 요청(Owner 2026-12-14). {items: [{candidate_id? | document_id+page, caption}]} 최대 10.
    지금 처리 중인 Owner 지시의 응답 아래에 사진으로 보인다(새 파일 생성 없음, 기존 열람 이미지)."""
    import json
    import uuid
    from sqlalchemy import text as _t
    from .ingest import storage
    from .models import Document, ExtractedField
    job = active_instruct(db, owner.org_id)
    out, bad = [], []
    for it in list(a.get("items") or [])[:10]:
        cap = str(it.get("caption") or "")[:300]
        cid, doc_id, page = it.get("candidate_id"), it.get("document_id"), it.get("page")
        try:
            if cid:
                c = db.get(RecordCandidate, uuid.UUID(str(cid)))
                if not c or c.org_id != owner.org_id:
                    raise ValueError("후보 없음")
                if not c.document_id:
                    raise ValueError("채팅 등록 후보라 원본 이미지가 없습니다")
                doc_id = str(c.document_id)
                page = page or (c.identification or {}).get("source_page") or db.scalar(
                    select(ExtractedField.page_no).where(ExtractedField.candidate_id == c.candidate_id, ExtractedField.page_no.is_not(None)).limit(1)) or 1
            d = db.get(Document, uuid.UUID(str(doc_id)))
            if not d or d.org_id != owner.org_id:
                raise ValueError("문서 없음")
            page = int(page or 1)
            if not (storage.derived_dir(str(d.document_id)) / f"view-{page}.png").exists():
                raise ValueError(f"{page}쪽 열람 이미지 없음")
            out.append({"type": "page", "document_id": str(d.document_id), "doc": f"DOC-{d.doc_no:04d}", "page": page,
                        "candidate_id": str(cid) if cid else None, "caption": cap,
                        "url": f"/api/sources/documents/{d.document_id}/pages/{page}/image"})
        except (ValueError, TypeError) as e:
            bad.append({"item": {k: it.get(k) for k in ("candidate_id", "document_id", "page")}, "reason": str(e)})
    if out:
        db.execute(_t("UPDATE work_jobs SET checkpoint = jsonb_set(coalesce(checkpoint, '{}'::jsonb), '{attachments}', "
                      "coalesce(checkpoint->'attachments', '[]'::jsonb) || cast(:p as jsonb)) WHERE job_id = :j"),
                   {"p": json.dumps(out, ensure_ascii=False), "j": job.job_id})
        db.commit()
    return {"shown": len(out), "skipped": bad, "note": "Owner 화면 응답 아래에 사진으로 표시됩니다. 무엇을 확인해 달라는지 답변에도 적으세요."}


def view_page(db, owner, a):
    """Hermes 가 원본 쪽 이미지를 직접 본다(Owner 지시 중, 읽기 전용) {candidate_id | document_id+page} — 긴 변 1600px JPEG."""
    import base64
    import io
    import uuid
    from PIL import Image
    from .ingest import storage
    from .models import Document, ExtractedField
    cid, doc_id, page = a.get("candidate_id"), a.get("document_id"), a.get("page")
    if cid:
        c = db.get(RecordCandidate, uuid.UUID(str(cid)))
        if not c or c.org_id != owner.org_id or not c.document_id:
            return {"error": "원본 이미지가 있는 후보가 아닙니다"}
        doc_id = str(c.document_id)
        page = page or (c.identification or {}).get("source_page") or db.scalar(
            select(ExtractedField.page_no).where(ExtractedField.candidate_id == c.candidate_id, ExtractedField.page_no.is_not(None)).limit(1)) or 1
    d = db.get(Document, uuid.UUID(str(doc_id))) if doc_id else None
    if not d or d.org_id != owner.org_id:
        return {"error": "문서 없음"}
    p = storage.derived_dir(str(d.document_id)) / f"view-{int(page or 1)}.png"
    if not p.exists():
        return {"error": f"{page}쪽 열람 이미지 없음"}
    im = Image.open(p).convert("RGB")
    im.thumbnail((1600, 1600))
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=80)
    return {"doc": f"DOC-{d.doc_no:04d}", "page": int(page or 1), "pages": d.page_count, "_images": [base64.b64encode(buf.getvalue()).decode()]}


def revise_candidate(db, owner, a):
    """검수 후보 값 정정(Owner 2026-12-14: 날짜 형식·병원명 등을 Hermes 가 고쳐 넣기). 기존 정정 경로(새 후보 버전·변경 전후 기록·재검증) 그대로.
    {candidate_id, fields: {visit_date: '2026-12-12', hospital: '...'}, customer_id?, device_id?, reason}"""
    import uuid
    from . import candidates as svc
    cand = db.get(RecordCandidate, uuid.UUID(str(a.get("candidate_id"))))
    if cand is None or cand.org_id != owner.org_id:
        return {"error": "NOT_FOUND"}
    fields = {str(k): {"value": None if v is None else str(v), "verified_against_original": False} for k, v in (a.get("fields") or {}).items()}
    try:
        new = svc.revise(db, cand, user=owner, field_edits=fields, row_edits=[], reason=str(a.get("reason") or "Hermes 정정(Owner 지시)"),
                         customer_id=a.get("customer_id"), device_id=a.get("device_id"), decision=None)
        db.commit()
    except svc.CandidateError as e:
        db.rollback()
        return {"error": e.code, "message": e.message}
    return {"candidate_id": str(new.candidate_id), "version": new.version, "status": new.status}


def split_report(db, owner, a):
    """한 건으로 뭉친 SR 분리 {report: 'SR-0002'|report_id, parts: [{symptom, suspected_cause, confirmed_cause, action, outcome, follow_up}, ...], reason}."""
    from . import candidates as svc
    from .hermes_tools import _report_by_ref
    r = _report_by_ref(db, owner.org_id, str(a.get("report") or a.get("report_id") or ""))
    try:
        out = svc.split_report(db, r.report_id, user=owner, parts=a.get("parts") or [], reason=str(a.get("reason") or "Hermes 판독: 직원 요청 건별 분리"))
        db.commit()
        return out
    except svc.CandidateError as e:
        db.rollback()
        return {"error": e.code, "message": e.message}


# ------------------------------------------------------------------ 지시서 PART B 학습·자율 개선(§12~§16)
def _learn(fn):
    """학습 도구 공통: LearningError → 오류 응답(롤백), 성공 시 커밋."""
    def run(db, owner, a):
        from . import hermes_learning as hl
        try:
            out = fn(db, owner, a, hl)
        except (hl.LearningError, ValueError, TypeError) as e:
            db.rollback()
            return {"error": "LEARNING", "message": str(e)}
        db.commit()
        return out
    run.__doc__ = fn.__doc__
    return run


@_learn
def classify_feedback(db, owner, a, hl):
    """{item_id, cause, remedy, corrected?, note?, register_regression?}"""
    return hl.classify(db, owner, a.get("item_id"), str(a.get("cause") or ""), str(a.get("remedy") or ""), str(a.get("corrected") or ""),
                       str(a.get("note") or ""), bool(a.get("register_regression")))


@_learn
def regression_result(db, owner, a, hl):
    """{results: [{regression_id, passed, evidence}]}"""
    return hl.record_regression_run(db, owner, a.get("results") or [])


@_learn
def proposal_update(db, owner, a, hl):
    """{task_id, stage: DISCOVERED|ANALYZED|PROPOSED|DISCUSSING|VERIFIED, proposal?, note?}"""
    return hl.set_stage(db, owner, a.get("task_id"), str(a.get("stage") or ""), str(a.get("note") or ""), a.get("proposal"), by_owner=False)


@_learn
def skill_propose(db, owner, a, hl):
    """{name, purpose, steps: [{step, tool, args_hint?}], reason, linked_cases?: [regression_id]}"""
    return hl.skill_propose(db, owner, str(a.get("name") or ""), str(a.get("purpose") or ""), a.get("steps") or [], str(a.get("reason") or ""),
                            a.get("linked_cases") or [])


@_learn
def skill_evaluate(db, owner, a, hl):
    """{name, version, results: [{regression_id|'baseline', passed, note}], regression_ok, notes?}"""
    return hl.skill_evaluate(db, owner, str(a.get("name") or ""), int(a.get("version") or 0), a.get("results") or [], bool(a.get("regression_ok")),
                             str(a.get("notes") or ""))


@_learn
def ops_memory_save(db, owner, a, hl):
    """{kind, subject, content, evidence?, valid_until?}"""
    return hl.ops_save(db, owner, str(a.get("kind") or ""), str(a.get("subject") or ""), str(a.get("content") or ""), a.get("evidence") or [],
                       a.get("valid_until"))


@_learn
def case_knowledge(db, owner, a, hl):
    """{report_id, statement, kind: FACT|STAFF_HYPOTHESIS|MANUFACTURER, conditions?, same_model_only?, success?, recurrence?, manufacturer_prohibition?, evidence?}"""
    return hl.case_from_report(db, owner, a.get("report_id"), str(a.get("statement") or ""), str(a.get("kind") or ""), str(a.get("conditions") or ""),
                               a.get("same_model_only", True) is not False, a.get("success"), a.get("recurrence"),
                               str(a.get("manufacturer_prohibition") or ""), a.get("evidence") or [])


@_learn
def case_knowledge_update(db, owner, a, hl):
    """{knowledge_id, statement?, kind?, outcome?: SUCCESS|FAIL, add_report_id?, retire?, reason}"""
    return hl.case_update(db, owner, a.get("knowledge_id"), a.get("statement"), str(a.get("reason") or ""), a.get("outcome"), a.get("add_report_id"),
                          a.get("kind"), bool(a.get("retire")))


ACTIONS = {
    "ask_staff": (ask_staff, "직원 개인 에이전트에게 질문·확인 요청 {to: 이름|이메일, question, context, document_id?} — 직원이 답하면 사내 DB 에 답만 남음"),
    "post_review": (post_review, "서비스리포트 사후 검수 판정 {candidate_id, report_revision(읽은 개정 그대로), verdict: OK|ISSUES, issues: [{field, problem, suggestion}], pages?, note} — 그 사이 수정됐으면 거절(다시 읽기). 문제는 등록 직원 에이전트 탭으로 확인 요청(승인·수정 아님). 재료는 post_review 묶음"),
    "recommend_assignment": (recommend_assignment, "엔지니어 배정 추천 {event_id? | all_pending: true} — 담당자 없는 방문 일정의 후보 전원을 거리·이동 시간 가까운 순으로 배정 담당 관리자 에이전트 탭에 보냄(배정은 관리자가)"),
    "questions_asked": (questions_asked, "보낸 질문과 받은 답 확인 {open_only?}"),
    "retype_document": (retype_document, "자료 유형 지정 {document_id, data_type: SERVICE_REPORT|QC_CAL|CONSULTATION|MANUAL, reason} — 서버가 그 유형 후보를 만든다"),
    "make_sheet_images": (make_sheet_images, "엑셀 문서의 시트마다 서식 그대로 PNG 저장 + 전 직원 AI 공유 {document_id | document_code} — 엑셀을 이미지로 저장하라는 지시는 이것으로 처리(PNG 업로드·개발 제안 불필요)"),
    "comparison_store": (comparison_store, "문서에서 읽은 장비 비교검사 표 저장·확정 {document_id, hospital|customer_id, ref_label, comp_label, study_date, samples:[{results:[{analyte, ref, comp, unit}]}], approve}"),
    "save_knowledge": (save_knowledge, "자료의 학술·원리·결론을 사내 공용 지식으로 저장 {document_id, cards:[{title, content, page}]} — 원문 근거만"),
    "document_done": (document_done, "자료 판독 마무리 기록 {document_id, result}"),
    "view_page": (view_page, "원본 쪽 이미지를 Hermes 가 직접 보기(읽기) {candidate_id | document_id+page}"),
    "show_to_owner": (show_to_owner, "Owner 에게 원본 쪽 이미지를 대화에 첨부해 검수 요청 {items: [{candidate_id | document_id+page, caption: '무엇을 확인해 달라는지'}]} 최대 10, 한 건씩 권장"),
    "site_api": (site_api, "Owner 가 화면에서 할 수 있는 모든 일(등록·수정·삭제)을 같은 사이트 API 로 실행 {method, path: '/api/...', body?, query?} — 먼저 GET 으로 조회해 대상·건수 확인 후 변경, 한 일은 Owner 에게 보고. 직원 계정·역할은 Owner 지시 중에만, 삭제는 지시 중에만(자동 점검 중 불가). Hermes 자기 제어·사장님 비밀번호는 제외"),
    "revise_candidate": (revise_candidate, "검수 후보 값 정정 {candidate_id, fields: {visit_date: 'YYYY-MM-DD', hospital, model, ...}, customer_id?, device_id?, reason} — 새 버전·재검증. 원문에 근거한 값만(추측 금지)"),
    "force_approve_sr": (force_approve_sr, "보완 필요 서비스리포트 Owner 강제 승인 {candidate_ids? | document_id? | all_pending: true, reason} — 거래처·방문일을 정할 수 없거나 치명 소견이면 건너뛰고 사유 보고(거래처가 없으면 link_pending_sr 사용)"),
    "link_pending_sr": (link_pending_sr, "대기 서비스리포트 일괄 처리: 원문(OCR) 병원명으로 거래처 연결 → 등록되지 않은 거래처는 새로 등록 → 승인, 이미 승인된 리포트의 빈 장비도 연결 "
                        "{all_pending: true | document_id | candidate_ids, items?: [{candidate_id, customer_id? | new_customer_name?(대리점은 '대리점명(병원명)'), confirm_new?, region?, visit_date?, model?, device_id?} "
                        "| {report: 'SR-0001', device_id}], approve?: true, register_new?: true, include_approved?, reason} — need_decision 은 원본을 보고 직접 정해 items 로 다시 호출(Owner 에게 불가라고 답하지 않음)"),
    "setup_customer": (setup_customer, "신규 거래처 등록과 '신규 거래처 세팅' 업무 활동 기록을 한 번에 {name, region?, confirm_new? | customer_id(이미 등록된 거래처면 활동만), performer(세팅한 직원 이름·이메일 | 'OWNER'), "
                       "occurred_on?: 'YYYY-MM-DD', start_time?, end_time?: 'HH:MM', detail?, result?, follow_up?, reason?} — 들은 내용만 넣고, 수행자를 모르면 묻는다"),
    "record_activity": (record_activity, "빠진 업무 활동을 직원 이름으로 기록(초안) {performer(직원 이름·이메일 | 'OWNER'), activity_type: VISIT|REMOTE|CALL|EDUCATION|SALES_CONTACT|QUOTE|DEMO|INSTALL|INTERNAL|OTHER, "
                        "occurred_on: 'YYYY-MM-DD', customer_id?, start_time?, end_time?: 'HH:MM', purpose?, detail?, action?, result?, follow_up?, allow_duplicate?, reason?} — 들은 내용만. 신규 거래처 세팅은 setup_customer"),
    "split_report": (split_report, "한 건으로 뭉친 서비스리포트 분리 {report: 'SR-0002', parts: [건별 {symptom, suspected_cause, confirmed_cause, action, outcome, follow_up}], reason} — 첫 건은 기존 리포트 개정, 나머지는 새 리포트. 대화 원문(read_report_source)에 있는 내용만"),
    "hermes_read": (hermes_read, "업로드 자료(손글씨 포함) Hermes 판독 {document_ids? | candidate_ids? | all_pending: true, record_types?}"),
    "confirm_hermes_values": (confirm_hermes_values, "Owner 가 원본 대조 후 Hermes 판독값 확인 {candidate_ids | all: true} → 승인 가능"),
    "approve_verified": (approve_verified, "검수 통과(VERIFIED) 후보 일괄 승인 {record_types?: [MANUAL, SERVICE_REPORT, QC, CAL, CONSULTATION…], limit?}"),
    "approve_candidates": (approve_candidates, "지정 후보 승인 {candidate_ids: [...]} (VERIFIED 만 통과)"),
    "reject_candidates": (reject_candidates, "지정 후보 반려 {candidate_ids, reason}"),
    "retry_failed_documents": (retry_failed_documents, "처리 실패 문서 재시도 {document_ids? | all: true, include_storage_full?: false}"),
    "cleanup_failed": (cleanup_failed, "실패 문서·격리 작업 Owner 승인 삭제(보존형) {document_ids?, job_ids? | all_failed: true, keep_storage_full?: true}"),
    "decide_task": (decide_task, "제안 작업 결정 {task_id, decision: APPROVE|REJECT|STOP}"),
    "comparison_document": (comparison_document, "비교검사 원본 {document_id, op: link|approve|reject|reread, customer_id?, note?}"),
    # 지시서 PART B(§12~§16) — 재료는 call_read_tool 'learning' 묶음
    "classify_feedback": (classify_feedback, "직원 답변 피드백 원인 분류·조치 {item_id, cause: SEARCH_FAIL|DATA_ERROR|OCR_ERROR|STALE_MEMORY|DEVICE_ID_FAIL|TOOL_GAP|MODEL_REASONING|PERMISSION|INTENT|PROMPT_SKILL, remedy: DATA_FIX|SEARCH_IMPROVE|SKILL_IMPROVE|TOOL_PROPOSAL|DEV_REQUEST|NONE, corrected?(교정된 답), note?, register_regression?(검증된 오류면 true)}"),
    "regression_result": (regression_result, "회귀 평가 사례 재확인 결과 기록 {results: [{regression_id, passed, evidence}]} — Hermes 재평가로 표시"),
    "proposal_update": (proposal_update, "개선 제안 단계·내용 갱신 {task_id, stage: DISCOVERED|ANALYZED|PROPOSED|DISCUSSING|VERIFIED, proposal?: {problem, frequency, evidence, why_not_existing, needed, reuse, io, effect, permissions, data_impact, implementation, verification, cost, owner_questions}, note?} — 승인·개발·배포 단계는 Owner"),
    "skill_propose": (skill_propose, "업무 스킬 새 버전(후보) {name, purpose, steps: [{step, tool(실제 도구 이름), args_hint?}], reason(개선 이유), linked_cases?: [회귀 사례 ID]} — 이전 버전 보존"),
    "skill_evaluate": (skill_evaluate, "스킬 후보 격리 평가 결과 {name, version, results: [{regression_id|'baseline', passed, note}], regression_ok(기존 정상 동작 유지), notes?} — 통과 시 Owner 승인 대기"),
    "ops_memory_save": (ops_memory_save, "Hermes 운영 기억 {kind: REVIEW_ERROR|DATA_QUALITY|FAILURE_CAUSE|POLICY|PROCEDURE|DECISION|OUTCOME, subject, content, evidence?: [회사 DB 근거 ID], valid_until?} — 웹 자료(URL) 저장 불가"),
    "case_knowledge": (case_knowledge, "검수 끝난 서비스리포트 → 사례 지식 {report_id, statement, kind: FACT|STAFF_HYPOTHESIS|MANUFACTURER, conditions?, same_model_only?(기본 true), success?, recurrence?, manufacturer_prohibition?, evidence?} — 직원 AI 공용 지식 검색에 나옴"),
    "case_knowledge_update": (case_knowledge_update, "사례 지식 교정·적용 결과·근거 추가·폐기 {knowledge_id, statement?, kind?, outcome?: SUCCESS|FAIL, add_report_id?, retire?, reason}"),
}


def describe():
    return {"tools": {k: d for k, (_, d) in ACTIONS.items()},
            "rule": "Owner 가 Hermes 화면에서 요청한 일만 실행. 스스로 판단한 변경은 propose_task. 실행 전 대상 건수를 조회로 확인하고, 실행 후 결과(성공·건너뜀 사유)를 그대로 보고."}


def action_key(name: str, args) -> str:
    """같은 지시(작업) 안에서 같은 도구·같은 인자를 가리키는 멱등 키."""
    import hashlib
    import json
    return hashlib.sha256((name + "|" + json.dumps(args or {}, sort_keys=True, ensure_ascii=False, default=str)).encode()).hexdigest()[:20]


def _replayed(job, key):
    """같은 지시의 다른 시도(재시도·중복 점유)가 이미 끝낸 같은 호출이면 그 결과를 돌려준다. 같은 시도 안의 반복 호출은 정상 실행."""
    rec = ((job.checkpoint or {}).get("owner_actions") or {}).get(key)
    if rec and rec.get("attempt") != job.attempts:
        return rec
    return None


def _record(db, job, key, name, out):
    """완료 결과를 지시 작업 checkpoint 에 원자적으로 병합(지시 스레드의 최종 기록과 충돌하지 않게 jsonb 병합)."""
    import json
    from sqlalchemy import text
    rec = {key: {"tool": name, "attempt": job.attempts, "result": out, "at": datetime.now(timezone.utc).isoformat()}}
    db.execute(text("UPDATE work_jobs SET checkpoint = jsonb_set(coalesce(checkpoint, '{}'::jsonb), '{owner_actions}', "
                    "coalesce(checkpoint->'owner_actions', '{}'::jsonb) || cast(:p as jsonb)) WHERE job_id = :j"),
               {"p": json.dumps(rec, ensure_ascii=False, default=str), "j": job.job_id})


def call(db, agent, name, args):
    if name == "describe":
        return describe()
    if name not in ACTIONS:
        raise ValueError(f"알 수 없는 도구: {name}")
    try:
        job, owner = gate(db, agent.org_id)
    except NotAllowed as e:   # 거부도 기록(Owner 2026-12-14 진단: Hermes 가 실행을 시도했는지 확인)
        audit(db, org_id=agent.org_id, actor_id=agent.user_id, action="hermes.owner_action", status="DENIED",
              detail={"tool": name, "error": str(e)[:200]})
        db.commit()
        raise
    key = action_key(name, args)
    prev = _replayed(job, key)
    if prev:   # 재시도·중복 점유 시 같은 일을 다시 실행하지 않는다(승인·반려·정리 이중 실행 방지)
        audit(db, org_id=owner.org_id, actor_id=owner.user_id, action="hermes.owner_action", status="REPLAYED",
              detail={"tool": name, "instruct_job": job.job_no, "first_attempt": prev.get("attempt"), "this_attempt": job.attempts})
        db.commit()
        return {**(prev.get("result") if isinstance(prev.get("result"), dict) else {"result": prev.get("result")}), "replayed": True,
                "note": "같은 지시의 이전 시도에서 이미 실행된 결과입니다(다시 실행하지 않음)"}
    fn = ACTIONS[name][0]
    from .audit import HERMES_VIA
    via_tok = HERMES_VIA.set({"via": "hermes", "hermes_job": str(job.job_no), "through": name})   # D4: 이 실행 중 감사 기록에 Hermes 표시
    try:
        out = fn(db, owner, args or {})
    except Exception as e:
        HERMES_VIA.reset(via_tok)
        db.rollback()
        audit(db, org_id=owner.org_id, actor_id=owner.user_id, action="hermes.owner_action", status="ERROR",
              detail={"tool": name, "instruct_job": job.job_no, "error": str(getattr(e, "detail", None) or e)[:300]})
        db.commit()
        raise
    HERMES_VIA.reset(via_tok)
    from fastapi.encoders import jsonable_encoder
    out = jsonable_encoder(out)
    audit(db, org_id=owner.org_id, actor_id=owner.user_id, action="hermes.owner_action",
          detail={"tool": name, "instruct_job": job.job_no, "via": "hermes", "summary": {k: (v if isinstance(v, (int, str)) else len(v) if isinstance(v, list) else None)
                                                                                         for k, v in (out.items() if isinstance(out, dict) else [])}})
    _record(db, job, key, name, {k: v for k, v in out.items() if k != "_images"} if isinstance(out, dict) else out)   # 이미지 본문은 기록하지 않음
    db.commit()
    return out
