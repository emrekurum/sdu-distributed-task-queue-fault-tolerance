"""Tek bir koşunun baştan sona yürütülmesi."""

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from celery import Celery

from dtqlab.clock import monotonic_ns
from dtqlab.config import FaultPoint, FaultType, RunConfig
from dtqlab.db.connection import observation_connection
from dtqlab.db.records import log_event
from dtqlab.harness.broker import BrokerProbe
from dtqlab.harness.containers import WorkerPool
from dtqlab.harness.manifest import Job, build_manifest, save_manifest
from dtqlab.harness.validity import TargetEvidence, as_details, check_after_fault, check_before_fault
from dtqlab.worker.app import build_app

SOURCE = "runner"


class RunInvalid(Exception):
    """Koşul kurulamadı; koşu ana sonuçlara girmez."""


@dataclass
class RunOutcome:
    run_id: str
    valid: bool
    problems: list[str] = field(default_factory=list)


class Runner:
    """Worker'ları açar, işleri yayımlar, arızayı uygular ve eşit süreyle izler."""

    def __init__(self, run: RunConfig):
        self.run = run
        self.jobs = build_manifest(run)
        self.workers = WorkerPool(run)
        self.broker = BrokerProbe(run)
        self._app: Celery = build_app(run)
        self._problems: list[str] = []

    def execute(self) -> RunOutcome:
        # Önceki bir kesintide aynı kimlikle yarım kalmış mesajlar yeni koşuya sızmasın.
        self.broker.delete_run_keys()
        self._register_run()
        try:
            self._start_workers()
            self._publish_and_disturb()
            self._observe()
        except RunInvalid as error:
            self._problems.append(str(error))
            self._event("run_invalid", reason=str(error))
        finally:
            self.workers.remove()
            self.broker.delete_run_keys()
            self._app.close()
        return RunOutcome(self.run.run_id, not self._problems, self._problems)

    # -- kurulum ---------------------------------------------------------------------------

    def _register_run(self) -> None:
        observation_connection().execute(
            "INSERT INTO runs (run_id, campaign, config) VALUES (%s, %s, %s)",
            (self.run.run_id, self.run.campaign, self.run.to_json()),
        )
        save_manifest(self.run, self.jobs)
        self._event("run_started", worker_image=self.workers.image_id())

    def _start_workers(self) -> None:
        holds_targets = self.run.scenario == "fault"
        self.workers.start("A", self.run.queue)
        self.workers.start("B", self.run.idle_queue if holds_targets else self.run.queue)
        self._wait_for(
            lambda: (
                self._count("SELECT count(DISTINCT source) FROM events WHERE run_id = %s AND event = 'worker_ready'")
                == 2
            ),
            timeout_s=40,
            problem="worker'lar hazır olmadı",
        )

    # -- yayımlama ve arıza ----------------------------------------------------------------

    def _publish_and_disturb(self) -> None:
        if self.run.scenario != "fault":
            self._publish(self.jobs)
            self._event("observation_started")
            return
        time.sleep(self.run.phase_delay_s)
        self._event("phase_delay_applied", seconds=self.run.phase_delay_s)
        targets = [j for j in self.jobs if j.is_target]
        self._publish(targets)
        self._wait_for_targets(len(targets))
        self._let_b_consume()
        self._publish([j for j in self.jobs if not j.is_target])
        if self.run.fault_type is FaultType.NONE:
            self._event("observation_started")
        else:
            self._inject_fault()

    def _publish(self, jobs: list[Job]) -> None:
        # Olay kaydı yayımdan hemen önce alınan zamanla, yayımdan sonra yazılır.
        stamps = []
        with self._app.connection_for_write() as connection, connection.Producer() as producer:
            for job in jobs:
                stamps.append((job, monotonic_ns()))
                self._app.send_task(
                    "dtqlab.process_document",
                    kwargs={
                        "logical_job_id": job.logical_job_id,
                        "is_target": job.is_target,
                        "params": job.params,
                    },
                    task_id=job.task_id,
                    queue=self.run.queue,
                    producer=producer,
                )
        for job, at in stamps:
            log_event(
                self.run.run_id,
                SOURCE,
                "published",
                logical_job_id=job.logical_job_id,
                task_id=job.task_id,
                mono_ns=at,
            )

    def _wait_for_targets(self, count: int) -> None:
        event = "ack_sent" if self.run.fault_point is FaultPoint.NONE else "barrier_reached"
        self._wait_for(
            lambda: (
                self._count(
                    "SELECT count(DISTINCT logical_job_id) FROM events WHERE run_id = %s AND event = %s"
                    " AND source = 'A' AND logical_job_id IS NOT NULL",
                    event,
                )
                >= count
            ),
            timeout_s=20,
            problem=f"hedef görevler Worker A'da '{event}' aşamasına ulaşmadı",
        )

    def _let_b_consume(self) -> None:
        replies = self._app.control.add_consumer(
            self.run.queue, destination=["B@worker-b"], reply=True, timeout=5, limit=1
        )
        if not replies:
            raise RunInvalid("Worker B kuyruğu dinlemeye başlamadı")
        self._app.send_task("dtqlab.wake", queue=self.run.idle_queue)
        self._wait_for(
            lambda: self._count("SELECT count(*) FROM events WHERE run_id = %s AND event = 'woke'") == 1,
            timeout_s=5,
            problem="Worker B uyanmadı",
        )
        self._event("worker_b_consuming")

    def _inject_fault(self) -> None:
        state = self.broker.state()
        evidence = self._collect_evidence(state.unacked)
        self._event("fault_evidence", targets=as_details(evidence), queued=len(state.queued))
        problems = check_before_fault(self.run, evidence)
        if problems:
            raise RunInvalid("; ".join(problems))
        commanded = self._event("fault_commanded", type=self.run.fault_type.value)
        if self.run.fault_type is FaultType.CHILD_KILL:
            applied = self.workers.kill_children("A", [e.pid for e in evidence])
        else:
            applied = commanded
            self.workers.kill_container("A")
        log_event(
            self.run.run_id,
            SOURCE,
            "fault_applied",
            mono_ns=applied,
            type=self.run.fault_type.value,
            confirmed_mono=monotonic_ns(),
        )
        self._event("observation_started", mono_ns=applied)

    def _collect_evidence(self, unacked: frozenset[str]) -> list[TargetEvidence]:
        rows = (
            observation_connection()
            .execute(
                "SELECT a.logical_job_id, a.worker, a.pid, a.task_id::text,"
                " (SELECT count(*) FROM effects e WHERE e.run_id = a.run_id AND e.logical_job_id = a.logical_job_id)"
                " FROM attempts a JOIN events v ON v.attempt_id = a.attempt_id AND v.event = 'barrier_reached'"
                " WHERE a.run_id = %s AND a.attempt_no = 1 ORDER BY a.logical_job_id",
                (self.run.run_id,),
            )
            .fetchall()
        )
        return [TargetEvidence(job, worker, pid, task in unacked, count) for job, worker, pid, task, count in rows]

    # -- izleme ----------------------------------------------------------------------------

    def _observe(self) -> None:
        started = (
            observation_connection()
            .execute(
                "SELECT mono_ns FROM events WHERE run_id = %s AND event = 'observation_started'",
                (self.run.run_id,),
            )
            .fetchone()[0]
        )
        deadline = started + int(self.run.observation_s * 1e9)
        time.sleep(max(0.0, (deadline - monotonic_ns()) / 1e9))
        state = self.broker.state()
        a_running = self.workers.is_running("A")
        b_running = self.workers.is_running("B")
        self._event(
            "observation_ended",
            mono_ns=deadline,
            unacked=sorted(state.unacked),
            queued=list(state.queued),
            worker_a_running=a_running,
            worker_b_running=b_running,
        )
        if not b_running:
            self._problems.append("Worker B izleme sırasında durdu")
        if self.run.fault_type is not FaultType.NONE:
            self._problems += check_after_fault(self.run, self._late_target_events(), a_running)

    def _late_target_events(self) -> list[tuple[str, str]]:
        return (
            observation_connection()
            .execute(
                "SELECT v.logical_job_id, v.event FROM events v JOIN attempts a USING (attempt_id)"
                " JOIN manifest m ON m.run_id = a.run_id AND m.task_id = a.task_id AND m.is_target"
                " JOIN events f ON f.run_id = v.run_id AND f.event = 'fault_applied'"
                " WHERE v.run_id = %s AND a.attempt_no = 1 AND v.mono_ns > f.mono_ns",
                (self.run.run_id,),
            )
            .fetchall()
        )

    # -- yardımcılar -----------------------------------------------------------------------

    def _event(self, event: str, *, mono_ns: int | None = None, **details) -> int:
        return log_event(self.run.run_id, SOURCE, event, mono_ns=mono_ns, **details)

    def _count(self, sql: str, *params) -> int:
        return observation_connection().execute(sql, (self.run.run_id, *params)).fetchone()[0]

    def _wait_for(self, condition: Callable[[], bool], *, timeout_s: float, problem: str) -> None:
        deadline = time.monotonic() + timeout_s
        while not condition():
            if time.monotonic() > deadline:
                logs = {w: self.workers.logs(w)[-1500:] for w in self.workers.containers}
                self._event("wait_timeout", problem=problem, logs=logs)
                raise RunInvalid(problem)
            time.sleep(0.02)
