"""Owner 2026-12-22: "유저가 요청하는 자료를 만들 때 Gemini 가 이미지 출력 기능이 없다면 Hermes 가 만들어 주고 채팅창에 바로 보낼 수 있도록".

- 원본 그대로 보여 주기: show_source_pages — 등록 매뉴얼·파라미터 시트·공용 지식 카드의 원본 쪽 이미지를 채팅에 띄운다(새로 그리지 않으므로 값이 바뀔 일이 없다).
- 새로 만드는 도식·안내 그림: AI 가 mermaid·svg 코드로 쓰고 화면이 그림으로 보여 준다. Gemini 가 직접 못 만들면 ask_hermes(MATERIAL) → Hermes 답이 같은 채팅에 붙는다."""
import re
import uuid

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from ..models import AuditLog, Document, KnowledgeDocument, ServiceReport

SOURCE_RE = re.compile(r"\[출처\] DOC-(\d+)\b.*?(?: p\.(\d+))?\s*$")
DRAW_RULE = ("그림은 ```mermaid(절차·관계·비교: flowchart·sequenceDiagram·gantt·pie·xychart-beta·mindmap·timeline, 노드 글자는 A[\"글자\"] 처럼 큰따옴표) 또는 "
             "```svg(배치가 자유로운 안내 그림·구조도 — viewBox 를 넣고 외부 주소·스크립트 없이 완전한 <svg>…</svg> 하나) 코드 블록으로 쓰면 화면이 이미지로 보여 준다. "
             "수치는 조회한 값만 쓴다.")


def source_ref(summary: str) -> dict | None:
    """공용 지식 카드 끝의 '[출처] DOC-0066 파일명 p.3' → 원본 쪽."""
    m = SOURCE_RE.search(summary or "")
    return {"document_code": f"DOC-{int(m.group(1)):04d}", "page_no": int(m.group(2) or 1)} if m else None


def is_shared_source(db, doc: Document) -> bool:
    """전 직원에게 공유된 원본인가: 등록된 매뉴얼이거나 Hermes 가 공용 지식으로 정리한 자료(서버 감사 기록 기준 — 카드 글자만으로는 열리지 않는다)."""
    return bool(db.scalar(select(KnowledgeDocument.knowledge_id).where(KnowledgeDocument.org_id == doc.org_id, KnowledgeDocument.source_document_id == doc.document_id).limit(1))
                or db.scalar(select(AuditLog.target_id).where(AuditLog.org_id == doc.org_id, AuditLog.action == "hermes.doc_structured",
                                                              AuditLog.target_id == str(doc.document_id), AuditLog.detail["result"].astext.like("공용 지식%")).limit(1)))


def sheet_hits(db, org_id, query: str, limit: int = 5) -> list[tuple]:
    """공유된 엑셀 시트 이미지를 시트명(검사명)·파일명·셀 글자로 찾는다 → [(Document, page_no, 시트명)]. 시트명이 정확히 맞는 것 우선."""
    from sqlalchemy import or_
    from ..models import Page
    terms = [t for t in re.split(r"[\s,/]+", query) if t and t not in ("시트", "이미지", "파라미터", "원본", "보여줘", "그대로")][:6]
    if not terms:
        return []
    esc = lambda t: t.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")   # noqa: E731
    rows = db.execute(select(Page, Document).join(Document, Document.document_id == Page.document_id).where(
        Document.org_id == org_id, Page.text_source == "EXCEL_SHEET", or_(*[Page.ocr_text.ilike(f"%{esc(t)}%") for t in terms]))
        .order_by(Document.doc_no.desc(), Page.page_no).limit(600)).all()
    shared: dict = {}
    scored = []
    for p, d in rows:
        if d.document_id not in shared:
            shared[d.document_id] = is_shared_source(db, d)
        if not shared[d.document_id]:
            continue
        m = re.search(r"^\[엑셀 시트 \d+/\d+: (.*)\]$", p.ocr_text or "", re.M)
        name = re.sub(r" · \d+/\d+$", "", m.group(1)) if m else ""
        words = {w.lower() for w in re.split(r"[\s_()\-/.,]+", name) if w}
        body = (p.ocr_text or "").lower()
        score = sum(100 if t.lower() == name.strip().lower() else 60 if t.lower() in words else 20 if t.lower() in name.lower() else 0 for t in terms) \
            + sum(10 if t.lower() in d.filename.lower() else 1 if t.lower() in body else 0 for t in terms)
        scored.append((score, d, p.page_no, name, p.page_id))
    flat = lambda t: re.sub(r"[\s_\-]", "", t or "").lower()   # noqa: E731
    text = {p.page_id: flat(f"{d.filename} {p.ocr_text}") for p, d in rows}
    codes = [flat(t) for t in terms if re.search(r"\d", t)]   # 장비 모델·숫자 든 검사명은 반드시 맞아야 한다 — 다른 장비의 같은 검사 시트를 내주지 않는다
    scored = [x[:4] for x in scored if all(c in text[x[4]] for c in codes)]
    best = max((x[0] for x in scored), default=0)
    return [(d, n, name) for s, d, n, name in sorted(scored, key=lambda x: -x[0]) if s == best][:limit]


def sheet_catalog(db, org_id) -> list[dict]:
    """공유된 시트 이미지 목록(문서별 시트 이름) — 한글 검사명 등으로 못 찾았을 때 AI 가 맞는 시트를 고르게."""
    from ..models import Page
    docs: dict = {}
    for p, d in db.execute(select(Page, Document).join(Document, Document.document_id == Page.document_id).where(
            Document.org_id == org_id, Page.text_source == "EXCEL_SHEET").order_by(Document.doc_no.desc(), Page.page_no).limit(600)):
        if d.document_id not in docs:
            docs[d.document_id] = {"document_code": f"DOC-{d.doc_no:04d}", "title": d.filename, "sheets": []} if is_shared_source(db, d) else None
        m = re.search(r"^\[엑셀 시트 \d+/\d+: (.*)\]$", p.ocr_text or "", re.M)
        if docs[d.document_id] and m:
            docs[d.document_id]["sheets"].append({"page_no": p.page_no, "sheet": m.group(1)})
    return [x for x in docs.values() if x][:10]


def page_url(doc_id, page: int) -> str:
    return f"/api/sources/documents/{doc_id}/pages/{page}/image"


def existing_pages(doc: Document, first: int, n: int) -> list[int]:
    from ..ingest import storage
    d = storage.derived_dir(str(doc.document_id))
    return [p for p in range(first, first + n) if (d / f"view-{p}.png").exists()]


class ShowPagesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    knowledge_id: uuid.UUID | None = Field(default=None, description="search_manuals 결과의 knowledge_id")
    document_code: str | None = Field(default=None, pattern=r"^[Dd][Oo][Cc]-?[0-9]{1,8}$", description="예: DOC-0066 (search_shared_knowledge 결과의 source_page.document_code)")
    query: str | None = Field(default=None, min_length=1, max_length=120, description="엑셀 시트를 검사명·시트명(+장비명)으로 바로 찾기. 예: 'CREA' — 문서 번호를 몰라도 된다")
    page_no: int = Field(default=1, ge=1, le=5000, description="첫 쪽(엑셀은 시트 이미지 번호)")
    pages: int = Field(default=1, ge=1, le=5, description="이어서 보여 줄 쪽 수(최대 5)")


def show_source_pages(ctx, a: ShowPagesIn):
    from .tools import _locator, _out
    db, org = ctx.db, ctx.user.org_id
    doc = None
    if a.knowledge_id:
        k = db.get(KnowledgeDocument, a.knowledge_id)
        doc = db.get(Document, k.source_document_id) if k and k.org_id == org else None
    if doc is None and a.document_code:
        doc = db.scalar(select(Document).where(Document.org_id == org, Document.doc_no == int(re.sub(r"\D", "", a.document_code))))
    if a.query and doc is None and not a.document_code:
        recs = [{"document_code": f"DOC-{d.doc_no:04d}", "title": d.filename, "page_no": n, "locator": f"{name} 시트", "url": page_url(d.document_id, n)}
                for d, n, name in sheet_hits(db, org, a.query) if existing_pages(d, n, 1)]
        return _out("OK" if recs else "EMPTY", ctx, records=recs, total=len(recs),
                    **({} if recs else {"available_sheets": sheet_catalog(db, org),
                                          "message": "그 이름의 시트가 없습니다. available_sheets 에서 같은 검사(예: 글루코스=GLU)를 골라 document_code·page_no 로 다시 호출하고, 없으면 없다고 답하세요"}))
    if doc is None:
        return _out("EMPTY", ctx, message="원본 문서를 찾지 못했습니다 — search_manuals 또는 search_shared_knowledge 로 먼저 찾으세요")
    if not is_shared_source(db, doc) and not db.scalar(select(ServiceReport.report_id).where(
            ServiceReport.source_document_id == doc.document_id, ServiceReport.customer_id.in_(ctx.allowed)).limit(1)):
        return _out("DENIED", ctx, message="공유된 자료(등록 매뉴얼·공용 지식·승인 리포트)의 원본만 보여 줄 수 있습니다")
    shown = existing_pages(doc, a.page_no, a.pages)
    recs = [{"document_code": f"DOC-{doc.doc_no:04d}", "title": doc.filename, "page_no": p, "locator": _locator(doc.mime, p), "url": page_url(doc.document_id, p)} for p in shown]
    return _out("OK" if recs else "EMPTY", ctx, records=recs, total=len(recs), scope={"page_count": doc.page_count},
                **({} if recs else {"message": "그 쪽의 이미지가 없습니다(처리 중이거나 쪽 번호 범위 밖)"}))


# ------------------------------------------------------------------ Hermes 읽기 묶음(자료 만들기)
class MaterialSearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=200)
    limit: int = Field(default=6, ge=1, le=15)


def find_material_sources(db, org_id, _agent, a: MaterialSearchIn):
    """등록 매뉴얼·공용 지식 카드의 본문 + 원본 쪽 이미지(답에 그대로 붙일 markdown)."""
    from sqlalchemy import case, literal, or_
    from ..chat_knowledge import DELETED
    from ..models import KnowledgeChunk, MemoryVersion
    terms = [t for t in a.query.split() if len(t) >= 2][:6] or [a.query.strip()]
    rank = lambda col: sum((case((col.ilike(f"%{t}%"), 1), else_=0) for t in terms), start=literal(0))   # noqa: E731
    out = []

    def add(kind, title, text, doc, page):
        imgs = existing_pages(doc, page, 1) if doc is not None else []
        out.append({"kind": kind, "title": title, "text": text[:8000], "document_code": f"DOC-{doc.doc_no:04d}" if doc is not None else None, "page": page,
                    "image_markdown": f"![{(title or '원본')[:60]} {page}쪽]({page_url(doc.document_id, page)})" if imgs else None})

    for d, n, name in sheet_hits(db, org_id, a.query, a.limit):
        add("엑셀 시트 이미지", f"{name} 시트", d.filename, d, n)
    for c, k, d in db.execute(select(KnowledgeChunk, KnowledgeDocument, Document).join(KnowledgeDocument, KnowledgeDocument.knowledge_id == KnowledgeChunk.knowledge_id)
                              .join(Document, Document.document_id == KnowledgeDocument.source_document_id)
                              .where(KnowledgeDocument.org_id == org_id, or_(*[KnowledgeChunk.text.ilike(f"%{t}%") for t in terms]))
                              .order_by(rank(KnowledgeChunk.text).desc(), KnowledgeChunk.page_no).limit(a.limit)):
        add("등록 매뉴얼", k.title, c.text, d, c.page_no)
    latest = select(MemoryVersion.subject_id, func.max(MemoryVersion.version).label("v")).where(
        MemoryVersion.org_id == org_id, MemoryVersion.subject_type == "CHAT_KNOWLEDGE").group_by(MemoryVersion.subject_id).subquery()
    for m in db.scalars(select(MemoryVersion).join(latest, (latest.c.subject_id == MemoryVersion.subject_id) & (latest.c.v == MemoryVersion.version)).where(
            MemoryVersion.org_id == org_id, MemoryVersion.subject_type == "CHAT_KNOWLEDGE", ~MemoryVersion.summary.startswith(DELETED),
            or_(*[MemoryVersion.summary.ilike(f"%{t}%") for t in terms])).order_by(rank(MemoryVersion.summary).desc()).limit(a.limit)):
        ref = source_ref(m.summary)
        d = db.scalar(select(Document).where(Document.org_id == org_id, Document.doc_no == int(ref["document_code"][4:]))) if ref else None
        if d is not None and not is_shared_source(db, d):
            d = None
        add("공용 지식", m.summary.split("]")[0].lstrip("["), m.summary, d, ref["page_no"] if ref else 1)
    return {"items": out, "count": len(out), "use": "원본을 그대로 보여 줄 때는 image_markdown 을 답에 그대로 넣는다(직원 화면에 이미지로 보임). " + DRAW_RULE}
