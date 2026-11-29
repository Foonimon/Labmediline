"""Destructive-schema QA ONLY on a newly created, isolated synthetic PostgreSQL DB."""
from pathlib import Path
import sys
from datetime import date
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from app.db import engine, SessionLocal
from app.models import Org, User, Customer, Device, SymptomCode, SymptomCodeHistory, FailureCase
from app import cbr

DB_NAME="labmediline_qa_n10_upgrade"
TABLES=("orgs","users","customers","devices","symptom_codes","symptom_code_history","failure_cases")

def snapshot():
    with engine.connect() as c:
        return {t:c.execute(text(f"SELECT to_jsonb(x) FROM {t} x ORDER BY to_jsonb(x)::text")).scalars().all()
                for t in TABLES}

def bindings():
    with engine.connect() as c:
        return c.execute(text("""SELECT f.failure_case_id::text,f.org_id::text,f.customer_id::text,
              f.device_id::text,f.symptom_code,s.label,s.synonyms,h.history_id
              FROM failure_cases f JOIN symptom_codes s ON s.org_id=f.org_id AND s.code=f.symptom_code
              JOIN symptom_code_history h ON h.org_id=s.org_id AND h.code=s.code
              ORDER BY f.failure_case_id,h.history_id""")).all()

def constraints():
    with engine.connect() as c:
        return c.execute(text("""SELECT conrelid::regclass::text,conname,pg_get_constraintdef(oid)
              FROM pg_constraint WHERE contype='f' AND
              (conrelid IN ('symptom_codes'::regclass,'symptom_code_history'::regclass,'failure_cases'::regclass)
              OR confrelid='symptom_codes'::regclass) ORDER BY 1,2""")).all()

def main():
    if len(sys.argv)!=2:
        raise RuntimeError("Expected exact isolated PostgreSQL data directory argument")
    expected=Path(sys.argv[1]).resolve()
    if engine.url.host!="127.0.0.1" or engine.url.port!=55439 or engine.url.database!=DB_NAME:
        raise RuntimeError("Not the dedicated N10 QA DB")
    with engine.connect() as c:
        d,u,port,dd=c.execute(text("SELECT current_database(),current_user,inet_server_port(),current_setting('data_directory')")).one()
        if d!=DB_NAME or u!="qa_f09" or port!=55439 or Path(dd).resolve()!=expected:
            raise RuntimeError("Isolation proof failed")
        if c.execute(text("SELECT count(*) FROM information_schema.tables WHERE table_schema='public'")).scalar():
            raise RuntimeError("N10 migration test requires a fresh empty DB; no reset performed")
    cfg=Config("alembic.ini")
    command.upgrade(cfg,"0012")
    with SessionLocal() as db:
        org=Org(name="N10 existing synthetic org");db.add(org);db.flush()
        u=User(org_id=org.org_id,email="n10@example.invalid",name="synthetic",role="ADMIN",password_hash="not-a-real-credential")
        c=Customer(org_id=org.org_id,canonical_name="synthetic customer")
        db.add_all([u,c]);db.flush()
        d=Device(org_id=org.org_id,customer_id=c.customer_id,model="SYN-MODEL",serial_no="SYN-N10")
        db.add(d);db.flush()
        db.add(SymptomCode(org_id=org.org_id,code="LEAK",label="existing label",synonyms=["original","edited"]))
        db.add(SymptomCodeHistory(org_id=org.org_id,code="LEAK",version=1,action="SEED",value="original"))
        db.add(SymptomCodeHistory(org_id=org.org_id,code="LEAK",version=2,action="ADD_SYNONYM",value="edited",changed_by=u.user_id))
        f=FailureCase(org_id=org.org_id,customer_id=c.customer_id,device_id=d.device_id,model=d.model,serial_no=d.serial_no,
                      occurred_at=date(2026,11,25),symptom_raw="edited",symptom_code="LEAK",
                      extraction_method="SYNTHETIC_QA",evidence_level="DOCUMENTED",approved_by=u.user_id)
        db.add(f);db.flush();oid=org.org_id;db.commit()
    before=snapshot(); refs=bindings(); fks=constraints()
    assert len(refs)==2 and len(before["symptom_codes"])==1
    command.upgrade(cfg,"0013")
    assert snapshot()==before, "Existing data changed"
    assert bindings()==refs, "Logical code/history joins changed"
    assert constraints()==fks, "Existing foreign keys changed"
    with engine.connect() as c:
        pk=c.execute(text("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname='pk_symptom_codes'")).scalar()
        assert pk=="PRIMARY KEY (code, org_id)",pk
    with SessionLocal() as db:
        assert db.get(SymptomCode,("LEAK",oid)).synonyms==["original","edited"]
        new=Org(name="N10 second synthetic org");db.add(new);db.flush()
        cbr.ensure_dictionary(db,new.org_id)
        assert db.get(SymptomCode,("LEAK",new.org_id)).label!="existing label"
        assert cbr.classify_symptom(db,oid,"edited")==["LEAK"]
        assert cbr.classify_symptom(db,new.org_id,"edited")==[]
        db.commit()
    assert bindings()==refs
    after=snapshot()
    try:
        command.downgrade(cfg,"0012")
    except RuntimeError as e:
        assert "downgrade blocked" in str(e)
    else:
        raise AssertionError("Unsafe downgrade accepted")
    assert snapshot()==after and bindings()==refs and constraints()==fks
    with engine.connect() as c:
        assert c.execute(text("SELECT version_num FROM alembic_version")).scalar()=="0013"
    print("N10_UPGRADE_PASS: existing rows, 2 history joins, FK constraints, second org isolation, unsafe downgrade blocked; data unchanged")

if __name__=="__main__":
    main()
