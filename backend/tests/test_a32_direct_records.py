"""A32 isolated API/SQL tests; no independent AI or external provider."""
import io,uuid
from datetime import date,timedelta
from decimal import Decimal
from sqlalchemy import select,func
from openpyxl import Workbook
from app.db import SessionLocal
from app.models import (Device,Customer,User,RecordCandidate,RecordRegistration,WorkJob,ServiceReport,
    QcResult,CalEvent,Document,ExtractedField,MemoryVersion,FailureCase,Message)
from app.harness import tools,practical
from app import jobs
from app.ingest import worker
from tests.test_h01_s014 import scenario

def create_sheet(d,staff,sid,bad=False,direct=False):
    with SessionLocal() as db:
        dev=db.get(Device,uuid.UUID(d["old"]));dev.serial_no=dev.serial_no.upper();sn=dev.serial_no;db.commit()
    day=(practical.today()-timedelta(days=1)).isoformat()
    w=Workbook();q=w.active;q.title="QC"
    q.append(["시리얼번호","측정일","항목","Level","Lot","측정값","단위"])
    q.append([sn,day,"HbA1c","L1","A32-LOT",5.6,"mg/dL" if bad else "%"])
    c=w.create_sheet("Cal");c.append(["시리얼번호","수행일","항목","Lot","결과"])
    c.append([sn,day,"HbA1c","A32-CAL","통과"])
    data=io.BytesIO();w.save(data)
    r=staff.post(f"/api/sessions/{sid}/attachments",data={"data_type":"QC_CAL","direct_register":"true" if direct else "false"},
                 files={"files":("a32-synthetic.xlsx",data.getvalue(),"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert r.status_code==200,r.text
    did=r.json()["items"][0]["document_id"]
    # Claim this exact synthetic upload without stealing other workers' documents.
    import time
    from datetime import datetime,timezone
    with SessionLocal() as db:
        doc=db.scalar(select(Document).where(Document.document_id==uuid.UUID(did)).with_for_update())
        own=doc.status=="QUEUED"
        if own:
            doc.status="PROCESSING";doc.attempts=1;doc.locked_by="A32_TEST"
            doc.lease_until=datetime.now(timezone.utc)+timedelta(minutes=2)
        db.commit()
    if own:worker.process(uuid.UUID(did))
    for _ in range(100):
        with SessionLocal() as db:
            if db.get(Document,uuid.UUID(did)).status not in ("QUEUED","PROCESSING"):break
        time.sleep(.1)
    else:raise AssertionError("synthetic worker did not complete")
    r=staff.get("/api/direct-records/eligible",params={"session_id":sid,"document_id":did})
    assert r.status_code==200,r.text
    return did,{x["record_type"]:x for x in r.json()["items"]}

def submit(staff,c,sid):
    return staff.post("/api/direct-records",json={"candidate_id":c["candidate_id"],"expected_version":c["version"],"session_id":sid})

def test_qc_cal_direct_and_review_queue(scenario):
    d,staff,admin=scenario
    sid=staff.post("/api/sessions",json={}).json()["session_id"]
    did,items=create_sheet(d,staff,sid)
    assert set(items)=={"QC","CAL"},items
    results=[]
    for t,c in items.items():
        assert c["status"]=="VERIFIED",admin.get("/api/candidates/"+c["candidate_id"]).json()["latest_case"]["items"]
        r=submit(staff,c,sid);assert r.status_code==200,r.text
        x=r.json();assert x["registration_status"]=="REGISTERED" and x["review_status"]=="PENDING_AI" and x["independent_review"]=="PENDING" and x["eligible_for_confirmed_statistics"] is True
        assert x["document_id"]==did and x["device_id"]==d["old"]
        assert submit(staff,c,sid).json()==x
        assert admin.post("/api/candidates/"+c["candidate_id"]+"/approve",json={}).status_code==409
        results.append(x)
    with SessionLocal() as db:
        for x in results:
            c=db.get(RecordCandidate,uuid.UUID(x["candidate_id"]))
            assert c.status=="REGISTERED"
            reg=db.get(RecordRegistration,c.candidate_id)
            j=db.scalar(select(WorkJob).where(WorkJob.ref_id==c.candidate_id,WorkJob.kind=="RECORD_REVIEW"))
            assert j.status=="QUEUED" and jobs.claim(db,j.job_id) is None
            assert len(reg.source_digest)==64
            assert db.scalar(select(func.count()).select_from(WorkJob).where(WorkJob.ref_id==c.candidate_id,WorkJob.kind=="RECORD_REVIEW"))==1
            if reg.qc_id:
                q=db.get(QcResult,reg.qc_id);assert q.value==Decimal("5.6") and q.unit=="%" and q.source_document_id==uuid.UUID(did)
            else:
                q=db.get(CalEvent,reg.cal_id);assert q.result=="통과" and q.source_document_id==uuid.UUID(did)
        assert not list(db.scalars(select(MemoryVersion).where(MemoryVersion.org_id==reg.org_id)))
        assert db.get(Document,uuid.UUID(did)).status=="REGISTERED"
    listed=staff.get("/api/direct-records").json();assert listed["total_count"]==2
    assert staff.get("/api/qc",params={"device_id":d["old"]}).json()["total_count"]>=1   # Owner 2026-12-15 D5: QC/Cal 도 등록 즉시 확정 통계(이전 정책: 0건)
    assert staff.get("/api/cal",params={"device_id":d["old"]}).json()["total_count"]>=1   # D5: Cal 도 등록 즉시(이전 정책: 0건)

def test_invalid_source_and_scope(scenario):
    d,staff,admin=scenario;sid=staff.post("/api/sessions",json={}).json()["session_id"]
    did,items=create_sheet(d,staff,sid,bad=True)
    assert items["QC"]["status"]!="VERIFIED"
    assert submit(staff,items["QC"],sid).status_code==409
    assert submit(admin,items["CAL"],sid).status_code==404
    # A normalized field that no longer equals the actual source is rejected.
    with SessionLocal() as db:
        f=db.scalar(select(ExtractedField).where(ExtractedField.candidate_id==uuid.UUID(items["CAL"]["candidate_id"]),ExtractedField.field_name=="result"))
        f.normalized_value="합성 변조";db.commit()
    assert submit(staff,items["CAL"],sid).status_code==409
    assert staff.get("/api/direct-records").json()["total_count"]==0

def test_report_direct_from_chat_candidate(scenario):
    d,staff,admin=scenario;sid=staff.post("/api/sessions",json={}).json()["session_id"]
    from app import candidates
    from app.models import ChatSession
    with SessionLocal() as db:
        s=db.get(ChatSession,uuid.UUID(sid))
        cust=db.get(Customer,uuid.UUID(d["ref"]));dev=db.get(Device,uuid.UUID(d["old"]))
        v={"visit_date":(practical.today()-timedelta(days=1)).isoformat(),"hospital":cust.canonical_name,
            "model":dev.model,"serial":dev.serial_no,"symptom":"합성 장비 오류","action":"합성 점검 완료","outcome":"합성 정상 보고"}
        msg=Message(session_id=s.session_id,seq=1,role="user",content="\n".join(k+": "+x for k,x in v.items()))
        db.add(msg);db.flush()
        fields={k:{"raw":x,"normalized":x,"source_ref":str(msg.message_id),"source_text":k+": "+x} for k,x in v.items()}
        ident={"customer":{"status":"OK","customer_id":str(cust.customer_id)},"device":{"status":"OK","device_id":str(dev.device_id)}}
        c=candidates.create_from_chat(db,org_id=s.org_id,session_id=s.session_id,user_id=s.user_id,fields=fields,
              message_ids=[str(msg.message_id)],customer_id=cust.customer_id,device_id=dev.device_id,ident=ident)
        assert c.status=="VERIFIED",c.status
        cid=str(c.candidate_id);org=s.org_id;db.commit()
    r=submit(staff,{"candidate_id":cid,"version":1},sid);assert r.status_code==200,r.text
    x=r.json();assert x["record_type"]=="SERVICE_REPORT"
    with SessionLocal() as db:
        rep=db.get(ServiceReport,uuid.UUID(x["report_id"]));assert rep.approved_by is None and rep.approved_at is None
        assert rep.action=="합성 점검 완료"
        # Owner 2026-12-08: 직원 직접 등록 서비스리포트는 바로 사내 DB(확정) — 검색·리포트 목록·공용 기억에 반영
        assert db.scalar(select(func.count()).select_from(MemoryVersion).where(MemoryVersion.subject_type=="SERVICE_REPORT",MemoryVersion.subject_id==rep.report_id))==1
        u=db.get(User,uuid.UUID(x["registered_by"]))
        ctx=tools.ToolContext(db,u,{uuid.UUID(d["ref"])},"synthetic")
        assert tools.search_service_history(ctx,tools.ServiceHistoryIn(customer_id=uuid.UUID(d["ref"])))["total_count"]==1
    assert staff.get("/api/reports",params={"customer_id":d["ref"]}).json()["total_count"]==1
    assert staff.get("/api/direct-records").json()["total_count"]==1

def test_explicit_upload_auto_register_valid_only(scenario):
    d,staff,admin=scenario
    sid=staff.post("/api/sessions",json={}).json()["session_id"]
    did,items=create_sheet(d,staff,sid,bad=True,direct=True)
    assert items["QC"]["status"]!="REGISTERED" and items["CAL"]["status"]=="REGISTERED",items
    listed=staff.get("/api/direct-records").json()
    assert listed["total_count"]==1 and listed["items"][0]["record_type"]=="CAL"
    with SessionLocal() as db:
        reg=db.get(RecordRegistration,uuid.UUID(items["CAL"]["candidate_id"]))
        assert reg and db.get(CalEvent,reg.cal_id).result=="통과"
        assert db.get(Document,uuid.UUID(did)).status=="NEEDS_REVIEW"

def test_direct_policy_rejects_non_target_type(scenario):
    d,staff,admin=scenario
    sid=staff.post("/api/sessions",json={}).json()["session_id"]
    r=staff.post(f"/api/sessions/{sid}/attachments",data={"data_type":"AUTO","direct_register":"true"},
                 files={"files":("synthetic.png",b"not a file","image/png")})
    assert r.status_code==422
