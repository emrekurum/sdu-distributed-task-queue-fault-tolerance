"""Gözlem kayıtlarının ve iş etkisinin yazılması."""

import uuid
from dataclasses import dataclass
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from dtqlab.clock import monotonic_ns, utc_now
from dtqlab.config import Guard
from dtqlab.db.connection import observation_connection


@dataclass(frozen=True)
class Attempt:
    attempt_id: uuid.UUID
    run_id: str
    logical_job_id: str
    task_id: str
    attempt_no: int
    worker: str
    started_mono: int


def log_event(
    run_id: str,
    source: str,
    event: str,
    *,
    logical_job_id: str | None = None,
    task_id: str | None = None,
    attempt_id: uuid.UUID | None = None,
    mono_ns: int | None = None,
    **details: Any,
) -> int:
    """Olayı yazar ve olayın monotonik zamanını döndürür."""
    at = monotonic_ns() if mono_ns is None else mono_ns
    observation_connection().execute(
        "INSERT INTO events (run_id, logical_job_id, task_id, attempt_id, source, event, mono_ns, utc, details)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (run_id, logical_job_id, task_id, attempt_id, source, event, at, utc_now(), Jsonb(details)),
    )
    return at


def log_attempt_event(attempt: Attempt, event: str, **details: Any) -> int:
    return log_event(
        attempt.run_id,
        attempt.worker,
        event,
        logical_job_id=attempt.logical_job_id,
        task_id=attempt.task_id,
        attempt_id=attempt.attempt_id,
        **details,
    )


def register_attempt(
    *,
    run_id: str,
    logical_job_id: str,
    task_id: str,
    worker: str,
    container: str,
    pid: int,
    redelivered: bool,
    retries: int,
) -> Attempt:
    """Yeni denemeyi kaydeder. Aynı işin eşzamanlı denemeleri farklı sıra numarası alır."""
    attempt_id = uuid.uuid4()
    started = monotonic_ns()
    connection = observation_connection()
    with connection.transaction():
        connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"{run_id}/{logical_job_id}",))
        row = connection.execute(
            "INSERT INTO attempts (attempt_id, run_id, logical_job_id, attempt_no, task_id, worker, container,"
            " pid, redelivered, retries, started_mono, started_utc)"
            " SELECT %s, %s, %s, coalesce(max(attempt_no), 0) + 1, %s, %s, %s, %s, %s, %s, %s, %s"
            " FROM attempts WHERE run_id = %s AND logical_job_id = %s RETURNING attempt_no",
            (
                attempt_id,
                run_id,
                logical_job_id,
                task_id,
                worker,
                container,
                pid,
                redelivered,
                retries,
                started,
                utc_now(),
                run_id,
                logical_job_id,
            ),
        ).fetchone()
    return Attempt(attempt_id, run_id, logical_job_id, task_id, row[0], worker, started)


def insert_effect(connection: psycopg.Connection, attempt: Attempt, result_hash: str, guard: Guard) -> bool:
    """İş etkisini açık transaction içinde yazar; yeni satır oluştuysa True döner."""
    if guard is Guard.CHECK_THEN_INSERT:
        found = connection.execute(
            "SELECT 1 FROM effects WHERE run_id = %s AND logical_job_id = %s",
            (attempt.run_id, attempt.logical_job_id),
        ).fetchone()
        if found:
            return False
    sql = (
        "INSERT INTO effects (run_id, logical_job_id, attempt_id, worker, result_hash, guarded,"
        " written_mono, created_utc) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)"
    )
    if guard is Guard.ATOMIC:
        sql += " ON CONFLICT (run_id, logical_job_id) WHERE guarded DO NOTHING"
    cursor = connection.execute(
        sql,
        (
            attempt.run_id,
            attempt.logical_job_id,
            attempt.attempt_id,
            attempt.worker,
            result_hash,
            guard is Guard.ATOMIC,
            monotonic_ns(),
            utc_now(),
        ),
    )
    return cursor.rowcount == 1
