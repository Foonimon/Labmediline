"""대화 → 업무 기록 초안 (chat-draft-rules-1.0). 규칙 기반 추출이며 정본을 변경하지 않는다.
원인은 추정/확정 분리, '정상이라고 들었다'는 직원 보고(STAFF_REPORTED)로 구분한다. 근거 없는 값은 null."""
import re
from datetime import datetime, timedelta, timezone

from ..ingest.extract import DATE_RE

ACTION_WORDS = ["교체", "세척", "청소", "보정", "캘리브레이션", "재측정", "점검", "업데이트", "조치"]
OUTCOME_WORDS = ["정상", "해결", "개선", "재현 안", "재발", "동일"]
ISSUE_WORDS = ["이상", "오류", "에러", "고장", "벗어", "초과", "불량", "문제", "지연", "실패", "높", "낮"]
KST = timezone(timedelta(hours=9))


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?。])\s+|\n", text) if s.strip()]


def build_draft(messages: list[dict], customer: dict | None, device: dict | None) -> dict:
    """messages: [{message_id, role, content}] (해당 세션의 user 메시지, 시간순)"""
    fields = {k: None for k in ["visit_date", "hospital", "model", "serial", "technician", "symptom", "suspected_cause", "confirmed_cause",
                                "action", "outcome", "follow_up"]}
    refs = {}
    for m in messages:
        if m["role"] != "user":
            continue
        for s in _sentences(m["content"]):
            if not fields["symptom"] and any(w in s for w in ISSUE_WORDS) and not any(w in s for w in ("정상이라고", "해결")):
                fields["symptom"], refs["symptom"] = s, m["message_id"]
            if any(w in s for w in ACTION_WORDS) and ("했" in s or "함" in s or "완료" in s):
                fields["action"], refs["action"] = s, m["message_id"]
            if any(w in s for w in OUTCOME_WORDS) and ("라고" in s or "받았" in s or "확인" in s or "됐" in s):
                fields["outcome"], refs["outcome"] = s, m["message_id"]
            mm = re.search(r"원인(?:은|이)\s*(.+?)(?:\s*(?:으로|로)\s*확인|$)", s)
            if mm and "모르" not in s and "미확인" not in s:
                key = "confirmed_cause" if "확인" in s else "suspected_cause"
                fields[key], refs[key] = mm.group(1).strip(" .") or None, m["message_id"]
            dm = DATE_RE.search(s)
            if dm:
                fields["visit_date"], refs["visit_date"] = f"{int(dm.group(1)):04d}-{int(dm.group(2)):02d}-{int(dm.group(3)):02d}", m["message_id"]
    if not fields["visit_date"]:
        fields["visit_date"] = datetime.now(KST).date().isoformat()
        refs["visit_date"] = "CONFIRM"  # 오늘 날짜 가정 → 직원 확인 필요
    if not fields["confirmed_cause"]:
        fields["confirmed_cause"] = "미확인"
        refs["confirmed_cause"] = "CONFIRM"
    if customer:
        fields["hospital"] = f"{customer['name']} ({customer['region']})"
        refs["hospital"] = "IDENTIFIED"
    if device:
        fields["model"], fields["serial"] = device["model"], device["serial_no"]
        refs["model"] = refs["serial"] = "IDENTIFIED"
    unconfirmed = [k for k in ("symptom", "action", "outcome") if not fields[k]]
    return {"fields": fields, "refs": refs, "unconfirmed": unconfirmed, "outcome_verification": "STAFF_REPORTED" if fields["outcome"] else None,
            "customer_id": customer["customer_id"] if customer else None, "device_id": device["device_id"] if device else None,
            "note": "결과는 직원 보고 내용이며 시스템이 검증한 QC 결과가 아닙니다. 승인 전 정본 미반영."}
