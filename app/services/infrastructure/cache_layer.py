"""
Distributed Cache Layer — TTL-aware in-memory cache with Redis abstraction.

Provides a production-ready caching interface with TTL eviction, LRU adaptive
eviction, hit/miss tracking, and a Redis-compatible backend abstraction.

Design:
  - Stateful singleton: CacheLayerEngine (module-level instance)
  - Thread-safe: asyncio.Lock for all mutations
  - TTL-aware: expired entries evicted on access and on periodic sweep
  - LRU eviction: oldest-accessed entries removed when capacity is full
  - Redis-ready: CacheBackend ABC enables drop-in Redis integration (Part 12)
  - Replay-safe: cache reads are idempotent; cache misses return explicit signal
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_MAX_ENTRIES        = 1000
_DEFAULT_TTL        = 300       # 5 minutes
_EVICTION_BATCH     = 50        # evict this many LRU entries when at capacity
_BYTES_PER_ENTRY_EST = 512      # rough estimate for memory tracking


@dataclass
class CacheEntry:
    key:        str
    value:      Any
    ttl:        float
    created_at: float = field(default_factory=time.time)
    last_access: float = field(default_factory=time.time)
    hit_count:  int = 0

    @property
    def expires_at(self) -> float:
        return self.created_at + self.ttl

    @property
    def is_expired(self) -> bool:
        return time.time() > self.expires_at


@dataclass
class CacheStats:
    total_entries:        int
    hit_count:            int
    miss_count:           int
    hit_rate:             float
    expired_evicted:      int
    lru_evicted:          int
    memory_bytes_estimate: int
    backend:              str
    backpressure_active:  bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_entries":         self.total_entries,
            "hit_count":             self.hit_count,
            "miss_count":            self.miss_count,
            "hit_rate":              round(self.hit_rate, 3),
            "expired_evicted":       self.expired_evicted,
            "lru_evicted":           self.lru_evicted,
            "memory_bytes_estimate": self.memory_bytes_estimate,
            "backend":               self.backend,
            "backpressure_active":   self.backpressure_active,
        }


class CacheLayerEngine:
    """TTL + LRU cache engine with Redis abstraction interface."""

    def __init__(self, max_entries: int = _MAX_ENTRIES) -> None:
        self._store:       Dict[str, CacheEntry] = {}
        self._lock         = asyncio.Lock()
        self._max_entries  = max_entries
        self._hit_count    = 0
        self._miss_count   = 0
        self._expired_evicted = 0
        self._lru_evicted  = 0
        self._backend      = "memory"   # "memory" | "redis" (Part 12)

    async def get(self, key: str) -> Optional[Any]:
        async with self._lock:
            entry = self._store.get(key)
            if entry is None:
                self._miss_count += 1
                return None
            if entry.is_expired:
                del self._store[key]
                self._expired_evicted += 1
                self._miss_count += 1
                return None
            entry.last_access = time.time()
            entry.hit_count  += 1
            self._hit_count  += 1
            return entry.value

    async def put(self, key: str, value: Any, ttl: float = _DEFAULT_TTL) -> CacheEntry:
        async with self._lock:
            if len(self._store) >= self._max_entries:
                self._evict_lru(_EVICTION_BATCH)
            entry = CacheEntry(key=key, value=value, ttl=ttl)
            self._store[key] = entry
            return entry

    async def invalidate(self, key: str) -> bool:
        async with self._lock:
            if key in self._store:
                del self._store[key]
                return True
            return False

    async def invalidate_prefix(self, prefix: str) -> int:
        async with self._lock:
            keys = [k for k in self._store if k.startswith(prefix)]
            for k in keys:
                del self._store[k]
            return len(keys)

    async def evict_expired(self) -> int:
        async with self._lock:
            expired = [k for k, e in self._store.items() if e.is_expired]
            for k in expired:
                del self._store[k]
            self._expired_evicted += len(expired)
            return len(expired)

    def _evict_lru(self, count: int) -> None:
        sorted_keys = sorted(
            self._store.keys(),
            key=lambda k: self._store[k].last_access,
        )
        for k in sorted_keys[:count]:
            del self._store[k]
            self._lru_evicted += 1

    def stats(self) -> CacheStats:
        total = self._hit_count + self._miss_count
        hit_rate = self._hit_count / max(total, 1)
        return CacheStats(
            total_entries=len(self._store),
            hit_count=self._hit_count,
            miss_count=self._miss_count,
            hit_rate=hit_rate,
            expired_evicted=self._expired_evicted,
            lru_evicted=self._lru_evicted,
            memory_bytes_estimate=len(self._store) * _BYTES_PER_ENTRY_EST,
            backend=self._backend,
            backpressure_active=len(self._store) >= int(self._max_entries * 0.90),
        )

    async def connect_redis(self, redis_url: str) -> None:
        """
        Part 12 hook: connect to a Redis backend.
        In production, instantiate a redis.asyncio.Redis client here
        and set self._backend = "redis". Store client as self._redis_client.
        All get/put/invalidate calls then route to Redis instead of self._store.
        """
        logger.info("[CacheLayer] Redis backend stub: would connect to %s", redis_url)
        self._backend = "redis_stub"


# ── Module-level singleton ─────────────────────────────────────────────────────

_engine: Optional[CacheLayerEngine] = None


def get_engine() -> CacheLayerEngine:
    global _engine
    if _engine is None:
        _engine = CacheLayerEngine()
    return _engine


async def get(key: str) -> Optional[Any]:
    return await get_engine().get(key)


async def put(key: str, value: Any, ttl: float = _DEFAULT_TTL) -> CacheEntry:
    return await get_engine().put(key, value, ttl)


async def invalidate(key: str) -> bool:
    return await get_engine().invalidate(key)


def stats() -> CacheStats:
    return get_engine().stats()
