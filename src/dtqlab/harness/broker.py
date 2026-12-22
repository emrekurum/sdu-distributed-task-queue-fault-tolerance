"""Redis'teki mesaj durumunun worker'lardan bağımsız olarak okunması."""

import json
from dataclasses import dataclass

import redis

from dtqlab.config import ENDPOINTS, RunConfig


@dataclass(frozen=True)
class BrokerState:
    """Teslim edilmiş ama onaylanmamış ve hâlâ kuyrukta bekleyen mesajların görev kimlikleri."""

    unacked: frozenset[str]
    queued: tuple[str, ...]


class BrokerProbe:
    def __init__(self, run: RunConfig):
        self._run = run
        self._client = redis.Redis.from_url(ENDPOINTS.redis_url)

    def state(self) -> BrokerState:
        prefix = self._run.key_prefix
        with self._client.pipeline(transaction=True) as pipe:
            pipe.hvals(f"{prefix}unacked")
            pipe.lrange(f"{prefix}{self._run.queue}", 0, -1)
            unacked, queued = pipe.execute()
        return BrokerState(
            unacked=frozenset(_task_id(json.loads(raw)[0]) for raw in unacked),
            queued=tuple(_task_id(json.loads(raw)) for raw in queued),
        )

    def delete_run_keys(self) -> int:
        """Yalnız bu koşunun önekini taşıyan anahtarları siler; FLUSHALL kullanılmaz."""
        keys = list(self._client.scan_iter(match=f"{self._run.key_prefix}*", count=1000))
        return self._client.delete(*keys) if keys else 0


def _task_id(message: dict) -> str:
    return message["headers"]["id"]
