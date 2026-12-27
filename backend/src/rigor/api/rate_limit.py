import math
import time
from collections import deque
from collections.abc import Callable
from ipaddress import IPv6Address, ip_network
from threading import Lock

from rigor.api.network import IPAddress
from rigor.domain.errors import TooManyAttemptsError

WINDOW_SECONDS = 60
MAX_TRACKED_ADDRESSES = 10_000
IPV6_PREFIX = 64


class RateLimiter:
    """Ventana deslizante en memoria: ninguna IP se guarda en la base."""

    def __init__(self, limit: int, clock: Callable[[], float] = time.monotonic) -> None:
        self._limit = limit
        self._clock = clock
        self._requests: dict[str, deque[float]] = {}
        self._lock = Lock()

    def count(self, address: IPAddress | None) -> None:
        now = self._clock()
        with self._lock:
            if len(self._requests) >= MAX_TRACKED_ADDRESSES:
                self._forget_inactive(now)
            recent = self._requests.setdefault(_group(address), deque())
            while recent and now - recent[0] >= WINDOW_SECONDS:
                recent.popleft()
            if len(recent) >= self._limit:
                raise TooManyAttemptsError(math.ceil(WINDOW_SECONDS - (now - recent[0])))
            recent.append(now)

    def _forget_inactive(self, now: float) -> None:
        self._requests = {
            key: recent
            for key, recent in self._requests.items()
            if recent and now - recent[-1] < WINDOW_SECONDS
        }


def _group(address: IPAddress | None) -> str:
    # Una conexión IPv6 dispone de una red /64 completa.
    if isinstance(address, IPv6Address):
        return str(ip_network((address, IPV6_PREFIX), strict=False))
    return str(address)
