"""Hermes 판독기(Owner 2026-12-09): 직원 업로드 자료는 양식이 매번 다르고 손글씨가 많다 → Hermes 가 쪽 이미지와 OCR 글자를 함께 보고
DB 항목(FIELD_SPECS)별 값으로 바꿔 후보에 넣는다. DB 구조 변경 없음 — 기존 후보 정정(revise) 경로로 새 버전을 만든다.

- 대상: 문서 업로드 후보 중 자동 추출이 부족한 것(NEEDS_INPUT·FAILED·VALIDATING) — 기본 자동(HERMES_AUTO_READ), Owner 요청으로도 실행.
- 판독값은 '정정값(MANUAL, 원본 확인 전)'으로 들어간다. OCR 원문에 있는 값은 그대로 근거 통과, 손글씨처럼 OCR 에 없는 값은
  SRC-01(원본 확인 필요)로 남아 Owner(또는 관리자)가 원본과 대조해 '확인'하면 승인 가능 — 판독을 사실로 바로 굳히지 않는다.
- 이미지 전송(HERMES_VISION_ENABLED)은 Owner 지시에 따른 것. 글자 부분은 전화·주민번호·이메일·키 형태를 가려서 보낸다(이미지는 가릴 수 없음).
- 결과·근거·Hermes 가 이미지를 실제로 봤는지(image_seen)는 작업 기록(checkpoint)에 남는다.
"""
import base64
import io
import json
import re
import time
import uuid

import httpx
from sqlalchemy import select

from .audit import audit
from .config import get_settings
from .models import Document, ExtractedField, Page, RecordCandidate, User

READABLE = ("SERVICE_REPORT", "CONSULTATION", "MANUAL")   # 항목형 기록 + 매뉴얼 표지(제목·모델·버전)(Owner 2026-12-21). QC·Cal 표 행 판독은 다음 단계
PENDING = ("NEEDS_INPUT", "FAILED", "VALIDATING", "DRAFT")
KIND = "HERMES_READ"
MAX_IMG = 1600


def _agent(db, org_id):
    email = (get_settings().hermes_agent_email or "").strip().lower()
    u = db.scalar(select(User).where(User.org_id == org_id, User.email == email)) if email else None
    return u if (u and u.active) else None


class Held(Exception):
    pass


def enqueue(db, cand: RecordCandidate, user_id=None) -> bool:
    """판독 대기열(후보 버전별 1건, 이미 대기·진행 중이면 생략). 보류(hermes_read_enabled=False) 중이면 Held."""
    from sqlalchemy import func
    from . import jobs
    from .models import WorkJob
    if not get_settings().hermes_read_enabled:
        raise Held("Hermes 판독 보류 중(K3) — HERMES_READ_ENABLED 를 켠 뒤 다시 요청하세요")
    if cand.record_type not in READABLE or not cand.document_id or cand.status not in PENDING:
        return False
    base = f"hermes-read:{cand.candidate_id}:"
    if db.scalar(select(WorkJob.job_id).where(WorkJob.idempotency_key.like(base + "%"), WorkJob.status.in_(("QUEUED", "RUNNING")))):
        return False
    n = db.scalar(select(func.count()).select_from(WorkJob).where(WorkJob.idempotency_key.like(base + "%"))) or 0
    jobs.enqueue(db, org_id=cand.org_id, kind=KIND, ref_id=cand.candidate_id, key=f"{base}{n + 1}", user_id=user_id,
                 max_attempts=2, timeout_seconds=600)
    return True


def enqueue_document(db, doc: Document, user_id=None) -> int:
    n = 0
    for c in db.scalars(select(RecordCandidate).where(RecordCandidate.document_id == doc.document_id, RecordCandidate.status.in_(PENDING))):
        n += enqueue(db, c, user_id)
    return n


def auto_after_extract(db, doc: Document) -> int:
    s = get_settings()
    if not (s.hermes_enabled and s.hermes_read_enabled and s.hermes_auto_read):
        return 0
    return enqueue_document(db, doc)


def _page_nos(db, cand) -> list[int]:
    from .candidates import _cand_page
    sp = _cand_page(cand)
    if sp:
        return [int(sp)]
    nos = sorted({f.page_no for f in db.scalars(select(ExtractedField).where(ExtractedField.candidate_id == cand.candidate_id)) if f.page_no})
    if nos:
        return nos[:3]
    return [p.page_no for p in db.scalars(select(Page).where(Page.document_id == cand.document_id).order_by(Page.page_no).limit(3))]


def _image_b64(document_id, page_no) -> str | None:
    from .ingest import storage
    from PIL import Image
    p = storage.derived_dir(str(document_id)) / f"view-{page_no}.png"
    if not p.exists():
        return None
    im = Image.open(p).convert("L")
    if max(im.size) > MAX_IMG:
        r = MAX_IMG / max(im.size)
        im = im.resize((int(im.width * r), int(im.height * r)))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=80)
    return base64.b64encode(buf.getvalue()).decode()


def _prompt(cand, spec, current, texts) -> str:
    fields = "\n".join(f"- {n} ({label}){' [필수]' if req else ''}: 현재 값 = {json.dumps(current.get(n), ensure_ascii=False)}" for n, label, req in spec)
    pages = "\n\n".join(f"[{no}쪽 OCR 글자(오인식 많음)]\n{t[:6000]}" for no, t in texts)
    return ("[업로드 자료 판독 — 사내 DB 항목 변환] 직원이 올린 자료입니다. 양식이 매번 다르고 손글씨가 많습니다. 첨부된 쪽 이미지를 직접 보고(이미지가 없으면 OCR 글자로) "
            f"아래 '{cand.record_type}' 항목 값을 채우세요. 규칙: ① 자료에 적힌 내용만(추측·계산 금지, 안 보이면 null) ② 날짜는 YYYY-MM-DD ③ 손글씨는 읽은 그대로, 애매하면 confidence 를 낮게 "
            "④ 증상·조치 등 여러 줄은 줄바꿈 유지 ⑤ 환자 이름 등 개인정보는 넣지 않음 ⑥ 현재 값이 맞으면 같은 값을 그대로.\n"
            f"항목:\n{fields}\n\n{pages}\n\n마지막에 JSON 하나만 출력: "
            '{"image_seen": true/false(쪽 이미지를 실제로 봤는지), "fields": {"항목명": {"value": "값 또는 null", "evidence": "어디서 읽었는지 짧게", "confidence": 0.0~1.0}}, "note": "불확실한 부분"}')


def _parse(answer: str) -> dict | None:
    for m in re.finditer(r"\{", answer or ""):
        depth = 0
        for i in range(m.start(), len(answer)):
            depth += answer[i] == "{"
            depth -= answer[i] == "}"
            if depth == 0:
                try:
                    d = json.loads(answer[m.start():i + 1])
                except ValueError:
                    break
                if isinstance(d, dict) and isinstance(d.get("fields"), dict):
                    return d
                break
    return None


def _call(db, cand, prompt: str, images: list[str]):
    from . import hermes_bridge as hb
    hb.gate(db, cand.org_id)
    _, base, key, t = hb._cfg()
    content = [{"type": "text", "text": prompt}] + [{"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b}"}} for b in images]
    body = {"model": "hermes-agent", "messages": [{"role": "user", "content": content if images else prompt}]}
    started = time.monotonic()
    try:
        r = httpx.post(base + "/v1/chat/completions", json=body, timeout=max(t, 300),
                       headers={"Authorization": f"Bearer {key}", "X-Hermes-Session-Key": f"labmediline-reader:{cand.org_id}"})
        if r.status_code in (400, 413, 415, 422) and images:   # 이미지 미지원·과대 → 글자만으로 한 번 더
            r = httpx.post(base + "/v1/chat/completions", json={"model": "hermes-agent", "messages": [{"role": "user", "content": prompt}]},
                           timeout=max(t, 300), headers={"Authorization": f"Bearer {key}", "X-Hermes-Session-Key": f"labmediline-reader:{cand.org_id}"})
            images = []
        r.raise_for_status()
        data = r.json()
        hb.BREAKER.ok()
    except Exception as e:
        hb.BREAKER.fail()
        raise hb.HermesUnavailable("CALL_FAILED", f"Hermes 호출 실패: {type(e).__name__}")
    answer = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    audit(db, org_id=cand.org_id, actor_id=None, action="hermes.read_document", target_type="candidate", target_id=cand.candidate_id,
          detail={"images_sent": len(images), "ms": int((time.monotonic() - started) * 1000), "usage": data.get("usage") or {}})
    return answer, len(images)


def execute(db, j) -> None:
    from . import candidates as svc
    from . import hermes_bridge as hb
    from . import jobs
    from .datatypes import FIELD_SPECS
    if not get_settings().hermes_read_enabled:   # 보류 중 남은 대기열은 실행하지 않고 'HELD' 로 닫는다(재개 후 다시 요청하면 새로 등록)
        j.checkpoint = {**(j.checkpoint or {}), "outcome": "HELD"}
        jobs.complete_in_tx(db); db.commit(); return
    cand = db.get(RecordCandidate, j.ref_id)
    if cand is not None and cand.status == "SUPERSEDED":   # 그 사이 정정됐으면 최신 버전 판독
        cand = db.scalar(select(RecordCandidate).where(RecordCandidate.lineage_id == cand.lineage_id).order_by(RecordCandidate.version.desc()).limit(1))
    if cand is None or cand.status not in PENDING or cand.record_type not in READABLE:
        j.checkpoint = {**(j.checkpoint or {}), "outcome": "SKIPPED_NOT_PENDING"}
        jobs.complete_in_tx(db); db.commit(); return
    agent = _agent(db, cand.org_id)
    if agent is None:
        j.checkpoint = {**(j.checkpoint or {}), "outcome": "NO_AGENT"}
        jobs.complete_in_tx(db); db.commit(); return
    spec = FIELD_SPECS.get(cand.record_type) or []
    cur = {f.field_name: f.normalized_value or f.raw_value for f in svc.fields_of(db, cand.candidate_id)}
    nos = _page_nos(db, cand)
    pages = {p.page_no: p for p in db.scalars(select(Page).where(Page.document_id == cand.document_id, Page.page_no.in_(nos)))}
    texts = [(no, hb.redact(pages[no].ocr_text or "")[0]) for no in nos if no in pages]
    imgs = [b for b in (_image_b64(cand.document_id, no) for no in nos) if b] if get_settings().hermes_vision_enabled else []
    try:
        answer, sent = _call(db, cand, _prompt(cand, spec, cur, texts), imgs)
    except hb.HermesUnavailable as e:
        if e.code in ("CALL_FAILED", "CIRCUIT_OPEN") and (j.attempts or 0) < (j.max_attempts or 1):
            raise
        j.checkpoint = {**(j.checkpoint or {}), "outcome": f"HERMES_{e.code}"}
        jobs.complete_in_tx(db); db.commit(); return
    data = _parse(answer)
    if data is None:
        j.checkpoint = {**(j.checkpoint or {}), "outcome": "UNPARSEABLE"}
        jobs.complete_in_tx(db); db.commit(); return
    names = {n for n, _, _ in spec}
    edits, conf = {}, {}
    for n, v in (data.get("fields") or {}).items():
        if n not in names or not isinstance(v, dict):
            continue
        val = v.get("value")
        val = None if val in (None, "", "null") else str(val).strip()[:4000]
        if val and val != (cur.get(n) or None):
            edits[n] = {"value": val}
            conf[n] = v.get("confidence")
    outcome = "NO_CHANGE"
    new_id = None
    if edits:
        new = svc.revise(db, cand, user=agent, field_edits=edits, row_edits=[], reason="Hermes 판독" + (" (이미지)" if sent else " (글자)"))
        new_id, outcome = str(new.candidate_id), f"REVISED:{new.status}"
        if new.record_type == "MANUAL":   # 판독으로 검수를 통과했으면 자동 등록(설정 시)
            from . import manual_autoreg
            if manual_autoreg.maybe_register(db, new, via="hermes_read"):
                outcome = "REVISED:REGISTERED"
    j.checkpoint = {**(j.checkpoint or {}), "outcome": outcome, "image_seen": bool(data.get("image_seen")) and bool(sent), "images_sent": sent,
                    "fields_changed": sorted(edits), "confidence": conf, "note": str(data.get("note") or "")[:500], "new_candidate_id": new_id}
    jobs.complete_in_tx(db)
    db.commit()


def confirm(db, owner: User, candidate_ids: list) -> dict:
    """Owner(관리자)가 원본과 대조 후 'Hermes 판독값 확인' — 그 후보의 Hermes 정정값에 원본 확인 표시를 붙인 새 버전(검증 재실행)."""
    from . import candidates as svc
    from .models import Correction
    done, skipped = [], []
    for x in candidate_ids:
        c = db.get(RecordCandidate, uuid.UUID(str(x)))
        if not c or c.org_id != owner.org_id or c.status not in ("NEEDS_INPUT", "VERIFIED", "FAILED", "VALIDATING"):
            skipped.append({"candidate_id": str(x), "reason": "확인 가능한 상태 아님"}); continue
        hermes_fields = set()
        cur = c
        while cur is not None:   # 계보를 거슬러 Hermes 가 바꾼 항목 찾기
            for corr in db.scalars(select(Correction).where(Correction.to_candidate_id == cur.candidate_id, Correction.reason.like("Hermes 판독%"))):
                if corr.target.startswith("field:"):
                    hermes_fields.add(corr.target[6:])
            cur = db.get(RecordCandidate, cur.parent_candidate_id) if cur.parent_candidate_id else None
        flds = {f.field_name: f for f in svc.fields_of(db, c.candidate_id)}
        edits = {n: {"value": flds[n].normalized_value, "verified_against_original": True} for n in hermes_fields
                 if n in flds and flds[n].origin == "MANUAL" and not flds[n].manual_verified}
        if not edits:
            skipped.append({"candidate_id": str(x), "reason": "확인할 Hermes 판독값 없음"}); continue
        new = svc.revise(db, c, user=owner, field_edits=edits, row_edits=[], reason="Owner 원본 대조 확인(Hermes 판독값)")
        db.commit()
        done.append({"candidate_id": str(new.candidate_id), "status": new.status, "fields": sorted(edits)})
    return {"confirmed": done, "skipped": skipped[:30]}
