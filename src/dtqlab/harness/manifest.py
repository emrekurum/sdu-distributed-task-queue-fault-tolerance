"""Koşunun iş listesi: mantıksal iş kimlikleri, görev kimlikleri ve iş başına parametreler."""

import random
import uuid
from dataclasses import dataclass, field

from psycopg.types.json import Jsonb

from dtqlab.config import RunConfig
from dtqlab.db.connection import observation_connection


@dataclass(frozen=True)
class Job:
    logical_job_id: str
    task_id: str
    is_target: bool = False
    params: dict = field(default_factory=dict)


def build_manifest(run: RunConfig) -> list[Job]:
    """Aynı tohumla aynı iş listesi üretilir; görev kimlikleri de tohumdan türetilir."""
    rng = random.Random(f"{run.run_id}/{run.seed}")

    def new_id() -> str:
        return str(uuid.UUID(int=rng.getrandbits(128), version=4))

    if run.scenario == "race":
        return [
            Job(f"job-{i:04d}", new_id(), params={"parties": 2}) for i in range(run.jobs) for _ in range(2)
        ]
    if run.scenario == "retry":
        # İşlerin hangilerinin, nerede ve ne kadar kesintiye uğradığı politikadan bağımsız olmalı.
        faults = random.Random(f"retry-faults/{run.repeat}/{run.seed}")
        return [Job(f"job-{i:04d}", new_id(), params=_outage(faults)) for i in range(run.jobs)]
    return [Job(f"job-{i:04d}", new_id(), is_target=i < run.targets) for i in range(run.jobs)]


def _outage(rng: random.Random) -> dict:
    if rng.random() >= 0.4:
        return {}
    return {
        "fail_at": rng.choice(["before_write", "after_commit"]),
        "outage_ms": rng.randint(300, 6000),
    }


def save_manifest(run: RunConfig, jobs: list[Job]) -> None:
    connection = observation_connection()
    with connection.transaction(), connection.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO manifest (run_id, logical_job_id, task_id, is_target, params)"
            " VALUES (%s, %s, %s, %s, %s)",
            [(run.run_id, j.logical_job_id, j.task_id, j.is_target, Jsonb(j.params)) for j in jobs],
        )
