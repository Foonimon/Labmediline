from uuid import uuid4

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.harness import tools, verifier
from app.models import Device, EquipmentModel, User
from app.security import allowed_customer_ids
from tests.test_h01_s014 import scenario  # noqa: F401


@pytest.mark.parametrize("approved_alias", [False, True])
def test_exact_inventory_models_with_complete_scoped_counts(scenario, approved_alias):
    data, _, _ = scenario
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == f"h01-staff-{data['suffix']}@demo.local"))
        if approved_alias:
            db.add(EquipmentModel(org_id=user.org_id, manufacturer="Synthetic", standard_name="LX-7180",
                                  synonyms=["7180"]))
        db.add_all([
            Device(org_id=user.org_id, customer_id=customer,
                   model=model, serial_no=f"SYN-{uuid4()}", status=status)
            for customer, model, status in [
                *[(data["ref"], "생화학분석기, 7180(E+ID", "ACTIVE")] * 6,
                (data["other"], "7180", "ACTIVE"),
                (data["ref"], "71800", "ACTIVE"),
                (data["ref"], "7180(II)", "ACTIVE"),
                (data["ref"], "7180", "DISPOSED"),
                (data["forbidden"], "7180", "ACTIVE"),
            ]
        ])
        db.commit()
        ctx = tools.ToolContext(db, user, allowed_customer_ids(db, user), "synthetic-inventory-test")
        assert tools.find_inventory_models(ctx, "히타치 7180 장비 알려줘") == ["7180"]
        assert tools.find_inventory_models(ctx, "71800 장비 알려줘") == ["71800"]
        assert tools.find_inventory_models(ctx, "7180(II) 장비 알려줘") == ["7180(II)"]

        result = tools.execute(ctx, "search_devices_org", {"models": ["7180"], "limit": 1})
        assert result["status"] == "OK"
        assert result["total_count"] == 2
        assert result["total_device_count"] == 7
        assert len(result["records"]) == 1
        assert result["records"][0]["device_count"] == 6
        assert len(result["records"][0]["devices"]) == 5
        assert all(item["model"] == "생화학분석기, 7180(E+ID" for item in result["records"][0]["devices"])

        similar = tools.execute(ctx, "search_devices_org", {"models": ["71800"]})
        assert similar["total_device_count"] == 1
        assert similar["records"][0]["devices"][0]["model"] == "71800"


def test_model_number_is_neither_a_quantity_nor_a_partial_match():
    user_designation = verifier.verify("장비 모델 7180 관련 안내입니다.", {}, model_mentions=["7180"])
    assert user_designation["status"] == "PASS"

    evidence = {"profile": {"records": [{"model": "생화학분석기, 7180(E+ID"}]}}
    approved_designation = verifier.verify("7180 장비에 대해 안내합니다.", evidence)
    assert approved_designation["status"] == "PASS"

    for unsupported_text in ("71800 장비에 대해 안내합니다.",
                             "7180 장비의 설치 수량은 7180 대입니다.",
                             "7180 장비의 설치 수량은 7180대입니다."):
        result = verifier.verify(unsupported_text, evidence, conversational=True, model_mentions=["7180"])
        assert result["status"] == "WARN"
        assert len(result["unknown_numbers"]) == 1
