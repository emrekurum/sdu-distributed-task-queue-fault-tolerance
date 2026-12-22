"""Uçtan uca senaryolar: gerçek worker konteynerleri, gerçek SIGKILL."""

import pytest
import redis

import docker
from dtqlab.clock import monotonic_ns
from dtqlab.config import ENDPOINTS, FaultPoint, FaultType
from dtqlab.harness.runner import Runner

pytestmark = pytest.mark.integration
S1, S2 = FaultPoint.BEFORE_COMMIT, FaultPoint.AFTER_COMMIT
F1, F2 = FaultType.CHILD_KILL, FaultType.CONTAINER_KILL

ROWS_PER_TARGET = (
    "SELECT m.logical_job_id, (SELECT count(*) FROM attempts a WHERE a.run_id = m.run_id"
    " AND a.logical_job_id = m.logical_job_id), (SELECT count(*) FROM effects e WHERE e.run_id = m.run_id"
    " AND e.logical_job_id = m.logical_job_id) FROM manifest m WHERE m.run_id = %s AND m.is_target ORDER BY 1"
)


def outcomes(query, run):
    """Hedef başına (deneme sayısı, kalıcı satır sayısı) kümesi."""
    return {(attempts, rows) for _, attempts, rows in query(ROWS_PER_TARGET, run.run_id)}


def test_containers_share_the_monotonic_clock():
    before = monotonic_ns()
    container = docker.from_env().containers.run(
        ENDPOINTS.image,
        entrypoint=["python", "-I", "-c"],
        detach=True,
        command=["import time; print(time.clock_gettime_ns(time.CLOCK_MONOTONIC))"],
    )
    try:
        container.wait(timeout=20)
        assert before < int(container.logs()) < monotonic_ns()
    finally:
        container.remove(force=True)


def test_fault_free_run_uses_both_workers(make_run, query):
    run = make_run("K2", jobs=60)
    outcome = Runner(run).execute()
    assert outcome.valid, outcome.problems
    workers = query(
        "SELECT worker, container, count(*) FROM attempts WHERE run_id = %s GROUP BY 1, 2 ORDER BY 1",
        run.run_id,
    )
    assert [w[:2] for w in workers] == [("A", "worker-a"), ("B", "worker-b")]
    assert query("SELECT count(*), count(DISTINCT logical_job_id) FROM effects WHERE run_id = %s", run.run_id) == [
        (60, 60)
    ]


@pytest.mark.parametrize(
    ("config", "point", "expected"),
    [
        ("K0", S1, {(1, 0)}),  # erken ACK: iş kaybolur
        ("K1", S1, {(1, 0)}),  # geç ACK, reject kapalı: ana süreç mesajı yine onaylar
        ("K2", S1, {(2, 1)}),
        ("K2", S2, {(2, 2)}),  # koruma yok: çift kalıcı kayıt
        ("K3", S2, {(2, 1)}),  # aynı yeniden yürütme, tek kalıcı kayıt
    ],
)
def test_child_kill(make_run, query, config, point, expected):
    run = make_run(config, point, F1)
    outcome = Runner(run).execute()
    assert outcome.valid, outcome.problems
    assert outcomes(query, run) == expected


@pytest.mark.parametrize(
    ("config", "point", "expected"),
    [("K0", S1, {(1, 0)}), ("K1", S1, {(2, 1)}), ("K1", S2, {(2, 2)}), ("K4", S2, {(2, 1)})],
)
def test_container_kill(make_run, query, config, point, expected):
    run = make_run(config, point, F2, observation_s=9.0)
    outcome = Runner(run).execute()
    assert outcome.valid, outcome.problems
    assert outcomes(query, run) == expected
    second = query("SELECT DISTINCT worker FROM attempts WHERE run_id = %s AND attempt_no = 2", run.run_id)
    assert second in ([], [("B",)])


def test_restarted_worker_a_is_not_counted_as_takeover(make_run, query):
    """A yeniden açılıp kendi görevini geri alırsa kayıtta ikinci deneme A olarak görünür."""
    run = make_run("K2", S1, F2, observation_s=9.0)
    runner = Runner(run)
    kill = runner.workers.kill_container

    def kill_then_restart_alone(worker):
        kill(worker)
        runner.workers.containers["B"].pause()
        runner.workers.restart(worker)

    runner.workers.kill_container = kill_then_restart_alone
    outcome = runner.execute()
    assert "Worker A konteyneri durmadı" in outcome.problems
    second = query("SELECT DISTINCT worker FROM attempts WHERE run_id = %s AND attempt_no = 2", run.run_id)
    assert second == [("A",)]


def test_runner_touches_only_its_own_redis_keys(make_run):
    client = redis.Redis.from_url(ENDPOINTS.redis_url)
    client.set("baska-proje:anahtar", "1", ex=60)
    run = make_run("K2", jobs=6, observation_s=1.0)
    Runner(run).execute()
    assert client.get("baska-proje:anahtar") == b"1"
    assert not list(client.scan_iter(match=f"{run.key_prefix}*"))


def test_leftover_messages_of_an_interrupted_run_do_not_leak(make_run, query):
    """Aynı kimlikle yarım kalmış bir koşunun kuyruğundaki mesaj yeniden koşuda işlenmez."""
    run = make_run(config="K2", jobs=20)
    client = redis.Redis.from_url(ENDPOINTS.redis_url)
    client.lpush(f"{run.key_prefix}{run.queue}", "yarım kalmış mesaj")
    outcome = Runner(run).execute()
    assert outcome.valid
    assert query("SELECT count(*) FROM attempts WHERE run_id = %s", run.run_id) == [(20,)]
