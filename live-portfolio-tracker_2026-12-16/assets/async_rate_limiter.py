"""Async-safe rate limiter using token bucket algorithm."""
import asyncio
import time
from typing import Dict, Optional
from dataclasses import dataclass


@dataclass
class RateLimitConfig:
    """Configuration for a rate limiter."""
    requests_per_minute: int
    max_burst: Optional[int] = None  # If None, same as requests_per_minute

    def tokens_per_second(self) -> float:
        """Calculate tokens per second."""
        return self.requests_per_minute / 60.0


class AsyncRateLimiter:
    """Async-safe token bucket rate limiter. Does not block the event loop."""

    def __init__(self, config: RateLimitConfig):
        if isinstance(config, RateLimitConfig):
            self.config = config
        else:
            # Handle case where config is already a RateLimitConfig
            self.config = config if isinstance(config, RateLimitConfig) else RateLimitConfig(config)

        self.lock = asyncio.Lock()
        self.tokens = float(self.config.max_burst or self.config.requests_per_minute)
        self.max_tokens = float(self.config.max_burst or self.config.requests_per_minute)
        self.last_refill = time.monotonic()

    async def wait_if_needed(self) -> float:
        """Acquire one token. If unavailable, sleep until one is available.

        Re-checks the bucket after every sleep. Several waiters can wake at once, and each
        must take a token only if one is really there; otherwise the limit is exceeded.
        """
        waited = 0.0
        while True:
            async with self.lock:
                now = time.monotonic()
                elapsed = now - self.last_refill

                # Refill tokens based on elapsed time
                refill_tokens = elapsed * self.config.tokens_per_second()
                self.tokens = min(self.max_tokens, self.tokens + refill_tokens)
                self.last_refill = now

                if self.tokens >= 1.0:
                    self.tokens -= 1.0
                    return waited

                wait_seconds = (1.0 - self.tokens) / self.config.tokens_per_second()

            # Release the lock before sleeping, then check again
            await asyncio.sleep(wait_seconds)
            waited += wait_seconds

    async def acquire(self, count: int = 1) -> None:
        """Acquire multiple tokens."""
        for _ in range(count):
            await self.wait_if_needed()

    async def acquire_batch(self, count: int) -> float:
        """Acquire multiple tokens at once. Returns total wait time."""
        total_wait = 0.0
        for _ in range(count):
            wait = await self.wait_if_needed()
            total_wait += wait
        return total_wait


class RateLimiterManager:
    """Manager for multiple rate limiters, one per source."""

    def __init__(self):
        self._limiters: Dict[str, AsyncRateLimiter] = {}

    def get_limiter(self, source: str, config: RateLimitConfig) -> AsyncRateLimiter:
        """Get or create a limiter for a source."""
        if source not in self._limiters:
            self._limiters[source] = AsyncRateLimiter(config)
        return self._limiters[source]

    def get_existing(self, source: str) -> Optional[AsyncRateLimiter]:
        """Get a limiter if it exists, else None."""
        return self._limiters.get(source)


# Global manager instance
_manager = RateLimiterManager()


def get_limiter(source: str, config_or_rpm: any = 100) -> AsyncRateLimiter:
    """Get a rate limiter for a source. Creates one if it doesn't exist.

    Args:
        source: Source name
        config_or_rpm: Either a RateLimitConfig object or int requests_per_minute
    """
    if isinstance(config_or_rpm, RateLimitConfig):
        config = config_or_rpm
    else:
        config = RateLimitConfig(requests_per_minute=int(config_or_rpm))

    return _manager.get_limiter(source, config)
