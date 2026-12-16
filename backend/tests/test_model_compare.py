"""지시서 §22: 모델 비교 하네스 — --live 없이는 외부 호출 없음(MOCK 명시), 모델별 같은 지표. 합성."""
import json

from scripts import model_compare


def test_mock_compare_same_metrics_and_labels_mock(tmp_path):
    qs = [{"q": "합성 질문 하나", "expect_contains": ["MOCK"]}, {"q": "합성 질문 둘"}]
    res = model_compare.run(qs, ["synthetic-current", "synthetic-candidate"], "staff.a@demo.local", live=False)
    assert res["live"] is False and "MOCK" in res["note"]
    assert set(res["summary"]) == {"synthetic-current", "synthetic-candidate"}
    for m, s in res["summary"].items():
        assert s["n"] == 2 and s["ok"] == 2 and s["contains_ok"] == 1
    assert all(x["model_id"] in ("synthetic-current", "synthetic-candidate") for x in res["items"])
    f = tmp_path / "q.json"
    f.write_text(json.dumps(qs, ensure_ascii=False))
    assert model_compare.main(["--questions", str(f), "--models", "a,b", "--out", str(tmp_path / "o.json")]) == 0
