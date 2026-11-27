"""OCR·필드 추출 정확도 평가 (합성 정답셋 기준). DB 를 사용하지 않고 실제 OCR+추출 파이프라인만 실행한다.

사용: python -m scripts.eval_ocr [--upscale 1.0] [--json out.json]
정확도 = 정답과 정규화 값이 정확히 일치한 필드 수 / 평가 대상 필드 수 (정답 null 은 '추출 결과도 null' 이어야 일치)
"""
import json
import sys
import tempfile
from pathlib import Path

from app.config import REPO_DIR, get_settings
from app.ingest import ocr
from app.ingest.extract import FIELDS, extract, norm_key
from app.ingest.storage import detect_mime

GT = REPO_DIR / "fixtures" / "synthetic" / "ground_truth.json"


def _norm(name, v):
    if v is None:
        return None
    if name in ("hospital",):
        return norm_key(v)
    return norm_key(str(v))


def main():
    args = sys.argv[1:]
    if "--upscale" in args:
        get_settings().ocr_upscale = float(args[args.index("--upscale") + 1])
    truth = json.loads(GT.read_text(encoding="utf-8"))["reports"]
    per_field = {k: [0, 0] for k, _ in FIELDS}
    qc_cells = [0, 0]
    failures = []
    per_doc = []
    for r in truth:
        path = REPO_DIR / "fixtures" / "synthetic" / "scans" / r["file"]
        data = path.read_bytes()
        mime = detect_mime(path.name, data)
        with tempfile.TemporaryDirectory() as td:
            n = ocr.page_count(path, mime)
            pages = []
            for i in range(1, n + 1):
                pr = ocr.process_page(path, mime, i, Path(td))
                pages.append((i, pr.text, pr.words))
        ex = extract(pages)
        ok_doc = tot_doc = 0
        for k, _ in FIELDS:
            exp = r.get(k)
            got = ex.fields[k]["normalized"]
            hit = _norm(k, exp) == _norm(k, got)
            per_field[k][0] += hit
            per_field[k][1] += 1
            ok_doc += hit
            tot_doc += 1
            if not hit:
                failures.append({"file": r["file"], "field": k, "expected": exp, "got": got})
        rows = [x for x in ex.rows if x["kind"] == "QC"]
        for i, exp in enumerate(r["qc"]):
            got = rows[i] if i < len(rows) else {}
            for col, ev in zip(["measured_at", "analyte", "level", "lot", "value", "unit"], exp):
                gv = got.get(col)
                hit = norm_key(str(gv)) == norm_key(ev) if gv is not None else False
                if col == "value" and gv is not None:
                    try:
                        hit = float(gv) == float(ev)
                    except ValueError:
                        hit = False
                qc_cells[0] += hit
                qc_cells[1] += 1
                ok_doc += hit
                tot_doc += 1
                if not hit:
                    failures.append({"file": r["file"], "field": f"qc[{i + 1}].{col}", "expected": ev, "got": gv})
        per_doc.append({"file": r["file"], "quality": r["quality"], "render": r["render"], "correct": ok_doc, "total": tot_doc})
    tf = sum(v[0] for v in per_field.values())
    tt = sum(v[1] for v in per_field.values())
    result = {"upscale": get_settings().ocr_upscale, "engine": ocr.tesseract_version(), "documents": len(truth),
              "field_accuracy": {"correct": tf, "total": tt, "rate": round(tf / tt * 100, 1)},
              "qc_cell_accuracy": {"correct": qc_cells[0], "total": qc_cells[1], "rate": round(qc_cells[0] / qc_cells[1] * 100, 1) if qc_cells[1] else None},
              "per_field": {k: {"correct": a, "total": b} for k, (a, b) in per_field.items()}, "per_document": per_doc, "failures": failures}
    print(json.dumps({k: v for k, v in result.items() if k not in ("failures", "per_document", "per_field")}, ensure_ascii=False))
    for d in per_doc:
        print(f"  {d['file']}: {d['correct']}/{d['total']} ({d['quality']}/{d['render']})")
    if "--json" in args:
        Path(args[args.index("--json") + 1]).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
