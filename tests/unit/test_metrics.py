"""Ölçümler, elle kurulan küçük bir olay kaydı üzerinde sınanır."""

import pandas as pd
import pytest

from dtqlab.analysis.load import RUN_COLUMNS, Campaign
from dtqlab.analysis.metrics import job_table, run_table

S = 1_000_000_000


def event(job, source, name, at, attempt=None, **details):
    return {
        "run_id": "r",
        "logical_job_id": job,
        "attempt_id": attempt,
        "source": source,
        "event": name,
        "mono_ns": int(at * S),
        "details": details,
    }


def attempt(job, number, worker, at):
    return {
        "run_id": "r",
        "logical_job_id": job,
        "attempt_id": f"{job}/{number}",
        "attempt_no": number,
        "worker": worker,
        "started_mono": int(at * S),
        "redelivered": number > 1,
    }


def effect(job, worker, at):
    return {"run_id": "r", "logical_job_id": job, "worker": worker, "written_mono": int(at * S)}


@pytest.fixture
def jobs():
    """t1: B devraldı ve yazdı. t2: çift etki. t3: kayıp. b1: normal iş. Arıza t=10, pencere sonu t=30."""
    commit = {"inserted": True, "write_ns": 2_000_000}
    events = [
        event(None, "runner", "observation_started", 10),
        event(None, "runner", "observation_ended", 30),
        *[event(j, "runner", "published", 1) for j in ("t1", "t2", "t3", "b1")],
        event("t1", "B", "committed", 21, "t1/2", **commit),
        event("t1", "B", "returning", 22, "t1/2"),
        event("t2", "A", "committed", 2, "t2/1", **commit),
        event("t2", "A", "committed", 11, "t2/2", **commit),
        event("t2", "A", "returning", 12, "t2/2"),
        event("b1", "B", "committed", 4, "b1/1", **commit),
        event("b1", "B", "returning", 4, "b1/1"),
        # Pencere kapandıktan sonraki kurtarma sayılmamalı.
        event("t3", "B", "committed", 31, "t3/2", **commit),
        event("t3", "B", "returning", 32, "t3/2"),
    ]
    attempts = [
        attempt("t1", 1, "A", 1),
        attempt("t1", 2, "B", 20),
        attempt("t2", 1, "A", 1),
        attempt("t2", 2, "A", 10.5),
        attempt("t3", 1, "A", 1),
        attempt("t3", 2, "B", 30.5),
        attempt("b1", 1, "B", 3),
    ]
    effects = [
        effect("t1", "B", 21),
        effect("t2", "A", 2),
        effect("t2", "A", 11),
        effect("b1", "B", 4),
        effect("t3", "B", 31),
    ]
    manifest = [
        {"run_id": "r", "logical_job_id": j, "is_target": j != "b1", "params": "{}"} for j in ("t1", "t2", "t3", "b1")
    ]
    runs = pd.DataFrame(
        [
            {
                "run_id": "r",
                "key": "r",
                **dict.fromkeys(RUN_COLUMNS, 1),
                "config": "K2",
                "guard": "none",
                "condition": "S1F1",
            }
        ]
    )
    return job_table(Campaign("x", runs, *map(pd.DataFrame, (manifest, attempts, events, effects)), []))


def row(jobs, name):
    return jobs.set_index("logical_job_id").loc[name]


def test_takeover_by_b(jobs):
    t1 = row(jobs, "t1")
    assert t1.completed and t1.taken_by_b and t1.b_wrote and not t1.duplicate_effect
    assert (t1.redelivery_s, t1.recovery_s, t1.latency_s) == (10, 12, 20)


def test_same_worker_rerun_is_not_a_takeover(jobs):
    t2 = row(jobs, "t2")
    assert t2.duplicate_effect and t2.multi_attempt and not t2.taken_by_b
    assert t2.latency_s == 1


def test_result_after_the_window_is_not_counted_and_time_stays_missing(jobs):
    t3 = row(jobs, "t3")
    assert not t3.completed and t3.attempts == 1
    assert pd.isna(t3.recovery_s) and pd.isna(t3.latency_s)


def test_run_level_summary_separates_targets_from_load(jobs):
    run = run_table(jobs).iloc[0]
    assert (run.targets, run.completed, run.multi, run.duplicate, run.by_b, run.b_wrote) == (3, 2, 2, 1, 1, 1)
    assert (run.bg_jobs, run.bg_completed, run.bg_p50) == (1, 1, 3)
