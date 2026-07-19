"""Per-user rate limiting via Redis (PRD FR-10/8.8), a fixed-window counter
keyed by user (or session, for anonymous browsing). Simple by design -- a
sliding-window/token-bucket limiter would be more precise, but a fixed
window is enough to stop runaway usage on a demo deployment and is trivial
to reason about.
"""
from functools import lru_cache

import redis

from backend.config import get_settings

settings = get_settings()


@lru_cache
def _redis_client() -> redis.Redis:
    return redis.from_url(settings.redis_url, decode_responses=True)


class RateLimitExceeded(Exception):
    pass


def check_rate_limit(key: str, limit: int | None = None) -> None:
    """Raises RateLimitExceeded if `key` has made more than `limit`
    requests in the current 60-second window. Fails open (allows the
    request) if Redis is unreachable -- a demo shouldn't go fully down
    because the rate limiter's cache is unavailable.
    """
    limit = limit or settings.rate_limit_per_minute
    redis_key = f"ratelimit:{key}"
    try:
        client = _redis_client()
        count = client.incr(redis_key)
        if count == 1:
            client.expire(redis_key, 60)
    except redis.RedisError:
        return

    if count > limit:
        raise RateLimitExceeded(f"Rate limit exceeded: {limit} requests/minute")
