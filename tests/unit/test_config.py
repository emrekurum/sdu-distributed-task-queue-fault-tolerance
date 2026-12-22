from dtqlab.config import QUEUE_CONFIGS, FaultPoint, FaultType, Guard
from dtqlab.harness.plans import PLANS, main, pilot, visibility


def test_k_groups_match_the_midterm_report():
    table = {code: (c.acks_late, c.reject_on_worker_lost, c.guard is Guard.ATOMIC) for code, c in QUEUE_CONFIGS.items()}
    assert table == {
        "K0": (False, False, False),
        "K1": (True, False, False),
        "K2": (True, True, False),
        "K3": (True, True, True),
        "K4": (True, False, True),
    }


def test_matrix_has_25_conditions_and_s0_has_no_fault_type():
    plan = pilot()
    assert len({r.condition for r in plan}) == 25
    assert len(plan) == 75
    for run in plan:
        assert (run.fault_point is FaultPoint.NONE) == (run.fault_type is FaultType.NONE)


def test_every_block_contains_each_condition_once_in_a_different_order():
    plan = main()
    blocks = [[r.condition for r in plan if r.repeat == n] for n in range(1, 11)]
    assert all(len(set(block)) == 25 == len(block) for block in blocks)
    assert len({tuple(block) for block in blocks}) > 1


def test_plans_are_reproducible_and_ids_are_unique():
    for build in PLANS.values():
        first, second = build(), build()
        assert first == second
        assert len({r.run_id for r in first}) == len(first)


def test_run_config_survives_json():
    for build in PLANS.values():
        run = build()[0]
        assert type(run).from_json(run.to_json()) == run


def test_all_matrix_runs_share_the_same_observation_window_and_load():
    plan = main()
    assert len({(r.observation_s, r.jobs, r.targets, r.work_ms, r.visibility_timeout_s) for r in plan}) == 1


def test_phase_delay_is_seeded_bounded_and_varies_between_runs():
    delays = [r.phase_delay_s for r in main()]
    assert delays == [r.phase_delay_s for r in main()]
    assert all(0 <= d <= 1 for d in delays)
    assert min(delays) < 0.1 and max(delays) > 0.9


def test_visibility_plan_repeats_the_default_sweep_ten_times():
    plan = visibility()
    slow = [r for r in plan if r.restore_interval_s * r.restore_throttle == 100]
    assert len(plan) == 30 and len(slow) == 10
    assert len({r.run_id for r in plan}) == 30
