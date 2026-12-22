"""İş etkisi, gözlem kaydı ve tekillik kurallarının gerçek PostgreSQL üzerindeki davranışı."""

import threading

import psycopg
import pytest

from dtqlab.config import ENDPOINTS, Guard
from dtqlab.db.records import insert_effect, log_attempt_event

pytestmark = pytest.mark.integration
COUNT = "SELECT count(*) FROM effects WHERE run_id = %s"


def connect():
    return psycopg.connect(ENDPOINTS.postgres_dsn)


def test_rollback_removes_effect_but_keeps_observations(saved_run, attempt_of, query):
    run = saved_run()
    attempt = attempt_of(run)
    with connect() as connection:
        insert_effect(connection, attempt, "h", Guard.NONE)
        log_attempt_event(attempt, "effect_written")
        connection.rollback()
    assert query(COUNT, run.run_id) == [(0,)]
    assert query("SELECT count(*) FROM attempts WHERE run_id = %s", run.run_id) == [(1,)]
    assert query("SELECT count(*) FROM events WHERE attempt_id = %s", attempt.attempt_id) == [(1,)]


@pytest.mark.parametrize(("guard", "rows"), [(Guard.NONE, 2), (Guard.ATOMIC, 1)])
def test_repeated_attempt_with_and_without_guard(saved_run, attempt_of, query, guard, rows):
    run = saved_run()
    with connect() as connection:
        results = [insert_effect(connection, attempt_of(run, worker=w), "h", guard) for w in "AB"]
    assert results == [True, guard is Guard.NONE]
    assert query(COUNT, run.run_id) == [(rows,)]


def test_guard_is_scoped_to_the_run(saved_run, attempt_of, query):
    runs = [saved_run(), saved_run()]
    with connect() as connection:
        assert all(insert_effect(connection, attempt_of(r), "h", Guard.ATOMIC) for r in runs)


def test_concurrent_atomic_writers_leave_one_row(saved_run, attempt_of, query):
    """İkinci yazıcı, birincinin commit'ini bekler ve yeni satır oluşturmaz."""
    run = saved_run()
    attempts = [attempt_of(run, worker=w) for w in "AB"]
    first_wrote, results = threading.Event(), {}

    def second_writer():
        first_wrote.wait(5)
        with connect() as connection:
            results["B"] = insert_effect(connection, attempts[1], "h", Guard.ATOMIC)

    thread = threading.Thread(target=second_writer)
    thread.start()
    with connect() as connection:
        results["A"] = insert_effect(connection, attempts[0], "h", Guard.ATOMIC)
        first_wrote.set()
        thread.join(0.5)
        assert thread.is_alive(), "ikinci yazıcı açık transaction'ı beklemeliydi"
    thread.join(5)
    assert results == {"A": True, "B": False}
    assert query(COUNT, run.run_id) == [(1,)]


def test_check_then_insert_can_duplicate(saved_run, attempt_of, query):
    """Önce SELECT sonra INSERT, iki transaction iç içe geçtiğinde çift kayıt üretir."""
    run = saved_run()
    with connect() as first, connect() as second:
        assert insert_effect(first, attempt_of(run, worker="A"), "h", Guard.CHECK_THEN_INSERT)
        assert insert_effect(second, attempt_of(run, worker="B"), "h", Guard.CHECK_THEN_INSERT)
    assert query(COUNT, run.run_id) == [(2,)]


def test_event_log_is_append_only(saved_run, query):
    run = saved_run()
    for sql in ("UPDATE events SET event = 'x' WHERE run_id = %s", "DELETE FROM events WHERE run_id = %s"):
        with connect() as connection, pytest.raises(psycopg.errors.RaiseException):
            connection.execute(sql, (run.run_id,))


def test_attempt_numbers_are_sequential_under_concurrency(saved_run, attempt_of, query):
    run = saved_run()
    threads = [threading.Thread(target=attempt_of, args=(run,)) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    rows = query("SELECT attempt_no FROM attempts WHERE run_id = %s ORDER BY 1", run.run_id)
    assert [r[0] for r in rows] == list(range(1, 9))
