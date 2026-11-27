"""합성(가상) 마스터 데이터와 합성 서비스리포트 정의.

모든 병원·장비·담당자·수치는 가상이며 실제 회사/환자 데이터가 아니다.
REPORTS 는 합성 스캔을 '그리기' 위한 원고이자 OCR 정확도 평가용 정답셋이다.
파이프라인(OCR/추출)은 이 파일을 절대 읽지 않는다 — 오직 렌더링된 이미지/PDF만 처리한다.
"""

ORG_NAME = "가상의료기기(주) 기술부"

USERS = [
    # email, name, role, department, scope(None=전체 거래처)
    ("admin@demo.local", "관리자 김검수", "ADMIN", "품질관리", None),
    ("staff.a@demo.local", "직원A 이기술", "STAFF", "기술부", None),
    ("staff.b@demo.local", "직원B 박학술", "STAFF", "학술부", ["가람내과의원", "다온의원"]),
]
DEMO_PASSWORD = "Demo!2026"  # 합성 데모 전용. 실제 운영 계정 아님.

# canonical_name, region, aliases
CUSTOMERS = [
    ("가람내과의원", "서울 강남", ["A병원", "가람내과", "가람의원"]),
    ("나래병원", "서울 강남", ["나래병원", "B병원"]),
    ("나래병원", "경기 수원", ["나래병원", "수원 나래병원"]),
    ("다온의원", "인천 연수", ["C병원", "다온의원"]),
    ("라온검진센터", "부산 해운대", ["D병원", "라온검진"]),
    ("미르병원", "대전 유성", ["E병원", "미르병원"]),
    ("바른내과", "광주 북구", ["F병원", "바른내과"]),
]

# customer(name, region), model, serial, installed
DEVICES = [
    (("가람내과의원", "서울 강남"), "DPH20", "DPH20-1001", "2024-03-02"),
    (("가람내과의원", "서울 강남"), "DPH20", "DPH20-1002", "2025-01-15"),
    (("가람내과의원", "서울 강남"), "AFIAS-6", "AF6-2001", "2023-07-10"),
    (("나래병원", "서울 강남"), "AFIAS-6", "AF6-2002", "2024-05-20"),
    (("나래병원", "경기 수원"), "AFIAS-6", "AF6-2003", "2024-06-11"),
    (("나래병원", "경기 수원"), "DPH20", "DPH20-1003", "2025-02-03"),
    (("다온의원", "인천 연수"), "DPH20", "DPH20-1004", "2023-11-30"),
    (("라온검진센터", "부산 해운대"), "AFIAS-6", "AF6-2004", "2022-09-09"),
    (("라온검진센터", "부산 해운대"), "DPH20", "DPH20-1005", "2025-04-01"),
    (("미르병원", "대전 유성"), "AFIAS-6", "AF6-2005", "2024-12-12"),
    # 사례 분석(CBR) 시나리오: 합성 모델 LX-7180 (유사명 LX-7810 은 다른 모델)
    (("가람내과의원", "서울 강남"), "LX-7180", "LX7180-01", "2025-02-10"),
    (("다온의원", "인천 연수"), "LX-7180", "LX7180-02", "2025-03-05"),
    (("라온검진센터", "부산 해운대"), "LX-7180", "LX7180-03", "2025-04-12"),
    (("미르병원", "대전 유성"), "LX-7180", "LX7180-04", "2025-01-20"),
    (("나래병원", "서울 강남"), "LX-7180", "LX7180-05", "2025-06-01"),
    (("바른내과", "광주 북구"), "LX-7810", "LX7810-01", "2025-05-15"),
]

# render: png | jpg | pdf_scan (이미지 PDF, 텍스트 레이어 없음) | pdf_text (텍스트 레이어 PDF)
# quality: clean | skew | noisy | poor
REPORTS = [
    dict(file="SR-2026-001_가람_DPH20.png", render="png", quality="clean", expect="APPROVE",
         doc_no="SR-2026-001", visit_date="2026-09-08", hospital="가람내과의원 (서울 강남)", model="DPH20", serial="DPH20-1001",
         technician="이기술", symptom="QC Level 2 HbA1c 상한 근접", suspected_cause="시약 보관 온도 편차", confirmed_cause="미확인",
         action="시약 교체 및 광학부 세척", outcome="QC 재측정 결과 정상 범위", follow_up="2주 후 QC 추이 확인",
         qc=[("2026-09-08", "HbA1c", "L1", "QC2409A", "5.4", "%"), ("2026-09-08", "HbA1c", "L2", "QC2409A", "9.8", "%"),
             ("2026-09-08", "CRP", "L1", "CR2409B", "12.5", "mg/L")],
         cal=[]),
    dict(file="SR-2026-002_가람_DPH20.jpg", render="jpg", quality="skew", expect="APPROVE",
         doc_no="SR-2026-002", visit_date="2026-10-12", hospital="가람내과의원 (서울 강남)", model="DPH20", serial="DPH20-1001",
         technician="이기술", symptom="QC Level 2 HbA1c 상한 초과 재발", suspected_cause="시약 lot 변경 후 보정 미실시", confirmed_cause="보정값 미반영",
         action="캘리브레이션 재실시", outcome="QC 재측정 결과 정상 범위", follow_up="lot 변경 시 보정 절차 안내",
         qc=[("2026-10-12", "HbA1c", "L1", "QC2410A", "5.6", "%"), ("2026-10-12", "HbA1c", "L2", "QC2410A", "10.4", "%"),
             ("2026-10-12", "HbA1c", "L2", "QC2410A", "9.9", "%")],
         cal=[("2026-10-12", "HbA1c", "CA2410", "통과")]),
    dict(file="SR-2026-003_가람_DPH20-2호기.png", render="png", quality="clean", expect="APPROVE",
         doc_no="SR-2026-003", visit_date="2026-10-20", hospital="가람내과의원 (서울 강남)", model="DPH20", serial="DPH20-1002",
         technician="최현장", symptom="카트리지 인식 오류 간헐 발생", suspected_cause="리더부 오염", confirmed_cause="리더부 오염",
         action="리더부 청소 및 펌웨어 점검", outcome="오류 재현 안 됨", follow_up="없음",
         qc=[("2026-10-20", "CRP", "L1", "CR2410C", "8.7", "mg/L"), ("2026-10-20", "CRP", "L2", "CR2410C", "41.2", "mg/L")],
         cal=[]),
    dict(file="SR-2026-004_수원나래_AFIAS6.pdf", render="pdf_scan", quality="clean", expect="APPROVE", pages=2,
         doc_no="SR-2026-004", visit_date="2026-10-15", hospital="나래병원 (경기 수원)", model="AFIAS-6", serial="AF6-2003",
         technician="이기술", symptom="TSH 결과 변동 폭 증가", suspected_cause="온도 센서 편차", confirmed_cause="미확인",
         action="온도 센서 점검 및 QC 재측정", outcome="원문 확인 필요", follow_up="1개월 후 재방문",
         qc=[("2026-10-15", "TSH", "L1", "TS2410", "0.52", "uIU/mL"), ("2026-10-15", "TSH", "L2", "TS2410", "4.85", "uIU/mL"),
             ("2026-10-15", "T4", "L1", "T42410", "1.12", "ng/dL")],
         cal=[("2026-10-15", "TSH", "TC2410", "통과"), ("2026-10-15", "T4", "TC2410", "재수행 필요")]),
    dict(file="SR-2026-005_나래_지역누락.png", render="png", quality="clean", expect="NEEDS_INPUT(ENT 동명 병원)",
         doc_no="SR-2026-005", visit_date="2026-10-22", hospital="나래병원", model="AFIAS-6", serial=None,
         technician="최현장", symptom="장비 부팅 지연", suspected_cause="저장 공간 부족", confirmed_cause="미확인",
         action="로그 정리", outcome="부팅 시간 정상화", follow_up="없음", qc=[], cal=[]),
    dict(file="SR-2026-006_다온_필드누락.png", render="png", quality="clean", expect="NEEDS_INPUT(EXT 누락)",
         doc_no="SR-2026-006", visit_date="2026-10-25", hospital="다온의원 (인천 연수)", model="DPH20", serial=None,
         technician="이기술", symptom="QC 데이터 전송 실패", suspected_cause=None, confirmed_cause=None,
         action=None, outcome="원문 확인 필요", follow_up=None, qc=[], cal=[]),
    dict(file="SR-2026-007_라온_텍스트PDF.pdf", render="pdf_text", quality="clean", expect="APPROVE",
         doc_no="SR-2026-007", visit_date="2026-11-03", hospital="라온검진센터 (부산 해운대)", model="AFIAS-6", serial="AF6-2004",
         technician="최현장", symptom="HbA1c 결과 지연 출력", suspected_cause="프린터 모듈 과열", confirmed_cause="프린터 모듈 과열",
         action="프린터 모듈 교체", outcome="정상 출력 확인", follow_up="없음",
         qc=[("2026-11-03", "HbA1c", "L1", "QC2411A", "5.5", "%"), ("2026-11-03", "HbA1c", "L2", "QC2411A", "9.7", "%")],
         cal=[]),
    dict(file="SR-2026-008_미르_일련번호불일치.png", render="png", quality="clean", expect="FAIL(ENT 일련번호-거래처 불일치)",
         doc_no="SR-2026-008", visit_date="2026-11-05", hospital="미르병원 (대전 유성)", model="DPH20", serial="DPH20-1001",
         technician="이기술", symptom="QC 상한 초과", suspected_cause="시약 문제", confirmed_cause="미확인",
         action="시약 교체", outcome="정상", follow_up="없음",
         qc=[("2026-11-05", "HbA1c", "L1", "QC2411B", "5.7", "%")], cal=[]),
    dict(file="SR-2026-009_다온_수치모순.png", render="png", quality="clean", expect="NEEDS_INPUT(CON 본문-표 수치 모순)",
         doc_no="SR-2026-009", visit_date="2026-11-10", hospital="다온의원 (인천 연수)", model="DPH20", serial="DPH20-1004",
         technician="최현장", symptom="CRP 15.2 mg/L 로 상승 보고", suspected_cause="시약 lot 편차", confirmed_cause="미확인",
         action="QC 재측정", outcome="재측정 후 관찰", follow_up="lot 교체 검토",
         qc=[("2026-11-10", "CRP", "L1", "CR2411A", "12.5", "mg/L")], cal=[]),
    dict(file="SR-2026-010_저품질스캔.jpg", render="jpg", quality="poor", expect="NEEDS_INPUT(저품질 OCR)",
         doc_no="SR-2026-010", visit_date="2026-11-12", hospital="라온검진센터 (부산 해운대)", model="DPH20", serial="DPH20-1005",
         technician="이기술", symptom="화면 터치 불량", suspected_cause="터치 패널 노후", confirmed_cause="미확인",
         action="터치 보정", outcome="부분 개선", follow_up="패널 교체 견적",
         qc=[], cal=[]),
    dict(file="SR-2026-011_가람_AFIAS6.png", render="png", quality="noisy", expect="APPROVE",
         doc_no="SR-2026-011", visit_date="2026-11-14", hospital="가람내과의원 (서울 강남)", model="AFIAS-6", serial="AF6-2001",
         technician="최현장", symptom="정기 점검", suspected_cause=None, confirmed_cause=None,
         action="정기 점검 및 QC 확인", outcome="정상", follow_up="6개월 후 정기 점검",
         qc=[("2026-11-14", "TSH", "L1", "TS2411", "0.49", "uIU/mL"), ("2026-11-14", "TSH", "L2", "TS2411", "4.91", "uIU/mL")],
         cal=[]),
    dict(file="SR-2026-012_가람_DPH20_재발.png", render="png", quality="clean", expect="APPROVE",
         doc_no="SR-2026-012", visit_date="2026-11-18", hospital="가람내과의원 (서울 강남)", model="DPH20", serial="DPH20-1001",
         technician="이기술", symptom="QC Level 2 HbA1c 상한 초과", suspected_cause="광학부 오염 의심", confirmed_cause="미확인",
         action="광학부 세척 및 QC 재측정", outcome="QC 재측정 결과 정상 범위", follow_up="동일 증상 재발 시 광학 모듈 교체 검토",
         qc=[("2026-11-18", "HbA1c", "L1", "QC2411A", "5.5", "%"), ("2026-11-18", "HbA1c", "L2", "QC2411A", "10.6", "%"),
             ("2026-11-18", "HbA1c", "L2", "QC2411A", "9.6", "%")],
         cal=[]),
]

# 특수 fixture (정답셋 아님)
SPECIAL_FILES = [
    dict(file="SR-2026-001_가람_DPH20_사본.png", kind="duplicate_of", of="SR-2026-001_가람_DPH20.png", expect="DUPLICATE"),
    dict(file="SR-2026-099_손상파일.pdf", kind="corrupt", expect="FAILED(OCR 실패)"),
]

FIELD_LABELS = [
    ("visit_date", "방문일"),
    ("hospital", "병원명"),
    ("model", "장비 모델"),
    ("serial", "일련번호"),
    ("technician", "담당자"),
    ("symptom", "증상"),
    ("suspected_cause", "추정 원인"),
    ("confirmed_cause", "확정 원인"),
    ("action", "조치"),
    ("outcome", "결과"),
    ("follow_up", "후속 조치"),
]
