from dataclasses import replace

import pytest

from dtqlab.config import FaultPoint, FaultType
from dtqlab.harness.plans import pilot
from dtqlab.harness.validity import TargetEvidence, check_after_fault, check_before_fault


def run_for(config, point, kind):
    return next(r for r in pilot() if (r.config, r.fault_point, r.fault_type) == (config, point, kind))


def evidence(**changes):
    base = [TargetEvidence(f"job-{i:04d}", "A", 10 + i, True, 0) for i in range(4)]
    return [replace(base[0], **changes), *base[1:]]


S1F1 = run_for("K2", FaultPoint.BEFORE_COMMIT, FaultType.CHILD_KILL)
S1F2 = run_for("K2", FaultPoint.BEFORE_COMMIT, FaultType.CONTAINER_KILL)


def test_clean_evidence_is_accepted():
    assert check_before_fault(S1F1, evidence()) == []


@pytest.mark.parametrize(
    "change",
    [{"first_worker": "B"}, {"unacked_in_broker": False}, {"committed_rows": 1}, {"pid": 11}],
)
def test_each_missing_precondition_is_reported(change):
    assert len(check_before_fault(S1F1, evidence(**change))) == 1


def test_missing_target_is_reported():
    assert check_before_fault(S1F1, evidence()[:3]) == ["bariyere 3/4 hedef ulaştı"]


def test_early_ack_expects_message_to_be_gone_and_s2_expects_a_row():
    run = run_for("K0", FaultPoint.AFTER_COMMIT, FaultType.CHILD_KILL)
    ready = [replace(e, unacked_in_broker=False, committed_rows=1) for e in evidence()]
    assert check_before_fault(run, ready) == []
    assert len(check_before_fault(run, evidence())) == 8


def test_progress_after_the_fault_invalidates_the_run():
    assert check_after_fault(S1F1, [("job-0000", "committed")], worker_a_running=True)
    assert check_after_fault(S1F1, [], worker_a_running=True) == []


def test_container_state_must_match_the_fault_type():
    assert check_after_fault(S1F1, [], worker_a_running=False)
    assert check_after_fault(S1F2, [], worker_a_running=True)
    assert check_after_fault(S1F2, [], worker_a_running=False) == []
