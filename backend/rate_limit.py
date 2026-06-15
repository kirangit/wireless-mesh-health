import asyncio
import math
from typing import Awaitable, Callable, Optional, Tuple, TypeVar


RATE_LIMIT_TABLE = [
    (100, 10, 3),
    (500, 10, 3),
    (1000, 24, 3),
    (2000, 47, 5),
    (4000, 92, 10),
    (math.inf, 163, 17),
]


def get_rate_limits(total_devices: int) -> Tuple[int, int]:
    for threshold, get_rpm, post_rpm in RATE_LIMIT_TABLE:
        if total_devices <= threshold:
            return get_rpm, post_rpm
    return 163, 17


class RateLimitError(Exception):
    def __init__(self, retry_after: Optional[int] = None):
        super().__init__("cnMaestro 429 rate limit")
        self.retry_after = retry_after


class TransientServerError(Exception):
    """Raised for cnMaestro 5xx responses. Retryable — server is busy or flaking,
    not a client-side problem."""
    def __init__(self, status_code: int):
        super().__init__(f"cnMaestro transient error (HTTP {status_code})")
        self.status_code = status_code


T = TypeVar("T")


async def call_with_retry(
    fn: Callable[[], Awaitable[T]],
    *,
    max_retries: int = 3,
    on_wait: Optional[Callable[[int], None]] = None,
    bucket: Optional["TokenBucket"] = None,
) -> T:
    """
    Call fn(), retrying on RateLimitError with exponential backoff.

    If `bucket` is provided, acquire a token from it before EACH attempt
    (including retries). Without this, retries after a 429 would fire actual
    HTTP requests that bypass the rate-limit pacing — which is what causes
    cascading 429s on tight-budget endpoints like /remote_command.
    """
    for attempt in range(max_retries):
        try:
            if bucket is not None:
                await bucket.acquire()
            return await fn()
        except (RateLimitError, TransientServerError) as e:
            if attempt == max_retries - 1:
                raise
            # 429 may carry Retry-After; 5xx gets plain exponential backoff.
            retry_after = getattr(e, "retry_after", None)
            wait = retry_after if retry_after else (2 ** attempt) * 5
            if on_wait:
                on_wait(wait)
            await asyncio.sleep(wait)
            if on_wait:
                on_wait(0)
    raise RuntimeError("unreachable")


class TokenBucket:
    """
    Token-bucket rate limiter. Starts full. Refills at `rate` tokens/sec up to `capacity`.
    Allows short bursts (up to `capacity` back-to-back calls) while still enforcing the
    long-term rate. Use `await bucket.acquire()` before each outbound call.
    """

    def __init__(self, capacity: int, rate_per_sec: float):
        self.capacity = max(1, int(capacity))
        self.rate = max(0.0, float(rate_per_sec))
        self._tokens: float = float(self.capacity)
        self._last = asyncio.get_event_loop().time() if asyncio.get_event_loop().is_running() else 0.0
        self._lock = asyncio.Lock()

    def _refill(self, now: float) -> None:
        elapsed = max(0.0, now - self._last)
        self._tokens = min(float(self.capacity), self._tokens + elapsed * self.rate)
        self._last = now

    async def acquire(self, tokens: int = 1) -> None:
        async with self._lock:
            while True:
                now = asyncio.get_event_loop().time()
                self._refill(now)
                if self._tokens >= tokens:
                    self._tokens -= tokens
                    return
                if self.rate <= 0:
                    # Can't refill; wait indefinitely would hang, so fall back to sleep once.
                    await asyncio.sleep(1.0)
                    continue
                needed = tokens - self._tokens
                wait = needed / self.rate
                await asyncio.sleep(wait)


def buckets_from_device_count(total_devices: int) -> Tuple[TokenBucket, TokenBucket]:
    get_rpm, post_rpm = get_rate_limits(total_devices)
    return (
        TokenBucket(capacity=get_rpm, rate_per_sec=get_rpm / 60.0),
        TokenBucket(capacity=post_rpm, rate_per_sec=post_rpm / 60.0),
    )


# Backwards-compat alias (some callers may still expect Pacer.wait)
class Pacer:
    def __init__(self, interval_seconds: float):
        self._bucket = TokenBucket(capacity=1, rate_per_sec=1.0 / max(0.001, interval_seconds))

    async def wait(self) -> None:
        await self._bucket.acquire()


def pacers_from_device_count(total_devices: int) -> Tuple[Pacer, Pacer]:
    get_rpm, post_rpm = get_rate_limits(total_devices)
    return Pacer(60.0 / get_rpm), Pacer(60.0 / post_rpm)
