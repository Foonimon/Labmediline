"""F05 first-slice regression: structured QC source identity and unverified streaming."""
from app.harness import verifier, runtime
from app.providers.base import ModelResponse
from tests.test_h01_s014 import scenario,send


def evidence():
    def q(cid,dev,serial,qid,analyte,value):
        return {"status":"OK","scope":{"customer_id":cid,"device_id":dev,"model":"3100","serial_no":serial,"approved_only":True},
                "records":[{"qc_id":qid,"customer_id":cid,"device_id":dev,"model":"3100","serial_no":serial,
                "analyte":analyte,"value":value,"unit":"mg/dL","measured_at":"2026-11-25",
                "lot":"LOT-A","level":"L1","source_document_id":"doc-"+qid,"approval_status":"APPROVED","report_code":"SR-1001"}]}
    return {"qc_history":[q("hospital-A","dev-A","SN-A","qa","CRP","12.5"),q("hospital-B","dev-B","SN-B","qb","CRP","18.2")],
            "context":{"customer_name":"합성병원A"},"work_context":{"numbers":[{"value":"99.9","unit":"mg/dL"}]},
            "context_window":{"usage":{"total":9000}}}


def test_f05_swapped_measurements_are_not_verified():
    ev=evidence()
    out=verifier.verify("SN-A CRP QC 측정값은 18.2 mg/dL입니다.",ev,conversational=True)
    assert out["status"]=="WARN",out


def test_f05_history_numbers_are_not_current_fact():
    ev=evidence()
    out=verifier.verify("합성병원A QC 측정값은 99.9 mg/dL입니다.",ev,conversational=True)
    assert out["status"]=="WARN",out


def test_f05_unverified_stream_not_exposed(scenario,monkeypatch):
    _,staff,_=scenario
    sid=staff.post("/api/sessions",json={}).json()["session_id"]
    from app.harness import live
    leaked=[]
    def gen(provider,req):
        if req.on_delta:
            req.on_delta("QC 수치 99999 mg/dL")
        # inspect process-local buffer via real live API
        leaked.append(any("99999" in v for v in live._partial.values()))
        return ModelResponse(status="COMPLETED",text="일반 설명입니다.",provider="fixture",model_id="fixture-demo",is_demo=True)
    monkeypatch.setattr(runtime.gateway,"generate",gen)
    r=send(staff,sid,"일반 기술 설명")
    assert r["status"]=="COMPLETED",r
    assert not any(leaked)

def test_f05_qc_structured_binding_and_render():
    from app.harness.claims import verify_qc_claim
    ev=evidence()
    row=ev["qc_history"][0]["records"][0]
    verified=verify_qc_claim(row,ev)
    assert verified["status"]=="VERIFIED"
    assert verifier.verify(verified["text"],ev,conversational=True)["claims"][0]["status"]=="VERIFIED"
    for field,wrong in (("customer_id","hospital-B"),("device_id","dev-B"),("serial_no","SN-B"),
                        ("analyte","ALT"),("value","18.2"),("unit","mmol/L"),("measured_at","2026-11-24"),
                        ("lot","LOT-B"),("level","L2"),("report_code","SR-9999"),("source_document_id","doc-qb")):
        res=verify_qc_claim({**row,field:wrong},ev)
        assert res["status"]=="CONTRADICTED" and field in res["fields"],(field,res)
    assert verify_qc_claim({**row,"qc_id":"unrelated"},ev)["status"]=="UNVERIFIED"
    ev["qc_history"][0]["records"][0]["approval_status"]="PENDING"
    assert verify_qc_claim(row,ev)["status"]=="UNVERIFIED"
    assert verifier.verify(verified["text"],ev,conversational=True)["status"]=="WARN"


def test_f05_general_numbers_not_overblocked():
    assert verifier.verify("일반적으로 QC 예시로 10 mg/dL을 가정하면 됩니다.",{},conversational=True)["status"]=="PASS"
    assert verifier.verify("물은 100 도에서 끓습니다.",{},conversational=True)["status"]=="PASS"

def test_f05_real_qc_sql_source_binding(scenario):
    import uuid
    from datetime import date
    from decimal import Decimal
    from sqlalchemy import select
    from app.db import SessionLocal
    from app.models import Device, User, RecordCandidate, QcResult, Document, ImportBatch
    from app.harness import tools
    from app.harness.claims import QcClaim,verify_qc_claim
    from app.security import allowed_customer_ids
    data,_,_=scenario
    with SessionLocal() as db:
        d=db.get(Device,uuid.UUID(data["old"]))
        user=db.scalar(select(User).where(User.org_id==d.org_id,User.role=="STAFF"))
        batch=ImportBatch(org_id=d.org_id,created_by=user.user_id,name="F05 synthetic")
        db.add(batch);db.flush()
        doc=Document(org_id=d.org_id,batch_id=batch.batch_id,filename="synthetic-qc.xlsx",
                     storage_key="synthetic-test-only",sha256=uuid.uuid4().hex*2,size_bytes=1,
                     mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",status="APPROVED")
        db.add(doc);db.flush()
        c=RecordCandidate(org_id=d.org_id,lineage_id=uuid.uuid4(),source_type="EXCEL",record_type="QC",
                          document_id=doc.document_id,customer_id=d.customer_id,device_id=d.device_id,
                          status="APPROVED",schema_version="test",extractor_version="test")
        db.add(c);db.flush()
        q=QcResult(org_id=d.org_id,device_id=d.device_id,candidate_id=c.candidate_id,source_document_id=doc.document_id,
                   measured_at=date(2026,11,25),analyte="CRP",lot="QA-LOT",level="L1",value=Decimal("12.5"),
                   value_raw="12.5",unit="mg/dL",source_row=1)
        db.add(q);db.flush()
        ctx=tools.ToolContext(db=db,user=user,allowed=allowed_customer_ids(db,user),trace_id="f05-test")
        result=tools.get_qc_history(ctx,tools.QcHistoryIn(device_id=d.device_id,date_from=date(2026,11,1),date_to=date(2026,11,30)))
        assert result["status"]=="OK" and result["total_count"]==1,result
        row=result["records"][0]
        assert row["customer_id"]==str(d.customer_id) and row["device_id"]==str(d.device_id)
        assert row["source_document_id"]==str(doc.document_id) and row["approval_status"]=="APPROVED"
        claim={k:row[k] for k in QcClaim.model_fields}
        assert verify_qc_claim(claim,{"qc_history":[result]})["status"]=="VERIFIED"
        c.customer_id=uuid.UUID(data["forbidden"]);db.flush()
        assert tools.get_qc_history(ctx,tools.QcHistoryIn(device_id=d.device_id,date_from=date(2026,11,1),date_to=date(2026,11,30)))["status"]=="EMPTY"
        db.rollback()
