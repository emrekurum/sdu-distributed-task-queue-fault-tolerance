"""Yapılandırma grupları (K0-K4), arıza koşulları ve tek bir koşunun parametreleri."""

import json
import os
import random
from dataclasses import asdict, dataclass, replace
from enum import StrEnum


class Guard(StrEnum):
    """İş etkisini yazarken kullanılan tekillik yöntemi."""

    NONE = "none"
    CHECK_THEN_INSERT = "check_then_insert"  # yalnız yarış testinde, hatalı yöntemi göstermek için
    ATOMIC = "atomic"


class FaultPoint(StrEnum):
    NONE = "S0"
    BEFORE_COMMIT = "S1"
    AFTER_COMMIT = "S2"


class FaultType(StrEnum):
    NONE = "none"
    CHILD_KILL = "F1"
    CONTAINER_KILL = "F2"


@dataclass(frozen=True)
class QueueConfig:
    """Vize raporundaki K0-K4 gruplarından biri."""

    code: str
    acks_late: bool
    reject_on_worker_lost: bool
    guard: Guard


QUEUE_CONFIGS = {
    c.code: c
    for c in (
        QueueConfig("K0", acks_late=False, reject_on_worker_lost=False, guard=Guard.NONE),
        QueueConfig("K1", acks_late=True, reject_on_worker_lost=False, guard=Guard.NONE),
        QueueConfig("K2", acks_late=True, reject_on_worker_lost=True, guard=Guard.NONE),
        QueueConfig("K3", acks_late=True, reject_on_worker_lost=True, guard=Guard.ATOMIC),
        QueueConfig("K4", acks_late=True, reject_on_worker_lost=False, guard=Guard.ATOMIC),
    )
}


@dataclass(frozen=True)
class RunConfig:
    """Tek bir koşunun yürürlükteki bütün parametreleri. Worker'lara JSON olarak aktarılır."""

    run_id: str
    campaign: str
    scenario: str
    config: str
    acks_late: bool
    reject_on_worker_lost: bool
    guard: Guard
    fault_point: FaultPoint = FaultPoint.NONE
    fault_type: FaultType = FaultType.NONE
    repeat: int = 1
    seed: int = 0
    jobs: int = 50
    targets: int = 4
    work_ms: int = 40
    observation_s: float = 20.0
    concurrency: int = 4
    prefetch_multiplier: int = 1
    visibility_timeout_s: int = 10
    restore_interval_s: float = 1.0
    restore_throttle: int = 1
    barrier_timeout_s: float = 45.0
    phase_jitter_s: float = 0.0
    retry_policy: str = "none"
    max_retries: int = 0

    @property
    def queue(self) -> str:
        return f"q.{self.run_id}"

    @property
    def idle_queue(self) -> str:
        """Worker B hedef görevler yakalanana kadar bu boş kuyruğu dinler."""
        return f"idle.{self.run_id}"

    @property
    def key_prefix(self) -> str:
        return f"dtq:{self.run_id}:"

    @property
    def phase_delay_s(self) -> float:
        """Hedeflerin yayımı ile broker taramasının fazını koşudan koşuya değiştiren tohumlu gecikme.

        Gecikme olmasaydı worker açılışı ile yayım arasındaki süre sabit kalır, tarama her koşuda
        aynı ana denk gelir ve kurtarma süresinin yayılımı olduğundan küçük görünürdü.
        """
        return random.Random(f"phase/{self.run_id}/{self.seed}").uniform(0, self.phase_jitter_s)

    @property
    def condition(self) -> str:
        """Koşul etiketi, ör. K2-S1F2 veya K2-S0."""
        fault = "" if self.fault_type is FaultType.NONE else self.fault_type.value
        return f"{self.config}-{self.fault_point.value}{fault}"

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, sort_keys=True)

    @classmethod
    def from_json(cls, text: str) -> "RunConfig":
        raw = json.loads(text)
        raw["guard"] = Guard(raw["guard"])
        raw["fault_point"] = FaultPoint(raw["fault_point"])
        raw["fault_type"] = FaultType(raw["fault_type"])
        return cls(**raw)

    def with_id(self, run_id: str) -> "RunConfig":
        return replace(self, run_id=run_id)


@dataclass(frozen=True)
class Endpoints:
    """Altyapı adresleri. Varsayılanlar compose ağındaki servis adlarıdır."""

    redis_url: str = os.environ.get("DTQ_REDIS_URL", "redis://redis:6379/0")
    postgres_dsn: str = os.environ.get("DTQ_POSTGRES_DSN", "host=postgres user=dtq dbname=dtq connect_timeout=5")
    network: str = os.environ.get("DTQ_NETWORK", "dtq-lab")
    image: str = os.environ.get("DTQ_IMAGE", "dtq-lab:1.0.0")


ENDPOINTS = Endpoints()
