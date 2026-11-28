"""고객사 Master(2026-02-06) → 업로드용 정리본(거래처 + 장비 테이블 형식) 1개 파일 생성.

규칙(PROPOSED, Owner 2026-11-28 요청):
- 거래처 시트: 병원리스트 그대로(고객사 등록 자료만, 새 거래처 생성 없음). 거래처명이 빈 행은 제외.
- 장비 시트: RAW DATA 전 행. 병원명은 Master 거래처명과 '표시 제거 후 정확히 1곳 일치'면 Master 이름으로 맞추고 원본은 '원본 병원명'에 보존.
- 제조사·장비구분 보정: 장비명(모델) 별로 '일관된 행'(장비구분 ↔ 장비명 분류가 조직 다수결과 일치)의 제조사·장비구분 다수결을 기준값으로 삼아,
  불일치 행만 기준값으로 바꾸고 원본·사유를 남긴다. 근거(일관된 행 2건 이상, 다수결 70% 이상)가 없으면 바꾸지 않고 '확인 필요'.
- 업로드 대상 열 이름은 시스템 표준 열(거래처명 / 설치 거래처명·모델명·시리얼번호·제조사·장비 구분 …). 보정 기록 열은 시스템이 무시.
사용: python -m scripts.clean_master <원본 Master.xlsx> <출력.xlsx> <검토목록.xlsx>   (실제 자료 파일은 저장소에 넣지 말 것)
"""
import collections
import re
import sys

import openpyxl
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

SRC, OUT, REVIEW = sys.argv[1:4]
_PREFIX = re.compile(r"^\d{4}[^_]{0,6}_")
_TAG = re.compile(r"^[(（][^)）]{1,6}[)）]\s*")


def norm(s):
    s = str(s or "").strip()
    s = re.sub(r"\*+$", "", s).strip()
    s = _TAG.sub("", _PREFIX.sub("", s))
    return re.sub(r"\s+", "", s).lower()


def model_class(m):
    return str(m or "").split(",")[0].strip()


wb = openpyxl.load_workbook(SRC, read_only=True, data_only=True)
L = list(wb["병원리스트"].iter_rows(values_only=True))
hl = next(i for i, r in enumerate(L[:10]) if r and "거래처명" in [str(x).strip() if x else "" for x in r])
LH = [str(x).strip() if x else "" for x in L[hl]]
cust = [dict(zip(LH, r)) for r in L[hl + 1:] if r and r[LH.index("거래처명")]]
R = list(wb["RAW DATA"].iter_rows(values_only=True))
hr = next(i for i, r in enumerate(R[:10]) if r and "병원명" in [str(x).strip() if x else "" for x in r])
RH = [str(x).strip() if x else "" for x in R[hr]]
eq = [dict(zip(RH, r)) for r in R[hr + 1:] if r and r[RH.index("병원명")]]

# 병원명 → Master 이름
idx = collections.defaultdict(set)
for c in cust:
    idx[norm(c["거래처명"])].add(str(c["거래처명"]).strip())

# 장비구분 → 기대 장비명 분류(조직 다수결), 일관된 행
pairs = collections.Counter((str(d.get("장비구분") or "").strip(), model_class(d.get("장비명"))) for d in eq)
best = {}
for (cat, cls), n in pairs.items():
    if cat and (cat not in best or n > pairs[(cat, best[cat])]):
        best[cat] = cls
consistent = lambda d: best.get(str(d.get("장비구분") or "").strip()) == model_class(d.get("장비명"))
by_model = collections.defaultdict(lambda: {"mfr": collections.Counter(), "cat": collections.Counter(), "major": collections.Counter()})
for d in eq:
    if consistent(d):
        k = re.sub(r"\s+", "", str(d.get("장비명") or "")).lower()
        by_model[k]["mfr"][str(d.get("제조사(품명)") or "").strip()] += 1
        by_model[k]["cat"][str(d.get("장비구분") or "").strip()] += 1
        by_model[k]["major"][str(d.get("장비대분류") or "").strip()] += 1


def majority(cnt: collections.Counter):
    if not cnt:
        return None
    v, n = cnt.most_common(1)[0]
    tot = sum(cnt.values())
    return v if (n >= 2 and n / tot >= 0.7 and v) else None


stats = collections.Counter()
out_rows, review = [], []
for d in eq:
    raw_h = str(d["병원명"]).strip()
    hits = idx.get(norm(raw_h), set())
    hosp = next(iter(hits)) if len(hits) == 1 else raw_h
    stats["병원명 Master 일치" if len(hits) == 1 else ("병원명 복수 일치(원본 유지)" if hits else "병원명 Master 없음(원본 유지)")] += 1
    if len(hits) == 1 and hosp != raw_h:
        stats["병원명 표기 보정"] += 1
    cat, mfr, major = (str(d.get(k) or "").strip() for k in ("장비구분", "제조사(품명)", "장비대분류"))
    note = []
    if not consistent(d) and cat:
        k = re.sub(r"\s+", "", str(d.get("장비명") or "")).lower()
        bm = by_model.get(k)
        nm, nc, nj = (majority(bm["mfr"]), majority(bm["cat"]), majority(bm["major"])) if bm else (None, None, None)
        if nm and nc:
            if nm != mfr:
                note.append(f"제조사 {mfr or '(빈칸)'}→{nm}")
            if nc != cat:
                note.append(f"장비구분 {cat}→{nc}")
            if nj and nj != major:
                note.append(f"대분류 {major or '(빈칸)'}→{nj}")
            mfr, cat, major = nm, nc, (nj or major)
            stats["제조사·장비구분 보정(같은 모델 다수결)"] += 1
        else:
            note.append("장비구분·장비명 불일치 — 근거 부족, 원본 유지(확인 필요)")
            stats["불일치·근거 부족(원본 유지)"] += 1
    sn = d.get("S/N")
    row = [hosp, major, cat, mfr, d.get("장비명"), sn, d.get("제조년월"), d.get("세팅 년월"), d.get("도입 형태"), d.get("팀"), d.get("담당자"), d.get("비고"),
           raw_h if hosp != raw_h else None, str(d.get("장비구분") or "").strip() if note else None, str(d.get("제조사(품명)") or "").strip() if note else None,
           " / ".join(note) or None]
    out_rows.append(row)
    flags = []
    if not len(hits) == 1:
        flags.append("설치처 Master 미일치")
    if sn in (None, ""):
        flags.append("S/N 없음")
    if note:
        flags.append(note[-1])
    if flags:
        review.append([raw_h, d.get("장비명"), sn, " · ".join(flags)])

# 업로드 파일
o = openpyxl.Workbook()
HF, HB = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="305496")
FIX = PatternFill("solid", fgColor="FFF2CC")


def sheet(ws, header, rows, widths):
    ws.append(header)
    for c in ws[1]:
        c.font, c.fill = HF, HB
    for r in rows:
        ws.append(r)
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


ws0 = o.active
ws0.title = "안내"
for line in ["업로드용 정리본 — 고객사 Master(2026-02-06) 기반 자동 정리 (원본 파일은 그대로 보존)",
             "업로드: 웹 '운영 자료 적재' → Master 칸에 이 파일. 시스템이 '거래처' 시트를 거래처, '장비' 시트를 설치 장비로 인식합니다.",
             "거래처: 병원리스트 그대로(새 거래처 생성 없음).",
             "장비: 병원명이 Master 와 표시(*, 연도_, (서진) 등) 차이만 있으면 Master 이름으로 맞춤 — 원본은 '원본 병원명' 열.",
             "제조사·장비구분: 같은 모델의 일관된 행 다수결로 보정(노란 칸) — 원본·사유는 오른쪽 열. 근거 부족은 원본 유지 + '확인 필요'.",
             "보류: 설치처 미일치·S/N 없음·S/N 중복 장비는 업로드 후 '검수 대기'로 남습니다(삭제 안 함). 목록은 별도 '검토목록' 파일."]:
    ws0.append([line])
ws0.column_dimensions["A"].width = 140
ws0.append([])
for k, v in stats.most_common():
    ws0.append([f"{k}: {v}"])

sheet(o.create_sheet("거래처"), ["거래처명", "담당 직원", "확인", "비고"],
      [[str(c["거래처명"]).strip(), c.get("담당자"), c.get("확인"), c.get("비고")] for c in cust], [40, 12, 8, 30])
ws2 = o.create_sheet("장비")
sheet(ws2, ["설치 거래처명", "장비 대분류", "장비 구분", "제조사", "모델명", "시리얼번호", "제조 년월", "설치(세팅) 년월", "도입 형태", "담당 팀", "담당 직원", "비고",
            "원본 병원명(보정 전)", "원본 장비구분(보정 전)", "원본 제조사(보정 전)", "보정 내용"],
      out_rows, [34, 10, 12, 14, 34, 18, 10, 12, 10, 10, 10, 20, 30, 14, 14, 40])
for r in ws2.iter_rows(min_row=2):
    if r[15].value and "→" in str(r[15].value):
        for i in (1, 2, 3):
            r[i].fill = FIX
o.save(OUT)

rv = openpyxl.Workbook()
sheet(rv.active, ["원본 병원명", "장비명", "S/N", "확인 사항"], review, [34, 34, 18, 60])
rv.active.title = "검토목록"
rv.save(REVIEW)
print({"거래처": len(cust), "장비": len(out_rows), "검토 대상": len(review), **dict(stats)})
