"""QA: 성능·부하 실측 (합성 데이터, 추가만).

1) 동시 10명: 직원 계정 2개로 10개 세션을 동시에 열어 채팅 실행(자동 SQL 조회 포함) → 응답 완료까지 시간 p50/p95
2) 조회 API: 서비스리포트·QC 목록 50회 → p50/p95
3) 대량 Excel: QC 2,000행 합성 Excel 업로드 → worker 처리(검증·중복 검사) 완료까지 시간
실행: python -m scripts.qa_load   (API 8000·worker 실행 중) → docs/qa/load_result.json
수치는 이 실행 환경 1대 기준이며 운영 성능을 보장하지 않는다.
"""
import concurrent.futures as cf
import io
import json
import statistics
import time
import uuid
from datetime import date, timedelta

import httpx
import openpyxl

from app.config import REPO_DIR

API = "http://127.0.0.1:8000"
H = {"X-Requested-With": "labmediline"}


def client(email):
    c = httpx.Client(base_url=API, headers=H, timeout=180)
    c.post("/api/auth/login", json={"email": email, "password": "Demo!2026"}).raise_for_status()
    return c


def pct(xs, p):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))], 2)


def one_chat(email, text):
    c = client(email)
    sid = c.post("/api/sessions", json={}).json()["session_id"]
    t0 = time.time()
    r = c.post("/api/v1/agent/runs", json={"session_id": sid, "text": text, "request_id": "load-" + uuid.uuid4().hex}).json()
    while True:
        st = c.get(f"/api/v1/agent/runs/{r['run_id']}").json()["status"]
        if st in ("COMPLETED", "FAILED", "NEEDS_INPUT", "WAITING_MANUAL", "CANCELLED"):
            return time.time() - t0, st
        time.sleep(0.2)


def main():
    out = {}
    texts = ["A병원 DPH20-1001 QC가 또 이상하대.", "가람내과의원 최근 서비스 이력 알려줘", "다온의원 DPH20 QC 수치가 기준을 벗어났대",
             "7180 장비 누수 문제가 반복되는데 타병원은 보통 어떻게 처리했어?", "C병원 상담 이력 좀 보여줘"]
    jobs = [("staff.a@demo.local" if i % 2 == 0 else "staff.b@demo.local", texts[i % len(texts)] if i % 2 == 0 else "가람내과의원 DPH20-1001 QC 확인") for i in range(10)]
    t0 = time.time()
    with cf.ThreadPoolExecutor(10) as ex:
        res = list(ex.map(lambda a: one_chat(*a), jobs))
    lat = [r[0] for r in res]
    out["동시 10명 채팅"] = {"요청": 10, "완료 상태": dict((s, sum(1 for _, x in res if x == s)) for s in {x for _, x in res}),
                         "p50_초": pct(lat, 50), "p95_초": pct(lat, 95), "최대_초": round(max(lat), 2), "전체_초": round(time.time() - t0, 2)}
    c = client("admin@demo.local")
    for name, path in (("서비스리포트 목록", "/api/reports?page_size=20"), ("QC 목록", "/api/qc?page_size=50")):
        xs = []
        for _ in range(50):
            t = time.time(); c.get(path).raise_for_status(); xs.append((time.time() - t) * 1000)
        out[f"조회 API {name}"] = {"요청": 50, "p50_ms": pct(xs, 50), "p95_ms": pct(xs, 95)}
    # 대량 Excel 2,000행
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "QC"
    ws.append(["시리얼번호", "측정일", "항목", "Level", "Lot", "측정값", "단위", "기준 하한", "기준 상한"])
    d0 = date(2025, 1, 1)
    tag = uuid.uuid4().hex[:6]
    for i in range(2000):
        ws.append(["DPH20-1005", (d0 + timedelta(days=i // 4)).isoformat(), "HbA1c", "L1" if i % 2 == 0 else "L2", f"LD{tag}{i // 50}",
                   round(5.5 + (i % 7) * 0.1, 1) if i % 2 == 0 else round(9.8 + (i % 5) * 0.1, 1), "%", None, None])
    buf = io.BytesIO(); wb.save(buf)
    fname = f"부하시험_QC_2000행_{tag}.xlsx"
    t1 = time.time()
    r = c.post("/api/imports", data={"data_type": "QC_CAL", "attested": "true", "batch_name": "부하 시험"},
               files=[("files", (fname, buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))])
    st, doc = None, None
    for _ in range(600):
        o = c.get("/api/integration/overview").json()
        doc = next((f for f in o["files"] if f["filename"] == fname), None)
        if doc and doc["status"] in ("NEEDS_REVIEW", "FAILED", "APPROVED"):
            st = doc["status"]; break
        time.sleep(1)
    out["대량 Excel 2,000행"] = {"업로드 응답": r.status_code, "처리 상태": st, "처리 완료까지_초": round(time.time() - t1, 1) if st else "600초 초과"}
    out["기준"] = "이 실행 환경 1대(개발 서버 uvicorn 1 프로세스) 측정치 · 합성 데이터 · 운영 성능 보장 아님"
    (REPO_DIR / "docs" / "qa" / "load_result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
