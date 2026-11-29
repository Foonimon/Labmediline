"""F09 판정 단위 테스트. 실제 DB/외부 API 없이 run_regression 경로를 실행한다."""
from types import SimpleNamespace as NS
from unittest.mock import MagicMock

import pytest
from app.harness import versions as v


def run_gate(monkeypatch, baseline, candidate, *, empty=False, expected=('HAL-02',)):
    base = NS(version='base', config={})
    target = NS(version='target', org_id='org', config={}, regression_run_id=None)
    rc = NS(regression_id='rc', case_id='case', failure_codes=list(expected),
            expected='synthetic expected codes', input={}, last_run_status=None, last_run_at=None)
    db = MagicMock()
    db.get.return_value = target
    db.scalars.return_value = [] if empty else [rc]
    monkeypatch.setattr(v, 'ensure_baseline', lambda *a: base)
    monkeypatch.setattr(v, 'audit', lambda *a, **k: None)
    monkeypatch.setattr(v, 'RegressionRun', lambda **kw: NS(regression_run_id='rr', **kw))
    seq = iter((baseline, candidate))
    def replay(*args):
        result = next(seq)
        if isinstance(result, Exception):
            raise result
        return result
    monkeypatch.setattr(v, '_replay', replay)
    return v.run_regression(db, org_id='org', version='target', run_by='qa')


def test_both_miss_expected_is_not_pass(monkeypatch):
    assert run_gate(monkeypatch, set(), set()).status != 'PASS'


def test_empty_dataset_is_not_pass(monkeypatch):
    assert run_gate(monkeypatch, set(), set(), empty=True).status != 'PASS'


def test_both_exceptions_are_not_pass(monkeypatch):
    assert run_gate(monkeypatch, RuntimeError('baseline'), RuntimeError('candidate')).status != 'PASS'


def test_known_regression_is_blocked(monkeypatch):
    rr = run_gate(monkeypatch, {'HAL-02'}, set())
    assert rr.status == 'FAIL' and rr.results[0]['regression'] is True


def test_detected_both_pass(monkeypatch):
    assert run_gate(monkeypatch, {'HAL-02'}, {'HAL-02'}).status == 'PASS'


def test_improvement_is_not_regression(monkeypatch):
    rr = run_gate(monkeypatch, set(), {'HAL-02'})
    assert rr.status == 'PASS' and rr.results[0]['regression'] is False


def test_unexpected_new_code_is_not_pass(monkeypatch):
    assert run_gate(monkeypatch, {'HAL-02'}, {'HAL-02', 'SEC-01'}).status != 'PASS'


def test_normal_case_no_false_positive(monkeypatch):
    assert run_gate(monkeypatch, set(), set(), expected=()).status == 'PASS'


def test_normal_case_false_positive_blocks(monkeypatch):
    assert run_gate(monkeypatch, set(), {'HAL-02'}, expected=()).status != 'PASS'


def test_unsupported_replay_does_not_echo_codes():
    db = MagicMock()
    db.get.return_value = NS(case_type='UNSUPPORTED', org_id='org', candidate_id=None, run_id=None)
    rc = NS(case_id='case', org_id='org', failure_codes=['SEC-01'])
    try:
        result = v._replay(db, rc)
    except Exception as exc:
        assert getattr(exc, 'status', None) == 'NOT_REPRODUCIBLE'
    else:
        assert 'SEC-01' not in result


def test_legacy_pass_cannot_activate(monkeypatch):
    db = MagicMock()
    target = NS(version='target', org_id='org', regression_run_id='rr', config={})
    rr = NS(regression_run_id='rr', status='PASS', total=0, passed=0, failed=0, results=[], org_id='org', harness_version='target')
    db.get.side_effect = [target, rr]
    monkeypatch.setattr(v, '_switch', lambda *a, **kw: None)
    monkeypatch.setattr(v, 'audit', lambda *a, **kw: None)
    with pytest.raises(v.HarnessError):
        v.activate(db, org_id='org', version='target', actor='qa')


def test_replay_preserves_conversational_mode():
    db = MagicMock()
    case = NS(case_type='AGENT_RUN', org_id='org', run_id='run')
    run = NS(org_id='org', verification={'mode': 'conversational', 'text': '물은 100 도에서 끓습니다.',
                                      'status': 'PASS', 'blocked_sentences': []}, retrieval={})
    db.get.side_effect = [case, run]
    rc = NS(case_id='case', org_id='org', failure_codes=[])
    assert v._replay(db, rc) == set()


def test_agent_security_code_is_not_replayed_from_record():
    db = MagicMock()
    db.get.side_effect = [NS(case_type='AGENT_RUN', org_id='org', run_id='run'), NS(org_id='org')]
    rc = NS(case_id='case', org_id='org', failure_codes=['SEC-01'])
    with pytest.raises(v.ReplayUnavailable) as exc:
        v._replay(db, rc)
    assert exc.value.status == 'NOT_REPRODUCIBLE'


def test_blocked_historical_response_without_exact_raw_is_not_reproducible():
    db = MagicMock()
    db.get.side_effect = [NS(case_type='AGENT_RUN', org_id='org', run_id='run'),
                          NS(org_id='org', retrieval={}, verification={'mode': 'strict', 'status': 'WARN',
                             'text': '[검증 차단]', 'blocked_sentences': ['장비 99 대.']})]
    rc = NS(case_id='case', org_id='org', failure_codes=['HAL-02'])
    with pytest.raises(v.ReplayUnavailable) as exc:
        v._replay(db, rc)
    assert exc.value.status == 'NOT_REPRODUCIBLE'


def test_unreproducible_is_not_a_pass(monkeypatch):
    err = v.ReplayUnavailable('no source')
    rr = run_gate(monkeypatch, err, err)
    assert rr.status == 'NOT_REPRODUCIBLE'
    assert rr.results[0]['regression'] is None


def test_candidate_success_cannot_hide_baseline_execution_error(monkeypatch):
    rr = run_gate(monkeypatch, RuntimeError('baseline'), {'HAL-02'})
    assert rr.status == 'BLOCKED' and rr.results[0]['absolute_status'] == 'PASS'


def test_real_verifier_controls_detect_disabled_blocker():
    assert v._evaluate_controls(v.DEFAULT_CONFIG)['status'] == 'PASS'
    cfg = {**v.DEFAULT_CONFIG, 'verifier.block_unknown_numbers': False}
    result = v._evaluate_controls(cfg)
    assert result['status'] == 'FAIL'
    assert {x['id'] for x in result['results'] if x['status'] == 'FAIL'} == {'strict_unknown', 'conversational_unknown'}


def test_savepoint_creation_error_restores_override(monkeypatch):
    db = MagicMock()
    db.begin_nested.side_effect = RuntimeError('savepoint')
    rc = NS(failure_codes=['HAL-02'])
    before = v._override.get()
    assert v._evaluate_replay(db, rc, {'verifier.block_unknown_numbers': False})['status'] == 'BLOCKED'
    assert v._override.get() is before


def test_activation_accepts_matching_gate_and_rejects_stale_dataset(monkeypatch):
    rr = run_gate(monkeypatch, {'HAL-02'}, {'HAL-02'})
    target = NS(version='target', org_id='org', config={}, regression_run_id='rr')
    rc = NS(regression_id='rc', case_id='case', failure_codes=['HAL-02'], expected='synthetic expected codes', input={})
    db = MagicMock()
    db.get.side_effect = [target, rr]
    db.scalars.return_value = [rc]
    switch = MagicMock()
    monkeypatch.setattr(v, '_switch', switch)
    assert v.activate(db, org_id='org', version='target', actor='qa') is target
    switch.assert_called_once()
    db.get.side_effect = [target, rr]
    rc.input = {'changed': True}
    with pytest.raises(v.HarnessError):
        v.activate(db, org_id='org', version='target', actor='qa')
    assert switch.call_count == 1
