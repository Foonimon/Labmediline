"""N10: organizations share standard code strings, never dictionary values."""
from sqlalchemy import select
from app import cbr
from app.db import SessionLocal
from app.models import Org, SymptomCode, SymptomCodeHistory


def test_two_orgs_have_independent_default_dictionary():
    with SessionLocal() as db:
        a,b=Org(name="N10 synthetic A"),Org(name="N10 synthetic B")
        db.add_all([a,b]);db.flush()
        cbr.ensure_dictionary(db,a.org_id)
        cbr.ensure_dictionary(db,b.org_id)
        aa={x.code:x for x in cbr.symptom_dict(db,a.org_id)}
        bb={x.code:x for x in cbr.symptom_dict(db,b.org_id)}
        assert set(aa)==set(bb)=={x[0] for x in cbr.DEFAULT_SYMPTOMS}
        aa["LEAK"].synonyms=[*aa["LEAK"].synonyms,"unique-synthetic-a"]
        db.flush()
        assert cbr.classify_symptom(db,a.org_id,"unique-synthetic-a")==["LEAK"]
        assert cbr.classify_symptom(db,b.org_id,"unique-synthetic-a")==[]
        for org in (a,b):
            assert len(list(db.scalars(select(SymptomCodeHistory).where(SymptomCodeHistory.org_id==org.org_id))))==len(cbr.DEFAULT_SYMPTOMS)
        db.rollback()
