"""Deneyin saatleri.

Süreler CLOCK_MONOTONIC ile ölçülür. Aynı Docker ana makinesindeki konteynerler aynı
çekirdeği paylaştığı için bu saat konteynerler arasında ortaktır; entegrasyon testi bunu
doğrular. UTC yalnızca kayıtların okunabilirliği için tutulur.
"""

import time
from datetime import UTC, datetime


def monotonic_ns() -> int:
    return time.clock_gettime_ns(time.CLOCK_MONOTONIC)


def utc_now() -> datetime:
    return datetime.now(UTC)
