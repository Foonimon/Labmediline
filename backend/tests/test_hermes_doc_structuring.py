"""Owner 2026-12-14 K3 해제: 업로드 자료(채팅 첨부)를 Hermes 가 바로 판독·구조화 — 비교검사 저장·확정, 공용 지식 저장, 유형 지정,
판독 작업 자동 접수(한 번만), 상관성 그래프 자료(회귀 y=ax+b, R²). 합성 데이터만."""
import uuid

from sqlalchemy import select

from app import comparison as cmp
from app import hermes_bridge as hb
from app.db import SessionLocal
from app.models import Agent, AuditLog, ChatSession, Customer, ComparisonStudy, Document, ImportBatch, Message, User, WorkJob
from tests.test_hermes_bridge import cfg  # noqa: F401
from tests.test_hermes_owner_actions import _call, _running_instruct


def _chat_doc(name="syn-cmp.pdf"):
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "admin@demo.local"))
        b = ImportBatch(org_id=u.org_id, name="합성 채팅 첨부", created_by=u.user_id); db.add(b); db.flush()
        d = Document(org_id=u.org_id, batch_id=b.batch_id, filename=name, storage_key="x/" + uuid.uuid4().hex, sha256=uuid.uuid4().hex * 2,
                     size_bytes=1, mime="application/pdf", status="OCR_DONE", data_type="CHAT_FILE", page_count=1)
        db.add(d); db.flush()
        s = ChatSession(org_id=u.org_id, user_id=u.user_id, agent_id=db.scalar(select(Agent.agent_id).where(Agent.user_id == u.user_id)))
        db.add(s); db.flush()
        db.add(Message(session_id=s.session_id, seq=1, role="user", content=f"📎 {name}",
                       content_blocks={"kind": "attachment", "document_id": str(d.document_id), "filename": name, "data_type": "CHAT_FILE"}))
        db.commit()
        return d.document_id


def _done(jid):
    with SessionLocal() as db:
        db.get(WorkJob, jid).status = "SUCCEEDED"; db.commit()


def test_correlation_math():
    studies = [{"customer_id": "c", "customer": "합성병원", "external_lab": "기준", "instrument": "HITACHI 7180", "sample_label": f"검체 {i}",
                "results": [{"analyte": "TP", "unit": "g/dL", "external_value": x, "internal_value": 2 * x + 1}]} for i, x in enumerate([1, 2, 3, 4], 1)]
    ch = cmp.correlation_charts(studies)
    assert len(ch) == 1 and ch[0]["fit"] == {"slope": 2.0, "intercept": 1.0, "r2": 1.0, "n": 4} and ch[0]["comp_label"] == "HITACHI 7180"


def test_comparison_store_knowledge_and_retype(cfg):
    did = _chat_doc()
    with SessionLocal() as db:
        cust = db.scalar(select(Customer).order_by(Customer.customer_code).limit(1))
    args = {"document_id": str(did), "customer_id": str(cust.customer_id), "ref_label": "합성 기준장비", "comp_label": "HITACHI 7180",
            "study_date": "2026-12-01", "samples": [{"results": [{"analyte": "TP", "ref": str(6 + i * 0.1), "comp": str(6.1 + i * 0.1), "unit": "g/dL"}]}
                                                     for i in range(5)], "approve": True}
    err, msg = _call(cfg, "comparison_store", args)
    assert err                                                                              # Owner 지시·자동 점검 중이 아니면 거부
    jid = _running_instruct()
    try:
        err, out = _call(cfg, "comparison_store", args)
        assert not err and out["samples"] == 5 and out["results"] == 5 and out["approved"] == 5, out
        with SessionLocal() as db:
            sts = db.scalars(select(ComparisonStudy).where(ComparisonStudy.document_id == did)).all()
            assert {s.status for s in sts} == {"ACTIVE"} and all(s.customer_id == cust.customer_id and s.study_date.isoformat() == "2026-12-01" for s in sts)
            st = cmp.study_dict(db, sts[0], with_results=True)
            r = st["results"][0]
            assert r["external_value"] is not None and abs(float(r["diff"]) - 0.1) < 1e-9   # Y−X 서버 계산
        err, k = _call(cfg, "save_knowledge", {"document_id": str(did), "cards": [{"title": "합성 LDL 원리", "content": "합성 1단계 소거 2단계 발색", "page": 1}]})
        assert not err and k["saved"] == 1
        from app import chat_knowledge
        with SessionLocal() as db:
            assert any("합성 LDL 원리" in m.summary and "[출처] DOC-" in m.summary for m in db.scalars(chat_knowledge._latest_q(cust.org_id)))
            assert db.scalar(select(AuditLog).where(AuditLog.action == "hermes.doc_structured", AuditLog.target_id == str(did))) is not None
        did2 = _chat_doc("syn-sr.jpg")
        err, rt = _call(cfg, "retype_document", {"document_id": str(did2), "data_type": "SERVICE_REPORT", "reason": "합성 손글씨 리포트"})
        assert not err and rt["data_type"] == "SERVICE_REPORT" and rt["status"] == "QUEUED", rt
        err, bad = _call(cfg, "retype_document", {"document_id": str(did2), "data_type": "COMPARISON"})
        assert bad.get("error") == "BAD_TYPE"
    finally:
        _done(jid)


def test_doc_triage_enqueued_once_and_picked_by_auto(cfg):
    did = _chat_doc("syn-triage.pdf")
    with SessionLocal() as db:
        for j in db.scalars(select(WorkJob).where(WorkJob.kind == hb.INSTRUCT_KIND, WorkJob.status.in_(("QUEUED", "RUNNING")))):
            j.status = "SUCCEEDED"
        db.commit()
        d = db.get(Document, did)
        assert d in hb.pending_docs(db, d.org_id, limit=500)
        assert hb.enqueue_doc_triage(db, d) == "enqueued"; db.commit()
        assert hb.enqueue_doc_triage(db, d) == "already"                      # 같은 자료는 한 번만
        j = db.scalar(select(WorkJob).where(WorkJob.checkpoint["document_id"].astext == str(did)))
        assert j.checkpoint["auto"] is True and "자료 판독" in j.checkpoint["question"] and "view_page" in j.checkpoint["prompt"]
        assert d not in hb.pending_docs(db, d.org_id, limit=500)
        j.status = "FAILED"; db.commit()                                      # 실패하면 다시 대상
        assert d in hb.pending_docs(db, d.org_id, limit=500)
        j.status = "SUCCEEDED"; db.commit()



def test_comparison_store_matches_customer_by_name_form(cfg):
    """병원 이름이 등록명과 표시만 다를 때(…_시약) 부르는 이름으로 연결해 확정."""
    from app.identify import norm_key
    from app.models import CustomerAlias
    tag = uuid.uuid4().hex[:5]
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "admin@demo.local"))
        c = Customer(org_id=u.org_id, canonical_name=f"합성{tag}우리병원_시약", region="합성시"); db.add(c); db.flush()
        db.add(CustomerAlias(org_id=u.org_id, customer_id=c.customer_id, alias=c.canonical_name, normalized=norm_key(c.canonical_name)))
        db.commit(); cid = c.customer_id
    did = _chat_doc(f"syn-{tag}.pdf")
    jid = _running_instruct()
    try:
        err, out = _call(cfg, "comparison_store", {"document_id": str(did), "hospital": f"합성{tag}우리병원", "ref_label": "기준", "comp_label": "HITACHI 7180",
                                                    "samples": [{"results": [{"analyte": "TP", "ref": "6.1", "comp": "6.2"}]}], "approve": True})
        assert not err and out["approved"] == 1 and out["customer_linked"], out
        with SessionLocal() as db:
            assert db.scalar(select(ComparisonStudy.customer_id).where(ComparisonStudy.document_id == did)) == cid
    finally:
        _done(jid)
