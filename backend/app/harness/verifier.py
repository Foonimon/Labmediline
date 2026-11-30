"""응답 검증기 (verifier-0.1.0): 모델/수동 응답의 수치·기록 ID 를 실제 조회 결과(evidence)와 대조.
근거 없는 수치·가짜 인용이 포함된 문장은 차단 표시한다."""
import json
import re

VERIFIER_VERSION = "verifier-0.4.0"
CODE_RE = re.compile(r"\b(?:SR|DOC|VF)-\d{2,}\b")
_QUANTITY_UNIT = r"(?:대|건|곳|개|회|명)(?:\b|입|이|가|은|는|를|을|의|로|라|씩|만|도|와|과|까지)"
NUM_RE = re.compile(rf"(?<![\w.])-?\d+(?:\.\d+)?(?:(?![\w.])|(?={_QUANTITY_UNIT}))")
_MODEL_BEFORE = re.compile(r"(?:모델(?:명)?|기종|히타치|hitachi)(?:은|는|이|가)?\s*:?\s*[\"'`*]*$", re.I)
_MODEL_AFTER = re.compile(r"^[\"'`*]*\s*(?:모델(?:명)?|기종|장비|보유(?:한|하는)?\s*(?:거래처|병원)|\(\s*S/?N\b)")  # '3100 (S/N …)' 장비 표기
_QUANTITY_AFTER = re.compile(rf"^[\"'`*]*\s*(?:{_QUANTITY_UNIT}|%|mg/dL|mg/L|mmol/L|µg/L|ng/mL|U/L)", re.I)


def _evidence_without_model_names(value, model_names: set[str]):
    if isinstance(value, list):
        return [_evidence_without_model_names(item, model_names) for item in value]
    if not isinstance(value, dict):
        return value
    filtered = {}
    for key, item in value.items():
        if key == "model" and isinstance(item, str):
            model_names.add(item)
        elif key == "models" and isinstance(item, list) and all(isinstance(name, str) for name in item):
            model_names.update(item)
        elif key == "device_label" and isinstance(item, str):
            continue  # Legacy display label combines model, serial number and punctuation.
        else:
            filtered[key] = _evidence_without_model_names(item, model_names)
    return filtered


def _evidence_tokens(evidence: dict, model_names: set[str]) -> tuple[set, set]:
    # Historical context, user/OCR reports and UI counters are not approved facts.
    trusted = {k:v for k,v in evidence.items() if k not in {"work_context","restored_context","context_window","attachments","draft","inbox","web"}}
    blob = json.dumps(_evidence_without_model_names(trusted, model_names), ensure_ascii=False)
    nums = set(NUM_RE.findall(blob))
    nums.update(re.findall(r"\d+(?:\.\d+)?", blob))
    return nums, set(CODE_RE.findall(blob))


def mask_model_designations(text: str, model_names) -> str:
    """Mask known model identifiers in place before looking for quantities."""
    if not model_names:
        return text
    from .tools import numeric_model_name

    literals = set()
    for name in model_names:
        if isinstance(name, str) and re.search(r"[0-9]", name):
            literals.add(name.strip())
            if (short := numeric_model_name(name)):
                literals.update((short, name.rsplit(",", 1)[-1].strip()))
    if not literals:
        return text
    alternatives = "|".join(re.escape(name) for name in sorted(literals, key=lambda name: (-len(name), name)))
    pattern = re.compile(rf"(?<![A-Za-z0-9_.-])(?:{alternatives})(?![A-Za-z0-9_-]|\.\d)", re.I)

    def mask(match):
        name = match.group()
        if name.isdecimal():
            before, after = text[:match.start()], text[match.end():]
            if _QUANTITY_AFTER.match(after) or not (_MODEL_BEFORE.search(before) or _MODEL_AFTER.match(after)):
                return name
        return " " * len(name)

    return pattern.sub(mask, text)


def entity_tokens(evidence: dict) -> set[str]:
    """회사 고유 대상(거래처명·장비 모델·S/N) 표기 — 이 표기가 들어간 문장의 근거 없는 수치는 회사 사실 주장으로 보고 차단."""
    toks = set()
    ctx = evidence.get("context") or {}
    for k in ("customer_name",):
        if ctx.get(k):
            toks.add(str(ctx[k]).split(" (")[0])
    for d in ((evidence.get("profile") or {}).get("records") or []):
        toks.add(str(d.get("serial_no") or ""))
        toks.add(str(d.get("model") or "").split(",")[-1].strip())
    for k in ("service_history", "consultations", "similar_cases"):
        for r in ((evidence.get(k) or {}).get("records") or []):
            toks.add(str(r.get("customer_name") or ""))
    return {t for t in toks if len(t) >= 3}



def company_targets(evidence):
    """Company-specific identity, not a bare model name used in technical discussion."""
    ctx=evidence.get("context") or {}
    targets={str(ctx.get(k) or "") for k in ("customer_id","device_id")}
    if ctx.get("customer_name"):
        targets.add(str(ctx["customer_name"]).split(" (")[0])
    groups=[evidence.get(k) or {} for k in ("profile","service_history","consultations","similar_cases")]
    groups+=list(evidence.get("qc_history") or [])+list(evidence.get("cal_history") or [])
    for group in groups:
        for row in group.get("records") or []:
            for k in ("customer_name","customer_id","device_id","serial_no","report_code","qc_id","cal_id"):
                targets.add(str(row.get(k) or ""))
    for row in (evidence.get("org_device_search") or {}).get("records") or []:
        targets.add(str(row.get("customer") or ""))
        targets.add(str(row.get("customer_id") or ""))
    return {v for v in targets if len(v)>=3}


def provenance(sent,evidence,targets):
    """Heuristic classification only; a model's own label is never proof."""
    text=sent.strip()
    company=bool(CODE_RE.search(text) or any(x in text for x in targets)
        or re.search(r"\[회사 사실\]|\[승인 |S/N|시리얼|(?:회사|내부|승인|등록된)\s*(?:DB|정본|기록|이력|장비|거래처)|거래처|설치(?:되어|된|대수)|병원.*(?:보유|설치|기록|사용 중)",text,re.I))
    # Preserve the old company-inventory numeric guard even without a known name.
    if re.search(r"(?:장비|이력|병원|서비스|거래처|등록).*\d+\s*(?:대|건|곳|개|회)",text):
        company=True
    inference=bool(re.search(r"\[AI 추론\]|추정|가능성|가설|의심|추론",text))
    explicit_general=bool(re.search(r"\[일반(?: 기술)? 설명\]|일반적으로|예를 들면|가정하면|예시로|원리|방법|확인해야|확인하세요|권장|확인할 수",text))
    if company and not (inference and not re.search(r"\b(?:SR|DOC|VF)-\d|S/N|시리얼|승인|기록된|설치(?:되어|된)",text,re.I)):
        return {"source_type":"COMPANY_FACT","status":"UNVERIFIED","reason":"UNSTRUCTURED_SEMANTIC_CHECK_PENDING"}
    if re.search(r"\[직원 보고\]|직원이 보고|직원 보고|OCR 후보|미승인",text):
        return {"source_type":"STAFF_REPORTED","status":"UNVERIFIED","reason":"NOT_APPROVED_MASTER"}
    if re.search(r"\[외부 근거\]|웹 검색|외부 자료|https?://",text,re.I):
        web=evidence.get("web") or {}
        ids=[]
        for row in web.get("results") or []:
            if (row.get("url") and row["url"] in text and web.get("status")=="OK"
                    and web.get("is_mock") is False and row.get("is_mock") is False
                    and row.get("verification_status") not in ("BLOCKED","CONFLICT")
                    and not row.get("injection_flags") and not row.get("conflicts")):
                ids.append(row.get("web_source_id"))
        return {"source_type":"EXTERNAL_SOURCE","status":"UNVERIFIED",
                "source_binding":"REFERENCE_PRESENT" if ids else "UNVERIFIED",
                "source_ids":ids,"reason":"EXTERNAL_NOT_COMPANY_FACT_OR_ENTAILMENT"}
    if inference:
        return {"source_type":"AI_INFERENCE","status":"NOT_APPLICABLE","reason":"HYPOTHESIS_NOT_APPROVED_FACT"}
    if explicit_general and not company:
        return {"source_type":"GENERAL_TECHNICAL","status":"NOT_APPLICABLE"}
    if company:
        return {"source_type":"COMPANY_FACT","status":"UNVERIFIED","reason":"UNSTRUCTURED_SEMANTIC_CHECK_PENDING"}
    return {"source_type":"GENERAL_TECHNICAL","status":"NOT_APPLICABLE"}


def _segments(text,canonical):
    # An exact server-rendered source row is indivisible even if values include punctuation.
    for line in text.splitlines(keepends=True):
        if line.strip() in canonical or line.lstrip().startswith("[CLAIM]") :
            yield line
        else:
            yield from re.split(r"(?<=[!?。])|(?<=\.)(?!\d)(?=\s|$)",line)

def verify(text: str, evidence: dict, extra_allowed: set | None = None, conversational: bool = False,
           *, model_mentions=()) -> dict:
    """conversational=True(외부 AI 대화형): 거래처·장비 표기가 있는 문장(회사 사실 주장)의 근거 없는 수치·가짜 기록 코드만 차단하고,
    일반 지식 문장의 수치는 남기되 '근거 DB 밖 수치'로 기록만 한다."""
    model_names = set(model_mentions)
    nums, codes = _evidence_tokens(evidence, model_names)
    ents = entity_tokens(evidence) if conversational else set()
    noted: set = set()
    nums |= extra_allowed or set()
    blocked, unknown_nums, unknown_codes = [], set(), set()
    from .claims import verified_qc_lines, verified_cal_lines, verified_stats_lines, verified_device_lines, verify_typed_claim
    qc_lines = verified_qc_lines(evidence) | verified_cal_lines(evidence) | verified_stats_lines(evidence) | verified_device_lines(evidence)
    targets=company_targets(evidence)
    claims = []
    out_lines = []
    # Avoid splitting decimal numbers or a server-rendered record into fragments.
    for sent in _segments(text,qc_lines):
        if not sent.strip():
            out_lines.append(sent)
            continue
        if sent.lstrip().startswith("[CLAIM]"):
            raw=sent.strip()[len("[CLAIM]"):].strip()
            try:
                obj=json.loads(raw)
                if set(obj)!={"kind","claim"} or obj["kind"] not in ("QC","CAL","STATISTICS","DEVICE","SERVICE_REPORT","EXTERNAL_QUOTE"):
                    raise ValueError("unsupported claim")
                checked=verify_typed_claim(obj["kind"],obj["claim"],evidence)
            except (ValueError,TypeError,KeyError):
                checked={"source_type":"UNKNOWN","status":"UNVERIFIED","reason":"INVALID_TYPED_CLAIM"}
            claims.append(checked)
            if checked["status"]=="VERIFIED" and checked.get("text"):
                out_lines.append(checked["text"]+("\n" if sent.endswith("\n") else ""))
            elif checked.get("source_binding")=="VERIFIED" and checked.get("claim"):
                c=checked["claim"]
                out_lines.append(f"[외부 자료 인용 · 정확성 별도 확인] {c['quote']} ({c['url']})" +
                                 ("\n" if sent.endswith("\n") else ""))
            else:
                blocked.append(sent.strip())
                out_lines.append("[검증 보류: 구조화 주장의 원본 근거 불일치] ")
            continue
        if sent.strip() in qc_lines:
            claims.append({"source_type":"COMPANY_FACT","status":"VERIFIED","claim":qc_lines[sent.strip()]})
            out_lines.append(sent)
            continue
        bad_codes = {c for c in CODE_RE.findall(sent) if c not in codes}
        numeric_text = mask_model_designations(CODE_RE.sub("", sent), model_names)
        bad_nums = {n for n in NUM_RE.findall(numeric_text) if n not in nums and n.lstrip("-") not in nums}
        from .versions import flag

        meta=provenance(sent,evidence,targets)
        explanatory=bool(re.search(r"일반적으로|예를 들면|가정하면|예시로|원리|방법|확인해야|확인하세요|권장",sent))
        company_claim = (not conversational) or bad_codes or meta["source_type"]=="COMPANY_FACT" or (
            not (meta["source_type"]=="GENERAL_TECHNICAL" and explanatory) and
            (any(e in sent for e in ents) or any(e in sent for e in targets) or
             re.search(r"(대|건|곳|개)\b|거래처|장비|S/N|시리얼|이력",sent)))
        # QC measurements are not verified by numeric membership, even when
        # every number and record ID exists. Require a complete server row.
        measurement = bool(re.search(r"(?:QC|정도관리|측정값|측정치|검사결과|검사 결과)",sent,re.I) and
                           re.search(r"\d+(?:\.\d+)?\s*(?:mg/dL|mg/L|mmol/L|µg/L|ng/mL|U/L|%)",sent,re.I))
        general = meta["source_type"]=="GENERAL_TECHNICAL" and bool(re.search(
            r"일반적으로|예를 들면|가정하면|예시로|원리|방법|확인해야|확인하세요|확인할 수|확인하는|확인하십시오|권장",sent))
        structured_prefix = sent.strip().startswith(("[승인 QC]", "[승인 Cal]", "[검증 통계]", "[승인 장비]"))
        cal_result = bool(re.search(r"(?:Cal|캘리브레이션|보정|교정)",sent,re.I) and
                          re.search(r"(?:결과|성공|실패|통과|PASS|FAIL|정상|불량)",sent,re.I))
        stats_rate = bool(re.search(r"(?:해결률|재발률)",sent) and re.search(r"\d",sent))
        if structured_prefix or ((measurement or cal_result or stats_rate) and not general):
            claims.append({"source_type":"COMPANY_FACT","status":"UNVERIFIED","reason":"SOURCE_CLAIM_BINDING_REQUIRED","text":sent.strip()})
            blocked.append(sent.strip())
            out_lines.append("[검증 보류: 원본 또는 집계 근거와의 관계 확인 필요] ")
            continue
        claims.append(meta | {"text":sent.strip()})
        if bad_nums and not bad_codes and conversational and not company_claim:
            noted |= bad_nums
            out_lines.append(sent)
            continue
        if (bad_codes or bad_nums) and flag("verifier.block_unknown_numbers"):
            unknown_codes |= bad_codes
            unknown_nums |= bad_nums
            claims[-1] = meta | {"text":sent.strip(),"status":"UNVERIFIED","reason":"NUMERIC_OR_CITATION_SCREEN_FAILED"}
            blocked.append(sent.strip())
            out_lines.append("[검증 차단: 근거 없는 수치/기록 ID가 포함된 문장] ")
        else:
            out_lines.append(sent)
    by_source={}
    for c in claims:
        key=c["source_type"]
        counts=by_source.setdefault(key,{"VERIFIED":0,"UNVERIFIED":0,"NOT_APPLICABLE":0,"CONTRADICTED":0})
        counts[c["status"]]+=1
    # PASS is the existing block-screen result, not a proof of all prose claims.
    claim_status="UNVERIFIED" if any(c["status"] in ("UNVERIFIED","CONTRADICTED") for c in claims) else (
        "VERIFIED" if any(c["status"]=="VERIFIED" for c in claims) else "NOT_APPLICABLE")
    return {"version": VERIFIER_VERSION, "status": "WARN" if blocked else "PASS",
            "claim_status":claim_status,"claims_by_source":by_source, "blocked_sentences": blocked,
            "unknown_numbers": sorted(unknown_nums), "unknown_citations": sorted(unknown_codes), "text": "".join(out_lines),
            "general_numbers": sorted(noted), "claims": claims, "mode": "conversational" if conversational else "strict"}
