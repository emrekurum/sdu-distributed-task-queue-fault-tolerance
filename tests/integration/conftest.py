import uuid

import pytest

from dtqlab.config import QUEUE_CONFIGS, FaultPoint, FaultType, RunConfig
from dtqlab.db.connection import apply_schema, observation_connection
from dtqlab.db.records import register_attempt
from dtqlab.harness.runner import Runner


@pytest.fixture(scope="session", autouse=True)
def schema():
    apply_schema()


@pytest.fixture
def make_run():
    """Her test kendi run_id'siyle çalışır; başka koşuların verisine dokunmaz."""

    def build(config="K2", point=FaultPoint.NONE, kind=FaultType.NONE, **extra) -> RunConfig:
        queue = QUEUE_CONFIGS[config]
        values = {
            "campaign": "test",
            "scenario": "fault",
            "config": config,
            "acks_late": queue.acks_late,
            "reject_on_worker_lost": queue.reject_on_worker_lost,
            "guard": queue.guard,
            "fault_point": point,
            "fault_type": kind,
            "jobs": 12,
            "observation_s": 3.0,
            "visibility_timeout_s": 4,
            **extra,
        }
        return RunConfig(run_id=f"test-{uuid.uuid4().hex[:10]}", **values)

    return build


@pytest.fixture
def saved_run(make_run):
    def build(**extra) -> RunConfig:
        run = make_run(**extra)
        Runner(run)._register_run()
        return run

    return build


@pytest.fixture
def attempt_of():
    def build(run: RunConfig, job="job-0000", worker="A"):
        return register_attempt(
            run_id=run.run_id,
            logical_job_id=job,
            task_id=str(uuid.uuid4()),
            worker=worker,
            container=f"worker-{worker.lower()}",
            pid=1,
            redelivered=False,
            retries=0,
        )

    return build


@pytest.fixture
def query():
    def run_query(sql, *params):
        return observation_connection().execute(sql, params).fetchall()

    return run_query
