from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from .gateway import OutboundLimited


@dataclass
class _Bucket:
    semaphore: asyncio.Semaphore
    tokens: float
    last_refill: float
    last_used: float = field(default_factory=time.monotonic)


class OutboundLimiter:
    """进程内按 (tenant_id, host) 限制并发与 QPS；超限快速失败，不排队等待。"""

    def __init__(
        self,
        *,
        concurrency: int = 8,
        qps: int = 20,
        burst: int = 20,
        max_buckets: int = 10_000,
        acquire_timeout: float = 0.05,
    ) -> None:
        self._concurrency = concurrency
        self._qps = qps
        self._burst = burst
        self._max_buckets = max_buckets
        self._acquire_timeout = acquire_timeout
        self._buckets: dict[tuple[str, str], _Bucket] = {}

    @asynccontextmanager
    async def slot(self, tenant_id: str, host: str) -> AsyncIterator[None]:
        bucket = self._bucket(tenant_id, host)
        bucket.last_used = time.monotonic()
        try:
            await asyncio.wait_for(
                bucket.semaphore.acquire(), timeout=self._acquire_timeout
            )
        except TimeoutError as exc:
            raise OutboundLimited() from exc
        try:
            if not self._take_token(bucket):
                raise OutboundLimited()
            yield
        finally:
            bucket.semaphore.release()

    def _bucket(self, tenant_id: str, host: str) -> _Bucket:
        key = (tenant_id, host)
        bucket = self._buckets.get(key)
        if bucket is None:
            self._maybe_cleanup()
            bucket = _Bucket(
                semaphore=asyncio.Semaphore(self._concurrency),
                tokens=float(self._burst),
                last_refill=time.monotonic(),
            )
            self._buckets[key] = bucket
        return bucket

    def _take_token(self, bucket: _Bucket) -> bool:
        now = time.monotonic()
        elapsed = now - bucket.last_refill
        bucket.tokens = min(float(self._burst), bucket.tokens + elapsed * self._qps)
        bucket.last_refill = now
        if bucket.tokens < 1:
            return False
        bucket.tokens -= 1
        return True

    def _maybe_cleanup(self) -> None:
        if len(self._buckets) < self._max_buckets:
            return
        ordered = sorted(self._buckets.items(), key=lambda item: item[1].last_used)
        for key, _ in ordered[: max(1, self._max_buckets // 10)]:
            self._buckets.pop(key, None)
