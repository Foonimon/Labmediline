"""Source-bound QC claim contract. A complete row, not a bag of numeric tokens."""
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, ValidationError


class QcClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")
    qc_id: str
    customer_id: str
    device_id: str
    model: str
    serial_no: str
    analyte: str
    value: Decimal
    unit: str
    measured_at: str
    lot: str | None
    level: str | None
    source_document_id: str
    approval_status: str
    report_code: str | None


def approved_rows(evidence):
    for group in evidence.get("qc_history") or []:
        if group.get("status") != "OK" or not (group.get("scope") or {}).get("approved_only"):
            continue
        for row in group.get("records") or []:
            if row.get("approval_status") != "APPROVED":
                continue
            try:
                claim = QcClaim.model_validate({k: row[k] for k in QcClaim.model_fields})
            except (ValidationError, KeyError):
                continue
            if all((claim.qc_id, claim.customer_id, claim.device_id, claim.model, claim.serial_no,
                    claim.analyte, claim.unit, claim.measured_at, claim.source_document_id)) and claim.value.is_finite():
                yield claim


def verify_qc_claim(data, evidence):
    try:
        claim = QcClaim.model_validate(data)
    except ValidationError:
        return {"status": "UNVERIFIED", "reason": "INCOMPLETE_OR_INVALID_CLAIM"}
    rows = [r for r in approved_rows(evidence) if r.qc_id == claim.qc_id]
    if not rows:
        return {"status": "UNVERIFIED", "reason": "APPROVED_SOURCE_NOT_FOUND"}
    if len(rows) != 1:
        return {"status": "UNVERIFIED", "reason": "AMBIGUOUS_SOURCE"}
    row = rows[0]
    mismatches = [k for k in QcClaim.model_fields if getattr(claim,k) != getattr(row,k)]
    if mismatches:
        return {"status": "CONTRADICTED", "fields": mismatches, "qc_id": claim.qc_id}
    return {"status": "VERIFIED", "claim": row.model_dump(mode="json"), "text": render_qc_claim(row)}


def render_qc_claim(row: QcClaim):
    # The answer is built from the verified row, never from model prose.
    val = format(row.value, "f")
    return (f"[승인 QC] 거래처 ID {row.customer_id} | 장비 {row.model} / S/N {row.serial_no} | "
            f"{row.measured_at} | {row.analyte} {val} {row.unit} | Lot {row.lot or '미기재'} | "
            f"Level {row.level or '미기재'} | QC ID {row.qc_id} | 원본 {row.source_document_id} | "
            f"리포트 {row.report_code or '미기재'}")


def verified_qc_lines(evidence):
    return {render_qc_claim(r):r.model_dump(mode="json") for r in approved_rows(evidence)}

class CalClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cal_id: str
    customer_id: str
    device_id: str
    model: str
    serial_no: str
    analyte: str
    performed_at: str
    lot: str | None
    result: str
    source_document_id: str
    approval_status: str
    report_code: str | None


def approved_cal_rows(evidence):
    for group in evidence.get("cal_history") or []:
        if group.get("status") != "OK" or not (group.get("scope") or {}).get("approved_only"):
            continue
        for row in group.get("records") or []:
            try:
                claim = CalClaim.model_validate({k: row[k] for k in CalClaim.model_fields})
            except (ValidationError, KeyError):
                continue
            if claim.approval_status == "APPROVED" and all(
                getattr(claim, k) for k in CalClaim.model_fields if k not in ("lot", "report_code")
            ):
                yield claim


def render_cal_claim(row):
    return (f"[승인 Cal] 거래처 ID {row.customer_id} | 장비 {row.model} / S/N {row.serial_no} | "
            f"{row.performed_at} | {row.analyte} | Lot {row.lot or '미기재'} | 결과 {row.result} | "
            f"Cal ID {row.cal_id} | 원본 {row.source_document_id} | 리포트 {row.report_code or '미기재'}")


def verify_cal_claim(data, evidence):
    try:
        claim = CalClaim.model_validate(data)
    except ValidationError:
        return {"status": "UNVERIFIED", "reason": "INCOMPLETE_OR_INVALID_CLAIM"}
    rows = [r for r in approved_cal_rows(evidence) if r.cal_id == claim.cal_id]
    if len(rows) != 1:
        return {"status": "UNVERIFIED", "reason": "SOURCE_MISSING_OR_AMBIGUOUS"}
    row = rows[0]
    mismatches = [k for k in CalClaim.model_fields if getattr(claim,k) != getattr(row,k)]
    if mismatches:
        return {"status": "CONTRADICTED", "fields": mismatches}
    return {"status": "VERIFIED", "claim": row.model_dump(mode="json"), "text": render_cal_claim(row)}


def verified_cal_lines(evidence):
    return {render_cal_claim(r): r.model_dump(mode="json") for r in approved_cal_rows(evidence)}


class StatsClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str
    metric: str
    numerator: int
    denominator: int
    rate: Decimal | None


def _stats_sources(evidence):
    cb = evidence.get("cbr") or {}
    if (cb.get("status") != "COMPLETED" or (cb.get("validation") or {}).get("status") != "PASS"
            or not (cb.get("scope") or {}).get("approved_only") or not cb.get("request_id")):
        return
    for metric, group, nk, dk in (("resolution_rate", "resolution", "resolved", "confirmed"),
                                  ("recurrence_rate", "recurrence", "recurred", "eligible")):
        row = (cb.get("stats") or {}).get(group) or {}
        n, d = row.get(nk), row.get(dk)
        if type(n) is not int or type(d) is not int or not 0 <= n <= d:
            continue
        expected = Decimal(n) / Decimal(d) if d else None
        try:
            stored = Decimal(str(row["rate"])) if row["rate"] is not None else None
        except (ArithmeticError, KeyError, ValueError):
            continue
        if expected is None:
            if stored is not None:
                continue
        elif stored is None or not stored.is_finite() or abs(expected-stored) > Decimal("1e-12"):
            continue
        yield StatsClaim(request_id=cb["request_id"], metric=metric, numerator=n, denominator=d, rate=expected)


def render_stats_claim(row):
    label = "해결률(결과 확인 사례 기준)" if row.metric == "resolution_rate" else "재발률(관찰 적격 해결 사례 기준)"
    rate = f"{row.rate*100:.2f}%" if row.rate is not None else "산정 불가"
    return f"[검증 통계] {label}: {row.numerator}/{row.denominator} = {rate} | 분석 ID {row.request_id}"


def verify_stats_claim(data, evidence):
    try:
        claim = StatsClaim.model_validate(data)
    except ValidationError:
        return {"status": "UNVERIFIED", "reason": "INCOMPLETE_OR_INVALID_CLAIM"}
    rows = [r for r in _stats_sources(evidence) if r.request_id == claim.request_id]
    if not rows:
        return {"status": "UNVERIFIED", "reason": "VERIFIED_SQL_SOURCE_NOT_FOUND"}
    row = next((r for r in rows if r.metric == claim.metric), None)
    if row is None:
        return {"status": "UNVERIFIED", "reason": "METRIC_NOT_AVAILABLE"}
    mismatches = [k for k in ("numerator","denominator") if getattr(claim,k) != getattr(row,k)]
    if (claim.rate is None) != (row.rate is None) or (claim.rate is not None and row.rate is not None and
            (not claim.rate.is_finite() or abs(claim.rate-row.rate) > Decimal("1e-12"))):
        mismatches.append("rate")
    if mismatches:
        return {"status": "CONTRADICTED", "fields": mismatches}
    return {"status": "VERIFIED", "claim": row.model_dump(mode="json"), "text": render_stats_claim(row)}


def verified_stats_lines(evidence):
    return {render_stats_claim(r): r.model_dump(mode="json") for r in _stats_sources(evidence)}

# Generic source classes: never confuse an exact source binding with truth of
# an arbitrary natural-language inference.
class DeviceClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device_id: str
    customer_id: str
    customer_name: str
    model: str
    serial_no: str
    status: str
    source_candidate_id: str | None
    approval_status: str


def approved_device_rows(evidence):
    p=evidence.get("profile") or {}
    scope=p.get("scope") or {}
    if p.get("status")!="OK" or not scope.get("approved_only"):
        return
    for row in p.get("records") or []:
        try:
            c=DeviceClaim.model_validate({k:row[k] for k in DeviceClaim.model_fields})
        except (KeyError,ValidationError):
            continue
        if (c.approval_status=="APPROVED_MASTER" and c.customer_id==scope.get("customer_id")
                and all((c.device_id,c.customer_id,c.customer_name,c.model,c.serial_no,c.status))):
            yield c


def render_device_claim(row):
    return f"[승인 장비] {row.customer_name} | {row.model} | S/N {row.serial_no} | 상태 {row.status}"


def verify_device_claim(data,evidence):
    try:
        c=DeviceClaim.model_validate(data)
    except ValidationError:
        return {"status":"UNVERIFIED","reason":"INCOMPLETE_OR_INVALID_CLAIM"}
    rows=[r for r in approved_device_rows(evidence) if r.device_id==c.device_id]
    if len(rows)!=1:
        return {"status":"UNVERIFIED","reason":"APPROVED_SOURCE_MISSING_OR_AMBIGUOUS"}
    row=rows[0]
    diff=[k for k in DeviceClaim.model_fields if getattr(c,k)!=getattr(row,k)]
    if diff:
        return {"status":"CONTRADICTED","fields":diff}
    return {"status":"VERIFIED","claim":row.model_dump(mode="json"),"text":render_device_claim(row)}


def verified_device_lines(evidence):
    rows={}
    ambiguous=set()
    for r in approved_device_rows(evidence):
        line=render_device_claim(r)
        if line in rows:
            ambiguous.add(line)
        rows[line]=r.model_dump(mode="json")
    return {k:v for k,v in rows.items() if k not in ambiguous}


class ServiceReportClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")
    report_id: str
    code: str
    occurred_at: str
    customer_name: str
    customer_region: str | None = None
    device_label: str | None = None
    symptom: str
    suspected_cause: str | None = None
    confirmed_cause: str | None = None
    action: str
    outcome: str | None = None
    outcome_verification: str | None = None
    follow_up: str | None = None
    source_type: str
    source_document_id: str | None = None


def approved_service_rows(evidence):
    # This tool's result is already sourced from the legacy trusted() SQL path.
    # A32 RecordRegistration rows are deliberately not promoted by this verifier.
    for group in evidence.get("service_history") or []:
        if group.get("status") != "OK" or (group.get("scope") or {}).get("approved_only") is not True:
            continue
        for row in group.get("records") or []:
            try:
                claim = ServiceReportClaim.model_validate(row)
            except ValidationError:
                continue
            if all((claim.report_id, claim.code, claim.occurred_at, claim.customer_name,
                    claim.symptom, claim.action, claim.source_type)):
                yield claim


def render_service_report_claim(row):
    parts = [f"{row.customer_name} | {row.code} | {row.occurred_at}"]
    if row.device_label: parts.append(f"장비 {row.device_label}")
    parts.append(f"증상 {row.symptom}")
    if row.suspected_cause: parts.append(f"추정 원인 {row.suspected_cause}")
    if row.confirmed_cause: parts.append(f"확인 원인 {row.confirmed_cause}")
    parts.append(f"조치 {row.action}")
    if row.outcome: parts.append(f"결과 {row.outcome}")
    if row.outcome_verification: parts.append(f"해결 확인 {row.outcome_verification}")
    if row.follow_up: parts.append(f"후속 {row.follow_up}")
    return "[검증된 서비스리포트] " + " | ".join(parts)


def verify_service_report_claim(data, evidence):
    try:
        claim = ServiceReportClaim.model_validate(data)
    except ValidationError:
        return {"status": "UNVERIFIED", "reason": "INCOMPLETE_OR_INVALID_CLAIM"}
    rows = [r for r in approved_service_rows(evidence) if r.report_id == claim.report_id]
    if len(rows) != 1:
        return {"status": "UNVERIFIED", "reason": "TRUSTED_SERVICE_SOURCE_MISSING_OR_AMBIGUOUS"}
    row = rows[0]
    mismatches = [k for k in ServiceReportClaim.model_fields
                  if getattr(claim, k) != getattr(row, k)]
    if mismatches:
        return {"status": "CONTRADICTED", "fields": mismatches, "report_id": claim.report_id}
    return {"status": "VERIFIED", "claim": row.model_dump(mode="json"),
            "text": render_service_report_claim(row)}


def verified_service_lines(evidence):
    return {render_service_report_claim(r): r.model_dump(mode="json")
            for r in approved_service_rows(evidence)}


class ExternalQuote(BaseModel):
    model_config = ConfigDict(extra="forbid")
    web_source_id: str
    url: str
    quote: str


def verify_external_quote(data,evidence):
    try:
        c=ExternalQuote.model_validate(data)
    except ValidationError:
        return {"status":"UNVERIFIED","source_binding":"UNVERIFIED","reason":"INVALID_EXTERNAL_CLAIM"}
    web=evidence.get("web") or {}
    rows=[r for r in web.get("results",[]) if r.get("web_source_id")==c.web_source_id]
    if web.get("status")!="OK" or len(rows)!=1:
        return {"status":"UNVERIFIED","source_binding":"UNVERIFIED","reason":"EXTERNAL_SOURCE_MISSING"}
    row=rows[0]
    if web.get("is_mock") is not False or row.get("is_mock") is not False:
        return {"status":"UNVERIFIED","source_binding":"UNVERIFIED","reason":"MOCK_NOT_REAL_SOURCE"}
    if row.get("verification_status") in ("BLOCKED","CONFLICT") or row.get("injection_flags") or row.get("conflicts"):
        return {"status":"UNVERIFIED","source_binding":"UNVERIFIED","reason":"EXTERNAL_SOURCE_BLOCKED_OR_CONFLICT"}
    if c.url!=row.get("url") or not c.quote.strip() or c.quote not in (row.get("snippet") or ""):
        return {"status":"CONTRADICTED","source_binding":"CONTRADICTED","reason":"QUOTE_OR_URL_MISMATCH"}
    # Exact retrieved excerpt verified; its accuracy or applicability is not.
    return {"status":"UNVERIFIED","source_binding":"VERIFIED","claim":c.model_dump(mode="json"),
            "reason":"EXTERNAL_EXCERPT_ONLY"}


def verify_typed_claim(kind,data,evidence):
    check={"QC":verify_qc_claim,"CAL":verify_cal_claim,"STATISTICS":verify_stats_claim,
           "DEVICE":verify_device_claim,"SERVICE_REPORT":verify_service_report_claim,
           "EXTERNAL_QUOTE":verify_external_quote}.get(kind)
    if check:
        result=check(data,evidence)
        return result | {"source_type":"EXTERNAL_SOURCE" if kind=="EXTERNAL_QUOTE" else "COMPANY_FACT"}
    if kind in ("GENERAL_TECHNICAL","AI_INFERENCE"):
        return {"status":"NOT_APPLICABLE","source_type":kind,"reason":"NOT_A_COMPANY_DB_FACT"}
    return {"status":"UNVERIFIED","source_type":"UNKNOWN","reason":"UNSUPPORTED_CLAIM_TYPE"}
