"""Owner 2026-12-22: 직원 AI 가 원본 시트·쪽을 이미지로 채팅에 띄우고, 직접 못 만드는 자료는 Hermes 가 만들어 같은 채팅에 붙인다. 합성 데이터."""
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.db import SessionLocal
from app.harness import material_tools as mt
from app.harness import memory_tools
from app.harness.direct_agent import NEW_TOOLS, READ_TOOLS
from app.harness.tools import REGISTRY
from app.hermes_owner_actions import save_knowledge
from app.ingest import storage
from app.models import Document, ImportBatch, User
from tests.conftest import client_for


@pytest.fixture
def shared_doc():
    """매뉴얼이 아닌 합성 문서 + 열람 이미지 2쪽."""
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "admin@demo.local"))
        sha = uuid.uuid4().hex * 2
        b = ImportBatch(org_id=u.org_id, name="합성", created_by=u.user_id)
        db.add(b)
        db.flush()
        d = Document(org_id=u.org_id, batch_id=b.batch_id, filename="합성 파라미터.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", sha256=sha,
                     storage_key=f"syn/{sha}", data_type="CHAT_FILE", status="OCR_DONE", page_count=2, size_bytes=1)
        db.add(d)
        db.commit()
        from PIL import Image
        for p in (1, 2):
            f = storage.derived_dir(str(d.document_id)) / f"view-{p}.png"
            f.parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (40, 30), "white").save(f)
        return str(d.document_id), d.doc_no


def _ctx(db, email="staff.a@demo.local"):
    from app.security import allowed_customer_ids
    u = db.scalar(select(User).where(User.email == email))
    return SimpleNamespace(db=db, user=u, allowed=allowed_customer_ids(db, u), trace_id="t", trace=[], context={}), u


def test_source_ref():
    assert mt.source_ref("[합성] 내용\n[출처] DOC-0066 합성 시트.xlsx p.12") == {"document_code": "DOC-0066", "page_no": 12}
    assert mt.source_ref("[합성] 내용\n[출처] DOC-0007 a.pdf")["page_no"] == 1
    assert mt.source_ref("출처 없음") is None


def test_show_pages_only_for_shared_sources(shared_doc, monkeypatch):
    did, no = shared_doc
    monkeypatch.setattr(get_settings(), "staff_data_integration", False)
    staff = client_for("staff.a@demo.local")
    url = mt.page_url(did, 2)
    fake = "[출처] DOC-%04d 합성.xlsx p.1" % no
    with SessionLocal() as db:
        ctx, u = _ctx(db)
        a = mt.ShowPagesIn(document_code=f"DOC-{no:04d}", page_no=1, pages=5)
        from app import chat_knowledge
        chat_knowledge.save(db, u, "합성 메모 " + fake, source_message_id="syn:" + did)   # 직원이 출처를 흉내 내도 열리지 않음
        db.commit()
        assert mt.show_source_pages(ctx, a)["status"] == "DENIED"
    assert staff.get(url).status_code == 403
    key = "합성파라" + uuid.uuid4().hex[:6]
    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.email == "admin@demo.local"))
        save_knowledge(db, owner, {"document_id": did, "cards": [{"title": key, "content": "합성 파장 340", "page": 2}]})
    with SessionLocal() as db:
        ctx, u = _ctx(db)
        found = memory_tools.search_shared_knowledge(ctx, memory_tools.SearchSharedKnowledgeIn(query=key))
        ref = found["records"][0]["source_page"]
        assert ref == {"document_code": f"DOC-{no:04d}", "page_no": 2}
        out = mt.show_source_pages(ctx, mt.ShowPagesIn(**ref, pages=3))
        assert out["status"] == "OK" and [r["url"] for r in out["records"]] == [url]          # 없는 쪽은 빠짐
        src = mt.find_material_sources(db, u.org_id, None, mt.MaterialSearchIn(query=key))
        assert src["items"][0]["image_markdown"].endswith(f"({url})")
    assert staff.get(url).status_code == 200
    assert "show_source_pages" in REGISTRY and "show_source_pages" in READ_TOOLS and "show_source_pages" in NEW_TOOLS


def test_hermes_material_reply_lands_in_staff_chat(monkeypatch):
    """ask_hermes(MATERIAL) → 작업 실행 → 같은 세션에 Hermes 자료 메시지. 지시문은 자료 제작용."""
    from app import hermes_bridge, jobs
    from app.models import ChatSession, Message
    seen = {}

    def fake_call(db, org, uid, prompt, *a, **k):
        seen["prompt"] = prompt
        return "## 합성 자료\n```mermaid\nflowchart LR\n A[\"가\"] --> B[\"나\"]\n```", {}
    monkeypatch.setattr(hermes_bridge, "_call", fake_call)
    monkeypatch.setattr(hermes_bridge, "gate", lambda *a: None)
    monkeypatch.setattr(hermes_bridge, "_cfg", lambda: (None, "", "", 60))
    monkeypatch.setattr(get_settings(), "hermes_staff_delegation_enabled", True)
    monkeypatch.setattr(jobs, "complete_in_tx", lambda db: None)
    staff = client_for("staff.a@demo.local")
    sid = staff.post("/api/sessions", json={"title": "합성"}).json()["session_id"]
    with SessionLocal() as db:
        s = db.get(ChatSession, uuid.UUID(sid))
        j = SimpleNamespace(session_id=s.session_id, user_id=s.user_id, checkpoint={"question": "합성 절차 그림", "ask_kind": "MATERIAL"})
        memory_tools.execute_delegate(db, j)
        assert "[직원 자료 제작 요청]" in seen["prompt"] and "합성 절차 그림" in seen["prompt"] and "materials" in seen["prompt"]
        m = db.scalar(select(Message).where(Message.session_id == s.session_id))
        assert m.content_blocks["kind"] == "hermes_reply" and "```mermaid" in m.content
        assert db.scalar(select(func.count()).select_from(Message).where(Message.session_id == s.session_id)) == 1
