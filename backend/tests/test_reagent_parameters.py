"""0021 장비별 시약 PARAMETER 구조(Owner 2026-12-18 — 구조만 먼저): 제약·이력 보존 규칙 확인."""
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal
from app.models import ReagentParameter, ReagentParameterSet, User


def _ids():
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "admin@demo.local"))
        return u.org_id, u.user_id


def _set(org, uid, tag, **kw):
    return ReagentParameterSet(org_id=org, model_name=f"합성 BS-360S {tag}", test_item="ALT", reagent_name="합성 ALT 시약", created_by=uid, **kw)


def test_reagent_parameter_set_keeps_raw_values_and_history():
    org, uid = _ids()
    tag = uuid.uuid4().hex[:6]
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        old = _set(org, uid, tag, status="ACTIVE", approved_by=uid, approved_at=now, parameter_version="1.0", source_sheet="BS-360S 생화학")
        db.add(old); db.flush()
        db.add_all([ReagentParameter(set_id=old.set_id, org_id=org, seq=1, section="분석 조건", name="주파장", value_text="340 nm", value_num=Decimal("340"), unit="nm",
                                     source_row=2, source_col="D"),
                    ReagentParameter(set_id=old.set_id, org_id=org, seq=2, section="분석 조건", name="반응 방식", value_text="Rate")])
        db.commit()
        # 새 버전: 이전 묶음은 SUPERSEDED 로 남기고 새 묶음을 ACTIVE
        old.status = "SUPERSEDED"
        new = _set(org, uid, tag, status="ACTIVE", approved_by=uid, approved_at=now, parameter_version="1.1", supersedes_set_id=old.set_id)
        db.add(new); db.commit()
        rows = db.scalars(select(ReagentParameter).where(ReagentParameter.set_id == old.set_id).order_by(ReagentParameter.seq)).all()
        assert [r.value_text for r in rows] == ["340 nm", "Rate"] and rows[0].value_num == Decimal("340") and rows[1].value_num is None
        assert db.get(ReagentParameterSet, new.set_id).supersedes_set_id == old.set_id


@pytest.mark.parametrize("case", ["bad_status", "active_unapproved", "two_active", "dup_seq"])
def test_reagent_parameter_constraints(case):
    org, uid = _ids()
    tag = uuid.uuid4().hex[:6]
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        with pytest.raises(IntegrityError):
            if case == "bad_status":
                db.add(_set(org, uid, tag, status="DONE")); db.flush()
            elif case == "active_unapproved":
                db.add(_set(org, uid, tag, status="ACTIVE")); db.flush()                     # 승인 없는 '사용 중' 금지
            elif case == "two_active":                                                        # 같은 모델·항목·시약(대소문자 무시) ACTIVE 1개만
                db.add(_set(org, uid, tag, status="ACTIVE", approved_at=now, approved_by=uid)); db.flush()
                s2 = _set(org, uid, tag, status="ACTIVE", approved_at=now, approved_by=uid)
                s2.model_name = s2.model_name.lower(); s2.test_item = "alt"
                db.add(s2); db.flush()
            else:
                s = _set(org, uid, tag); db.add(s); db.flush()
                db.add_all([ReagentParameter(set_id=s.set_id, org_id=org, seq=1, name="a", value_text="1"),
                            ReagentParameter(set_id=s.set_id, org_id=org, seq=1, name="b", value_text="2")]); db.flush()
        db.rollback()
    with SessionLocal() as db:                                                                # 제안(PROPOSED)은 여러 개 허용
        db.add_all([_set(org, uid, tag + "p"), _set(org, uid, tag + "p")]); db.commit()
