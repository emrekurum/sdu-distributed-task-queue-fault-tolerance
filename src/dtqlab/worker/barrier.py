"""Olay bariyeri: görevi tam istenen noktada, süre sınırıyla bekletir.

Arıza anı uyku süresiyle tahmin edilmez. Görev bariyere geldiğini bildirir, yürütücü kanıtları
toplar ve arızayı uygular. Bariyer yalnız bekleme sağlar; üretim sistemi özelliği değildir.
"""

import redis

from dtqlab.config import ENDPOINTS, RunConfig


def _client() -> redis.Redis:
    return redis.Redis.from_url(ENDPOINTS.redis_url, socket_timeout=None)


def wait_for_release(run: RunConfig, name: str) -> bool:
    """Serbest bırakılırsa True, süre dolarsa False döner."""
    with _client() as client:
        key = f"{run.key_prefix}barrier:{name}"
        return client.blpop([key], timeout=run.barrier_timeout_s) is not None


def meet(run: RunConfig, name: str, parties: int, timeout_s: float = 5.0) -> bool:
    """Aynı işin `parties` kadar denemesi buluşunca hepsini birlikte bırakır."""
    with _client() as client:
        base = f"{run.key_prefix}meet:{name}"
        if client.incr(f"{base}:count") == parties:
            client.rpush(f"{base}:go", *(["1"] * parties))
        return client.blpop([f"{base}:go"], timeout=timeout_s) is not None
