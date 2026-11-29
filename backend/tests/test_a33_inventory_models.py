from uuid import uuid4

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.harness import final_response, tools, verifier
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


@pytest.mark.parametrize(("row_count", "device_count"), [(2, 7), (0, 0)])
def test_inventory_aggregate_claims_bind_model_and_count(row_count, device_count):
    statements = [
        ("total_count", row_count, f"7180 장비 보유 거래처 수는 {row_count}곳입니다."),
        ("total_device_count", device_count, f"7180 장비 대수는 {device_count}대입니다."),
    ]
    claims = [{"claim_id": f"C{i}", "kind": "RESULT_FIELD", "evidence_ref": "call:inventory",
               "field_path": field, "value": value, "statement": statement}
              for i, (field, value, statement) in enumerate(statements, 1)]
    segments = [{"kind": "FACT", "text": claim["statement"], "claim_id": claim["claim_id"]} for claim in claims]
    completion = "COMPLETED" if row_count else "NO_RESULTS"
    if not row_count:
        segments.append({"kind": "LIMITATION", "text": "조회 권한이 있는 현재 장비만 포함합니다."})
    result = {"status": "OK" if row_count else "NO_MATCH", "records": [{}] * row_count,
              "total_count": row_count, "total_device_count": device_count, "scope": {"models": ["7180"]}}
    kwargs = dict(results=[{"ref": "call:inventory", "tool": "search_devices_org", "result": result}],
                  answer_refs=["call:inventory"], source_scope="AUTO",
                  execution_status=completion, returned_count=row_count)
    response = {"objective": "보유 현황", "completion_status": completion, "claims": claims, "segments": segments}
    checked = final_response.verify(response, **kwargs)
    assert checked["status"] == "PASS", checked
    assert {claim["source_type"] for claim in checked["claims"]} == {"SQL_CALCULATION"}

    claims[1]["statement"] = segments[1]["text"] = "7180 장비 대수는 7180대입니다."
    assert final_response.verify(response, **kwargs)["status"] == "BLOCKED"
