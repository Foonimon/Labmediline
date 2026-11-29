"""H01 read-only workflow: durable selection continuation and same-model lookup.

This is a deterministic safety/DB path for an explicit same-model request, not
a replacement for the later general LLM tool loop. Task IDs survive choice turns.
"""
import re
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from ..models import Customer, Device, Message
from . import tools

SAME_RE = re.compile(r"(?:같은|동일(?:한)?)\s*(?:[가-힣A-Za-z0-9 -]{0,25}?)장비")
TARGET_RE = re.compile(r"병원|거래처|의원|곳|군데")
DISTANCE_RE = re.compile(r"가까운|가까이|거리|이동\s*시간|지도|근처|인근|최단")
CATEGORY_RE = re.compile(r"생화학|혈액학|혈액응고|면역|소변|요화학|전해질|혈액가스|당화혈색소|원심분리|형광면역")


def same_requested(text):
    return bool(SAME_RE.search(text) and TARGET_RE.search(text))


def new_task(run, msg, text):
    return {"task_id": str(run.run_id), "original_message_id": str(msg.message_id),
            "original_request": text, "status": "IN_PROGRESS"}


def resume_choice(db, sess, choice, allowed):
    """Only a currently pending, server-generated candidate may resume a task."""
    pending = (sess.context or {}).get("pending_task")
    if not choice or not choice.get("customer_id"):
        return None
    if not pending:
        return False if choice.get("task_id") else None  # legacy choice has no task_id
    if choice.get("task_id") and choice["task_id"] != pending.get("task_id"):
        return False
    candidate = str(choice["customer_id"])
    if candidate not in pending.get("customer_options", []) or candidate not in {str(i) for i in allowed}:
        return False
    try:
        msg = db.get(Message, uuid.UUID(pending["original_message_id"]))
    except (ValueError, KeyError, TypeError):
        return False
    if not msg or msg.session_id != sess.session_id or msg.role != "user":
        return False
    return {**pending, "original_request": msg.content, "status": "IN_PROGRESS",
            "selection": {"customer_id": candidate, "source": "USER_CHOICE"}}


def put_task(sess, task, pending=False):
    ctx = dict(sess.context or {})
    ctx["task"] = dict(task)
    if pending:
        ctx["pending_task"] = dict(task)
    else:
        ctx.pop("pending_task", None)
        ctx.pop("pending_alias", None)
    sess.context = ctx


def lookup(ctx, task, p, text, session_ctx):
    """Read fresh approved current devices. No draft or cached model is authoritative."""
    task = {**task, "intent": "SAME_MODEL_SEARCH", "checked_at": datetime.now(timezone.utc).isoformat()}
    cust = p.get("customer")
    limit_match = re.search(r"(\d+)\s*(?:곳|군데|개\s*병원)", text)
    limit = min(50, max(1, int(limit_match.group(1)))) if limit_match else 5
    task["limit"] = limit
    if not cust:
        return {**task, "status": "NEEDS_INPUT"}, None, "기준 거래처를 확인해 주세요."
    cid = uuid.UUID(cust["customer_id"])
    task["customer_id"] = str(cid)
    if cid not in ctx.allowed:
        return {**task, "status": "FAILED"}, None, "접근 권한 범위 밖 거래처입니다."
    rows = list(ctx.db.scalars(select(Device).where(Device.org_id == ctx.user.org_id,
                                      Device.customer_id == cid, Device.status == "ACTIVE")))
    cat_match = CATEGORY_RE.search(text)
    if cat_match:
        rows = [d for d in rows if tools.category_matches(d, cat_match.group())]
    elif (session_ctx or {}).get("device_id"):
        selected = [d for d in rows if str(d.device_id) == session_ctx["device_id"]]
        if selected:
            rows = selected
    index = tools.model_index(ctx)
    identities = {}
    for d in rows:
        ident = tools.model_identity(d.model, index, d.model_id)
        if ident is None:
            return {**task, "status": "NEEDS_INPUT"}, None, "장비 표준 모델 또는 별칭이 모호합니다. 모델을 확인해 주세요."
        canonical = index[0][ident[1]].standard_name if ident[0] == "id" else d.model
        identities.setdefault(ident, (canonical, []))[1].append(str(d.device_id))
    if len(identities) != 1:
        task["candidate_models"] = sorted({v[0] for v in identities.values()})
        return {**task, "status": "NEEDS_INPUT"}, None, ("현재 승인 장비 모델을 하나로 확정할 수 없습니다. "
                + (", ".join(task["candidate_models"]) or "해당 분류의 현재 장비가 확인되지 않습니다."))
    model, device_ids = next(iter(identities.values()))
    task.update(model=model, reference_device_ids=device_ids, category=cat_match.group() if cat_match else None)
    # Do not pretend arbitrary list ordering is distance ordering.
    geographic = bool(DISTANCE_RE.search(text))
    if geographic:
        return {**task, "status": "NEEDS_INPUT", "reason": "DISTANCE_UNAVAILABLE"}, None, "동일 모델은 확인했지만 실제 지도 거리 조회 기능은 아직 연결되지 않았습니다. 가까운 순위를 계산하지 않았습니다."
    args = {"models": [model], "exclude_customer_id": str(cid), "limit": limit}
    result = tools.execute(ctx, "search_devices_org", args)
    task["tools"] = [{"name": "search_devices_org", "args": args, "status": result["status"],
                      "source_ids": result.get("source_ids", []), "total_count": result.get("total_count")}]
    records = result.get("records") or []
    ids = [x.get("customer_id") for x in records]
    ok = (result["status"] in ("OK", "NO_MATCH") and isinstance(result.get("total_count"), int)
          and result["total_count"] >= 0
          and ((result["status"] == "OK" and result["total_count"] > 0) or
               (result["status"] == "NO_MATCH" and result["total_count"] == 0))
          and len(records) == min(limit, result["total_count"])
          and len(set(ids)) == len(ids) and str(cid) not in ids
          and set(ids) <= {str(x) for x in ctx.allowed}
          and all(x.get("devices") and all(y.get("status") == "ACTIVE" and y.get("device_id")
                  for y in x["devices"]) for x in records))
    if not ok:
        return {**task, "status": "FAILED", "reason": "SEARCH_UNVERIFIED"}, result, "동일 모델 검색 결과를 검증하지 못했습니다. 완료 처리하지 않았습니다."
    if not records:
        return {**task, "status": "NO_MATCH"}, result, f"{model}을 현재 사용하는 다른 접근 가능한 거래처가 없습니다."
    lines = [f"현재 승인 장비 {model} 기준, 동일 모델 보유 거래처 {result['total_count']}곳 중 {len(records)}곳입니다 (거리순 아님)."]
    for row in records:
        lines.append(f"· {row['customer']} ({row['region']}) — {row['device_count']}대")
    return {**task, "status": "COMPLETED", "result_customer_ids": ids}, result, "\n".join(lines)
