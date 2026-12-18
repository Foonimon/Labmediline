"""데이터 통합 관리: 업로드 유형(data_type) → 기록 유형(record_type) → 필드 사양·열 동의어.

등록 순서(Owner 승인 정책): 01 거래처 → 02 장비 → 03 서비스리포트 → 04 QC·Cal → 05 상담·기타 → 06 매뉴얼·SOP
기준 데이터(거래처·장비)가 승인되기 전에는 이력을 연결하지 않는다.
"""

DATA_TYPES = {
    "CUSTOMER": {"order": 1, "label": "거래처 정보", "folder": "01_customers", "record_types": ["CUSTOMER"], "formats": ["xlsx", "xls", "pdf"]},
    "EQUIPMENT": {"order": 2, "label": "설치 장비 정보", "folder": "02_equipment", "record_types": ["EQUIPMENT", "EQUIPMENT_EVENT"], "formats": ["xlsx", "xls", "pdf"]},
    "SERVICE_REPORT": {"order": 3, "label": "과거 서비스리포트", "folder": "03_service_reports", "record_types": ["SERVICE_REPORT"], "formats": ["pdf", "png", "jpg", "xlsx", "xls"]},
    "QC_CAL": {"order": 4, "label": "QC 및 Calibration 이력", "folder": "04_qc_calibration", "record_types": ["QC", "CAL"], "formats": ["xlsx", "xls", "pdf", "png", "jpg"]},
    "CONSULTATION": {"order": 5, "label": "상담·통화·기타 업무 이력", "folder": "05_consultations", "record_types": ["CONSULTATION"], "formats": ["xlsx", "xls", "pdf"]},
    "MANUAL": {"order": 6, "label": "기술 매뉴얼·SOP·시약 파라미터", "folder": "06_manuals", "record_types": ["MANUAL"], "formats": ["pdf", "docx", "hwp", "xlsx", "xls"]},   # 엑셀은 시트별 캡처 이미지(2026-12-18)
    # Owner 2026-12-08: 장비 비교검사(타 기관 결과 vs 원내 결과) — 열 매핑 후 별도 구조(comparison_studies/results)로 저장
    "COMPARISON": {"order": 7, "label": "장비 비교검사(타 기관·원내 결과)", "folder": None, "record_types": ["COMPARISON"], "formats": ["xlsx", "xls"]},
    # 한 통합 문서(Excel)에 거래처 시트와 장비 시트가 함께 있는 고객사 원본 — 시트별로 기록 유형을 판별한다.
    # 거래처 후보가 먼저 승인되어야 장비가 연결된다(장비는 '기준 데이터 승인 대기' 로 보존 후 재검증).
    "MASTER_COMBINED": {"order": 1, "label": "거래처+장비 통합 Master(한 파일)", "folder": None, "record_types": ["CUSTOMER", "EQUIPMENT", "EQUIPMENT_EVENT"], "formats": ["xlsx", "xls"]},
    # Owner 2026-12-01: AI 대화 첨부 — OCR 만 하고 등록 후보는 만들지 않는다(무엇을 할지는 AI 가 대화 맥락으로 판단). 관리 화면 업로드 유형 아님.
    "CHAT_FILE": {"order": 99, "label": "채팅 첨부(AI 판독)", "folder": None, "record_types": [], "formats": ["pdf", "png", "jpg", "jpeg", "webp"], "internal": True},
}
MASTER_TYPES = {"CUSTOMER", "EQUIPMENT", "EQUIPMENT_EVENT"}
HISTORY_TYPES = {"SERVICE_REPORT", "QC", "CAL", "CONSULTATION"}

# (field, 한글 라벨, 필수 여부)
FIELD_SPECS = {
    # 지역은 선택(고객사 Master 에 지역 열이 없는 경우 — 2026-02-06 거래처 목록). 동명 거래처 보호(DUP-01/02)는 그대로 적용
    "CUSTOMER": [("customer_code", "거래처코드", False), ("name", "거래처명", True), ("region", "지역", False), ("aliases", "별칭", False),
                 ("previous_name", "이전 명칭", False), ("name_changed_on", "명칭 변경일", False),
                 ("account_manager", "담당 직원", False), ("check_flag", "확인", False), ("note", "비고", False)],
    "EQUIPMENT": [("serial_no", "시리얼번호", True), ("model", "모델명", True), ("manufacturer", "제조사", False), ("customer_code", "거래처코드", False),
                  ("customer_name", "설치 거래처명", False), ("customer_region", "설치 지역", False), ("installed_at", "설치일", False), ("status", "상태", False),
                  ("installed_ym", "설치(세팅) 년월", False), ("manufactured_ym", "제조 년월", False), ("category_major", "장비 대분류", False),
                  ("category", "장비 구분", False), ("acquisition_type", "도입 형태", False), ("team", "담당 팀", False),
                  ("account_manager", "담당 직원", False), ("note", "비고", False)],
    "EQUIPMENT_EVENT": [("serial_no", "시리얼번호", True), ("event_date", "일자", True), ("event_type", "유형", True), ("from_customer", "이전 거래처", False),
                        ("to_customer", "신규 거래처", False), ("replaced_by_serial", "교체 장비 시리얼", False), ("note", "비고", False)],
    "SERVICE_REPORT": [("visit_date", "방문일", True), ("customer_code", "거래처코드", False), ("hospital", "병원명", True), ("region", "지역", False),
                       ("model", "장비 모델", True), ("serial", "일련번호", False), ("technician", "담당자", False), ("symptom", "증상", False),
                       ("suspected_cause", "추정 원인", False), ("confirmed_cause", "확정 원인", False), ("action", "조치", True), ("outcome", "결과", False),
                       ("follow_up", "후속 조치", False)],
    "QC": [("serial_no", "시리얼번호", True), ("measured_at", "측정일", True), ("analyte", "항목", True), ("level", "Level", False), ("lot", "Lot", False),
           ("value", "측정값", True), ("unit", "단위", True), ("reference_low", "기준 하한", False), ("reference_high", "기준 상한", False)],
    "CAL": [("serial_no", "시리얼번호", True), ("performed_at", "수행일", True), ("analyte", "항목", True), ("lot", "Lot", False), ("result", "결과", True)],
    "CONSULTATION": [("occurred_at", "일자", True), ("customer_code", "거래처코드", False), ("customer_name", "거래처명", True), ("customer_region", "지역", False),
                     ("serial_no", "시리얼번호", False), ("channel", "유형", False), ("content", "내용", True), ("staff", "담당자", False)],
    "COMPARISON": [("instrument", "검사장비", False), ("analyte", "검사명", True), ("hl_flag", "HL", False), ("dp_flag", "DP", False),
                   ("external_value", "타 기관(외부) 결과", True), ("internal_value", "원내 결과", True), ("unit", "단위", False),
                   ("reference_range", "참고치", False)],
    "MANUAL": [("title", "제목", True), ("doc_kind", "문서 종류", False), ("models", "적용 모델", False), ("doc_version", "버전", False),
               ("manufacturer", "제조사", False), ("revised_on", "개정일", False), ("hw_version", "하드웨어 버전", False), ("sw_version", "소프트웨어 버전", False),
               ("scope", "적용 범위", False)],
}

# 열 머리글 동의어 (정규화 후 비교). 매핑은 제안일 뿐이며 관리자가 수정·확정한다.
SYNONYMS = {
    "customer_code": ["거래처코드", "고객코드", "customercode", "cuscode", "거래처id", "고객id"],
    "name": ["거래처명", "병원명", "고객명", "기관명", "상호", "customername", "name"],
    "region": ["지역", "소재지", "region", "시군구"],
    "aliases": ["별칭", "약칭", "alias", "aliases", "다른이름"],
    "previous_name": ["이전명칭", "구명칭", "변경전명칭", "이전상호"],
    "name_changed_on": ["명칭변경일", "변경일"],
    "serial_no": ["시리얼번호", "시리얼", "일련번호", "serial", "serialno", "s/n", "sn"],
    "serial": ["일련번호", "시리얼번호", "시리얼", "serial", "sn"],
    "model": ["모델명", "모델", "장비모델", "장비명", "model"],
    "instrument": ["검사장비", "장비", "분석기", "instrument"],
    "hl_flag": ["hl", "h/l", "판정"],
    "dp_flag": ["dp", "델타"],
    "external_value": ["이원결과", "외부결과", "수탁결과", "타기관결과", "비교기관결과", "의뢰결과"],
    "internal_value": ["원내결과", "자체결과", "장비결과", "원내"],
    "reference_range": ["참고치", "참고범위", "참고구간", "reference", "referencerange", "정상범위"],
    "manufacturer": ["제조사", "제조원", "maker", "manufacturer", "브랜드", "제조사(품명)", "제조사품명"],
    "customer_name": ["설치거래처명", "설치거래처", "거래처명", "병원명", "고객명", "설치처"],
    "customer_region": ["설치지역", "지역", "소재지"],
    "installed_at": ["설치일", "설치일자", "installdate", "installedat"],
    "status": ["상태", "장비상태", "status"],
    "event_date": ["일자", "이벤트일자", "변경일", "날짜", "date"],
    "event_type": ["유형", "구분", "이벤트", "변경유형", "type"],
    "from_customer": ["이전거래처", "기존거래처", "from"],
    "to_customer": ["신규거래처", "이전후거래처", "to"],
    "replaced_by_serial": ["교체장비시리얼", "신규시리얼", "교체시리얼"],
    "note": ["비고", "메모", "note", "특이사항"],
    "installed_ym": ["세팅년월", "세팅연월", "설치년월", "설치연월"],
    "manufactured_ym": ["제조년월", "제조연월"],
    "category_major": ["장비대분류", "대분류"],
    "category": ["장비구분", "장비분류", "장비종류"],
    "acquisition_type": ["도입형태", "도입구분", "계약형태"],
    "team": ["팀", "담당팀", "소속팀"],
    "account_manager": ["담당자", "담당직원", "영업담당", "관리담당"],
    "check_flag": ["확인", "확인여부", "체크"],
    "visit_date": ["방문일", "방문일자", "작업일", "서비스일"],
    "hospital": ["병원명", "거래처명", "고객명", "거래처"],
    "technician": ["담당자", "엔지니어", "작업자", "기술자"],
    "symptom": ["증상", "고장증상", "접수내용", "문제"],
    "suspected_cause": ["추정원인", "예상원인"],
    "confirmed_cause": ["확정원인", "원인"],
    "action": ["조치", "조치내용", "처리내용", "작업내용"],
    "outcome": ["결과", "처리결과"],
    "follow_up": ["후속조치", "후속", "followup"],
    "measured_at": ["측정일", "측정일자", "qc일자", "date"],
    "performed_at": ["수행일", "cal일자", "보정일", "calibration일"],
    "analyte": ["항목", "검사항목", "검사명", "analyte", "test"],
    "level": ["level", "레벨", "농도"],
    "lot": ["lot", "로트", "lotno"],
    "value": ["측정값", "결과값", "값", "value", "result값"],
    "unit": ["단위", "unit"],
    "reference_low": ["기준하한", "하한", "low"],
    "reference_high": ["기준상한", "상한", "high"],
    "result": ["결과", "판정", "result"],
    "occurred_at": ["일자", "상담일", "통화일", "날짜", "접수일"],
    "channel": ["유형", "구분", "채널", "상담유형"],
    "content": ["내용", "상담내용", "통화내용", "메모"],
    "staff": ["담당자", "상담자", "직원"],
}

EVENT_TYPES = {"설치": "INSTALL", "INSTALL": "INSTALL", "이전": "TRANSFER", "이동": "TRANSFER", "TRANSFER": "TRANSFER",
               "교체": "REPLACE", "REPLACE": "REPLACE", "폐기": "DISPOSE", "DISPOSE": "DISPOSE", "철수": "DISPOSE"}


def required_fields(record_type: str) -> list[str]:
    return [f for f, _, req in FIELD_SPECS[record_type] if req]


def field_names(record_type: str) -> list[str]:
    return [f for f, _, _ in FIELD_SPECS[record_type]]


def labels(record_type: str) -> dict:
    return {f: lbl for f, lbl, _ in FIELD_SPECS[record_type]}
