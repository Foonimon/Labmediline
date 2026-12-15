"""대화 맥락 최신성(지시서 §8.1·§8.2, 2026-12-16) — migration 없음.

- 메시지 근거 참조(refs): 답이 근거로 쓴 거래처 ID · 공용 지식(종류:ID → 버전) · 서비스리포트 ID · 웹 근거 여부.
- 공용 지식이 이후 수정·삭제됐으면 그 답(또는 이 세션에 전달된 공용 기억)을 확정 사실로 쓰지 않도록 모델 입력에 표지를 붙인다.
- 압축 요약(compaction)은 접은 구간의 refs 와 리포트 개정 번호를 함께 저장하고, 권한·지식·개정·웹 전달 조건이 바뀌면 무효화 후 재구성한다.
"""
from __future__ import annotations

import uuid

from sqlalchemy import and_, func, select

KNOWLEDGE_NOTE = ("[서버 표지: 이 답이 근거로 쓴 공용 지식 {n}건이 이후 수정·삭제됨 — 확정 사실로 쓰지 말고 search_shared_knowledge 로 "
                  "최신 내용을 다시 확인]")


def _collect(v, key: str, out: set) -> set:
    if isinstance(v, dict):
        for k, x in v.items():
            if k == key and isinstance(x, str):
                out.add(x)
            else:
                _collect(x, key, out)
    elif isinstance(v, list):
        for x in v:
            _collect(x, key, out)
    return out


def refs(blocks: dict | None) -> dict:
    """한 답변의 근거 참조(content_blocks.evidence.direct_tools 기준)."""
    from .direct_agent import _customer_ids
    tools = (((blocks or {}).get("evidence") or {}).get("direct_tools")) or []
    know = {}
    for t in tools:
        if t.get("tool") != "search_shared_knowledge":
            continue
        for r in ((t.get("result") or {}).get("records") or []):
            if r.get("knowledge_id") and r.get("subject_type") and r.get("version"):
                know[f"{r['subject_type']}:{r['knowledge_id']}"] = int(r["version"])
    return {"customers": sorted(_customer_ids(tools, set())), "knowledge": know, "reports": sorted(_collect(tools, "report_id", set()))}


def merge(items: list[dict]) -> dict:
    out = {"customers": set(), "knowledge": {}, "reports": set(), "web": False}
    for x in items:
        r = x.get("refs") or {}
        out["customers"] |= set(r.get("customers") or [])
        out["knowledge"].update(r.get("knowledge") or {})
        out["reports"] |= set(r.get("reports") or [])
        out["web"] = out["web"] or bool(x.get("web"))
    return {"customers": sorted(out["customers"]), "knowledge": out["knowledge"], "reports": sorted(out["reports"]), "web": out["web"]}


def latest_knowledge(db, org_id, keys) -> dict:
    """{'TYPE:id': (최신 버전, 삭제 여부)} — 없으면 빠짐."""
    from ..chat_knowledge import DELETED
    from ..models import MemoryVersion
    pairs = []
    for k in keys:
        t, _, sid = k.partition(":")
        try:
            pairs.append((t, uuid.UUID(sid)))
        except ValueError:
            continue
    if not pairs:
        return {}
    ids = {p[1] for p in pairs}
    latest = select(MemoryVersion.subject_type, MemoryVersion.subject_id, func.max(MemoryVersion.version).label("v")).where(
        MemoryVersion.org_id == org_id, MemoryVersion.subject_id.in_(ids)).group_by(MemoryVersion.subject_type, MemoryVersion.subject_id).subquery()
    rows = db.scalars(select(MemoryVersion).join(latest, and_(latest.c.subject_type == MemoryVersion.subject_type,
                                                              latest.c.subject_id == MemoryVersion.subject_id, latest.c.v == MemoryVersion.version)))
    return {f"{m.subject_type}:{m.subject_id}": (m.version, (m.summary or "").startswith(DELETED)) for m in rows}


def changed_knowledge(db, org_id, knowledge: dict) -> list[str]:
    """근거로 쓴 공용 지식 중 이후 버전이 올라갔거나 삭제·없어진 것."""
    if not knowledge:
        return []
    cur = latest_knowledge(db, org_id, knowledge.keys())
    return sorted(k for k, v in knowledge.items() if k not in cur or cur[k][0] != v or cur[k][1])


def knowledge_snapshot(db, org_id, keys) -> dict:
    """요약 시점의 공용 지식 상태 {'TYPE:id': 'v3' | 'DELETED' | 'MISSING'} — 요약은 그때의 표지까지 반영했으므로 이후 변화만 무효화 사유."""
    cur = latest_knowledge(db, org_id, keys)
    return {k: ("MISSING" if k not in cur else "DELETED" if cur[k][1] else f"v{cur[k][0]}") for k in keys}


def report_revisions(db, ids) -> dict:
    from ..models import ServiceReport
    uids = []
    for i in ids or []:
        try:
            uids.append(uuid.UUID(str(i)))
        except ValueError:
            continue
    if not uids:
        return {}
    return {str(r.report_id): r.revision for r in db.scalars(select(ServiceReport).where(ServiceReport.report_id.in_(uids)))}


def summary_stale(db, org_id, summ: dict, allowed, web_ok: bool) -> str | None:
    """압축 요약을 계속 써도 되는지. 무효 사유(재구성) 또는 None."""
    r = (summ or {}).get("refs")
    if not summ or not summ.get("text"):
        return None
    if r is None:
        return "NO_REFS"                       # 지시서 §8.1 이전 요약 — 참조가 없어 한 번 재구성
    if allowed is not None and set(r.get("customers") or []) - {str(x) for x in allowed}:
        return "SCOPE_CHANGED"
    if r.get("web") and not web_ok:
        return "WEB_NOT_ALLOWED_FOR_PROVIDER"
    snap = r.get("knowledge_state") or {}
    if snap and knowledge_snapshot(db, org_id, snap.keys()) != snap:
        return "KNOWLEDGE_CHANGED"
    revs = r.get("report_revisions") or {}
    if revs:
        cur = report_revisions(db, revs.keys())
        if any(cur.get(k) != v for k, v in revs.items()):
            return "REPORT_REVISED"
    return None


def inbox_lines(db, org_id, inbox) -> list[str]:
    """이 세션에 전달된 공용 기억을 최신 정본과 연결(§8.2): 수정됐으면 최신 버전 내용·표지, 삭제·폐기됐으면 쓰지 않음."""
    from ..models import MemoryVersion, Outbox, ServiceReport
    from ..chat_knowledge import DELETED
    out = []
    for i in inbox:
        if not i.summary:
            continue
        ev = db.get(Outbox, i.event_id)
        etype, _, sid = ((ev.dedupe_key if ev else "") or "").partition(":")
        stype = etype.removesuffix(".approved").upper()
        try:
            subj = uuid.UUID(sid)
        except ValueError:
            out.append(f"- {i.summary}")
            continue
        mv = db.scalar(select(MemoryVersion).where(MemoryVersion.org_id == org_id, MemoryVersion.subject_type == stype,
                                                   MemoryVersion.subject_id == subj).order_by(MemoryVersion.version.desc()).limit(1))
        if mv is not None and (mv.summary or "").startswith(DELETED):
            out.append(f"- [폐기된 공용 기억 — 사용하지 않음 · {stype}:{subj}]")
            continue
        note = ""
        if mv is not None and mv.version > 1:
            out.append(f"- {mv.summary} (공용 기억 v{mv.version} — 전달 이후 개정된 최신 내용)")
            continue
        if stype == "SERVICE_REPORT":
            rep = db.get(ServiceReport, subj)
            if rep is None:
                out.append(f"- [삭제된 서비스리포트의 공용 기억 — 사용하지 않음 · {subj}]")
                continue
            if rep.revision > 1:
                note = f" (리포트가 전달 이후 수정됨 — 현재 개정 {rep.revision}. 확정 사실로 쓰기 전에 get_service_report 로 최신 확인)"
        out.append(f"- {i.summary}{note}")
    return out
