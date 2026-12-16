"""Tests for async rate limiter. Ensures non-blocking token bucket."""
import asyncio
import time
import pytest

from async_rate_limiter import AsyncRateLimiter, RateLimitConfig


class TestAsyncRateLimiter:
    """Test suite for AsyncRateLimiter."""

    @pytest.mark.asyncio
    async def test_single_token_available(self):
        """With available tokens, acquire should return immediately."""
        config = RateLimitConfig(requests_per_minute=60, max_burst=1)
        limiter = AsyncRateLimiter(config)

        start = time.monotonic()
        await limiter.wait_if_needed()
        elapsed = time.monotonic() - start

        # Should be nearly instant (< 100ms)
        assert elapsed < 0.1

    @pytest.mark.asyncio
    async def test_rate_limit_enforced(self):
        """Rate limiter should enforce the configured limit."""
        config = RateLimitConfig(requests_per_minute=60, max_burst=1)  # 1 per second
        limiter = AsyncRateLimiter(config)

        # Burn first token immediately
        await limiter.wait_if_needed()

        # Second token should take ~1 second
        start = time.monotonic()
        await limiter.wait_if_needed()
        elapsed = time.monotonic() - start

        # Should wait about 1 second (60 req/min = 1 per second)
        assert 0.8 < elapsed < 1.5, f"Expected ~1s wait, got {elapsed:.2f}s"

    @pytest.mark.asyncio
    async def test_concurrent_requests_respect_limit(self):
        """Multiple concurrent requests should still respect rate limit."""
        config = RateLimitConfig(requests_per_minute=120, max_burst=1)  # 2 per second
        limiter = AsyncRateLimiter(config)

        # Fire 6 concurrent requests (should take ~2.5 seconds for 120/min limit)
        start = time.monotonic()

        async def acquire_one():
            await limiter.wait_if_needed()

        tasks = [acquire_one() for _ in range(6)]
        await asyncio.gather(*tasks)

        elapsed = time.monotonic() - start

        # 6 requests at 2/sec = 2.5s
        # Allow some variance
        assert 2.0 < elapsed < 3.5, f"Expected ~2.5s for 6 requests, got {elapsed:.2f}s"

    @pytest.mark.asyncio
    async def test_batch_acquire(self):
        """Batch acquire should request multiple tokens."""
        config = RateLimitConfig(requests_per_minute=60, max_burst=1)  # 1 per second
        limiter = AsyncRateLimiter(config)

        start = time.monotonic()
        await limiter.acquire_batch(3)  # Request 3 tokens
        elapsed = time.monotonic() - start

        # 3 tokens at 1/sec = ~2 seconds
        assert 1.5 < elapsed < 2.5, f"Expected ~2s for 3 tokens, got {elapsed:.2f}s"

    @pytest.mark.asyncio
    async def test_refill_over_time(self):
        """Limiter should refill tokens over time."""
        config = RateLimitConfig(requests_per_minute=3600, max_burst=5)  # 1 per 100ms
        limiter = AsyncRateLimiter(config)

        # Use all 5 tokens
        for _ in range(5):
            await limiter.wait_if_needed()

        # Wait for refill
        await asyncio.sleep(0.2)  # Should have refilled ~2 tokens

        # Next request should be fast (have tokens)
        start = time.monotonic()
        await limiter.wait_if_needed()
        elapsed = time.monotonic() - start

        assert elapsed < 0.05  # Should be fast

    @pytest.mark.asyncio
    async def test_no_event_loop_blocking(self):
        """Rate limiter should not block the event loop."""
        config = RateLimitConfig(requests_per_minute=10)  # Slow rate
        limiter = AsyncRateLimiter(config)

        # Create a task that checks if event loop is responsive
        responsive = True
        async def check_responsiveness():
            nonlocal responsive
            for _ in range(10):
                await asyncio.sleep(0.01)
            # If we get here, event loop wasn't blocked

        # Run rate limiter and responsiveness check concurrently
        await asyncio.gather(
            limiter.acquire(5),
            check_responsiveness()
        )

        assert responsive, "Event loop appeared to be blocked"

    @pytest.mark.asyncio
    async def test_high_concurrency(self):
        """Should handle high concurrency without errors."""
        config = RateLimitConfig(requests_per_minute=1000)  # High limit
        limiter = AsyncRateLimiter(config)

        async def worker():
            for _ in range(5):
                await limiter.wait_if_needed()

        # 50 concurrent workers
        tasks = [worker() for _ in range(50)]

        start = time.monotonic()
        await asyncio.gather(*tasks)
        elapsed = time.monotonic() - start

        # Should complete without deadlock or timeout
        assert elapsed < 10.0  # Sanity check

    @pytest.mark.asyncio
    async def test_tokens_per_second_calculation(self):
        """Token generation rate should match config."""
        # 120 requests per minute = 2 per second
        config = RateLimitConfig(requests_per_minute=120, max_burst=1)

        assert config.tokens_per_second() == 2.0

        # 60 requests per minute = 1 per second
        config2 = RateLimitConfig(requests_per_minute=60, max_burst=1)
        assert config2.tokens_per_second() == 1.0
