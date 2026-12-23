"""비교검사 Hermes 판독(Owner 2026-12-08): 양식이 매번 달라 Hermes 가 시트를 직접 읽고 DB 구조(JSON)로 변환한다.

- 최종 판독 = Hermes, 승인 = 관리자. Hermes 결과는 comparison_studies(PROPOSED, reader=HERMES)로 저장되고,
  관리자가 승인해야 ACTIVE(사내 DB 반영)가 된다.
- Hermes 에 보내기 전 개인정보를 가린다: '…님'·'성명' 줄은 '[검체 구분]'으로 바꾸고, 전화·주민번호 등은 기존 가림 규칙(redact).
- Hermes 가 준 값은 원문 문자열로만 받고, 숫자 해석·차이·참고치 판정은 서버가 다시 계산한다. 없는 행 번호·빈 검사명은 버린다.
"""
import json
import re

from sqlalchemy import select

from . import comparison as cmp
from .audit import audit
from .models import ComparisonStudy, Document, SourceRow

PERSON_LINE = re.compile(r"(님\s*$|님\s*[\(\)]|성\s*명|환자\s*명|이\s*름)")
MAX_ROWS = 5000
CHUNK = 80     # 한 번에 Hermes 에 보내는 행 수(긴 시트는 검체 경계에서 나눠 여러 작업으로 판독 — 응답 잘림 방지)
HEAD = 6        # 나눈 조각마다 붙이는 시트 머리글(제목·열 이름) 참고 행 수
SCHEMA = ('{"title": "시트 제목 또는 null", "hospital": "자료를 보낸 병원(원내) 이름 — 시트·제목에 보이면, 없으면 null", '
          '"external_lab": "비교(외부·수탁) 기관 이름 또는 null", '
          '"samples": [{"instrument": "검사장비 또는 null", "results": [{"source_row": 7, "analyte": "검사명", "hl": null, "dp": null, '
          '"external": "외부 기관 결과 원문", "internal": "원내 결과 원문", "unit": "단위", "reference": "참고치 원문"}]}], '
          '"note": "판독 메모(불확실한 부분)"}')


def _lines(db, document_id, sheet) -> list[tuple[int, str, bool]]:
    """(행 번호, 가린 행 문자열, 검체 구분 줄 여부). 빈 행은 뺀다."""
    rows = db.scalars(select(SourceRow).where(SourceRow.document_id == document_id, SourceRow.sheet_name == sheet)
                      .order_by(SourceRow.row_no).limit(MAX_ROWS)).all()
    from .hermes_bridge import redact
    out = []
    for r in rows:
        cells = ["" if c in (None, "") else str(c).replace("\n", " ").strip() for c in (r.cells or [])]
        if not any(cells):
            continue
        txt = " | ".join(cells).rstrip(" |")
        person = bool(PERSON_LINE.search(txt) and sum(1 for c in cells if c) <= 2)
        if person:
            txt = "[검체 구분]"   # 환자 이름·나이 줄은 보내지 않는다(새 검체 시작 표시만)
        txt, _ = redact(txt)
        out.append((r.row_no, txt, person))
    return out


def sheet_text(db, document_id, sheet, lo=None, hi=None) -> tuple[str, set[int]]:
    """lo~hi 행(포함)만 판독 대상. 시트 중간 조각이면 머리글 몇 줄을 '참고'로 앞에 붙인다(그 행은 결과로 받지 않음)."""
    allr = _lines(db, document_id, sheet)
    body = [x for x in allr if (lo is None or x[0] >= lo) and (hi is None or x[0] <= hi)]
    head = [x for x in allr[:HEAD] if lo is not None and x[0] < lo and not x[2]]
    lines = [f"(참고 머리글) R{n}: {t}" for n, t, _ in head] + [f"R{n}: {t}" for n, t, _ in body]
    return "\n".join(lines), {n for n, _, _ in body}


def chunks(db, document_id, sheet) -> list[tuple[int, int]]:
    """CHUNK 행 단위로 나누되, 가능하면 검체 구분 줄 바로 앞에서 끊는다."""
    allr = _lines(db, document_id, sheet)
    out, i = [], 0
    while i < len(allr):
        j = min(i + CHUNK, len(allr))
        if j < len(allr):
            cut = next((k for k in range(j, i + CHUNK // 2, -1) if allr[k][2]), None)   # 뒤에서부터 검체 시작 줄 찾기
            j = cut or j
        out.append((allr[i][0], allr[j - 1][0]))
        i = j
    return out


def enqueue(db, doc: Document, sheet: str, user_id=None) -> int:
    """시트별 판독 작업(긴 시트는 조각별 여러 건). 같은 시트 작업이 대기·진행 중이면 새로 만들지 않는다.
    다시 판독하면 아직 승인 안 된 이전 판독은 여기서 VOID(보존) — 조각들이 서로 지우지 않게 저장 단계가 아니라 대기열 단계에서 정리한다."""
    from sqlalchemy import func
    from . import jobs
    from .models import WorkJob
    base = f"hermes-comparison:{doc.document_id}:{sheet}:"
    if db.scalar(select(WorkJob.job_id).where(WorkJob.idempotency_key.like(base + "%"), WorkJob.status.in_(("QUEUED", "RUNNING")))):
        return 0
    cmp.void_pending(db, doc.document_id, sheet)
    n = db.scalar(select(func.count()).select_from(WorkJob).where(WorkJob.idempotency_key.like(base + "%"))) or 0
    parts = chunks(db, doc.document_id, sheet) or [(None, None)]
    for k, (lo, hi) in enumerate(parts, 1):
        j = jobs.enqueue(db, org_id=doc.org_id, kind="HERMES_COMPARISON", ref_id=doc.document_id, key=f"{base}{n + k}", user_id=user_id,
                         max_attempts=2, timeout_seconds=600)
        if "sheet" not in (j.checkpoint or {}):
            j.checkpoint = {**(j.checkpoint or {}), "sheet": sheet, "lo": lo, "hi": hi, "part": k, "parts": len(parts)}
    return len(parts)


def parse(answer: str, key: str = "samples") -> dict | None:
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
                if isinstance(d, dict) and isinstance(d.get(key), list):
                    return d
                break
    return None


def match_customer(db, org_id, name):
    """Hermes 가 읽은 병원 이름 → 거래처(정식 이름 또는 별칭이 정확히 한 곳과 같을 때만). 모르면 None(관리자가 지정)."""
    from .models import Customer, CustomerAlias
    n = str(name or "").strip()
    if len(n) < 2:
        return None
    ids = set(db.scalars(select(Customer.customer_id).where(Customer.org_id == org_id, Customer.canonical_name == n)))
    ids |= set(db.scalars(select(CustomerAlias.customer_id).where(CustomerAlias.org_id == org_id, CustomerAlias.alias == n)))
    return ids.pop() if len(ids) == 1 else None


def _doc_customer(db, document_id):
    """같은 원본에서 관리자가 이미 지정한 병원이 있으면 이어 받는다(다시 판독해도 병원 연결 유지)."""
    return db.scalar(select(ComparisonStudy.customer_id).where(ComparisonStudy.document_id == document_id,
                                                               ComparisonStudy.customer_id.is_not(None)).order_by(ComparisonStudy.created_at.desc()).limit(1))


def store(db, doc: Document, sheet: str, data: dict, valid_rows: set[int], actor_id=None) -> int:
    from sqlalchemy import func
    n = 0
    cust = match_customer(db, doc.org_id, data.get("hospital"))
    sample_no = db.scalar(select(func.max(ComparisonStudy.sample_no)).where(   # 조각별 저장: 같은 시트의 기존 판독 뒤로 번호 이어 붙임
        ComparisonStudy.document_id == doc.document_id, ComparisonStudy.sheet_name == sheet, ComparisonStudy.status != "VOID",
        ComparisonStudy.reader == "HERMES")) or 0   # 열 매핑 판독(대체 경로)이 늦게 저장돼도 Hermes 검체 번호는 1부터
    for smp in data.get("samples") or []:
        results = [r for r in (smp.get("results") or []) if isinstance(r, dict) and str(r.get("analyte") or "").strip()
                   and (r.get("external") not in (None, "") or r.get("internal") not in (None, ""))]
        results = [r for r in results if not isinstance(r.get("source_row"), int) or r["source_row"] in valid_rows]   # 없는 행 번호는 버림
        if not results:
            continue
        sample_no += 1
        st = ComparisonStudy(org_id=doc.org_id, document_id=doc.document_id, sheet_name=sheet, sample_no=sample_no,
                             sample_label=f"검체 {sample_no}", title=(str(data.get("title") or "")[:300] or None),
                             external_lab=(str(data.get("external_lab") or "")[:100] or None),
                             instrument=(str(smp.get("instrument") or "")[:200] or None), status="PROPOSED", reader="HERMES",
                             customer_id=cust or _doc_customer(db, doc.document_id),
                             reader_note=(str(data.get("note") or "")[:2000] or None), created_by=actor_id)
        db.add(st)
        db.flush()
        for i, r in enumerate(results, 1):
            cmp.add_result(db, st, i, {**r, "instrument": r.get("instrument") or smp.get("instrument"),
                                       "source_row": r["source_row"] if isinstance(r.get("source_row"), int) else None})
            n += 1
    db.flush()
    return n


def execute(db, j) -> None:
    from . import hermes_bridge, jobs
    doc = db.get(Document, j.ref_id)
    sheet = (j.checkpoint or {}).get("sheet")
    if not doc or not sheet:
        jobs.complete_in_tx(db); db.commit(); return
    ck = j.checkpoint or {}
    text, nos = sheet_text(db, doc.document_id, sheet, ck.get("lo"), ck.get("hi"))
    part = f" (조각 {ck['part']}/{ck['parts']}, R{ck['lo']}~R{ck['hi']} — '(참고 머리글)' 줄은 열 이름 참고용이며 결과로 넣지 마세요)" if (ck.get("parts") or 1) > 1 else ""
    prompt = ("[장비 비교검사 판독 — 사내 DB 변환] 아래는 업로드된 비교검사 시트입니다(행 번호 R…, 셀은 ' | ' 로 구분, 환자 정보는 가렸습니다). "
              "양식은 매번 다릅니다. 각 검체(‘[검체 구분]’ 또는 머리글 반복으로 나뉨)의 항목별로 외부(타 기관) 결과와 원내 결과를 찾아 "
              "먼저 머리글에서 어느 열이 외부 결과·원내 결과·장비인지 정한 뒤 모든 행에 같은 열을 적용하세요. "
              "external·internal 에는 결과 값(숫자, <0.01, 음성/양성 등)만 넣고, 장비명·모델명(예: BS-240E)·검사명·단위는 절대 넣지 마세요(장비는 instrument). "
              "결과 칸이 비어 있으면 null. "
              "아래 JSON 구조로만 변환하세요. 값은 시트에 적힌 원문 그대로(계산·추정 금지), 없으면 null. 병합 셀(위 칸과 같은 장비)은 이어 쓰세요. "
              "환자 이름·나이 등 개인정보는 넣지 마세요. 마지막에 JSON 하나만 출력:\n" + SCHEMA + "\n\n시트 '" + sheet + "'" + part + ":\n" + text[:60000])
    try:
        answer, _ = hermes_bridge._call(db, doc.org_id, j.user_id, prompt, f"labmediline-comparison:{doc.org_id}", "hermes.comparison_read",
                                        doc.document_id, {"sheet": sheet, "rows": len(nos), "part": ck.get("part")}, min_timeout=420)
    except hermes_bridge.HermesUnavailable as e:
        if e.code in ("CALL_FAILED", "CIRCUIT_OPEN"):
            raise   # 일시 장애 → 작업 큐 재시도
        j.checkpoint = {**(j.checkpoint or {}), "outcome": f"HERMES_{e.code}"}
        jobs.complete_in_tx(db); db.commit(); return
    data = parse(answer)
    if data is None:
        j.checkpoint = {**(j.checkpoint or {}), "outcome": "UNPARSEABLE"}
        audit(db, org_id=doc.org_id, actor_id=j.user_id, action="comparison.hermes_read", target_type="document", target_id=doc.document_id,
              status="FAILED", detail={"sheet": sheet, "reason": "판독 결과 형식 오류"})
        jobs.complete_in_tx(db); db.commit(); return
    n = store(db, doc, sheet, data, nos, j.user_id)
    j.checkpoint = {**(j.checkpoint or {}), "outcome": "PROPOSED", "results": n}
    audit(db, org_id=doc.org_id, actor_id=j.user_id, action="comparison.hermes_read", target_type="document", target_id=doc.document_id,
          detail={"sheet": sheet, "results": n})
    jobs.complete_in_tx(db)
    db.commit()
