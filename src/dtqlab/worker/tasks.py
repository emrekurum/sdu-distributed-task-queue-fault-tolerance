"""Deneyde yürütülen görev: küçük, simüle bir belge işleme sonucu yazar."""

import hashlib
import os
import platform
import time

from dtqlab.clock import monotonic_ns
from dtqlab.config import FaultPoint
from dtqlab.db.connection import business_connection, observation_connection
from dtqlab.db.records import Attempt, insert_effect, log_attempt_event, log_event, register_attempt
from dtqlab.worker.app import RUN, WORKER_NAME, app
from dtqlab.worker.barrier import meet, wait_for_release


class TransientDependencyError(Exception):
    """Geçici kesinti deneyinde bilerek üretilen uygulama hatası."""


@app.task(name="dtqlab.wake")
def wake() -> None:
    """Boş kuyruğu dinleyen Worker B'nin sürmekte olan BRPOP çağrısını hemen sonlandırır.

    Kombu bu çağrıyı 1 saniyeye kadar açık tutar; yeni eklenen kuyruk ancak sonraki çağrıda dinlenir.
    """
    log_event(RUN.run_id, WORKER_NAME, "woke")


@app.task(
    bind=True,
    name="dtqlab.process_document",
    Request="dtqlab.worker.request:ObservedRequest",
    max_retries=RUN.max_retries if RUN else 0,
)
def process_document(self, *, logical_job_id: str, is_target: bool = False, params: dict | None = None):
    params = params or {}
    attempt = register_attempt(
        run_id=RUN.run_id,
        logical_job_id=logical_job_id,
        task_id=self.request.id,
        worker=WORKER_NAME,
        container=platform.node(),
        pid=os.getpid(),
        redelivered=bool((self.request.delivery_info or {}).get("redelivered")),
        retries=self.request.retries,
    )
    try:
        _execute(attempt, is_target, params)
    except TransientDependencyError as error:
        _handle_transient(self, attempt, error)
    else:
        log_attempt_event(attempt, "returning")


def _execute(attempt: Attempt, is_target: bool, params: dict) -> None:
    result_hash = _simulate_processing(attempt.logical_job_id)
    if params.get("fail_at") == "before_write":
        _raise_if_dependency_down(attempt, params)
    if params.get("parties"):
        met = meet(RUN, attempt.logical_job_id, params["parties"])
        log_attempt_event(attempt, "race_released", met=met)

    connection = business_connection()
    write_started = monotonic_ns()
    with connection.transaction():
        inserted = insert_effect(connection, attempt, result_hash, RUN.guard)
        log_attempt_event(attempt, "effect_written", inserted=inserted)
        _hold_if_target(attempt, is_target, FaultPoint.BEFORE_COMMIT)
    log_attempt_event(attempt, "committed", inserted=inserted, write_ns=monotonic_ns() - write_started)

    _hold_if_target(attempt, is_target, FaultPoint.AFTER_COMMIT)
    if params.get("fail_at") == "after_commit":
        _raise_if_dependency_down(attempt, params)


def _simulate_processing(logical_job_id: str) -> str:
    time.sleep(RUN.work_ms / 1000)
    return hashlib.sha256(logical_job_id.encode()).hexdigest()


def _hold_if_target(attempt: Attempt, is_target: bool, point: FaultPoint) -> None:
    """Yalnız hedef işin Worker A'daki ilk denemesi bekletilir; sonraki denemeler serbest akar."""
    if not (is_target and RUN.fault_point is point and attempt.attempt_no == 1 and attempt.worker == "A"):
        return
    log_attempt_event(attempt, "barrier_reached", point=point.value, pid=os.getpid())
    released = wait_for_release(RUN, attempt.logical_job_id)
    log_attempt_event(attempt, "barrier_released" if released else "barrier_timeout", point=point.value)


def _raise_if_dependency_down(attempt: Attempt, params: dict) -> None:
    """Bağımlılık, işin ilk denemesinden itibaren `outage_ms` boyunca yanıt vermiyormuş gibi davranır."""
    first = (
        observation_connection()
        .execute(
            "SELECT started_mono FROM attempts WHERE run_id = %s AND logical_job_id = %s AND attempt_no = 1",
            (attempt.run_id, attempt.logical_job_id),
        )
        .fetchone()[0]
    )
    if monotonic_ns() - first < params["outage_ms"] * 1_000_000:
        raise TransientDependencyError("geçici kesinti")


def _handle_transient(task, attempt: Attempt, error: TransientDependencyError) -> None:
    delay = retry_delay(RUN.retry_policy, task.request.retries)
    log_attempt_event(attempt, "transient_error", retries=task.request.retries, next_delay_s=delay)
    if delay is None:
        raise error
    raise task.retry(exc=error, countdown=delay)


def retry_delay(policy: str, retries: int) -> float | None:
    """Politikaya göre sonraki bekleme süresi (saniye); None yeniden deneme yok demektir."""
    if policy == "none":
        return None
    if policy == "fixed":
        return 1.0
    if policy == "exponential":
        return float(2**retries)
    raise ValueError(f"bilinmeyen retry politikası: {policy}")
