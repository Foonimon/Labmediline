"""C06 (A33 §8): 서비스리포트 실태 감사 — 읽기 전용·수량만 출력."""
import json

from scripts import audit_service_reports as audit


def test_audit_read_only_counts_only(capsys):
    assert audit.main([]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["read_only"] is True
    org = out["orgs"][0]
    assert org["service_reports_stored"] >= org["approved_legacy_trusted"] >= org["searchable_in_service_history_tool"]
    assert org["reports_used_by_cbr_cases"] <= org["trusted_with_device"]
    dumped = json.dumps(out, ensure_ascii=False)
    for leak in ("다온의원", "가람내과의원", "LX-7180", ".xlsx", "@demo.local"):
        assert leak not in dumped  # 행 내용·파일명·계정 미출력
