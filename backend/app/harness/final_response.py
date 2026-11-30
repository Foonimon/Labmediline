"""Grounded AI final-response contract for A33-T02.

The model authors prose and analysis. The server binds each asserted company fact to
one executed result, record identity, field path and exact value. This is a bounded
verification contract, not a proof of arbitrary natural-language entailment.
"""
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import claims, verifier

class ResponseClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")
    claim_id: str = Field(pattern=r"^C[1-9][0-9]{0,2}$")
    kind: Literal["ROW_FIELD", "RESULT_FIELD", "ABSENCE"]
    evidence_ref: str = Field(min_length=1, max_length=128)
    record_id_field: str | None = Field(default=None, max_length=64)
    record_id: str | None = Field(default=None, max_length=256)
    field_path: str = Field(min_length=1, max_length=128)
    value: Any = None
    statement: str = Field(min_length=3, max_length=800)

class ResponseSegment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["FACT", "REPORTED", "OCR_CANDIDATE", "ANALYSIS",
                  "GENERAL_TECHNICAL", "UNCONFIRMED", "LIMITATION", "FOLLOW_UP"]
    text: str = Field(min_length=2, max_length=1200)
    claim_id: str | None = None
    basis_claim_ids: list[str] = Field(default_factory=list, max_length=12)
    analysis_type: Literal["COMPARISON", "INFERENCE"] | None = None

class FinalResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    objective: str = Field(min_length=1, max_length=500)
    claims: list[ResponseClaim] = Field(default_factory=list, max_length=40)
    segments: list[ResponseSegment] = Field(min_length=1, max_length=32)
    completion_status: Literal["COMPLETED", "PARTIAL", "NO_RESULTS"]

SOURCE_SCOPES = ("AUTO", "COMPANY_DB_ONLY", "SERVICE_REPORTS_ONLY",
                 "ATTACHMENTS_ONLY", "WEB_ONLY", "CONFLICT")

def source_scope(text: str) -> str:
    """Recognize explicit source-only restrictions; never infer ordinary work intent."""
    t = str(text or "")
    found = []
    patterns = (
        ("WEB_ONLY", r"(?:웹|web)\s*검색\s*만|(?:웹|외부)\s*(?:자료|출처)\s*만"),
        ("COMPANY_DB_ONLY", r"(?:회사|내부)\s*(?:DB|데이터베이스)\s*만"),
        ("ATTACHMENTS_ONLY", r"첨부(?:파일)?\s*(?:원본\s*)?만|첨부\s*원본만"),
        ("SERVICE_REPORTS_ONLY", r"(?:기존\s*)?서비스\s*리포트\s*만|서비스리포트만"),
    )
    for scope, pattern in patterns:
        if re.search(pattern, t, re.I):
            found.append(scope)
    if len(found) > 1:
        return "CONFLICT"
    return found[0] if found else "AUTO"

# 출처 범위 정책: 등록된 도구마다 출처 분류를 명시한다. 분류되지 않은 신규 도구(예: 향후 web_search)는
# 출처 제한 요청에서 자동으로 차단된다(fail closed). 신규 도구 등록 시 이 표를 함께 갱신해야 한다.
TOOL_SOURCE_CLASS = {
    "resolve_customer": "COMPANY_DB_IDENTITY",
    "list_devices": "COMPANY_DB_IDENTITY",
    "get_customer_profile": "COMPANY_DB",
    "search_devices_org": "COMPANY_DB",
    "get_org_summary": "COMPANY_DB",
    "get_qc_history": "COMPANY_DB",
    "get_cal_history": "COMPANY_DB",
    "search_service_history": "COMPANY_DB_SERVICE_REPORT",
    "search_failure_cases": "COMPANY_DB_SERVICE_REPORT",
    "get_service_report": "COMPANY_DB_SERVICE_REPORT",
    "prepare_visit": "COMPANY_DB",
    "search_consultations": "COMPANY_DB",
    "search_manuals": "COMPANY_DB",
    "get_team_members": "COMPANY_DB",
    "get_schedule": "COMPANY_DB",
    "get_schedule_event": "COMPANY_DB",
    "get_schedule_recommendation": "COMPANY_DB",
    "get_practical_tasks": "COMPANY_DB",
    "propose_schedule": "COMPANY_DB_PROPOSAL",
    "draft_master_change": "COMPANY_DB_PROPOSAL",
    "propose_record_registration": "COMPANY_DB_PROPOSAL",
    "get_session_attachments": "ATTACHMENT_OCR",
}

LIVE_TOOL_SOURCE_CLASS = {"apply_schedule": "COMPANY_DB"}


def tool_allowed(scope: str, tool: str) -> bool:
    """실행 허용. SERVICE_REPORTS_ONLY 에서도 거래처·장비 식별 도구는 대상 ID 확정용으로만 실행할 수 있다(인용 불가)."""
    cls = TOOL_SOURCE_CLASS.get(tool) or LIVE_TOOL_SOURCE_CLASS.get(tool)
    if scope == "AUTO":
        return True
    if scope == "COMPANY_DB_ONLY":
        return bool(cls) and cls.startswith("COMPANY_DB")
    if scope == "SERVICE_REPORTS_ONLY":
        return cls in ("COMPANY_DB_SERVICE_REPORT", "COMPANY_DB_IDENTITY")
    return False  # WEB_ONLY, ATTACHMENTS_ONLY, CONFLICT, 알 수 없는 범위

def tool_citable(scope: str, tool: str) -> bool:
    """최종 응답의 근거(answer_refs·claim evidence_ref)로 인용 가능한지."""
    cls = TOOL_SOURCE_CLASS.get(tool) or LIVE_TOOL_SOURCE_CLASS.get(tool)
    if scope == "AUTO":
        return True
    if scope == "COMPANY_DB_ONLY":
        return bool(cls) and cls.startswith("COMPANY_DB") and cls != "COMPANY_DB_PROPOSAL"
    if scope == "SERVICE_REPORTS_ONLY":
        return cls == "COMPANY_DB_SERVICE_REPORT"
    return False

def _path(obj, path):
    cur = obj
    parts = path.split(".")
    if not parts or len(parts) > 5:
        return False, None
    for part in parts:
        if isinstance(cur, dict):
            if part not in cur:
                return False, None
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit():
            i = int(part)
            if i < 0 or i >= len(cur) or i > 199:
                return False, None
            cur = cur[i]
        else:
            return False, None
    return True, cur

def _same(a, b):
    return type(a) is type(b) and a == b

def _value_text(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return ""
    return str(value).strip()

def _contains_value(text, value):
    raw = _value_text(value)
    if not raw:
        return False
    if raw.casefold() in text.casefold():
        return True
    aliases = {
        "APPROVED_MASTER": ("승인된 Master", "승인 장비"),
        "APPROVED": ("승인 완료", "승인된"),
        "UNVERIFIED": ("미검증", "검수 대기"),
        "PENDING": ("대기", "검수 대기"),
        "ACTIVE": ("활성", "사용 중"),
        "DISPOSED": ("폐기",),
        "APPLIED": ("적용", "반영", "저장"),
        "CREATE": ("등록",),
        "UPDATE": ("변경",),
        "CANCEL": ("취소",),
        "COMPLETED": ("완료",),
        "FAILED": ("실패",),
        "EMPTY": ("결과 없음", "조회되지 않음"),
        "NO_MATCH": ("일치 결과 없음", "검색 결과 없음"),
    }
    return any(x.casefold() in text.casefold() for x in aliases.get(raw.upper(), ()))

FIELD_LABELS = {
    "customer_name": ("거래처", "병원"),
    "customer": ("거래처", "병원"),
    "customer_id": ("거래처 ID",),
    "customer_region": ("지역",),
    "region": ("지역",),
    "device_id": ("장비 ID",),
    "model": ("모델", "기종"),
    "serial_no": ("시리얼", "S/N"),
    "status": ("상태",),
    "approval_status": ("검수 상태", "승인 상태"),
    "symptom": ("증상",),
    "suspected_cause": ("추정 원인", "의심 원인"),
    "confirmed_cause": ("확인된 원인", "확인 원인"),
    "action": ("조치", "수행한 조치"),
    "outcome": ("처리 결과", "결과"),
    "outcome_verification": ("해결 확인", "결과 확인", "검증 상태"),
    "follow_up": ("후속 조치", "후속"),
    "occurred_at": ("발생일", "서비스 날짜", "날짜"),
    "measured_at": ("측정일", "측정 날짜"),
    "performed_at": ("수행일", "Cal 날짜", "날짜"),
    "analyte": ("검사항목", "항목"),
    "value": ("측정값", "값"),
    "value_raw": ("측정값", "원본 측정값"),
    "unit": ("단위",),
    "level": ("Level", "레벨"),
    "lot": ("Lot",),
    "reference_low": ("하한", "참고 하한"),
    "reference_high": ("상한", "참고 상한"),
    "report_id": ("서비스리포트 ID", "리포트 ID"),
    "report_code": ("서비스리포트 코드", "리포트 코드"),
    "code": ("기록 코드", "서비스리포트 코드"),
    "source_document_id": ("원본 문서 ID", "원본 ID"),
    "source_type": ("자료 유형", "출처 유형"),
    "device_label": ("장비", "기종"),
    "device_count": ("장비 수", "장비 대수"),
    "devices": ("장비",),
    "customers": ("거래처 수",),
    "service_reports": ("서비스리포트 수", "서비스 기록 수"),
    "review_pending": ("검수 대기",),
    "master_change_pending": ("Master 변경 대기",),
    "total_count": ("전체 조회 건수", "전체 건수", "총 건수"),
    "total_device_count": ("장비 대수", "장비 수", "설치 대수", "보유 대수", "장비는", "장비가"),
    "title": ("제목",),
    "content": ("내용",),
    "excerpt": ("발췌 내용", "문서 내용"),
    "channel": ("채널",),
    "staff": ("직원", "담당자"),
    "task_id": ("업무 ID",),
    "event_id": ("일정 ID",),
    "operation": ("일정", "작업"),
    "start_date": ("시작일", "날짜"),
    "start_time": ("시작 시간", "시간"),
    "end_date": ("종료일",),
    "end_time": ("종료 시간",),
    "kind": ("유형",),
    "priority": ("우선순위",),
    "due_date": ("기한", "마감일"),
    "assignees": ("담당자",),
    "numerator": ("분자",),
    "denominator": ("분모",),
    "rate": ("비율", "비율값"),
    "count": ("건수", "수량"),
    "searched": ("검색 범위",),
    "shown": ("표시 건수", "반환 건수"),
}

ORG_DEVICE_CUSTOMER_COUNT_LABELS = ("거래처 수", "병원 수", "거래처는", "거래처가", "병원은", "병원이")


ID_FIELDS = {"customer_id", "device_id", "report_id", "qc_id", "cal_id",
             "event_id", "task_id", "consult_id", "knowledge_id",
             "document_id", "candidate_id", "source_document_id", "code"}

def _numeric_tokens(value):
    return set(re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?", str(value if value is not None else "")))

def _code_tokens(value):
    return set(re.findall(r"\b(?:SR|DOC|VF|CS)-\d{2,}\b", str(value or ""), re.I))

def _labels_match(statement, field_path, value, extra_labels=()):
    leaf = field_path.split(".")[-1]
    labels = FIELD_LABELS.get(leaf, ()) + extra_labels
    if re.fullmatch(r"assignees\.\d+\.name", field_path):
        labels = ("담당자", "담당")
    if not labels or not any(label.casefold() in statement.casefold() for label in labels):
        return False
    return _contains_value(statement, value)

def _typed_row_status(tool, result, row):
    """Reuse F05's full-row typed verifiers before accepting any individual field."""
    if tool == "get_qc_history":
        from .claims import QcClaim, verify_qc_claim
        try:
            data = {k: row[k] for k in QcClaim.model_fields}
        except KeyError:
            return {"status": "UNVERIFIED", "reason": "QC_ROW_INCOMPLETE"}
        return verify_qc_claim(data, {"qc_history": [result]})
    if tool == "get_cal_history":
        from .claims import CalClaim, verify_cal_claim
        try:
            data = {k: row[k] for k in CalClaim.model_fields}
        except KeyError:
            return {"status": "UNVERIFIED", "reason": "CAL_ROW_INCOMPLETE"}
        return verify_cal_claim(data, {"cal_history": [result]})
    if tool == "search_service_history":
        from .claims import ServiceReportClaim, verify_service_report_claim
        try:
            data = {k: row.get(k) for k in ServiceReportClaim.model_fields}
        except KeyError:
            return {"status": "UNVERIFIED", "reason": "SERVICE_REPORT_ROW_INCOMPLETE"}
        return verify_service_report_claim(data, {"service_history": [result]})
    if tool == "get_customer_profile":
        from .claims import DeviceClaim, verify_device_claim
        try:
            data = {k: row[k] for k in DeviceClaim.model_fields}
        except KeyError:
            return {"status": "UNVERIFIED", "reason": "DEVICE_ROW_INCOMPLETE"}
        return verify_device_claim(data, {"profile": result})
    return {"status": "NOT_APPLICABLE"}

def _source_type(tool, result, row=None):
    if tool == "search_consultations":
        return "STAFF_REPORTED"
    if tool == "get_session_attachments":
        return "OCR_CANDIDATE"
    if tool == "search_manuals":
        if row and row.get("approval_status") == "APPROVED":
            return "APPROVED_TECHNICAL"
        return "UNVERIFIED"
    if tool in ("search_failure_cases", "get_service_report"):  # 승인 사례·승인 리포트만 확정 사실, 나머지는 참고
        approved = (result.get("scope") or {}).get("approved_only") is True and (row or {}).get("review_status") == "APPROVED"
        return "COMPANY_FACT" if approved else "UNVERIFIED"
    if tool in ("get_qc_history", "get_cal_history", "search_service_history", "get_customer_profile"):
        checked = _typed_row_status(tool, result, row or {})
        return "COMPANY_FACT" if checked.get("status") == "VERIFIED" else "UNVERIFIED"
    if tool in ("list_devices", "search_devices_org"):
        if tool == "list_devices" and row and row.get("approval_status") != "APPROVED_MASTER":
            return "UNVERIFIED"
        return "COMPANY_FACT"
    if tool == "get_org_summary":
        return "SQL_CALCULATION"
    if tool in ("get_schedule", "get_schedule_event", "get_team_members",
                "get_schedule_recommendation", "get_practical_tasks"):
        return "COMPANY_FACT"
    if tool == "apply_schedule":
        return "COMPANY_FACT" if row and row.get("status") == "APPLIED" else "UNVERIFIED"
    if tool == "resolve_customer":
        return "UNVERIFIED"
    return "UNVERIFIED"

def _result_map(results):
    return {x["ref"]: x for x in results if isinstance(x, dict) and isinstance(x.get("ref"), str)}

def _analysis_guard(segment, claim_results, claim_models):
    ids = segment.basis_claim_ids
    if not ids or len(ids) != len(set(ids)) or any(i not in claim_results for i in ids):
        return "ANALYSIS_BASIS_MISSING"
    if any(claim_results[i]["status"] != "VERIFIED" for i in ids):
        return "ANALYSIS_BASIS_UNVERIFIED"
    basis = [claim_models[i] for i in ids]
    allowed_numbers = set()
    allowed_codes = set()
    allowed_values = []
    for c in basis:
        allowed_values.append(c["value"])
        allowed_numbers |= _numeric_tokens(c["value"])
        allowed_codes |= _code_tokens(c["value"])
    if not _numeric_tokens(segment.text) <= allowed_numbers:
        return "ANALYSIS_UNBOUND_NUMBER"
    if not _code_tokens(segment.text) <= allowed_codes:
        return "ANALYSIS_UNBOUND_RECORD_CODE"
    if segment.analysis_type == "COMPARISON":
        if len(basis) < 2 or len({c["field_path"] for c in basis}) != 1:
            return "COMPARISON_FIELD_MISMATCH"
        # 같은 레코드(또는 같은 결과 필드)를 두 번 인용한 '비교'는 비교가 아니다.
        if len({c["record_key"] for c in basis}) != len(basis):
            return "COMPARISON_SAME_RECORD"
        owners = [c.get("customer") for c in basis]
        if re.search(r"다른\s*(?:거래처|병원)|타\s*(?:거래처|병원)|(?:거래처|병원)\s*간", segment.text):
            if any(o is None for o in owners) or len(set(owners)) < 2:
                return "COMPARISON_CROSS_CUSTOMER_UNSUPPORTED"
        if re.search(r"(?:같은|동일)\s*(?:거래처|병원)", segment.text):
            if any(o is None for o in owners) or len(set(owners)) != 1:
                return "COMPARISON_SAME_CUSTOMER_UNSUPPORTED"
        values = [c["value"] for c in basis]
        equal = all(_same(values[0], v) for v in values[1:])
        if equal and not re.search(r"동일|같은|일치", segment.text):
            return "COMPARISON_EQUALITY_MISMATCH"
        if not equal and not re.search(r"다르|차이|상이", segment.text):
            return "COMPARISON_DIFFERENCE_MISMATCH"
        label = FIELD_LABELS.get(basis[0]["field_path"].split(".")[-1], ())
        if not any(x.casefold() in segment.text.casefold() for x in label):
            return "COMPARISON_LABEL_MISSING"
    elif segment.analysis_type == "INFERENCE":
        if not re.search(r"추정|가능성|가설|단정할 수 없|확정할 수 없|확인되지 않|판단하기 어렵", segment.text):
            return "INFERENCE_NOT_QUALIFIED"
    else:
        return "ANALYSIS_TYPE_MISSING"
    # A service action is not proof of causality or resolution; absence of a later
    # report is not proof of no recurrence.
    if re.search(r"재발(?:하지|이 없|은 없|하지 않)|재발 없음", segment.text):
        if not re.search(r"재발.*(?:미확인|확인되지 않|판단할 수 없|알 수 없)", segment.text):
            return "RECURRENCE_ABSENCE_UNSUPPORTED"
    causal = re.search(r"때문에|원인으로 작용|원인이다|원인으로 판단|조치로 해결|교체로 해결|해결했다|해결되었다|해결됐다|개선했다|개선되었다", segment.text)
    causal_limit = re.search(r"인과관계.*(?:확인되지 않|단정할 수 없)|원인.*(?:확정할 수 없|단정할 수 없|미확인|확인되지 않)", segment.text)
    if causal and not causal_limit:
        return "CAUSAL_ATTRIBUTION_UNSUPPORTED"
    if re.search(r"해결(?:되었|됐|됨|했다|했습니다)", segment.text) and not re.search(r"해결.*(?:미확인|확인되지 않|단정할 수 없|확정할 수 없)", segment.text):
        if not any(c["field_path"].split(".")[-1] == "outcome_verification" for c in basis):
            return "RESOLUTION_NOT_VERIFIED"
    return None

def verify(payload, *, results, answer_refs, source_scope, execution_status,
           requested_count=None, returned_count=0):
    """Return verified prose only; invalid model prose is never returned to callers."""
    try:
        response = payload if isinstance(payload, FinalResponse) else FinalResponse.model_validate(payload)
    except (ValidationError, TypeError, ValueError):
        return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_SCHEMA_INVALID"}
    if source_scope in ("WEB_ONLY", "ATTACHMENTS_ONLY", "CONFLICT"):
        return {"status": "BLOCKED", "reason": "SOURCE_SCOPE_UNAVAILABLE"}
    mapping = _result_map(results)
    refs = set(answer_refs)
    if not refs or not refs <= set(mapping):
        return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_RESULT_REF_INVALID"}
    selected = [mapping[x] for x in answer_refs]
    # answer_refs 는 '실행된 결과 전부'를 포함해야 하므로(숨김 금지) 실행 허용 여부만 본다.
    # 출처 전용 요청의 인용 제한은 아래 claim 단위(evidence_ref)로 적용한다.
    for item in selected:
        if not tool_allowed(source_scope, item["tool"]):
            return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_SOURCE_SCOPE_VIOLATION"}
        if item["result"].get("status") not in ("OK", "EMPTY", "NO_MATCH"):
            return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_TOOL_NOT_SUCCESSFUL"}
    expected_completion = {"COMPLETED": "COMPLETED", "PARTIAL": "PARTIAL", "NO_RESULTS": "NO_RESULTS"}.get(execution_status)
    if expected_completion != response.completion_status:
        return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_COMPLETION_MISMATCH"}

    claim_results = {}
    claim_models = {}
    for c in response.claims:
        if c.claim_id in claim_results or c.evidence_ref not in refs:
            return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_CLAIM_REF_INVALID"}
        item = mapping[c.evidence_ref]
        result = item["result"]
        tool = item["tool"]
        if not tool_citable(source_scope, tool):
            return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_CLAIM_SOURCE_SCOPE_VIOLATION"}
        # 빈 결과에서도 결과 수준 필드(total_count 등 SQL 사실)는 인용 가능. 행 단위 주장은 실제 행이 있어야 한다.
        if result.get("status") != "OK" and not (c.kind == "RESULT_FIELD" and result.get("status") in ("EMPTY", "NO_MATCH")):
            return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_CLAIM_SOURCE_EMPTY"}
        if c.kind == "ROW_FIELD":
            if not c.record_id_field or c.record_id_field not in ID_FIELDS or not c.record_id:
                return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_RECORD_ID_INVALID"}
            rows = [r for r in result.get("records", [])
                    if isinstance(r, dict) and str(r.get(c.record_id_field)) == c.record_id]
            if len(rows) != 1:
                return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_RECORD_NOT_FOUND"}
            row = rows[0]
            exists, actual = _path(row, c.field_path)
            if not exists:
                return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_FIELD_NOT_RETURNED"}
            if actual is None or isinstance(actual, (dict, list)) or not _same(actual, c.value):
                return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_FIELD_VALUE_MISMATCH"}
            source_type = _source_type(tool, result, row)
            typed = _typed_row_status(tool, result, row)
            if typed.get("status") == "CONTRADICTED":
                return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_TYPED_CLAIM_CONTRADICTED"}
            if typed.get("status") == "UNVERIFIED":
                source_type = "UNVERIFIED"
            if tool == "search_service_history" and (result.get("scope") or {}).get("approved_only") is not True:
                source_type = "UNVERIFIED"
            if tool in ("get_qc_history", "get_cal_history") and row.get("approval_status") != "APPROVED":
                source_type = "UNVERIFIED"
            if not _labels_match(c.statement, c.field_path, c.value):
                return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_SEMANTIC_LABEL_OR_VALUE_MISMATCH"}
            allowed_num = _numeric_tokens(c.value)
            allowed_codes = _code_tokens(c.value)
            statement = c.statement
            if c.field_path == "model" and isinstance(c.value, str):
                statement = verifier.mask_model_designations(statement, [c.value])
                allowed_num = set()
            if not _numeric_tokens(statement) <= allowed_num or not _code_tokens(c.statement) <= allowed_codes:
                return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_UNBOUND_NUMBER_OR_CODE"}
            claim_status = "VERIFIED" if source_type in ("COMPANY_FACT", "SQL_CALCULATION", "APPROVED_TECHNICAL") else "UNVERIFIED"
            reason = None if claim_status == "VERIFIED" else "SOURCE_NOT_APPROVED_OR_INDEPENDENTLY_VERIFIED"
        elif c.kind == "RESULT_FIELD":
            if c.record_id_field is not None or c.record_id is not None:
                return {"status": "BLOCKED", "reason": "RESULT_FIELD_MUST_NOT_CLAIM_RECORD_ID"}
            exists, actual = _path(result, c.field_path)
            if not exists or not _same(actual, c.value):
                return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_RESULT_FIELD_MISMATCH"}
            leaf = c.field_path.split(".")[-1]
            count_labels = ()
            statement = c.statement
            is_inventory_count = tool == "search_devices_org" and c.field_path in ("total_count", "total_device_count")
            if is_inventory_count:
                if leaf == "total_count":
                    count_labels = ORG_DEVICE_CUSTOMER_COUNT_LABELS
                models = (result.get("scope") or {}).get("models") or []
                statement = verifier.mask_model_designations(statement, models)
            if not _labels_match(statement, leaf, c.value, count_labels):
                return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_SEMANTIC_LABEL_OR_VALUE_MISMATCH"}
            numbers = _numeric_tokens(statement)
            allowed_numbers = _numeric_tokens(c.value)
            if not numbers <= allowed_numbers or (is_inventory_count and numbers != allowed_numbers):
                return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_UNBOUND_NUMBER"}
            source_type = "SQL_CALCULATION" if leaf in ("total_count", "total_device_count", "customers", "devices", "service_reports", "device_count", "review_pending", "master_change_pending") else "COMPANY_FACT"
            claim_status = "VERIFIED"
            reason = None
        else:  # ABSENCE: only a returned null/empty field, never "no record exists".
            if not c.record_id_field or c.record_id_field not in ID_FIELDS or not c.record_id:
                return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_ABSENCE_ID_INVALID"}
            rows = [r for r in result.get("records", [])
                    if isinstance(r, dict) and str(r.get(c.record_id_field)) == c.record_id]
            if len(rows) != 1:
                return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_ABSENCE_RECORD_NOT_FOUND"}
            exists, actual = _path(rows[0], c.field_path)
            if not exists or actual not in (None, "") or c.value is not None:
                return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_ABSENCE_NOT_PROVEN"}
            labels = FIELD_LABELS.get(c.field_path.split(".")[-1], ())
            if (not any(x.casefold() in c.statement.casefold() for x in labels)
                    or not re.search(r"미확인|기록되지 않|확인되지 않|알 수 없", c.statement)):
                return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_ABSENCE_SEMANTICS_INVALID"}
            source_type, claim_status, reason = "UNCONFIRMED", "UNVERIFIED", "SOURCE_FIELD_EMPTY"
        claim_results[c.claim_id] = {"claim_id": c.claim_id, "status": claim_status,
            "source_type": source_type, "evidence_ref": c.evidence_ref,
            "record_id": c.record_id, "field_path": c.field_path, "reason": reason}
        owner_row = rows[0] if c.kind in ("ROW_FIELD", "ABSENCE") else None
        owner = None
        if owner_row is not None:
            owner = owner_row.get("customer_id") or owner_row.get("customer_name") or owner_row.get("customer")
        claim_models[c.claim_id] = {"field_path": c.field_path, "value": c.value,
                                    "source_type": source_type, "kind": c.kind,
                                    "record_key": (c.evidence_ref, c.record_id_field, c.record_id) if c.kind != "RESULT_FIELD" else (c.evidence_ref, c.field_path),
                                    "customer": str(owner) if owner is not None else None}

    used_claims = []
    answer_lines = []
    analyses = []
    unconfirmed = []
    limitations = []
    follow_up = []
    for seg in response.segments:
        if seg.kind in ("FACT", "REPORTED", "OCR_CANDIDATE"):
            if not seg.claim_id or seg.basis_claim_ids or seg.claim_id not in claim_results:
                return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_SEGMENT_CLAIM_INVALID"}
            cr = claim_results[seg.claim_id]
            cm = claim_models[seg.claim_id]
            claim = next(x for x in response.claims if x.claim_id == seg.claim_id)
            if seg.text != claim.statement:
                return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_STATEMENT_MISMATCH"}
            if seg.kind == "FACT" and cr["status"] != "VERIFIED":
                return {"status": "BLOCKED", "reason": "UNVERIFIED_FACT_CANNOT_BE_CONFIRMED"}
            if seg.kind == "REPORTED" and cr["source_type"] != "STAFF_REPORTED":
                return {"status": "BLOCKED", "reason": "REPORTED_SOURCE_TYPE_MISMATCH"}
            if seg.kind == "OCR_CANDIDATE" and cr["source_type"] != "OCR_CANDIDATE":
                return {"status": "BLOCKED", "reason": "OCR_SOURCE_TYPE_MISMATCH"}
            if seg.kind == "REPORTED":
                answer_lines.append("[직원 보고 · 미검증] " + seg.text)
            elif seg.kind == "OCR_CANDIDATE":
                answer_lines.append("[OCR 추출 후보 · 독립 검수 전] " + seg.text)
            else:
                answer_lines.append(seg.text)
            used_claims.append(seg.claim_id)
        elif seg.kind == "ANALYSIS":
            if seg.claim_id is not None:
                return {"status": "BLOCKED", "reason": "ANALYSIS_CANNOT_DECLARE_FACT_CLAIM"}
            why = _analysis_guard(seg, claim_results, claim_models)
            if why:
                return {"status": "BLOCKED", "reason": why}
            checked = verifier.verify("[AI 추론] " + seg.text, {}, conversational=True)
            if checked["status"] != "PASS":
                return {"status": "BLOCKED", "reason": "ANALYSIS_VERIFIER_BLOCKED"}
            answer_lines.append("[AI 분석/추론] " + seg.text)
            analyses.append({"status": "NOT_APPLICABLE", "basis_claim_ids": seg.basis_claim_ids})
        elif seg.kind == "GENERAL_TECHNICAL":
            if seg.claim_id is not None or seg.basis_claim_ids or source_scope in ("COMPANY_DB_ONLY", "SERVICE_REPORTS_ONLY"):
                return {"status": "BLOCKED", "reason": "GENERAL_TECHNICAL_SOURCE_SCOPE_VIOLATION"}
            text = "[일반 기술 설명] " + seg.text
            checked = verifier.verify(text, {}, conversational=True)
            if checked["status"] != "PASS" or any(_value_text(c["value"]) and _value_text(c["value"]).casefold() in seg.text.casefold()
                                                   for c in claim_models.values()):
                return {"status": "BLOCKED", "reason": "GENERAL_TECHNICAL_VERIFICATION_FAILED"}
            answer_lines.append(text)
        elif seg.kind == "UNCONFIRMED":
            if seg.claim_id is not None:
                if seg.claim_id not in claim_results or claim_results[seg.claim_id]["status"] != "UNVERIFIED":
                    return {"status": "BLOCKED", "reason": "UNCONFIRMED_CLAIM_INVALID"}
                claim = next(x for x in response.claims if x.claim_id == seg.claim_id)
                if seg.text != claim.statement:
                    return {"status": "BLOCKED", "reason": "UNCONFIRMED_STATEMENT_MISMATCH"}
                used_claims.append(seg.claim_id)
            elif seg.basis_claim_ids and any(x not in claim_results for x in seg.basis_claim_ids):
                return {"status": "BLOCKED", "reason": "UNCONFIRMED_BASIS_INVALID"}
            if seg.basis_claim_ids and not seg.claim_id:
                allowed = set()
                for x in seg.basis_claim_ids:
                    if claim_results[x]["status"] != "VERIFIED":
                        return {"status": "BLOCKED", "reason": "UNCONFIRMED_BASIS_NOT_VERIFIED"}
                    allowed |= _numeric_tokens(claim_models[x]["value"])
                if not _numeric_tokens(seg.text) <= allowed:
                    return {"status": "BLOCKED", "reason": "UNCONFIRMED_UNBOUND_NUMBER"}
            if not re.search(r"미확인|확인되지 않|판단할 수 없|알 수 없|기록되지 않", seg.text):
                return {"status": "BLOCKED", "reason": "UNCONFIRMED_LABEL_MISSING"}
            answer_lines.append("[미확인] " + seg.text)
            unconfirmed.append({"status": "UNVERIFIED"})
        elif seg.kind == "LIMITATION":
            if seg.claim_id is not None or seg.basis_claim_ids or _numeric_tokens(seg.text) or _code_tokens(seg.text):
                return {"status": "BLOCKED", "reason": "LIMITATION_UNBOUND_FACT"}
            answer_lines.append("[검색/실행 제한] " + seg.text)
            limitations.append(seg.text)
        else:  # FOLLOW_UP
            if seg.claim_id is not None or seg.basis_claim_ids or _numeric_tokens(seg.text) or _code_tokens(seg.text):
                return {"status": "BLOCKED", "reason": "FOLLOW_UP_UNBOUND_FACT"}
            answer_lines.append("[후속 확인] " + seg.text)
            follow_up.append(seg.text)

    if sorted(used_claims) != sorted(x.claim_id for x in response.claims):
        return {"status": "BLOCKED", "reason": "FINAL_RESPONSE_UNUSED_OR_DUPLICATE_CLAIM"}
    if execution_status == "PARTIAL" and not limitations:
        return {"status": "BLOCKED", "reason": "PARTIAL_RESULT_LIMITATION_MISSING"}
    if execution_status == "NO_RESULTS" and not limitations and not unconfirmed:
        return {"status": "BLOCKED", "reason": "EMPTY_RESULT_LIMITATION_MISSING"}

    final = next((x for x in selected if x["ref"] == results[-1]["ref"]), selected[-1])
    r = final["result"]
    total = r.get("total_count")
    shown = len(r.get("records") or [])
    if type(total) is int and total > shown:
        if requested_count and returned_count >= requested_count:
            answer_lines.append(f"[조회 범위] 전체 검색 결과 {total}건 중 요청한 {returned_count}건을 표시했습니다.")
        else:
            answer_lines.append(f"[조회 범위] 전체 검색 결과 {total}건 중 {shown}건만 반환되었습니다.")
    applied = final["tool"] == "apply_schedule" and bool(r.get("records")) and all(
        row.get("status") == "APPLIED" for row in r["records"]
    )
    if applied:
        answer_lines.append("[업무 완료 여부] 일정 변경이 저장되었습니다.")
    elif execution_status == "NO_RESULTS":
        answer_lines.append("[조회 상태] 도구 실행은 완료했으나 요청 범위에서 일치하는 결과가 없습니다.")
    elif execution_status == "PARTIAL":
        answer_lines.append("[조회 상태] 일부 결과만 확보했습니다. 전체 결과로 간주하지 않습니다.")
    else:
        answer_lines.append("[조회 상태] 요청한 조회 작업이 실행되었습니다.")
    if not applied:
        answer_lines.append("[업무 완료 여부] 조회 실행 완료 · 실제 쓰기 작업은 수행하지 않았습니다.")
    claim_status = ("UNVERIFIED" if any(x["status"] == "UNVERIFIED" for x in claim_results.values())
                    else "VERIFIED" if claim_results else "NOT_APPLICABLE")
    return {"status": "PASS", "answer": "\n\n".join(answer_lines),
            "objective": response.objective, "completion_status": response.completion_status,
            "claim_status": claim_status, "claims": list(claim_results.values()),
            "analyses": analyses, "unconfirmed": unconfirmed, "limitations": limitations,
            "follow_up": follow_up,
            "semantic_scope": "STRUCTURED_SOURCE_RECORD_FIELD_AND_LABEL_CHECK; arbitrary paraphrase is not fully machine-verifiable"}
