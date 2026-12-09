"""사례 기반 추론(CBR) — 장애 사례 구축 · SQL 통계 · 규칙 기반 조치 우선순위 (cbr-rules-0.1.0).

원칙 (Owner A5·A6):
- 승인된 서비스리포트만 분석 대상. 장애 사례는 승인 리포트에서 재생성되는 파생 데이터(관리자 정정은 anchor 로 보존·재적용).
- 결과 원문에 해결 근거가 없으면 UNKNOWN (조치가 있다고 해결로 보지 않음). 후속 기록이 없으면 재발 UNKNOWN.
- 추정 원인 ≠ 확정 원인. 원문 표현과 표준 분류를 모두 보존. 분류 불확실은 UNCLASSIFIED(검수 대기).
- 동일 장비·동일 증상의 짧은 기간 내 반복 방문은 하나의 사례(후속 방문)로 병합.
- 통계는 권한 범위 내 전체 승인 사례를 SQL 로 집계(Top-K 상세 목록과 분리). 복합 조치는 단독 효과로 귀속하지 않음.
- 우선순위: 제조사 지침(현행) > 사례 결과. 금지 조치 제외, 표본 부족·복합·구버전 충돌은 경고. 가중치·기준은 제안값(PROPOSED).
"""
import difflib
import re
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .ingest.extract import norm_key
from .models import (
    ActionGuideline,
    CalEvent,
    CaseAction,
    CaseRevision,
    CaseVisit,
    CbrSetting,
    Consultation,
    Customer,
    Device,
    EquipmentModel,
    FailureCase,
    KnowledgeChunk,
    KnowledgeDocument,
    QcResult,
    RecordCandidate,
    ServiceReport,
    SymptomCode,
    SymptomCodeHistory,
)

ENGINE = "cbr-rules-0.1.0"
DEFAULT_PARAMS = {
    "min_sample": 3,                # 표본 부족 기준 (제안)
    "observation_days": 90,         # 재발 관찰 기간 (제안)
    "merge_window_days": 30,        # 미해결 사례의 후속 방문 병합 기간 (제안)
    "recurrence_window_days": 90,   # 해결 후 동일 증상 재발 인정 기간 (제안)
    "sample_target": 5,
    "weights": {"resolution": 0.30, "no_recurrence": 0.20, "model_match": 0.20, "sample": 0.15, "source": 0.15},
}
DEFAULT_SYMPTOMS = [
    ("LEAK", "누수·누액", ["누수", "누액", "leak", "leakage", "액체 유출", "액 유출", "새어", "샘", "리크"]),
    ("QC_OUT", "QC 이탈·이상", ["qc 상한", "qc 하한", "상한 초과", "상한 근접", "하한 미달", "qc가 이상", "qc 이상", "qc 벗어", "qc level"]),
    ("CARTRIDGE", "카트리지 인식 오류", ["카트리지"]),
    ("BOOT", "부팅 지연·불가", ["부팅"]),
    ("PRINT", "출력 지연·불량", ["프린터", "출력"]),
    ("TOUCH", "터치 불량", ["터치"]),
    ("COMM", "데이터 전송 실패", ["전송 실패", "전송"]),
    ("RESULT_VAR", "결과 변동 증가", ["변동 폭", "변동"]),
]
ROUTINE = ["정기 점검", "정기점검", "예방 점검", "예방점검", "pm 점검"]
# 순서 중요: 구체적인 표현 → 일반 표현
ACTION_TYPES = [
    ("LINE_INSPECT", "전원 차단 후 라인·연결부 점검", ["라인 점검", "라인과 연결부", "연결부 점검", "전원 차단", "전원을 차단"]),
    ("ADHESIVE_SEAL", "접착제·실리콘 임시 밀봉", ["접착제", "실리콘", "임시 밀봉", "밀봉"]),
    ("TUBE_REPLACE", "펌프 튜브 교체", ["튜브 교체", "튜브를 교체", "튜브교체", "펌프 튜브"]),
    ("SEAL_REPLACE", "실링 교체", ["실링", "패킹", "오링", "o-ring"]),
    ("PUMP_REPLACE", "펌프 교체", ["펌프 교체", "펌프를 교체", "펌프교체"]),
    ("FITTING_TIGHTEN", "피팅·연결부 조임", ["피팅", "조임", "체결"]),
    ("DRAIN_REPLACE", "드레인 교체", ["드레인"]),
    ("CALIBRATE", "캘리브레이션·보정", ["캘리브레이션", "보정"]),
    ("REAGENT_REPLACE", "시약 교체", ["시약 교체", "시약을 교체"]),
    ("CLEAN", "세척·청소", ["세척", "청소"]),
    ("SENSOR_CHECK", "센서 점검", ["센서"]),
    ("FIRMWARE", "펌웨어 점검", ["펌웨어"]),
    ("LOG_CLEANUP", "로그 정리", ["로그"]),
    ("QC_RERUN", "QC 재측정", ["재측정"]),
    ("PART_REPLACE", "부품 교체(기타)", ["교체"]),
    ("INSPECT", "점검", ["점검"]),
]
ACTION_LABEL = {k: l for k, l, _ in ACTION_TYPES} | {"OTHER": "기타 조치"}
UNKNOWN_OUT = ["원문 확인 필요", "확인 필요", "확인 예정", "미확인", "관찰 예정", "모니터링", "추후 확인"]
UNRESOLVED_OUT = ["재발", "지속", "동일 증상", "미해결", "해결 안", "여전", "개선 없음", "실패"]
PARTIAL_OUT = ["부분", "일부", "소량", "감소", "다소"]
RESOLVED_OUT = ["정상", "해결", "없음 확인", "재현 안", "이상 없음", "누수 없음", "누액 없음", "양호"]
UNCONFIRMED_CAUSE = {"미확인", "모름", "원문확인필요", "확인필요", "없음"}


# ------------------------------------------------------------------ 설정·사전
def settings(db: Session, org_id) -> CbrSetting:
    s = db.scalar(select(CbrSetting).where(CbrSetting.org_id == org_id).order_by(CbrSetting.version.desc()).limit(1))
    if s is None:
        s = CbrSetting(org_id=org_id, version=1, params=DEFAULT_PARAMS, status="PROPOSED")
        db.add(s)
        db.flush()
    return s


def ensure_dictionary(db: Session, org_id) -> None:
    if db.scalar(select(func.count()).select_from(SymptomCode).where(SymptomCode.org_id == org_id)):
        return
    # Concurrent first access may both see an empty dictionary. Only the winning
    # insertion creates seed history; existing organization-specific words are preserved.
    values = [{"code": code, "org_id": org_id, "label": label, "synonyms": syn}
              for code, label, syn in DEFAULT_SYMPTOMS]
    inserted = set(db.scalars(insert(SymptomCode).values(values).on_conflict_do_nothing(
        index_elements=["code", "org_id"]).returning(SymptomCode.code)))
    for code, _, syn in DEFAULT_SYMPTOMS:
        if code in inserted:
            db.add(SymptomCodeHistory(org_id=org_id, version=1, code=code, action="SEED", value=", ".join(syn), reason="초기 제안 사전"))
    db.flush()


def dictionary_version(db: Session, org_id) -> int:
    return db.scalar(select(func.max(SymptomCodeHistory.version)).where(SymptomCodeHistory.org_id == org_id)) or 0


def symptom_dict(db: Session, org_id) -> list[SymptomCode]:
    ensure_dictionary(db, org_id)
    return list(db.scalars(select(SymptomCode).where(SymptomCode.org_id == org_id).order_by(SymptomCode.code)))


def classify_symptom(db: Session, org_id, text: str | None) -> list[str]:
    t = (text or "").lower()
    return [s.code for s in symptom_dict(db, org_id) if any(w.lower() in t for w in s.synonyms)]


def is_routine(symptom: str | None, action: str | None) -> bool:
    t = f"{symptom or ''} {action or ''}".lower()
    return (not (symptom or "").strip()) or any(r in t for r in ROUTINE)


def split_actions(text: str | None) -> list[tuple[str, str]]:
    """조치 원문 → [(표준 유형, 원문 조각)]. 매칭 없으면 OTHER. 같은 유형 중복 제거."""
    if not text:
        return []
    segs = [s.strip(" .-·") for s in re.split(r"\s*(?:\n|및|,|/|\+|→|->|그리고|하고|후에|한 후|후)\s*", text) if s.strip(" .-·")]   # 줄 나눔도 조치 구분
    out, seen = [], set()
    for seg in segs or [text]:
        low = seg.lower()
        at = next((k for k, _, kws in ACTION_TYPES if any(w.lower() in low for w in kws)), "OTHER")
        if at not in seen:
            seen.add(at)
            out.append((at, seg))
    return out


def parts_of(text: str | None) -> list[str]:
    return list(dict.fromkeys(m.group(1) for m in re.finditer(r"([가-힣A-Za-z0-9\-]{2,})\s*(?:를|을)?\s*교체", text or "")))


def classify_outcome(outcome: str | None) -> str:
    t = (outcome or "").strip()
    if not t:
        return "UNKNOWN"
    if any(w in t for w in UNKNOWN_OUT):
        return "UNKNOWN"
    if any(w in t for w in UNRESOLVED_OUT):
        return "UNRESOLVED"
    if any(w in t for w in PARTIAL_OUT):
        return "PARTIAL"
    if any(w in t for w in RESOLVED_OUT):
        return "RESOLVED"
    return "UNKNOWN"


def error_code_of(text: str | None) -> str | None:
    m = re.search(r"(?:에러|오류|error)\s*(?:코드)?\s*[:#]?\s*([A-Z]{0,3}-?\d{2,4})", text or "", re.I)
    return m.group(1) if m else None


# ------------------------------------------------------------------ 사례 구축 (장비 단위 재생성)
from .direct_records import trusted

def _last_checked(db: Session, device_id) -> date | None:
    ds = [db.scalar(select(func.max(ServiceReport.occurred_at)).where(trusted(ServiceReport), ServiceReport.device_id == device_id)),
          db.scalar(select(func.max(QcResult.measured_at)).where(trusted(QcResult), QcResult.device_id == device_id)),
          db.scalar(select(func.max(CalEvent.performed_at)).where(trusted(CalEvent), CalEvent.device_id == device_id)),
          db.scalar(select(func.max(Consultation.occurred_at)).where(Consultation.device_id == device_id))]
    ds = [d for d in ds if d]
    return max(ds) if ds else None


def _registrant(db: Session, r):
    """직원 직접 등록 SR(Owner 2026-12-08 즉시 사내 DB)은 승인자 대신 등록 직원을 근거 책임자로 기록."""
    from .models import RecordRegistration
    return db.scalar(select(RecordRegistration.registered_by).where(RecordRegistration.report_id == r.report_id))


def rebuild_device(db: Session, device_id) -> int:
    dev = db.get(Device, device_id)
    if dev is None:
        return 0
    org = dev.org_id
    p = settings(db, org).params
    # 기존 파생 사례 제거 (정정 이력은 anchor 로 보존)
    old = list(db.scalars(select(FailureCase.failure_case_id).where(FailureCase.device_id == device_id)))
    if old:
        db.query(CaseAction).filter(CaseAction.failure_case_id.in_(old)).delete(synchronize_session=False)
        db.query(CaseVisit).filter(CaseVisit.failure_case_id.in_(old)).delete(synchronize_session=False)
        db.query(FailureCase).filter(FailureCase.prev_case_id.in_(old)).update({FailureCase.prev_case_id: None}, synchronize_session=False)
        db.query(FailureCase).filter(FailureCase.failure_case_id.in_(old)).delete(synchronize_session=False)
        db.flush()
    reports = list(db.scalars(select(ServiceReport).where(trusted(ServiceReport), ServiceReport.device_id == device_id).order_by(ServiceReport.occurred_at, ServiceReport.report_no)))
    model = db.get(EquipmentModel, dev.model_id) if dev.model_id else None
    open_cases: dict[str, FailureCase] = {}     # symptom_code → 최근 사례
    last_visit: dict[uuid.UUID, date] = {}
    n = 0
    for r in reports:
        if is_routine(r.symptom, r.action):
            continue
        codes = classify_symptom(db, org, r.symptom)
        code = codes[0] if codes else "UNCLASSIFIED"
        res = classify_outcome(r.outcome)
        prev = open_cases.get(code) if code != "UNCLASSIFIED" else None
        follow = prev is not None and prev.resolution_status != "RESOLVED" and (r.occurred_at - last_visit[prev.failure_case_id]).days <= p["merge_window_days"]
        if follow:
            case = prev
            case.is_repeat = True
            vseq = db.scalar(select(func.count()).select_from(CaseVisit).where(CaseVisit.failure_case_id == case.failure_case_id)) + 1
            vtype = "FOLLOW_UP"
        else:
            case = FailureCase(org_id=org, customer_id=r.customer_id, device_id=device_id, manufacturer=dev.manufacturer or (model.manufacturer if model else None),
                               model=dev.model, serial_no=dev.serial_no, occurred_at=r.occurred_at, symptom_raw=r.symptom, symptom_code=code,
                               error_code=error_code_of(f"{r.symptom} {r.action}"), suspected_cause=r.suspected_cause,
                               confirmed_cause=r.confirmed_cause if norm_key(r.confirmed_cause or "") not in UNCONFIRMED_CAUSE else None,
                               extraction_method=f"{ENGINE} from {r.source_type}", verification_status="APPROVED",
                               evidence_level="DOCUMENTED" if r.source_type != "CHAT" else "STAFF_REPORTED", approved_by=r.approved_by or _registrant(db, r))
            if prev is not None and prev.resolution_status == "RESOLVED" and prev.resolution_confirmed_at and \
                    (r.occurred_at - prev.resolution_confirmed_at).days <= p["recurrence_window_days"]:
                prev.recurrence_status, prev.recurred_at = "RECURRED", r.occurred_at
                case.prev_case_id, case.is_repeat = prev.failure_case_id, True
            db.add(case)
            db.flush()
            vseq, vtype = 1, "INITIAL"
            n += 1
        visit = CaseVisit(failure_case_id=case.failure_case_id, report_id=r.report_id, visit_seq=vseq, visit_type=vtype, visit_date=r.occurred_at,
                          outcome_raw=r.outcome, resolution_status=res, follow_up=r.follow_up)
        db.add(visit)
        db.flush()
        acts = split_actions(r.action)
        for i, (at, raw) in enumerate(acts, start=1):
            db.add(CaseAction(failure_case_id=case.failure_case_id, visit_id=visit.visit_id, report_id=r.report_id, seq=i, action_type=at, action_raw=raw,
                              parts=parts_of(raw) or None, staff=r.technician, performed_at=r.occurred_at, combined=len(acts) > 1))
        # 사례의 해결 상태 = 마지막 방문 결과 (원문 근거)
        case.resolution_status = res
        case.resolution_confirmed_at = r.occurred_at if res == "RESOLVED" else None
        case.resolution_evidence = f"{r.outcome or '결과 미기재'} [SR-{r.report_no:04d}]"
        if r.confirmed_cause and norm_key(r.confirmed_cause) not in UNCONFIRMED_CAUSE:
            case.confirmed_cause = r.confirmed_cause
        open_cases[code] = case
        last_visit[case.failure_case_id] = r.occurred_at
    db.flush()
    _apply_revisions(db, device_id)
    _recompute_recurrence(db, device_id, p)
    return n


def _apply_revisions(db: Session, device_id) -> None:
    visits = {v.report_id: v for v in db.scalars(select(CaseVisit).join(FailureCase, FailureCase.failure_case_id == CaseVisit.failure_case_id).where(FailureCase.device_id == device_id))}
    for rev in db.scalars(select(CaseRevision).where(CaseRevision.anchor_report_id.in_(list(visits))).order_by(CaseRevision.created_at)):
        case = db.get(FailureCase, visits[rev.anchor_report_id].failure_case_id)
        setattr(case, rev.field, rev.new_value)
        rev.failure_case_id = case.failure_case_id
    db.flush()


def _recompute_recurrence(db: Session, device_id, p: dict) -> None:
    last = _last_checked(db, device_id)
    for c in db.scalars(select(FailureCase).where(FailureCase.device_id == device_id)):
        c.last_checked_at = last
        c.observation_days = p["observation_days"]
        if c.recurrence_status == "RECURRED":
            continue
        if c.resolution_status == "RESOLVED" and c.resolution_confirmed_at and last and (last - c.resolution_confirmed_at).days >= p["observation_days"]:
            c.recurrence_status = "NO_RECURRENCE_OBSERVED"
        else:
            c.recurrence_status = "UNKNOWN"  # 후속 기록 부족 → 재발 없음으로 판단하지 않음
    db.flush()


def rebuild_all(db: Session, org_id) -> int:
    ids = list(db.scalars(select(ServiceReport.device_id).where(trusted(ServiceReport), ServiceReport.org_id == org_id, ServiceReport.device_id.is_not(None)).distinct()))
    return sum(rebuild_device(db, d) for d in ids)


# ------------------------------------------------------------------ 기술자료 지침·유효성
GUIDE_STANCE = [("PROHIBITED", ["금지", "하지 않는다", "사용하지 말", "하지 말"]), ("REQUIRED_FIRST", ["필수", "반드시", "우선 실시", "먼저"]),
                ("CAUTION", ["확인 후", "주의", "기술지원 확인", "승인 후"]), ("RECOMMENDED", ["권장", "교체한다", "실시한다", "검토한다", "측정한다"])]


def extract_guidelines(db: Session, k: KnowledgeDocument) -> int:
    db.query(ActionGuideline).filter(ActionGuideline.knowledge_id == k.knowledge_id).delete(synchronize_session=False)
    n = 0
    for ch in db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.knowledge_id == k.knowledge_id).order_by(KnowledgeChunk.page_no)):
        for line in (ch.text or "").splitlines():
            ln = line.strip()
            if len(ln) < 6:
                continue
            stance = next((s for s, kws in GUIDE_STANCE if any(w in ln for w in kws)), None)
            if not stance:
                continue
            acts = [a for a, _ in split_actions(ln) if a not in ("OTHER", "INSPECT", "PART_REPLACE")]
            for at in acts[:1]:
                for m in (k.models or [None]):
                    db.add(ActionGuideline(org_id=k.org_id, model=m, action_type=at, stance=stance, text=ln, knowledge_id=k.knowledge_id, page_no=ch.page_no))
                    n += 1
    db.flush()
    return n


def recompute_validity(db: Session, org_id) -> None:
    """모델별 최신 개정 문서 = CURRENT, 이전 = SUPERSEDED. 구버전과 현행의 같은 조치 지침이 충돌하면 CONFLICT_REVIEW 노트.
    대체 근거가 없으면 대체하지 않는다: ① 모델이 없는(공통) 문서끼리는 비교하지 않고, ② 개정일·버전이 모두 없는 문서는 시점을 알 수 없으므로 항상 CURRENT,
    ③ 개정일·버전이 같으면 어느 쪽이 최신인지 알 수 없으므로 둘 다 CURRENT 로 둔다(검색에서 정상 문서가 구버전으로 오표시되는 것을 막는다)."""
    docs = list(db.scalars(select(KnowledgeDocument).where(KnowledgeDocument.org_id == org_id)))
    by_model: dict[str, list[KnowledgeDocument]] = defaultdict(list)
    for d in docs:
        if not (d.revised_on or d.doc_version):
            continue
        for m in d.models or []:
            by_model[m].append(d)

    def key(d):
        return (d.revised_on or date.min, d.doc_version or "")

    for d in docs:
        d.validity_status, d.validity_note = "CURRENT", None
    for m, ds in by_model.items():
        ds.sort(key=key, reverse=True)
        cur = ds[0]
        cur_g = {(g.action_type): g.stance for g in db.scalars(select(ActionGuideline).where(ActionGuideline.knowledge_id == cur.knowledge_id))}
        for old in ds[1:]:
            if key(old) >= key(cur) or old.validity_status == "SUPERSEDED":  # 같은 시점이면 대체 근거 없음 · 이미 다른 모델 그룹에서 대체됨으로 표시
                continue
            old.validity_status = "SUPERSEDED"
            conflicts = []
            for g in db.scalars(select(ActionGuideline).where(ActionGuideline.knowledge_id == old.knowledge_id)):
                if cur_g.get(g.action_type) != g.stance:
                    conflicts.append(f"{ACTION_LABEL.get(g.action_type, g.action_type)}: 구버전 {g.stance} ↔ 현행 {cur_g.get(g.action_type, '언급 없음')}")
            old.validity_note = f"{cur.title} v{cur.doc_version or '?'} 로 대체됨" + (f" · 충돌 {len(conflicts)}건: " + "; ".join(conflicts) if conflicts else "")
    db.flush()


# ------------------------------------------------------------------ 엔티티·의도
CASE_INTENT = ["타병원", "다른 병원", "다른병원", "타 병원", "보통", "어떻게 처리", "어떻게 해결", "어떻게 했", "사례", "효과", "반복", "재발", "해결 방법",
               "조치 방법", "처리했", "해결했", "통계", "해결률", "어떤 조치"]


def resolve_equipment_model(db: Session, org_id, text: str) -> dict:
    """모델 표준명·동의어 '토큰 정확 일치' (유사명은 별도 표시, 자동 포함 금지)."""
    toks = {norm_key(t) for t in re.findall(r"[A-Za-z0-9\-]+", text)} | {norm_key(text)}
    found, similar = [], []
    models = list(db.scalars(select(EquipmentModel).where(EquipmentModel.org_id == org_id)))
    for m in models:
        names = [m.standard_name] + list(m.synonyms or [])
        if any(norm_key(n) in toks for n in names):
            found.append(m)
    for m in models:
        if m in found:
            continue
        for f in found:
            if difflib.SequenceMatcher(None, norm_key(f.standard_name), norm_key(m.standard_name)).ratio() >= 0.6:
                similar.append(m.standard_name)
    status = "OK" if len(found) == 1 else "AMBIGUOUS" if found else "EMPTY"
    return {"status": status, "models": [{"model": m.standard_name, "manufacturer": m.manufacturer, "model_id": str(m.model_id)} for m in found],
            "excluded_similar": sorted(set(similar))}


def wants_case_analysis(text: str) -> bool:
    return any(w in text for w in CASE_INTENT)


# ------------------------------------------------------------------ SQL 통계 (전체 집계)
def _case_query(org_id, allowed, model=None, codes=None, date_from=None, date_to=None):
    q = select(FailureCase).where(FailureCase.org_id == org_id, FailureCase.customer_id.in_(allowed), FailureCase.verification_status == "APPROVED")
    if model:
        q = q.where(FailureCase.model == model)
    if codes:
        q = q.where(FailureCase.symptom_code.in_(codes))
    if date_from:
        q = q.where(FailureCase.occurred_at >= date_from)
    if date_to:
        q = q.where(FailureCase.occurred_at <= date_to)
    return q


def aggregate(db: Session, org_id, allowed, model=None, codes=None, date_from=None, date_to=None) -> dict:
    p = settings(db, org_id).params
    cases = list(db.scalars(_case_query(org_id, allowed, model, codes, date_from, date_to).order_by(FailureCase.occurred_at)))
    ids = [c.failure_case_id for c in cases]
    visits = list(db.scalars(select(CaseVisit).where(CaseVisit.failure_case_id.in_(ids)))) if ids else []
    actions = list(db.scalars(select(CaseAction).where(CaseAction.failure_case_id.in_(ids)))) if ids else []
    reports = {r.report_id: r for r in db.scalars(select(ServiceReport).where(ServiceReport.report_id.in_([v.report_id for v in visits])))} if visits else {}
    res = defaultdict(int)
    for c in cases:
        res[c.resolution_status] += 1
    confirmed = res["RESOLVED"] + res["PARTIAL"] + res["UNRESOLVED"]
    rec_elig = [c for c in cases if c.resolution_status == "RESOLVED" and c.recurrence_status in ("RECURRED", "NO_RECURRENCE_OBSERVED")]
    rec_insuff = [c for c in cases if c.resolution_status == "RESOLVED" and c.recurrence_status == "UNKNOWN"]
    recurred = sum(1 for c in rec_elig if c.recurrence_status == "RECURRED")
    with_src = sum(1 for v in visits if reports.get(v.report_id) and (reports[v.report_id].source_document_id or reports[v.report_id].source_session_id))
    stats = {
        "customers": len({c.customer_id for c in cases}), "devices": len({c.device_id for c in cases}), "unique_cases": len(cases), "visits": len(visits),
        "resolution": {"resolved": res["RESOLVED"], "partial": res["PARTIAL"], "unresolved": res["UNRESOLVED"], "unknown": res["UNKNOWN"], "confirmed": confirmed,
                       "rate": (res["RESOLVED"] / confirmed) if confirmed else None, "sufficient": confirmed >= p["min_sample"]},
        "recurrence": {"recurred": recurred, "eligible": len(rec_elig), "insufficient": len(rec_insuff), "observation_days": p["observation_days"],
                       "rate": (recurred / len(rec_elig)) if rec_elig else None, "sufficient": len(rec_elig) >= p["min_sample"]},
        "source_coverage": {"with_source": with_src, "total": len(visits), "rate": (with_src / len(visits)) if visits else None},
    }
    # 조치 유형별 (사례 단위, 단독/복합 분리)
    types_by_case: dict[uuid.UUID, set] = defaultdict(set)
    for a in actions:
        types_by_case[a.failure_case_id].add(a.action_type)
    case_by_id = {c.failure_case_id: c for c in cases}
    act_rows = []
    for at in sorted({a.action_type for a in actions}):
        cs = [case_by_id[cid] for cid, ts in types_by_case.items() if at in ts]
        iso = [c for c in cs if types_by_case[c.failure_case_id] == {at}]
        com = [c for c in cs if len(types_by_case[c.failure_case_id]) > 1]
        conf = lambda xs: [c for c in xs if c.resolution_status in ("RESOLVED", "PARTIAL", "UNRESOLVED")]  # noqa: E731
        act_rows.append({"action_type": at, "label": ACTION_LABEL.get(at, at), "cases": len(cs),
                         "isolated_cases": len(iso), "isolated_confirmed": len(conf(iso)), "isolated_resolved": sum(c.resolution_status == "RESOLVED" for c in iso),
                         "combined_cases": len(com), "combined_confirmed": len(conf(com)), "combined_resolved": sum(c.resolution_status == "RESOLVED" for c in com),
                         "unknown": sum(c.resolution_status == "UNKNOWN" for c in cs),
                         "recurred": sum(c.recurrence_status == "RECURRED" for c in cs),
                         "recurrence_eligible": sum(c.resolution_status == "RESOLVED" and c.recurrence_status in ("RECURRED", "NO_RECURRENCE_OBSERVED") for c in cs),
                         "source_visits": sum(1 for a in actions if a.action_type == at and reports.get(a.report_id) and reports[a.report_id].source_document_id),
                         "visits": sum(1 for a in actions if a.action_type == at)})
    act_rows.sort(key=lambda r: (-r["cases"], r["label"]))
    return {"stats": stats, "actions": act_rows, "cases": cases, "visits": visits, "case_actions": actions, "reports": reports, "params": p}


# ------------------------------------------------------------------ 우선순위 (규칙 정렬 — AI 판단 아님)
def guidelines_for(db: Session, org_id, model: str) -> tuple[dict, list[dict], list[str]]:
    cur, conflicts, out = {}, [], []
    q = select(ActionGuideline, KnowledgeDocument).join(KnowledgeDocument, KnowledgeDocument.knowledge_id == ActionGuideline.knowledge_id).where(
        ActionGuideline.org_id == org_id, (ActionGuideline.model == model) | ActionGuideline.model.is_(None))
    for g, k in db.execute(q):
        item = {"action_type": g.action_type, "stance": g.stance, "text": g.text, "title": k.title, "doc_version": k.doc_version, "page_no": g.page_no,
                "validity": k.validity_status, "revised_on": k.revised_on.isoformat() if k.revised_on else None}
        if k.validity_status == "CURRENT":
            cur.setdefault(g.action_type, item)
            out.append(item)
        else:
            conflicts.append(item)
    notes = [f"구버전 지침({c['title']} v{c['doc_version']}) [{ACTION_LABEL.get(c['action_type'], c['action_type'])}] '{c['text']}' — 현행 지침과 다름, 자동 추천하지 않고 담당자 확인"
             for c in conflicts if cur.get(c["action_type"], {}).get("stance") != c["stance"]]
    return cur, out, notes


def rank_actions(agg: dict, guides: dict, old_conflicts: list[str], params: dict) -> list[dict]:
    w = params["weights"]
    minn = params["min_sample"]
    rows = {a["action_type"]: a for a in agg["actions"]}
    types = set(rows) | {t for t, g in guides.items() if g["stance"] in ("REQUIRED_FIRST", "RECOMMENDED", "CAUTION", "PROHIBITED")}
    out = []
    for t in types:
        a = rows.get(t)
        g = guides.get(t)
        flags, basis = [], []
        if g:
            basis.append(f"{g['title']} v{g['doc_version'] or '?'} p.{g['page_no']}: {g['text']}")
            flags.append({"REQUIRED_FIRST": "제조사 필수 선행", "RECOMMENDED": "제조사 권장", "CAUTION": "제조사 주의 — 확인 후", "PROHIBITED": "제조사 금지"}[g["stance"]])
        if a:
            iso = f"단독 해결 {a['isolated_resolved']}/{a['isolated_confirmed']}" if a["isolated_confirmed"] else "단독 결과 없음"
            com = f"복합 포함 해결 {a['combined_resolved']}/{a['combined_confirmed']}" if a["combined_confirmed"] else "복합 결과 없음"
            basis.append(f"사례 {a['cases']}건 · {iso} · {com} · 미확인 {a['unknown']} · 재발 {a['recurred']}/{a['recurrence_eligible']}")
            if a["isolated_confirmed"] < minn:
                flags.append(f"표본 부족(단독 n<{minn})")
            if a["isolated_cases"] == 0 and a["combined_cases"]:
                flags.append("복합 조치만 — 단독 효과 판단 불가")
            if a["unknown"] and a["unknown"] >= a["cases"] / 2:
                flags.append("결과 미확인 다수")
        else:
            basis.append("과거 승인 사례 없음 — 지침 근거만")
        if any(f"[{ACTION_LABEL.get(t, t)}]" in n for n in old_conflicts):
            flags.append("구버전 지침 충돌 — 담당자 확인")
        from .harness.versions import flag

        excluded = bool(g and g["stance"] == "PROHIBITED") and flag("cbr.exclude_prohibited")
        if a:
            res_rate = (a["isolated_resolved"] / a["isolated_confirmed"]) if a["isolated_confirmed"] else ((a["combined_resolved"] / a["combined_confirmed"]) * 0.5 if a["combined_confirmed"] else 0.0)
            norec = (1 - a["recurred"] / a["recurrence_eligible"]) if a["recurrence_eligible"] else 0.0
            sample = min(1.0, a["cases"] / params["sample_target"])
            src = (a["source_visits"] / a["visits"]) if a["visits"] else 0.0
            score = w["resolution"] * res_rate + w["no_recurrence"] * norec + w["model_match"] * 1.0 + w["sample"] * sample + w["source"] * src
        else:
            score = 0.0
        tier = 9 if excluded else {"REQUIRED_FIRST": 0, "RECOMMENDED": 1}.get(g["stance"] if g else "", 3 if (g and g["stance"] == "CAUTION") else 2)
        if not a and not g:
            continue
        out.append({"action_type": t, "label": ACTION_LABEL.get(t, t), "score": round(score, 3), "tier": tier, "excluded": excluded, "basis": basis, "flags": flags,
                    "stance": g["stance"] if g else None, "reason": "제조사 지침상 금지 — 추천 제외" if excluded else None})
    out.sort(key=lambda r: (r["tier"], -r["score"], r["label"]))
    n = 0
    for r in out:
        if not r["excluded"]:
            n += 1
            r["rank"] = n
    return out


# ------------------------------------------------------------------ 독립 검증 (SQL·코드, AI 일치 여부와 무관)
def validate_sources(db: Session, org_id, allowed, agg: dict, model, codes) -> dict:
    checks, failed = 0, []
    reports = agg["reports"]
    case_by = {c.failure_case_id: c for c in agg["cases"]}
    for v in agg["visits"]:
        checks += 3
        r = reports.get(v.report_id)
        c = case_by[v.failure_case_id]
        if r is None:
            failed.append(f"방문 {v.visit_id} 출처 리포트 없음")
            continue
        if r.device_id != c.device_id:
            failed.append(f"SR-{r.report_no:04d} 장비 불일치")
        if r.occurred_at != v.visit_date:
            failed.append(f"SR-{r.report_no:04d} 날짜 불일치")
        if r.customer_id not in allowed:
            failed.append(f"SR-{r.report_no:04d} 권한 범위 밖")
    # 집계 재계산 (독립 SQL)
    checks += 2
    n_sql = db.scalar(select(func.count()).select_from(_case_query(org_id, allowed, model, codes).subquery()))
    if n_sql != agg["stats"]["unique_cases"]:
        failed.append(f"사례 수 불일치 SQL {n_sql} ≠ 집계 {agg['stats']['unique_cases']}")
    n_res = db.scalar(select(func.count()).select_from(_case_query(org_id, allowed, model, codes).where(FailureCase.resolution_status == "RESOLVED").subquery()))
    if n_res != agg["stats"]["resolution"]["resolved"]:
        failed.append("해결 건수 불일치")
    # Independent SQL cross-tab validates both rate numerators AND denominators.
    q = _case_query(org_id, allowed, model, codes).subquery()
    counts = {(r, c): n for r, c, n in db.execute(select(q.c.resolution_status, q.c.recurrence_status, func.count())
              .group_by(q.c.resolution_status, q.c.recurrence_status))}
    confirmed = sum(n for (r,c),n in counts.items() if r in ("RESOLVED","PARTIAL","UNRESOLVED"))
    eligible = sum(n for (r,c),n in counts.items() if r == "RESOLVED" and c in ("RECURRED","NO_RECURRENCE_OBSERVED"))
    recurred = counts.get(("RESOLVED","RECURRED"),0)
    expected = {"resolution": {"resolved": n_res, "confirmed": confirmed, "rate": n_res/confirmed if confirmed else None},
                "recurrence": {"recurred": recurred, "eligible": eligible, "rate": recurred/eligible if eligible else None}}
    for group, fields in expected.items():
        for field, value in fields.items():
            checks += 1
            if agg["stats"].get(group, {}).get(field) != value:
                failed.append(f"{group}.{field} independent SQL mismatch")
    return {"status": "PASS" if not failed else "FAIL", "checks": checks, "passed": checks - len(failed), "failed": failed}


def excluded_counts(db: Session, org_id, allowed, model, codes, similar_models: list[str]) -> dict:
    other = db.scalar(select(func.count()).select_from(FailureCase).where(FailureCase.org_id == org_id, FailureCase.customer_id.in_(allowed),
                                                                          FailureCase.model.in_(similar_models or ["__none__"]), FailureCase.symptom_code.in_(codes or ["__none__"])))
    syn = [w for s in db.scalars(select(SymptomCode).where(SymptomCode.org_id == org_id, SymptomCode.code.in_(codes or ["__none__"]))) for w in s.synonyms]
    from .models import ExtractedField

    pend = db.scalars(select(RecordCandidate).where(RecordCandidate.org_id == org_id, RecordCandidate.record_type == "SERVICE_REPORT",
                                                    RecordCandidate.status.in_(["VERIFIED", "NEEDS_INPUT", "FAILED", "VALIDATING"]))).all()
    unapproved = dup = 0
    for c in pend:
        f = {x.field_name: (x.normalized_value or "") for x in db.scalars(select(ExtractedField).where(ExtractedField.candidate_id == c.candidate_id))}
        if model and norm_key(model) not in norm_key(f.get("model", "")):
            continue
        if not any(w.lower() in f.get("symptom", "").lower() for w in syn):
            continue
        unapproved += 1
        from .candidates import latest_case
        from .models import FailureItem

        lc = latest_case(db, c)
        if lc and db.scalar(select(func.count()).select_from(FailureItem).where(FailureItem.case_id == lc.case_id, FailureItem.code.startswith("DUP"))):
            dup += 1
    return {"other_model": other, "unapproved": unapproved, "duplicates": dup}


def case_rows(agg: dict, db: Session) -> list[dict]:
    out = []
    acts_by_visit = defaultdict(list)
    for a in sorted(agg["case_actions"], key=lambda a: a.seq):
        acts_by_visit[a.visit_id].append(ACTION_LABEL.get(a.action_type, a.action_type) + ("" if a.action_type != "OTHER" else f"({a.action_raw})"))
    from .models import Document

    for c in agg["cases"]:
        cust = db.get(Customer, c.customer_id)
        vs = sorted([v for v in agg["visits"] if v.failure_case_id == c.failure_case_id], key=lambda v: v.visit_seq)
        visits = []
        for v in vs:
            r = agg["reports"].get(v.report_id)
            doc = db.get(Document, r.source_document_id) if r and r.source_document_id else None
            visits.append({"visit_date": v.visit_date.isoformat(), "visit_type": v.visit_type, "actions": acts_by_visit[v.visit_id], "outcome_raw": v.outcome_raw,
                           "resolution_status": v.resolution_status, "symptom_raw": r.symptom if r else None,
                           "source": {"report_id": str(v.report_id), "code": f"SR-{r.report_no:04d}" if r else None, "sheet": r.source_sheet if r else None,
                                      "row": r.source_row if r else None, "page": r.source_page if r else None, "filename": doc.filename if doc else None,
                                      "document_id": str(r.source_document_id) if r and r.source_document_id else None}})
        out.append({"failure_case_id": str(c.failure_case_id), "case_no": c.case_no, "customer": cust.canonical_name, "model": c.model, "serial_no": c.serial_no,
                    "occurred_at": c.occurred_at.isoformat(), "symptom_raw": c.symptom_raw, "symptom_code": c.symptom_code, "is_repeat": c.is_repeat,
                    "resolution_status": c.resolution_status, "recurrence_status": c.recurrence_status, "visits": visits, "visit_count": len(visits),
                    "confirmed_cause": c.confirmed_cause, "suspected_cause": c.suspected_cause, "evidence_level": c.evidence_level})
    return out
