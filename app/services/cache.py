"""Cache + fixed-window counter with Redis or in-memory backends (same interface)."""
import time
from typing import Protocol

import redis

from app.config import settings


class Store(Protocol):
    def get(self, key: str) -> str | None: ...
    def set(self, key: str, value: str, ttl: int) -> None: ...
    def incr_window(self, key: str, window_seconds: int) -> int: ...


class MemoryStore:
    def __init__(self) -> None:
        self._data: dict[str, tuple[str, float]] = {}

    def get(self, key: str) -> str | None:
        item = self._data.get(key)
        if not item:
            return None
        value, expires = item
        if expires < time.time():
            del self._data[key]
            return None
        return value

    def set(self, key: str, value: str, ttl: int) -> None:
        self._data[key] = (value, time.time() + ttl)

    def incr_window(self, key: str, window_seconds: int) -> int:
        current = int(self.get(key) or 0) + 1
        existing = self._data.get(key)
        expires = existing[1] if existing else time.time() + window_seconds
        self._data[key] = (str(current), expires)
        return current


class RedisStore:
    def __init__(self, url: str) -> None:
        self._r = redis.Redis.from_url(url, decode_responses=True)

    def get(self, key: str) -> str | None:
        return self._r.get(key)

    def set(self, key: str, value: str, ttl: int) -> None:
        self._r.set(key, value, ex=ttl)

    def incr_window(self, key: str, window_seconds: int) -> int:
        pipe = self._r.pipeline()
        pipe.incr(key)
        pipe.expire(key, window_seconds, nx=True)
        count, _ = pipe.execute()
        return int(count)


_store: Store | None = None


def get_store() -> Store:
    global _store
    if _store is None:
        _store = RedisStore(settings.redis_url) if settings.redis_url else MemoryStore()
    return _store
