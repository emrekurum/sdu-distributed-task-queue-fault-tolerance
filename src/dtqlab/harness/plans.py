"""Deney planları. Her plan, tohumlu ve yeniden üretilebilir bir koşu listesidir."""

import random
from collections.abc import Callable

from dtqlab.config import QUEUE_CONFIGS, FaultPoint, FaultType, Guard, RunConfig

FAULTS = [
    (FaultPoint.NONE, FaultType.NONE),
    (FaultPoint.BEFORE_COMMIT, FaultType.CHILD_KILL),
    (FaultPoint.BEFORE_COMMIT, FaultType.CONTAINER_KILL),
    (FaultPoint.AFTER_COMMIT, FaultType.CHILD_KILL),
    (FaultPoint.AFTER_COMMIT, FaultType.CONTAINER_KILL),
]
SEED = 2530138032 % 1_000_003


def _fault_run(campaign: str, config: str, point: FaultPoint, kind: FaultType, repeat: int, **extra) -> RunConfig:
    queue = QUEUE_CONFIGS[config]
    values = {"phase_jitter_s": 1.0, **extra}
    run = RunConfig(
        run_id="",
        campaign=campaign,
        scenario="fault",
        config=config,
        acks_late=queue.acks_late,
        reject_on_worker_lost=queue.reject_on_worker_lost,
        guard=queue.guard,
        fault_point=point,
        fault_type=kind,
        repeat=repeat,
        seed=SEED + repeat,
        **values,
    )
    return run.with_id(f"{campaign}-r{repeat:02d}-{run.condition}")


def _matrix(campaign: str, repeats: int, jobs: int) -> list[RunConfig]:
    """25 koşulun tamamı her tekrar bloğunda bir kez, bloğa özgü karışık sırayla yer alır."""
    plan = []
    for repeat in range(1, repeats + 1):
        block = [
            _fault_run(campaign, config, point, kind, repeat, jobs=jobs)
            for config in QUEUE_CONFIGS
            for point, kind in FAULTS
        ]
        random.Random(f"{campaign}/{SEED}/{repeat}").shuffle(block)
        plan += block
    return plan


def pilot() -> list[RunConfig]:
    return _matrix("pilot", repeats=3, jobs=50)


def main() -> list[RunConfig]:
    return _matrix("main", repeats=10, jobs=300)


def visibility() -> list[RunConfig]:
    """Kurtarma süresinin visibility timeout ve broker tarama periyoduna duyarlılığı (K2, S1-F2)."""
    fast_sweep = [(5, 1.0, 1, 25), (10, 1.0, 1, 30), (20, 1.0, 1, 40), (40, 1.0, 1, 60)]
    # Bir koşunun hedefleri aynı taramayla döner; yayılımı geniş olan bu düzeyde koşu sayısı iki kattır.
    default_sweep = [(10, 10.0, 10, 130)]
    plan = []
    for repeat in range(1, 11):
        block = []
        for timeout, interval, throttle, window in default_sweep + (fast_sweep if repeat <= 5 else []):
            run = _fault_run(
                "visibility",
                "K2",
                FaultPoint.BEFORE_COMMIT,
                FaultType.CONTAINER_KILL,
                repeat,
                jobs=50,
                visibility_timeout_s=timeout,
                restore_interval_s=interval,
                restore_throttle=throttle,
                observation_s=window,
                phase_jitter_s=interval * throttle,
            )
            sweep = round(interval * throttle)
            block.append(run.with_id(f"visibility-r{repeat:02d}-vt{timeout:02d}-sweep{sweep:03d}"))
        random.Random(f"visibility/{SEED}/{repeat}").shuffle(block)
        plan += block
    return plan


def backlog() -> list[RunConfig]:
    """Çocuk süreç kaybında kurtarma süresinin kuyrukta bekleyen iş sayısına duyarlılığı (K2, S1-F1)."""
    plan = []
    for repeat in range(1, 6):
        block = [
            _fault_run(
                "backlog", "K2", FaultPoint.BEFORE_COMMIT, FaultType.CHILD_KILL, repeat, jobs=4 + waiting
            ).with_id(f"backlog-r{repeat:02d}-n{waiting:03d}")
            for waiting in (0, 100, 300, 600)
        ]
        random.Random(f"backlog/{SEED}/{repeat}").shuffle(block)
        plan += block
    return plan


def retry() -> list[RunConfig]:
    """Uygulama düzeyi retry: worker arızası yoktur, broker yeniden tesliminden ayrı raporlanır."""
    plan = []
    for repeat in range(1, 6):
        block = [
            RunConfig(
                run_id=f"retry-r{repeat:02d}-{policy}-{guard.value}",
                campaign="retry",
                scenario="retry",
                config="retry",
                acks_late=True,
                reject_on_worker_lost=True,
                guard=guard,
                repeat=repeat,
                seed=SEED + repeat,
                jobs=200,
                targets=0,
                observation_s=20.0,
                visibility_timeout_s=60,
                retry_policy=policy,
                max_retries=0 if policy == "none" else 3,
            )
            for policy in ("none", "fixed", "exponential")
            for guard in (Guard.NONE, Guard.ATOMIC)
        ]
        random.Random(f"retry/{SEED}/{repeat}").shuffle(block)
        plan += block
    return plan


def race() -> list[RunConfig]:
    """Aynı işin iki denemesi aynı anda yazar: korumasız, SELECT+INSERT ve atomik yazma."""
    plan = []
    for repeat in range(1, 6):
        block = [
            RunConfig(
                run_id=f"race-r{repeat:02d}-{guard.value}",
                campaign="race",
                scenario="race",
                config="race",
                acks_late=True,
                reject_on_worker_lost=True,
                guard=guard,
                repeat=repeat,
                seed=SEED + repeat,
                jobs=100,
                targets=0,
                work_ms=5,
                observation_s=12.0,
                visibility_timeout_s=60,
            )
            for guard in (Guard.NONE, Guard.CHECK_THEN_INSERT, Guard.ATOMIC)
        ]
        random.Random(f"race/{SEED}/{repeat}").shuffle(block)
        plan += block
    return plan


PLANS: dict[str, Callable[[], list[RunConfig]]] = {
    "pilot": pilot,
    "main": main,
    "visibility": visibility,
    "backlog": backlog,
    "retry": retry,
    "race": race,
}
