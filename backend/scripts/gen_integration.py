"""데이터 통합 관리용 합성 Excel(.xlsx/.xls)·PDF 생성기 (가상 데이터, 실제 회사 자료 아님).

출력: fixtures/synthetic/integration/<0X_folder>/*
의도적 결함 포함 — 각 파일 하단 EXPECTED 주석 및 integration_expected.json 참조.
"""
import json
import random
import shutil
from pathlib import Path

import openpyxl
import xlwt
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from app.config import REPO_DIR, get_settings  # noqa: F401
from scripts.fixture_data import CUSTOMERS, DEVICES

OUT = get_settings().fixtures_dir / "integration"
FONT = "/usr/share/fonts/truetype/nanum/NanumGothic.ttf"
EXPECTED = []


def _xlsx(path: Path, sheets: dict[str, list[list]]):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for r in rows:
            ws.append(r)
    wb.save(path)


def customers(d: Path):
    rows = [["가상의료기기(주) 거래처 목록 — 합성 데이터"], [],
            ["거래처코드", "거래처명", "지역", "별칭", "이전 명칭", "명칭 변경일"]]
    for name, region, aliases in CUSTOMERS:
        prev, changed = (("다온내과", "2025-03-01") if name == "다온의원" else (None, None))
        rows.append([None, name, region, ";".join(a for a in aliases if a != name), prev, changed])
    rows.append([None, "가람내과의원", "서울 서초", "가람서초", None, None])  # 동명 다른 지역 → DUP-02 (자동 병합 금지)
    rows.append([None, "한빛의원", None, None, None, None])  # 지역 누락 → EXT-01
    _xlsx(d / "customers_master.xlsx", {"거래처": rows})
    EXPECTED.append({"file": "01_customers/customers_master.xlsx", "rows": len(CUSTOMERS) + 2,
                     "defects": {"가람내과의원(서울 서초)": "DUP-02", "한빛의원": "EXT-01"}})


def equipment(d: Path):
    variants = {"DPH20": ["DPH20", "DPH-20", "dph 20"], "AFIAS-6": ["AFIAS-6", "AFIAS6", "afias 6"], "LX-7180": ["LX-7180", "LX7180", "lx 7180"], "LX-7810": ["LX-7810", "LX7810", "lx-7810"]}
    rows = [["시리얼번호", "모델명", "제조사", "설치 거래처명", "설치 지역", "설치일", "상태"]]
    for i, ((cname, region), model, serial, inst) in enumerate(DEVICES):
        rows.append([serial, variants[model][i % 3], None, cname, region, inst, "사용중"])
    rows.append(["XQ9-0001", "XQ-900", None, "다온의원", "인천 연수", "2025-08-01", "사용중"])  # 미등록 모델 → EXT-06
    rows.append(["DPH20-1001", "DPH20", None, "미르병원", "대전 유성", "2025-01-01", "사용중"])  # 파일 내 시리얼 중복 → DUP-03
    rows.append(["DPH20-1006", "DPH20", None, "한결의원", "광주 서구", "2025-05-05", "사용중"])  # 미등록 거래처 → ENT-01 (미연결)
    events = [["시리얼번호", "일자", "유형", "이전 거래처", "신규 거래처", "교체 장비 시리얼", "비고"],
              ["AF6-2005", "2026-11-20", "이전", "미르병원", "라온검진센터", None, "합성 이전 이력"],
              ["DPH20-1004", "2026-11-21", "이전", "가람내과의원", "미르병원", None, "이전 거래처 불일치 → CON-07"]]
    _xlsx(d / "equipment_master.xlsx", {"장비": rows, "이전·교체 이력": events})
    EXPECTED.append({"file": "02_equipment/equipment_master.xlsx", "rows": len(DEVICES) + 3 + 2,
                     "defects": {"XQ9-0001": "EXT-06", "DPH20-1001(미르)": "DUP-03", "DPH20-1006": "ENT-01", "DPH20-1004 이전": "CON-07"}})


def service_history(d: Path):
    rows = [["방문일", "병원명", "지역", "장비 모델", "일련번호", "담당자", "증상", "추정 원인", "확정 원인", "조치", "결과", "후속 조치"],
            ["2026-09-02", "라온검진센터", "부산 해운대", "AFIAS-6", "AF6-2004", "최현장", "TSH QC L2 하한 근접", "시약 보관 온도", "미확인", "시약 교체", "정상", "없음"],
            ["2026-09-20", "미르병원", "대전 유성", "AFIAS-6", "AF6-2005", "이기술", "부팅 지연", "저장 공간 부족", "저장 공간 부족", "로그 정리", "정상", "없음"],
            ["2026-09-25", "다온의원", "인천 연수", "DPH20", "DPH20-7777", "이기술", "QC 전송 실패", None, None, "네트워크 점검", "원문 확인 필요", None]]  # 미등록 시리얼 → ENT-02
    _xlsx(d / "service_history_2026Q3.xlsx", {"서비스이력": rows})
    EXPECTED.append({"file": "03_service_reports/service_history_2026Q3.xlsx", "rows": 3, "defects": {"DPH20-7777": "ENT-02"}})


LX_ROWS = [  # 방문일, 병원, 지역, 모델, 시리얼, 담당, 증상, 추정, 확정, 조치, 결과, 후속
    ["2026-05-02", "미르병원", "대전 유성", "LX-7180", "LX7180-04", "이기술", "시약 라인 누수", "튜브 노후", "미확인", "접착제로 임시 밀봉", "부분 개선", "부품 입고 후 재방문"],
    ["2026-05-20", "미르병원", "대전 유성", "LX-7180", "LX7180-04", "이기술", "누수 재발", "튜브 노후", "튜브 균열", "튜브 교체 및 실링 교체", "정상", "없음"],
    ["2026-06-03", "가람내과의원", "서울 강남", "LX-7180", "LX7180-01", "최현장", "시약 라인 누수", "튜브 마모", "미확인", "튜브 교체", "누수 없음 확인", "없음"],
    ["2026-07-20", "가람내과의원", "서울 강남", "LX-7180", "LX7180-01", "최현장", "누액 재발(펌프 하단)", "펌프 씰 손상 의심", "미확인", "펌프 교체 및 튜브 교체", "정상", "3개월 후 점검"],
    ["2026-08-05", "다온의원", "인천 연수", "LX-7180", "LX7180-02", "이기술", "Leak 발생(하단 트레이)", "피팅 이완", "미확인", "피팅 조임", None, "1주 후 재방문"],
    ["2026-08-05", "다온의원", "인천 연수", "LX-7180", "LX7180-02", "이기술", "Leak 발생(하단 트레이)", "피팅 이완", "미확인", "피팅 조임", None, "1주 후 재방문"],  # 중복 행
    ["2026-08-12", "다온의원", "인천 연수", "LX-7180", "LX7180-02", "이기술", "누수 지속", "실링 손상", "실링 손상", "실링 교체", "해결", "없음"],
    ["2026-09-10", "라온검진센터", "부산 해운대", "LX-7180", "LX7180-03", "최현장", "액체 유출", "튜브 마모", "미확인", "튜브 교체", "누액 감소, 소량 잔존", "부품 추가 확인"],
    ["2026-09-14", "바른내과", "광주 북구", "LX-7810", "LX7810-01", "최현장", "누수", "드레인 막힘", "드레인 막힘", "드레인 교체", "정상", "없음"],  # 유사명 다른 모델
    ["2026-09-30", "다온의원", "인천 연수", "LX-7180", "LX7180-02", "이기술", "정기 점검", None, None, "점검", "이상 없음", "없음"],
    ["2026-10-01", "나래병원", "서울 강남", "LX-7180", "LX7180-05", "최현장", "누액", "미확인", "미확인", "튜브 교체", "원문 확인 필요", "결과 확인 예정"],
    ["2026-10-01", "미르병원", "대전 유성", "LX-7180", "LX7180-04", "이기술", "정기 점검", None, None, "점검", "이상 없음", "없음"],
    ["2026-10-07", "가람내과의원", "서울 강남", "LX-7180", "LX7180-99", "최현장", "누액", None, None, "튜브 교체", "정상", None],  # 미등록 시리얼
    ["2026-11-02", "가람내과의원", "서울 강남", "LX-7180", "LX7180-01", "최현장", "정기 점검", None, None, "점검", "이상 없음", "없음"],
]


def lx_history(d: Path):
    head = ["방문일", "병원명", "지역", "장비 모델", "일련번호", "담당자", "증상", "추정 원인", "확정 원인", "조치", "결과", "후속 조치"]
    _xlsx(d / "service_history_LX7180.xlsx", {"서비스이력": [head] + LX_ROWS})
    EXPECTED.append({"file": "03_service_reports/service_history_LX7180.xlsx", "rows": len(LX_ROWS),
                     "expected_cbr": {"model": "LX-7180", "symptom": "LEAK", "customers": 5, "devices": 5, "unique_cases": 6, "visits": 8, "resolved": 4, "partial": 1,
                                      "unresolved": 0, "unknown": 1, "resolution_rate": 0.8, "recurrence_eligible": 3, "recurred": 1, "recurrence_insufficient": 1,
                                      "excluded_other_model": 1, "excluded_duplicate": 1, "excluded_unidentified": 1, "prohibited": "ADHESIVE_SEAL"}})


def qc_cal(d: Path):
    rnd = random.Random(20261127)
    devs = {"DPH20-1001": ("DPH20", ["HbA1c"]), "DPH20-1002": ("DPH20", ["HbA1c"]), "AF6-2003": ("AFIAS-6", ["TSH"]), "DPH20-1004": ("DPH20", ["HbA1c"])}
    base = {"HbA1c": {"L1": (5.5, 0.15), "L2": (9.9, 0.3)}, "TSH": {"L1": (0.5, 0.03), "L2": (4.9, 0.15)}}
    unit = {"HbA1c": "%", "TSH": "uIU/mL"}
    dates = ["2026-09-15", "2026-09-29", "2026-10-06", "2026-10-27", "2026-11-10", "2026-11-24"]
    qc = [["시리얼번호", "측정일", "항목", "Level", "Lot", "측정값", "단위", "기준 하한", "기준 상한"]]
    for serial, (_, analytes) in devs.items():
        for dt in dates:
            for an in analytes:
                for lv, (mu, sd) in base[an].items():
                    v = round(rnd.gauss(mu, sd), 2 if an == "TSH" else 1)
                    qc.append([serial, dt, an, lv, f"{'QC' if an == 'HbA1c' else 'TS'}{dt[2:4]}{dt[5:7]}X", v, unit[an], None, None])
    qc.append(["DPH20-9999", "2026-10-06", "HbA1c", "L1", "QC2610X", 5.4, "%", None, None])  # 미등록 시리얼 → ENT-02
    qc.append(["DPH20-1002", "2026-10-06", "HbA1c", "L2", "QC2610Y", 10.1, "mg/dL", None, None])  # 단위 오류 → NUM-02
    qc.append(["AF6-2005", "2024-01-05", "TSH", "L1", "TS2401", 0.51, "uIU/mL", None, None])  # 설치일 이전 → CON-09
    qc.append(["DPH20-1001", "2026-10-12", "HbA1c", "L2", "QC2410A", 10.9, "%", None, None])  # 승인 SR QC와 동일 조건 다른 값 → CON-05
    qc.append(["DPH20-1001", "2026-11-24", "HbA1c", "L1", "QC2611Z", 5.6, "%", 6.0, 5.0])  # 기준 하한>상한 → CON-08
    cal = [["시리얼번호", "수행일", "항목", "Lot", "결과"],
           ["DPH20-1001", "2026-09-15", "HbA1c", "CA2609", "통과"], ["DPH20-1002", "2026-09-29", "HbA1c", "CA2609", "통과"],
           ["AF6-2003", "2026-10-06", "TSH", "TC2610", "재수행 필요"], ["AF6-2003", "2026-10-07", "TSH", "TC2610", "통과"],
           ["DPH20-1004", "2026-11-10", "HbA1c", "CA2611", "통과"], ["DPH20-8888", "2026-11-10", "HbA1c", "CA2611", "통과"]]  # 미등록 → ENT-02
    _xlsx(d / "qc_cal_2026H2.xlsx", {"QC": qc, "Cal": cal})
    EXPECTED.append({"file": "04_qc_calibration/qc_cal_2026H2.xlsx", "rows": len(qc) - 1 + len(cal) - 1,
                     "defects": {"DPH20-9999": "ENT-02", "mg/dL": "NUM-02", "AF6-2005 2024": "CON-09", "DPH20-1001 10.9": "CON-05", "ref": "CON-08", "DPH20-8888": "ENT-02"}})
    # PDF 표 (텍스트 레이어)
    pdfmetrics.registerFont(TTFont("NanumGothic", FONT))
    c = canvas.Canvas(str(d / "qc_report_AF6-2003_2026-11.pdf"), pagesize=A4)
    c.setFont("NanumGothic", 14)
    c.drawString(50, 800, "QC 결과 보고서 (합성 데이터) — AF6-2003")
    c.setFont("NanumGothic", 10)
    y = 770
    cols = [50, 140, 220, 280, 330, 400, 460]
    for r in [["시리얼번호", "측정일", "항목", "Level", "Lot", "측정값", "단위"], ["AF6-2003", "2026-11-17", "TSH", "L1", "TS2611", "0.53", "uIU/mL"],
              ["AF6-2003", "2026-11-17", "TSH", "L2", "TS2611", "4.88", "uIU/mL"], ["AF6-2003", "2026-11-17", "T4", "L1", "T42611", "1.10", "ng/dL"]]:
        for x, t in zip(cols, r):
            c.drawString(x, y, t)
        y -= 18
    c.showPage()
    c.save()
    EXPECTED.append({"file": "04_qc_calibration/qc_report_AF6-2003_2026-11.pdf", "rows": 3, "defects": {}})


def consultations(d: Path):
    wb = xlwt.Workbook(encoding="utf-8")
    ws = wb.add_sheet("상담")
    rows = [["일자", "거래처명", "지역", "시리얼번호", "유형", "내용", "담당자"],
            ["2026-10-13", "가람내과의원", "서울 강남", "DPH20-1001", "전화", "QC L2 상한 초과 재발 문의. 방문 일정 협의.", "이기술"],
            ["2026-10-21", "가람내과의원", "서울 강남", "DPH20-1002", "전화", "카트리지 인식 오류 재발 여부 확인 요청", "최현장"],
            ["2026-11-04", "라온검진센터", "부산 해운대", None, "메일", "프린터 교체 후 출력 상태 양호 회신", "최현장"],
            ["2026-11-11", "다온의원", "인천 연수", "DPH20-1004", "전화", "CRP 수치 상승 관련 lot 교체 문의", "이기술"],
            ["2026-11-15", "나래병원", None, None, "전화", "장비 소음 문의", "박학술"]]  # 동명 병원 지역 누락 → ENT-01 AMBIGUOUS
    for i, r in enumerate(rows):
        for j, v in enumerate(r):
            if v is not None:
                ws.write(i, j, v)
    wb.save(str(d / "consultations_2026.xls"))
    EXPECTED.append({"file": "05_consultations/consultations_2026.xls", "rows": 5, "defects": {"나래병원(지역 없음)": "ENT-01 AMBIGUOUS"}})
    c = canvas.Canvas(str(d / "consultation_note_2026-11-19.pdf"), pagesize=A4)
    c.setFont("NanumGothic", 14)
    c.drawString(50, 800, "상담 기록지 (합성 데이터)")
    c.setFont("NanumGothic", 11)
    y = 770
    for ln in ["일자: 2026-11-19", "거래처명: 미르병원", "지역: 대전 유성", "시리얼번호: AF6-2005", "유형: 방문", "담당자: 이기술",
               "내용: 장비 이전 일정 사전 협의. 라온검진센터로 이전 예정이며 이전 전 QC 확인 필요."]:
        c.drawString(50, y, ln)
        y -= 20
    c.showPage()
    c.save()
    EXPECTED.append({"file": "05_consultations/consultation_note_2026-11-19.pdf", "rows": 1, "defects": {}})


def _manual_pdf(path: Path, pages: list[list[str]]):
    c = canvas.Canvas(str(path), pagesize=A4)
    for lines in pages:
        c.setFont("NanumGothic", 12)
        y = 800
        for ln in lines:
            c.drawString(50, y, ln)
            y -= 22
        c.showPage()
    c.save()


def manuals(d: Path):
    _manual_pdf(d / "LX7180_누액대응_SOP_v2.0.pdf", [
        ["LX-7180 누액 대응 표준작업절차서 SOP (합성 문서)", "버전: 2.0", "개정일: 2026-03-10", "제조사: (합성) 제조사C", "적용 모델: LX-7180",
         "하드웨어: Rev.C", "소프트웨어: FW 3.x", "적용 범위: LX-7180 시약 라인 누액"],
        ["1. 누액 발생 시 반드시 전원을 차단한 후 시약 라인과 연결부를 점검한다.", "2. 마모·균열이 확인되면 펌프 튜브 교체를 권장한다.",
         "3. 실링 손상이 확인되면 실링 교체를 권장한다.", "4. 접착제 또는 실리콘을 이용한 임시 밀봉은 금지한다.",
         "5. 펌프 교체는 제조사 기술지원 확인 후 진행한다.", "※ 합성 데모 문서이며 실제 제조사 매뉴얼이 아니다."]])
    _manual_pdf(d / "LX7180_정비매뉴얼_v1.1.pdf", [
        ["LX-7180 정비 매뉴얼 (합성 문서, 구버전)", "버전: 1.1", "개정일: 2024-05-02", "제조사: (합성) 제조사C", "적용 모델: LX-7180",
         "하드웨어: Rev.B", "소프트웨어: FW 2.x", "적용 범위: LX-7180 일반 정비"],
        ["1. 누수 시 피팅 조임을 우선 실시한다.", "2. 펌프 튜브 교체는 6개월마다 권장한다.", "※ 합성 데모 문서이며 실제 제조사 매뉴얼이 아니다."]])
    EXPECTED.append({"file": "06_manuals/LX7180_*.pdf", "rows": 2, "defects": {"v1.1": "SUPERSEDED, 피팅 조임 우선 지침이 현행과 충돌"}})
    c = canvas.Canvas(str(d / "DPH20_QC_SOP_v1.2.pdf"), pagesize=A4)
    pages = [["DPH20 정도관리(QC) 표준작업절차서 SOP (합성 문서)", "버전: 1.2", "개정일: 2026-01-15", "제조사: (합성) 제조사A", "적용 모델: DPH20",
              "1. 목적: DPH20 장비의 QC 운영 절차를 정한다.", "2. QC Level 1/2 를 매 근무일 측정한다.",
              "3. QC 상한 초과 시 시약 lot 변경 여부를 확인하고 캘리브레이션 재실시를 검토한다."],
             ["4. 상한 초과가 반복되면 광학부 세척 후 재측정한다.", "5. 조치 결과는 서비스리포트에 기록하고 담당자 확인을 받는다.",
              "※ 본 문서는 합성 데모 문서이며 실제 제조사 매뉴얼이 아니다."]]
    for lines in pages:
        c.setFont("NanumGothic", 12)
        y = 800
        for ln in lines:
            c.drawString(50, y, ln)
            y -= 22
        c.showPage()
    c.save()
    EXPECTED.append({"file": "06_manuals/DPH20_QC_SOP_v1.2.pdf", "rows": 1, "defects": {}})


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    folders = {"01_customers": customers, "02_equipment": equipment, "03_service_reports": lambda p: (service_history(p), lx_history(p)), "04_qc_calibration": qc_cal,
               "05_consultations": consultations, "06_manuals": manuals}
    pdfmetrics.registerFont(TTFont("NanumGothic", FONT))
    for name, fn in folders.items():
        p = OUT / name
        p.mkdir(parents=True)
        fn(p)
    (OUT / "integration_expected.json").write_text(json.dumps(EXPECTED, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"generated integration fixtures in {OUT}")


if __name__ == "__main__":
    main()
