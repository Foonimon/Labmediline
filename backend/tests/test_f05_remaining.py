"""F05 follow-up: Cal row and independently verified SQL statistics."""
from copy import deepcopy
from decimal import Decimal
import pytest
from app.harness import claims


def cal_evidence():
    row={"cal_id":"cal-A","customer_id":"hospital-A","device_id":"dev-A",
         "model":"3100","serial_no":"SN-A","analyte":"CRP","performed_at":"2026-11-25",
         "lot":"LOT-A","result":"PASS","source_document_id":"doc-A",
         "approval_status":"APPROVED","report_code":"SR-1001"}
    other={**row,"cal_id":"cal-B","customer_id":"hospital-B","device_id":"dev-B","serial_no":"SN-B","result":"FAIL"}
    return row,{"cal_history":[{"status":"OK","scope":{"approved_only":True},"records":[row,other]}]}


def test_cal_claim_binding():
    row,ev=cal_evidence()
    out=claims.verify_cal_claim(row,ev)
    assert out["status"]=="VERIFIED" and "PASS" in out["text"]
    for field,wrong in (("result","FAIL"),("customer_id","hospital-B"),("serial_no","SN-B"),
                        ("analyte","ALT"),("lot","LOT-B"),("performed_at","2026-11-26"),
                        ("source_document_id","doc-B"),("report_code","SR-9999")):
        assert claims.verify_cal_claim({**row,field:wrong},ev)["status"]=="CONTRADICTED"
    assert claims.verify_cal_claim({**row,"cal_id":"missing"},ev)["status"]=="UNVERIFIED"
    ev["cal_history"][0]["records"][0]["approval_status"]="PENDING"
    assert claims.verify_cal_claim(row,ev)["status"]=="UNVERIFIED"


def test_cbr_stats_claim_binding_and_render():
    ev={"cbr":{"status":"COMPLETED","request_id":"req-A","validation":{"status":"PASS"},
               "scope":{"model":"3100","approved_only":True},
               "stats":{"unique_cases":10,"resolution":{"resolved":4,"confirmed":8,"rate":0.5},
                        "recurrence":{"recurred":1,"eligible":4,"rate":0.25}}}}
    good={"request_id":"req-A","metric":"resolution_rate","numerator":4,"denominator":8,"rate":"0.5"}
    assert claims.verify_stats_claim(good,ev)["status"]=="VERIFIED"
    for x in ({**good,"denominator":10},{**good,"rate":"0.4"},{**good,"metric":"recurrence_rate"}):
        assert claims.verify_stats_claim(x,ev)["status"]=="CONTRADICTED"
    wrong={**good,"request_id":"req-B"}
    assert claims.verify_stats_claim(wrong,ev)["status"]=="UNVERIFIED"
    ev["cbr"]["validation"]["status"]="FAIL"
    assert claims.verify_stats_claim(good,ev)["status"]=="UNVERIFIED"

def test_cal_and_stats_rendered_text():
    from app.harness import verifier
    row, ev = cal_evidence()
    result=claims.verify_cal_claim(row,ev)
    assert verifier.verify(result["text"],ev,conversational=True)["claims"][0]["status"]=="VERIFIED"
    assert verifier.verify(result["text"].replace("결과 PASS","결과 FAIL"),ev,conversational=True)["status"]=="WARN"
    ev={"cbr":{"status":"COMPLETED","request_id":"req-A","validation":{"status":"PASS"},"scope":{"approved_only":True},
               "stats":{"resolution":{"resolved":4,"confirmed":8,"rate":0.5}}}}
    good={"request_id":"req-A","metric":"resolution_rate","numerator":4,"denominator":8,"rate":"0.5"}
    result=claims.verify_stats_claim(good,ev)
    assert verifier.verify(result["text"],ev,conversational=True)["claims"][0]["status"]=="VERIFIED"
    assert verifier.verify("해결률 100%입니다.",ev,conversational=True)["status"]=="WARN"


from tests.test_h01_s014 import scenario

def test_real_cal_sql_source_binding(scenario):
    import uuid
    from datetime import date
    from sqlalchemy import select
    from app.db import SessionLocal
    from app.models import Device, User, RecordCandidate, CalEvent, Document, ImportBatch
    from app.harness import tools
    from app.security import allowed_customer_ids
    data,_,_=scenario
    with SessionLocal() as db:
        d=db.get(Device,uuid.UUID(data["old"]))
        user=db.scalar(select(User).where(User.org_id==d.org_id,User.role=="STAFF"))
        batch=ImportBatch(org_id=d.org_id,created_by=user.user_id,name="F05 Cal synthetic")
        db.add(batch);db.flush()
        doc=Document(org_id=d.org_id,batch_id=batch.batch_id,filename="synthetic-cal.xlsx",
                     storage_key="synthetic-test-only",sha256=uuid.uuid4().hex*2,size_bytes=1,
                     mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",status="APPROVED")
        db.add(doc);db.flush()
        c=RecordCandidate(org_id=d.org_id,lineage_id=uuid.uuid4(),source_type="EXCEL",record_type="CAL",
                          document_id=doc.document_id,customer_id=d.customer_id,device_id=d.device_id,
                          status="APPROVED",schema_version="test",extractor_version="test")
        db.add(c);db.flush()
        cal=CalEvent(org_id=d.org_id,device_id=d.device_id,candidate_id=c.candidate_id,source_document_id=doc.document_id,
                     performed_at=date(2026,11,25),analyte="CRP",lot="QA-LOT",result="PASS",source_row=1)
        db.add(cal);db.flush()
        ctx=tools.ToolContext(db=db,user=user,allowed=allowed_customer_ids(db,user),trace_id="f05-cal-test")
        args=tools.CalHistoryIn(device_id=d.device_id,date_from=date(2026,11,1),date_to=date(2026,11,30))
        result=tools.get_cal_history(ctx,args)
        assert result["status"]=="OK" and result["total_count"]==1,result
        claim={k:result["records"][0][k] for k in claims.CalClaim.model_fields}
        assert claims.verify_cal_claim(claim,{"cal_history":[result]})["status"]=="VERIFIED"
        c.customer_id=uuid.UUID(data["forbidden"]);db.flush()
        assert tools.get_cal_history(ctx,args)["status"]=="EMPTY"
        db.rollback()
