"""F05 claim provenance, exact company binding and no general-knowledge overblock."""
import json
from app.harness import verifier, claims

def device_evidence():
    row={"device_id":"dev-A","customer_id":"customer-A","customer_name":"합성병원A",
         "model":"AFIAS-6","serial_no":"SYN-A","status":"ACTIVE","source_candidate_id":"cand-A",
         "approval_status":"APPROVED_MASTER"}
    other={**row,"device_id":"dev-B","serial_no":"SYN-B","model":"AU480"}
    return row,{"profile":{"status":"OK","scope":{"approved_only":True,"customer_id":"customer-A"},"records":[row,other]},
                "context":{"customer_name":"합성병원A"}}

def typed(kind,claim):
    return "[CLAIM] "+json.dumps({"kind":kind,"claim":claim},ensure_ascii=False)

def test_device_typed_claim_is_rendered_and_wrong_binding_blocked():
    row,ev=device_evidence()
    good=verifier.verify(typed("DEVICE",row),ev,conversational=True)
    assert good["status"]=="PASS" and good["claim_status"]=="VERIFIED"
    assert good["claims"][0]["source_type"]=="COMPANY_FACT"
    assert "[승인 장비]" in good["text"] and "SYN-A" in good["text"] and "[CLAIM]" not in good["text"]
    for k,v in (("model","AU480"),("serial_no","SYN-B"),("customer_id","customer-B"),
                ("status","DISPOSED"),("source_candidate_id","cand-B"),("approval_status","PENDING")):
        bad=verifier.verify(typed("DEVICE",{**row,k:v}),ev,conversational=True)
        assert bad["status"]=="WARN" and bad["claims"][0]["status"]=="CONTRADICTED"
    assert verifier.verify(typed("DEVICE",{**row,"device_id":"missing"}),ev,conversational=True)["status"]=="WARN"

def test_company_natural_language_is_not_automatically_verified():
    row,ev=device_evidence()
    out=verifier.verify("합성병원A는 AFIAS-6 장비를 보유합니다.",ev,conversational=True)
    assert out["status"]=="PASS" and out["claim_status"]=="UNVERIFIED"
    assert out["claims"][0]["source_type"]=="COMPANY_FACT"
    assert verifier.verify("장비 99 대.",{},conversational=True)["status"]=="WARN"

def test_general_and_inference_are_not_company_facts_or_overblocked():
    _,ev=device_evidence()
    out=verifier.verify("AFIAS-6의 일반적인 QC 원리는 표준물질을 사용하는 방법입니다.\n일반적으로 QC 예시로 10 mg/dL을 가정합니다.\nCal 결과를 확인해야 합니다.\n[AI 추론] 시약 열화 가능성을 점검하세요.",ev,conversational=True)
    assert out["status"]=="PASS" and out["claim_status"]=="NOT_APPLICABLE",out
    assert out["claims_by_source"]["GENERAL_TECHNICAL"]["NOT_APPLICABLE"]==3
    assert out["claims_by_source"]["AI_INFERENCE"]["NOT_APPLICABLE"]==1
    assert verifier.verify("[일반 설명] 합성병원A QC 측정값 10 mg/dL입니다.",ev,conversational=True)["status"]=="WARN"

def test_external_quote_binding_does_not_verify_truth_or_mock():
    quote={"web_source_id":"web-A","url":"https://example.invalid/manual","quote":"synthetic excerpt"}
    ev={"web":{"status":"OK","is_mock":False,"results":[{**quote,"snippet":"synthetic excerpt in source","is_mock":False,
                           "verification_status":"UNVERIFIED","injection_flags":[],"conflicts":[]}]}}
    result=verifier.verify(typed("EXTERNAL_QUOTE",quote),ev,conversational=True)
    assert result["status"]=="PASS" and result["claim_status"]=="UNVERIFIED"
    assert result["claims"][0]["source_binding"]=="VERIFIED" and result["claims"][0]["source_type"]=="EXTERNAL_SOURCE"
    assert "정확성 별도 확인" in result["text"]
    assert verifier.verify(typed("EXTERNAL_QUOTE",{**quote,"quote":"made up"}),ev,conversational=True)["status"]=="WARN"
    ev["web"]["is_mock"]=True
    assert verifier.verify(typed("EXTERNAL_QUOTE",quote),ev,conversational=True)["status"]=="WARN"

def test_malformed_and_unsupported_typed_claim_cannot_bypass():
    for raw in ('[CLAIM] {"kind":"GENERAL_TECHNICAL","claim":{"text":"거래처 999곳"}}','[CLAIM] {broken'):
        assert verifier.verify(raw,{},conversational=True)["status"]=="WARN"
