"""Staff registration of validated source candidates. No AI review is performed here."""
from decimal import Decimal
from hashlib import sha256
import json
import uuid

from sqlalchemy import select, text, null, or_, exists, true
from . import candidates as svc, jobs
from .audit import audit
from .ingest.extract import parse_date, parse_decimal
from .models import (RecordRegistration, RecordCandidate, Document, ImportBatch, ChatSession, Message,
                     Customer, Device, QcResult, CalEvent, ServiceReport, SessionWorkRecord, User)
from .security import allowed_customer_ids

TYPES={"QC","CAL","SERVICE_REPORT"}
def fail(code,msg="등록 조건을 확인해 주세요",status=409):
    raise svc.CandidateError(code,msg,status)

def trusted(model):
    # Owner 2026-12-08: 직원 직접 등록 서비스리포트는 독립 검수를 기다리지 않고 바로 사내 DB(확정)로 쓴다 — 관리자·팀장이 수정.
    # QC/Cal 직접 등록은 기존 규칙(독립 검수 전 확정 근거 제외) 유지.
    if model is ServiceReport:
        return true()
    return ~exists(select(RecordRegistration.candidate_id).where(RecordRegistration.candidate_id==model.candidate_id))


def promote_report(db,report,user):
    """직접 등록 서비스리포트를 확정 기록처럼 연결: CBR 파생 사례 재생성 + 공용 기억 요약(없을 때만). 재실행해도 중복 없음."""
    from . import cbr
    from .models import MemoryVersion
    if report.device_id:
        cbr.rebuild_device(db,report.device_id)
    if not db.scalar(select(MemoryVersion.memory_version_id).where(MemoryVersion.subject_type=="SERVICE_REPORT",MemoryVersion.subject_id==report.report_id).limit(1)):
        cust=db.get(Customer,report.customer_id)
        summary=f"{cust.canonical_name} {report.occurred_at.isoformat()} 증상:{report.symptom or '-'} 조치:{report.action or '-'} 결과:{report.outcome or '-'}"
        db.add(MemoryVersion(org_id=report.org_id,subject_type="SERVICE_REPORT",subject_id=report.report_id,version=1,summary=summary,approved_by=user.user_id))
    db.flush()

def owned_document(db,user,doc,session_id=None,read_only=False):
    batch=db.get(ImportBatch,doc.batch_id) if doc else None
    if not doc or doc.org_id!=user.org_id or not batch or batch.org_id!=user.org_id:
        return False
    if batch.created_by!=user.user_id:
        # FX-03(RV01-D4): 같은 파일이 이미 있어 기존 문서에 연결된(DUPLICATE) 본인 채팅 첨부는 '읽기'만 허용 —
        # 업로더가 같은 바이트를 이미 갖고 있으므로 원문 열람은 새 정보 노출이 아니다. 등록·유형 변경 같은 쓰기는 기존대로 소유자만.
        if not (read_only and session_id):
            return False
        s=db.get(ChatSession,session_id)
        if not s or s.org_id!=user.org_id or s.user_id!=user.user_id or s.archived:return False
        return bool(db.scalar(select(Message.message_id).where(Message.session_id==session_id,Message.role=="user",
            Message.content_blocks["kind"].astext=="attachment",Message.content_blocks["outcome"].astext=="DUPLICATE",
            Message.content_blocks["document_id"].astext==str(doc.document_id)).limit(1)))
    if session_id:
        s=db.get(ChatSession,session_id)
        if not s or s.org_id!=user.org_id or s.user_id!=user.user_id or s.archived:return False
        return bool(db.scalar(select(Message.message_id).where(Message.session_id==session_id,
            Message.content_blocks["kind"].astext=="attachment",
            Message.content_blocks["document_id"].astext==str(doc.document_id)).limit(1)))
    return True

def source_allowed(db,user,cand,session_id=None):
    if cand.org_id!=user.org_id:return False
    if cand.document_id:
        return owned_document(db,user,db.get(Document,cand.document_id),session_id)
    s=db.get(ChatSession,cand.session_id) if cand.session_id else None
    return bool(s and s.user_id==user.user_id and s.org_id==user.org_id and not s.archived
                and cand.created_by==user.user_id and (session_id is None or s.session_id==session_id))

def scoped(db,user,cid,did=None):
    c=db.get(Customer,cid,populate_existing=True) if cid else None
    if not c or not c.active or c.org_id!=user.org_id or cid not in allowed_customer_ids(db,user):
        fail("CUSTOMER_CONFIRMATION_REQUIRED")
    if did:
        d=db.get(Device,did,populate_existing=True)
        if not d or d.org_id!=user.org_id or d.customer_id!=cid or d.status=="DISPOSED":
            fail("DEVICE_CONFIRMATION_REQUIRED")
    return c

def source_digest(db,c):
    source=svc._sources(db,c)
    fields=svc.fields_of(db,c.candidate_id)
    rows=svc.rows_of(db,c.candidate_id)
    doc=db.get(Document,c.document_id) if c.document_id else None
    if not source:fail("SOURCE_MISSING")
    if doc:
        from .ingest.storage import original_path
        h=sha256()
        try:
            with original_path(doc.storage_key).open("rb") as f:
                for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
        except OSError:fail("SOURCE_FILE_UNAVAILABLE")
        if h.hexdigest()!=doc.sha256:fail("SOURCE_FILE_CHANGED")
    else:
        if c.source_type!="CHAT" or not c.session_id:fail("SOURCE_MISSING")
        ids={uuid.UUID(str(i)) for i in c.source_message_ids or []}
        verified=set(db.scalars(select(Message.message_id).where(Message.session_id==c.session_id,Message.role=="user",Message.message_id.in_(ids))))
        if not ids or ids!=verified:fail("SOURCE_MESSAGE_SCOPE_MISMATCH")

    data={"source":sorted((str(k),v) for k,v in source.items()),"document_sha":doc.sha256 if doc else None,
          "fields":sorted((f.field_name,f.raw_value,f.normalized_value,f.page_no,f.source_ref,f.source_text) for f in fields),
          "rows":[(r.row_no,r.kind,r.analyte,str(r.value),r.value_raw,r.unit,r.result,str(r.measured_at),r.source_text) for r in rows],
          "candidate":str(c.candidate_id),"version":c.version,"customer":str(c.customer_id),"device":str(c.device_id)}
    return sha256(json.dumps(data,ensure_ascii=False,sort_keys=True,default=str).encode()).hexdigest()

def register(db,user,candidate_id,expected_version,session_id=None,*,org_admin=False):
    # org_admin: 관리자 SR OCR 재분석(sr_reprocess)만 사용 — 다른 직원이 올린 같은 조직 원본 문서 후보를 관리자 명의로 등록.
    # API 경로(POST /api/direct-records)는 이 값을 넘기지 않으므로 기존 '본인 원본만' 규칙은 그대로다.
    # Serializes direct writes for this organization, including distinct candidate lineages.
    db.execute(text("select pg_advisory_xact_lock(hashtextextended(:key,0))"),{"key":"direct-registration:"+str(user.org_id)})
    db.refresh(user)
    if not user.active:fail("ACCOUNT_DISABLED",status=403)
    c=db.scalar(select(RecordCandidate).where(RecordCandidate.candidate_id==candidate_id).with_for_update().execution_options(populate_existing=True))
    admin_doc=bool(org_admin and c and user.role=="ADMIN" and c.org_id==user.org_id and c.document_id and c.source_type=="DOCUMENT"
                   and c.record_type=="SERVICE_REPORT")
    if not c or not (admin_doc or source_allowed(db,user,c,session_id)):fail("NOT_FOUND","등록 대상 없음",404)
    if c.record_type not in TYPES:fail("APPROVAL_POLICY_UNCHANGED")
    if c.version!=expected_version:fail("VERSION_CONFLICT")
    existing=db.get(RecordRegistration,c.candidate_id)
    if existing:
        scoped(db,user,existing.customer_id,existing.device_id)
        return existing
    if c.status!="VERIFIED":fail("BASIC_VALIDATION_REQUIRED","미확인 또는 오류 자료는 원본과 후보를 보존합니다.")
    if c.record_type=="SERVICE_REPORT" and c.version>1 and db.scalar(select(ServiceReport.report_id).where(ServiceReport.candidate_id.in_(
            select(RecordCandidate.candidate_id).where(RecordCandidate.lineage_id==c.lineage_id)))):
        fail("REPORT_REVISION_VIA_REVIEW","이미 등록된 리포트의 새 버전은 원본 비교 검수에서 개정 승인합니다.")
    svc._gate(db,c,user,expected_version)
    scoped(db,user,c.customer_id,c.device_id)
    fields={f.field_name:f for f in svc.fields_of(db,c.candidate_id)}
    v={k:f.normalized_value for k,f in fields.items()}
    rows=svc.rows_of(db,c.candidate_id)
    from .integration import normalize
    for name,f in fields.items():
        if f.normalized_value is not None:
            if not f.raw_value or f.origin=="MANUAL" and not f.manual_verified:
                fail("SOURCE_VALUE_NOT_CONFIRMED")
            expected=normalize(db,c.org_id,c.record_type,name,f.raw_value)
            if name in ("value","reference_low","reference_high"):
                if parse_decimal(f.normalized_value)!=parse_decimal(f.raw_value):fail("SOURCE_VALUE_MISMATCH")
            elif name in ("serial","serial_no","model","analyte","level"):
                if expected!=normalize(db,c.org_id,c.record_type,name,f.normalized_value):fail("SOURCE_VALUE_MISMATCH")
            elif expected!=f.normalized_value and " ".join(str(expected or "").split())!=" ".join(f.normalized_value.split()):
                fail("SOURCE_VALUE_MISMATCH")
    if c.device_id:
        dev=db.get(Device,c.device_id)
        sn=v.get("serial_no") or v.get("serial")
        if sn and normalize(db,c.org_id,c.record_type,"serial_no",sn)!=normalize(db,c.org_id,c.record_type,"serial_no",dev.serial_no):
            fail("DEVICE_SOURCE_MISMATCH")
    if c.record_type in ("QC","CAL") and not c.device_id:fail("DEVICE_CONFIRMATION_REQUIRED")
    if c.record_type=="SERVICE_REPORT" and rows and not c.device_id:fail("DEVICE_CONFIRMATION_REQUIRED")
    # Refuse lossy NUMERIC rounding and nonfinite values before persisting.
    def number(x):
        if x is None:return None
        d=Decimal(x)
        if not d.is_finite() or abs(d)>=Decimal("10000000000") or d!=d.quantize(Decimal("0.0001")):fail("VALUE_NOT_LOSSLESS")
        return d
    def dt(x):
        d=parse_date(x)
        if not d:fail("DATE_UNKNOWN")
        return d
    kw=dict(org_id=c.org_id,device_id=c.device_id,candidate_id=c.candidate_id,source_document_id=c.document_id)
    reg=RecordRegistration(candidate_id=c.candidate_id,org_id=c.org_id,customer_id=c.customer_id,device_id=c.device_id,
        registered_by=user.user_id,session_id=session_id or c.session_id,version=c.version,review_status="PENDING_AI",
        source_digest=source_digest(db,c),basic_case_id=svc.latest_case(db,c).case_id)
    if c.record_type=="QC":
        item=QcResult(**kw,measured_at=dt(v.get("measured_at")),analyte=v["analyte"],level=v.get("level"),lot=v.get("lot"),
            value=number(v["value"]),value_raw=fields["value"].raw_value or v["value"],unit=v["unit"],
            reference_low=number(v.get("reference_low")),reference_high=number(v.get("reference_high")),
            source_sheet=c.sheet_name,source_row=c.row_no or 0,page_no=fields["value"].page_no)
        db.add(item);db.flush();reg.qc_id=item.qc_id
    elif c.record_type=="CAL":
        item=CalEvent(**kw,performed_at=dt(v.get("performed_at")),analyte=v["analyte"],lot=v.get("lot"),result=v["result"],
            source_sheet=c.sheet_name,source_row=c.row_no or 0,page_no=fields["result"].page_no)
        db.add(item);db.flush();reg.cal_id=item.cal_id
    else:
        item=ServiceReport(**kw,customer_id=c.customer_id,occurred_at=dt(v.get("visit_date")),symptom=v.get("symptom"),
            suspected_cause=v.get("suspected_cause"),confirmed_cause=v.get("confirmed_cause"),action=v.get("action"),
            outcome=v.get("outcome"),outcome_verification="STAFF_REPORTED",technician=v.get("technician"),
            follow_up=v.get("follow_up"),revision=c.version,source_type=c.source_type,source_session_id=c.session_id,
            source_sheet=c.sheet_name,source_row=c.row_no,source_page=next((f.page_no for f in fields.values() if f.page_no),None),
            approved_by=None,approved_at=null())
        db.add(item);db.flush();reg.report_id=item.report_id
        for r in rows:
            k={**kw,"report_id":item.report_id,"page_no":r.page_no,"source_row":r.row_no}
            if r.kind=="QC":
                db.add(QcResult(**k,measured_at=dt(str(r.measured_at)),analyte=r.analyte,level=r.level,lot=r.lot,
                    value=number(r.value),value_raw=r.value_raw,unit=r.unit))
            elif r.kind=="CAL":
                db.add(CalEvent(**k,performed_at=dt(str(r.measured_at)),analyte=r.analyte,lot=r.lot,result=r.result))
            else:fail("UNKNOWN_ROW_TYPE")
        wr=db.scalar(select(SessionWorkRecord).where(SessionWorkRecord.candidate_id==c.candidate_id,SessionWorkRecord.user_id==user.user_id))
        if wr:reg.work_record_id=wr.work_record_id;wr.status="REGISTERED"
    db.add(reg);c.status="REGISTERED";db.flush()
    if reg.report_id:
        promote_report(db,db.get(ServiceReport,reg.report_id),user)   # Owner 2026-12-08: 서비스리포트는 바로 사내 DB
    if c.document_id:
        from .integration import refresh_document_status
        refresh_document_status(db,c.document_id)
    # Deferred until actual independent reviewer is authorized; queue cannot claim this kind yet.
    jobs.enqueue(db,org_id=c.org_id,kind="RECORD_REVIEW",ref_id=c.candidate_id,
        key=f"record-review:{c.candidate_id}:v{c.version}",user_id=user.user_id,session_id=reg.session_id)
    audit(db,org_id=c.org_id,actor_id=user.user_id,action="record.direct_register",target_type="candidate",target_id=c.candidate_id,
        detail={"version":c.version,"review_status":reg.review_status,"report_id":str(reg.report_id) if reg.report_id else None,
                "qc_id":str(reg.qc_id) if reg.qc_id else None,"cal_id":str(reg.cal_id) if reg.cal_id else None})
    db.flush()
    return reg

def serialize(db,r):
    from .api.common import row
    c=db.get(RecordCandidate,r.candidate_id)
    result=row(r,"candidate_id","customer_id","device_id","registered_by","registered_at","version","review_status",
               "basic_case_id","session_id","work_record_id","report_id","qc_id","cal_id")
    result.update(record_type=c.record_type,document_id=str(c.document_id) if c.document_id else None,
                  registration_status="REGISTERED",basic_validation="PASS",independent_review="NOT_RUN",
                  eligible_for_confirmed_statistics=c.record_type=="SERVICE_REPORT")
    if r.qc_id:
        result["record"]=row(db.get(QcResult,r.qc_id),"qc_id","measured_at","analyte","value","unit","lot","level","source_row","page_no")
    elif r.cal_id:
        result["record"]=row(db.get(CalEvent,r.cal_id),"cal_id","performed_at","analyte","result","lot","source_row","page_no")
    else:
        result["record"]=row(db.get(ServiceReport,r.report_id),"report_id","occurred_at","symptom","action","outcome","approved_by","approved_at")
    return result

def register_uploaded_document(db,doc):
    """Explicit upload intent persists on the original attachment message.
    Only newly uploaded documents with the exact chosen type are eligible.
    No bulk transition of legacy candidates or implicit AUTO classification.
    """
    if doc.data_type not in ("QC_CAL","SERVICE_REPORT") or doc.status!="NEEDS_REVIEW":return
    db.flush()  # session disables autoflush; validation statuses must be persisted before selection
    m=db.scalar(select(Message).join(ChatSession,ChatSession.session_id==Message.session_id).where(
        ChatSession.org_id==doc.org_id,Message.content_blocks["kind"].astext=="attachment",
        Message.content_blocks["document_id"].astext==str(doc.document_id),
        Message.content_blocks["direct_register"].astext=="true",
        Message.content_blocks["data_type"].astext==doc.data_type,
        Message.content_blocks["outcome"].astext=="REGISTERED").order_by(Message.seq).limit(1))
    if not m:return
    sess=db.get(ChatSession,m.session_id)
    u=db.get(User,sess.user_id,populate_existing=True)
    if not u or not u.active or not owned_document(db,u,doc,sess.session_id):return
    expected={"QC","CAL"} if doc.data_type=="QC_CAL" else {"SERVICE_REPORT"}
    rows=list(db.scalars(select(RecordCandidate).where(RecordCandidate.document_id==doc.document_id,
        RecordCandidate.org_id==doc.org_id,RecordCandidate.status=="VERIFIED",RecordCandidate.record_type.in_(expected))
        .order_by(RecordCandidate.row_no,RecordCandidate.candidate_id)))
    for c in rows:
        try:
            with db.begin_nested():
                register(db,u,c.candidate_id,c.version,sess.session_id)
        except svc.CandidateError as exc:
            audit(db,org_id=doc.org_id,actor_id=u.user_id,action="record.direct_needs_input",target_type="candidate",
                  target_id=c.candidate_id,status="FAILED",detail={"code":exc.code})
