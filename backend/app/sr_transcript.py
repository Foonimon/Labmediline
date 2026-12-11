"""서비스 리포트 전산화본(PPT) → 쪽별 검수 후보 가져오기 (SR-PIPE T4 1차, Owner 2026-12-02 지시).

- 원본 PDF 1쪽 = PPT 1장 = 검수 후보 1건. 원본 PDF 는 기존 업로드 규칙(해시 중복 차단·원본 보존)으로 등록하되
  워커 자동 추출은 하지 않는다(문서 1개=후보 1건이 되는 D-6 회피). 쪽 이미지는 직접 렌더링한다.
- PPT 는 위치 고정 템플릿 2종(의뢰일·완료일형 / 단일 날짜형). 값 상자는 남색 글자(163C66), 라벨은 검정.
  좌표로 필드를 정한다. 계약 밖 위치의 값은 '매핑 불가'로 보고하고 추측하지 않는다.
- 판독불명·추정·확인 필요([...]) 값은 원문 그대로 두고 정규화하지 않는다 → 검증에서 보완 필요로 남아 검토자가 원본과 비교해 고친다.
- 확정(승인)은 지정 검토자 또는 관리자만. 검토자에게는 실무 업무(지시)로 알린다.
의존성 없이 zip/XML 로 읽는다.
"""
import re
import subprocess
import uuid
import zipfile
from datetime import date
from decimal import Decimal
from io import BytesIO
from xml.etree import ElementTree as ET

from sqlalchemy import select
from sqlalchemy.orm import Session

from .audit import audit
from .ingest import storage
from .models import Document, ExtractedField, ImportBatch, Page, PracticalTask, RecordCandidate, User

NS = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main", "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
RELNS = "{http://schemas.openxmlformats.org/package/2006/relationships}"
EMU = 9525
VALUE, NOTE = "163C66", "666666"
WT = [(54, "INSTALLATION"), (233, "PM"), (411, "REPAIR"), (589, "TRAINING")]
WT_KO = {"INSTALLATION": "장비설치", "PM": "장비점검", "REPAIR": "수리", "TRAINING": "장비교육"}
PART_COLS = [(126, 260, "part_no"), (260, 485, "part_name"), (485, 542, "quantity"), (542, 646, "unit_price"), (646, 753, "amount")]
PART_ROWS = [677, 704, 730, 757, 784, 810]
TEMPLATE_TEXT = {"소속: 담당:", "소속:     담당:"}
EXTRACTOR = "transcript-pptx-1.0"


class TranscriptError(ValueError):
    pass


# ------------------------------------------------------------------ PPT 읽기
def _region(layout: str, x: int, y: int) -> str | None:
    if 125 <= y < 154: return "device_name" if x < 396 else ("installed_on" if x >= 534 else None)
    if 154 <= y < 184: return "manufacturer" if x < 396 else ("serial_mfg_ym" if x >= 534 else None)
    if 184 <= y < 213: return "hospital" if x < 396 else ("phone" if x >= 534 else None)
    if 213 <= y < 242: return "address"
    if 242 <= y < 380: return "symptom"
    if 380 <= y < 650: return "repair"
    if 677 <= y < 810:
        row = max(i for i, t in enumerate(PART_ROWS) if y >= t) + 1
        col = next((n for a, b, n in PART_COLS if a <= x < b), None)
        return f"p{row}.{col}" if col else None
    if 810 <= y < 837: return "parts_total" if x >= 553 else None
    if 837 <= y < 864: return "billed_total_vat" if x >= 553 else None
    if layout == "REQ_DONE":
        if 864 <= y < 896: return "requested_on" if x < 553 else "engineer_sign_req"
        if 896 <= y < 928: return "completed_on" if x < 553 else "engineer_sign"
        if 928 <= y < 960: return "customer_signer" if x < 553 else "customer_sign"
    elif layout == "SINGLE_DATE":
        if 864 <= y < 912: return "written_on" if x < 553 else "engineer_sign"
        if 912 <= y < 960: return "customer_signer_org" if x < 553 else "customer_sign"
    return None


def marker(v: str | None) -> str:
    if not v: return "blank"
    if "판독불명" in v: return "unreadable"
    if re.search(r"\[[^\]]*추정[^\]]*\]", v): return "inferred"
    if "[" in v: return "pending_review"
    return "transcribed"


def _shapes(root):
    tree = root.find("p:cSld/p:spTree", NS)
    for el in list(tree) if tree is not None else []:
        tag = el.tag.split("}")[1]
        if tag not in ("sp", "cxnSp"):
            continue
        xfrm = el.find(".//a:xfrm", NS)
        off = xfrm.find("a:off", NS) if xfrm is not None else None
        ext = xfrm.find("a:ext", NS) if xfrm is not None else None
        if off is None or ext is None:
            continue
        x, y = int(off.get("x")) // EMU, int(off.get("y")) // EMU
        w, h = int(ext.get("cx")) // EMU, int(ext.get("cy")) // EMU
        paras, colors = [], set()
        for p in el.findall(".//a:p", NS):
            paras.append("".join(t.text or "" for t in p.findall(".//a:t", NS)))
            for r in p.findall("a:r", NS):
                c = r.find("a:rPr/a:solidFill/a:srgbClr", NS)
                colors.add(c.get("val").upper() if c is not None else "none")
        name = (el.find(".//p:cNvPr", NS).get("name") if el.find(".//p:cNvPr", NS) is not None else "")
        yield {"line": tag == "cxnSp", "name": name, "x": x, "y": y, "w": w, "h": h, "text": "\n".join(paras).strip(), "colors": colors}


def _xml(data: bytes):
    """PPTX 부분 XML 파싱. DTD/엔티티 선언은 거부(XXE·엔티티 폭탄 방지, 정상 PPTX 에는 없음)."""
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise TranscriptError("허용되지 않는 XML 선언이 있습니다")
    return ET.fromstring(data)


def _slide_paths(z: zipfile.ZipFile) -> list[str]:
    pres = _xml(z.read("ppt/presentation.xml"))
    rels = {r.get("Id"): r.get("Target") for r in _xml(z.read("ppt/_rels/presentation.xml.rels")).iter(RELNS + "Relationship")}
    out = []
    for s in pres.findall("p:sldIdLst/p:sldId", NS):
        t = rels[s.get("{%s}id" % NS["r"])]
        out.append("ppt/" + t.lstrip("/").removeprefix("ppt/"))
    return out


def parse_pptx(data: bytes) -> list[dict]:
    try:
        z = zipfile.ZipFile(BytesIO(data))
        paths = _slide_paths(z)
    except TranscriptError:
        raise
    except Exception as e:
        raise TranscriptError(f"PPT 를 읽을 수 없습니다: {type(e).__name__}")
    pages = []
    for i, path in enumerate(paths, 1):
        shapes = list(_shapes(_xml(z.read(path))))
        labels = [s["text"] for s in shapes if s["text"]]
        layout = "REQ_DONE" if "의뢰일" in labels else ("SINGLE_DATE" if "날짜" in labels else "UNKNOWN")
        issuer = next((t for t in labels if t.startswith("(주)")), None)
        anchor_meta = next((t for t in labels if "원본" in t and "/" in t and "전산화" in t), None)
        marks = [(s["x"], s["y"]) for s in shapes if s["line"] and s["y"] < 110]
        work_types = [{"type": t, "mark": "CHECKED" if any(x <= mx <= x + 20 for mx, _ in marks) else "UNCHECKED"} for x, t in WT]
        fields, notes, unmapped = {}, [], []
        for s in shapes:
            if not s["text"]:
                continue
            cx, cy = s["x"] + s["w"] // 2, s["y"] + s["h"] // 2
            if VALUE in s["colors"]:
                ref = _region(layout, cx, cy)
                if ref:
                    fields.setdefault(ref, []).append((cy, s["text"]))
                else:
                    unmapped.append({"text": s["text"], "x": cx, "y": cy})
            elif NOTE in s["colors"] and cy > 960 and "파란색" not in s["text"] and s["text"] != "원본 양식 발행처":
                notes.append(s["text"])
        joined = {k: "\n".join(t for _, t in sorted(v)) for k, v in fields.items()}
        joined = {k: ("" if v.strip() in TEMPLATE_TEXT else v) for k, v in joined.items()}
        pages.append({"page": i, "layout": layout, "issuer": issuer, "anchor_meta": anchor_meta, "work_types": work_types,
                      "fields": {k: v for k, v in joined.items() if v}, "notes": notes, "unmapped": unmapped})
    return pages


# ------------------------------------------------------------------ 값 해석(확실할 때만)
DATE_RE = re.compile(r"^\s*(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일\s*$")


def clean_date(raw: str | None) -> str | None:
    """'2026년 8월 10일' 처럼 대괄호·추정 표시가 전혀 없고 실제 존재하는 날짜만 ISO 로. 미래 날짜는 해석하지 않는다."""
    if not raw or "[" in raw:
        return None
    m = DATE_RE.match(raw)
    if not m:
        return None
    try:
        d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
    return d.isoformat() if d <= date.today() else None


def clean(raw: str | None) -> str | None:
    return raw.strip() if raw and "[" not in raw and raw.strip() else None


def to_candidate_fields(pg: dict) -> dict:
    """기존 SR 후보 필드(TEXT_FIELDS)로 옮긴다. 원문은 raw 그대로, 정규화는 확실한 값만."""
    f = pg["fields"]
    date_key = "completed_on" if pg["layout"] == "REQ_DONE" else "written_on"
    date_raw = f.get(date_key)
    serial_raw = f.get("serial_mfg_ym")
    out = {
        "visit_date": (date_raw, clean_date(date_raw)),
        "hospital": (f.get("hospital"), clean(f.get("hospital"))),
        "model": (f.get("device_name"), clean(f.get("device_name"))),
        "serial": (serial_raw, None),            # 'S/N·제조년월'이 한 칸 — 분리는 검토자 확인
        "technician": (f.get("engineer_sign"), clean(f.get("engineer_sign"))),
        "symptom": (f.get("symptom"), clean(f.get("symptom"))),
        "suspected_cause": (None, None), "confirmed_cause": (None, None),
        "action": (f.get("repair"), clean(f.get("repair"))),
        "outcome": (None, None), "follow_up": (None, None),
    }
    return out


EXTRA_KEYS = ("work_types", "manufacturer", "installed_on", "phone", "address", "parts", "parts_total", "billed_total_vat",
              "requested_on", "customer_signer", "customer_sign", "transcript_note")


def extra_fields(pg: dict) -> dict:
    """기존 필드에 없는 양식 항목은 원문 그대로 추가 필드로 보존(검토 화면 표시용)."""
    f = pg["fields"]
    checked = [WT_KO[w["type"]] for w in pg["work_types"] if w["mark"] == "CHECKED"]
    parts = []
    for r in range(1, 7):
        cells = {k.split(".")[1]: v for k, v in f.items() if k.startswith(f"p{r}.")}
        if cells:
            parts.append(" / ".join(f"{c}: {v}" for c, v in cells.items()))
    extra = {"work_types": "·".join(checked) or None, "manufacturer": f.get("manufacturer"), "installed_on": f.get("installed_on"),
             "phone": f.get("phone"), "address": f.get("address"), "parts": "\n".join(parts) or None,
             "parts_total": f.get("parts_total"), "billed_total_vat": f.get("billed_total_vat"),
             "requested_on": f.get("requested_on"), "customer_signer": f.get("customer_signer") or f.get("customer_signer_org"),
             "customer_sign": f.get("customer_sign"), "transcript_note": "\n".join(pg["notes"]) or None}
    return {k: v for k, v in extra.items() if v}


# ------------------------------------------------------------------ 가져오기
def _render(doc: Document, n_pages: int) -> None:
    src = storage.original_path(doc.storage_key)
    out = storage.derived_dir(str(doc.document_id))
    out.mkdir(parents=True, exist_ok=True)
    for n in range(1, n_pages + 1):
        subprocess.run(["pdftoppm", "-r", "100", "-f", str(n), "-l", str(n), "-png", "-singlefile", str(src), str(out / f"view-{n}")],
                       check=True, capture_output=True, timeout=120)


def _pdf_pages(path) -> int:
    r = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, timeout=60, check=True)
    m = re.search(r"^Pages:\s+(\d+)", r.stdout, re.M)
    if not m:
        raise TranscriptError("PDF 쪽 수를 읽을 수 없습니다")
    return int(m.group(1))


def import_transcript(db: Session, admin: User, *, pdf_name: str, pdf: bytes, pptx: bytes, reviewer: User) -> dict:
    from . import candidates as svc
    from .api.imports import register_file

    if reviewer.org_id != admin.org_id or not reviewer.active:
        raise TranscriptError("검토자 계정이 올바르지 않습니다")
    pages = parse_pptx(pptx)
    if not pages:
        raise TranscriptError("PPT 에 슬라이드가 없습니다")
    if any(p["layout"] == "UNKNOWN" for p in pages):
        raise TranscriptError("양식 배치를 알 수 없는 슬라이드가 있습니다: " + ", ".join(str(p["page"]) for p in pages if p["layout"] == "UNKNOWN"))
    batch = ImportBatch(org_id=admin.org_id, name=f"SR 전산화본 가져오기 {pdf_name}"[:200], created_by=admin.user_id)
    db.add(batch)
    db.flush()
    reg = register_file(db, admin, batch, pdf_name, pdf, "SERVICE_REPORT")
    if reg["outcome"] == "REJECTED":
        raise TranscriptError("원본 PDF 등록 실패: " + reg.get("detail", ""))
    doc = db.get(Document, uuid.UUID(reg["document_id"]))
    svc.lock_document(db, doc.document_id)  # OCR 워커와 동시 실행 직렬화(S3)
    if reg["outcome"] == "DUPLICATE":
        # 같은 원본의 전산화본 후보가 남아 있으면 재가져오기 차단. OCR 후보만 있으면 같은 쪽 계보의 새 처리 버전으로 연결(S3).
        live = db.scalar(select(RecordCandidate.candidate_id).where(RecordCandidate.document_id == doc.document_id,
                                                                  RecordCandidate.extractor_version == EXTRACTOR,
                                                                  RecordCandidate.status.not_in(("REJECTED", "SUPERSEDED"))).limit(1))
        if live:
            raise TranscriptError("이미 가져온 원본입니다(같은 파일의 검수 후보가 남아 있음)")
    n = _pdf_pages(storage.original_path(doc.storage_key))
    if n != len(pages):
        raise TranscriptError(f"원본 PDF {n}쪽과 PPT {len(pages)}장이 다릅니다")
    doc.page_count = n
    if reg["outcome"] != "DUPLICATE" or doc.status not in ("QUEUED", "PROCESSING"):   # 워커 자동 추출 안 함(기존 원본이 OCR 처리 중이면 그대로 둠)
        doc.status, doc.locked_by, doc.lease_until = "NEEDS_REVIEW", None, None
    db.flush()
    _render(doc, n)
    existing_pages = {p.page_no: p for p in db.scalars(select(Page).where(Page.document_id == doc.document_id))}
    created = []
    for pg in pages:
        cand_fields = to_candidate_fields(pg)
        text = "\n".join(v for v, _ in cand_fields.values() if v) + "\n" + "\n".join(extra_fields(pg).values())
        p = existing_pages.get(pg["page"]) or Page(document_id=doc.document_id, page_no=pg["page"])
        if not (p.status == "DONE" and p.text_source not in (None, "TRANSCRIPT")):   # OCR 원문이 있는 쪽은 덮어쓰지 않음(S3)
            p.status, p.text_source, p.ocr_text, p.ocr_engine, p.engine_version = "DONE", "TRANSCRIPT", text, "transcript-pptx", EXTRACTOR
        db.add(p)
        ident_fields = {k: {"normalized": nv, "raw": rv} for k, (rv, nv) in cand_fields.items()}
        ident, customer_id, device_id = svc.identify(db, admin.org_id, ident_fields)
        ident["transcript"] = {"reviewer_user_id": str(reviewer.user_id), "batch_id": str(batch.batch_id), "slide": pg["page"],
                               "layout": pg["layout"], "issuer": pg["issuer"], "work_types": pg["work_types"],
                               "unmapped": pg["unmapped"], "markers": {k: marker(v) for k, v in pg["fields"].items()},
                               "page_text": text}   # 전산화본 처리 버전의 근거 텍스트(쪽 OCR 원문과 분리 보존)
        ident["source_page"] = pg["page"]
        lineage, last_version, parent = svc._document_lineage(db, doc, pg["page"])   # 같은 원본·같은 쪽 = 같은 계보(S3)
        if lineage is None:
            lineage, last_version, parent = uuid.uuid4(), 0, None
        else:
            svc.supersede_pending(db, lineage, "전산화본 처리 버전 추가")
        cand = RecordCandidate(org_id=admin.org_id, lineage_id=lineage, version=last_version + 1,
                               parent_candidate_id=parent.candidate_id if parent else None, source_type="DOCUMENT", document_id=doc.document_id,
                               customer_id=customer_id, device_id=device_id, identification=ident, status="VALIDATING",
                               schema_version=svc.SCHEMA_VERSION, extractor_version=EXTRACTOR, created_by=admin.user_id)
        db.add(cand)
        db.flush()
        for name, (raw, norm) in cand_fields.items():
            db.add(ExtractedField(candidate_id=cand.candidate_id, field_name=name, raw_value=raw, normalized_value=norm,
                                  page_no=pg["page"] if raw else None, source_text=raw, confidence=None))
        for name, raw in extra_fields(pg).items():
            db.add(ExtractedField(candidate_id=cand.candidate_id, field_name=name, raw_value=raw, normalized_value=None,
                                  page_no=pg["page"], source_text=raw))
        db.flush()
        svc.validate(db, cand, actor_id=admin.user_id)
        created.append(cand)
    task = PracticalTask(org_id=admin.org_id, created_by=admin.user_id, assignee_id=reviewer.user_id, department=reviewer.department or "",
                         title=f"서비스리포트 전산화본 {len(created)}건 원본 대조 검수·승인", kind="SERVICE", status="OPEN", priority="HIGH",
                         description=(f"원본 PDF '{pdf_name}' {n}쪽을 쪽마다 검수 후보로 올렸습니다. 판독불명·추정 칸은 비워 두었으니 "
                                      "원본 이미지와 비교해 고친 뒤 승인해 주세요. 에이전트 화면 'SR 검수 대기' 또는 /review 에서 확인."),
                         result="", follow_up="", revision=1, request_key=f"sr-transcript:{doc.document_id}:{batch.batch_id}")  # 재가져오기(새 처리 버전)마다 검수 업무 1건
    db.add(task)
    db.flush()
    from .harness.practical import record_revision
    record_revision(db, task, admin)
    audit(db, org_id=admin.org_id, actor_id=admin.user_id, action="sr_transcript.import", target_type="document", target_id=doc.document_id,
          detail={"pages": n, "candidates": len(created), "reviewer": str(reviewer.user_id), "batch_id": str(batch.batch_id),
                  "unmapped": sum(len(p["unmapped"]) for p in pages)})
    status_counts: dict = {}
    for c in created:
        status_counts[c.status] = status_counts.get(c.status, 0) + 1
    return {"document_id": str(doc.document_id), "pages": n, "candidates": [str(c.candidate_id) for c in created], "status_counts": status_counts,
            "reviewer": reviewer.name, "task_id": str(task.task_id), "unmapped": sum(len(p["unmapped"]) for p in pages)}


def is_reviewer(cand: RecordCandidate, user: User) -> bool:
    t = (cand.identification or {}).get("transcript") or {}
    return bool(t.get("reviewer_user_id")) and t["reviewer_user_id"] == str(user.user_id)
