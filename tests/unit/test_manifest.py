from dataclasses import replace

from dtqlab.harness.manifest import build_manifest
from dtqlab.harness.plans import pilot, race, retry


def test_same_seed_gives_same_manifest_and_unique_task_ids():
    run = pilot()[0]
    jobs = build_manifest(run)
    assert jobs == build_manifest(run)
    assert len({j.task_id for j in jobs}) == run.jobs
    assert sum(j.is_target for j in jobs) == run.targets


def test_different_runs_never_share_task_ids():
    first, second = pilot()[:2]
    assert not {j.task_id for j in build_manifest(first)} & {j.task_id for j in build_manifest(second)}


def test_retry_policies_face_identical_outages():
    runs = [r for r in retry() if r.repeat == 1]
    faults = {tuple((j.logical_job_id, str(j.params)) for j in build_manifest(r)) for r in runs}
    assert len(runs) == 6 and len(faults) == 1


def test_race_publishes_each_job_twice_with_distinct_task_ids():
    run = replace(race()[0], jobs=3)
    jobs = build_manifest(run)
    assert [j.logical_job_id for j in jobs] == ["job-0000"] * 2 + ["job-0001"] * 2 + ["job-0002"] * 2
    assert len({j.task_id for j in jobs}) == 6
