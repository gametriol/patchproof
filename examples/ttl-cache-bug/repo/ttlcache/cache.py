from __future__ import annotations
from collections import OrderedDict
from dataclasses import dataclass
from typing import Generic, TypeVar
from .clock import Clock, SystemClock

K = TypeVar("K")
V = TypeVar("V")

@dataclass
class _Entry(Generic[V]):
    value: V
    expires_at: float

class TTLCache(Generic[K, V]):
    def __init__(self, maxsize: int, ttl_seconds: float, clock: Clock | None = None) -> None:
        if maxsize <= 0:
            raise ValueError("maxsize must be positive")
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")
        self._maxsize = maxsize
        self._ttl = ttl_seconds
        self._clock = clock or SystemClock()
        self._items: OrderedDict[K, _Entry[V]] = OrderedDict()

    def get(self, key: K, default: V | None = None) -> V | None:
        entry = self._items.get(key)
        if entry is None:
            return default
        now = self._clock.now()
        # BUG: strict '>' allows returning entry at exact expiry boundary
        if now > entry.expires_at:
            del self._items[key]
            return default
        self._items.move_to_end(key)
        return entry.value

    def put(self, key: K, value: V) -> None:
        now = self._clock.now()
        if key in self._items:
            self._items.move_to_end(key)
        self._items[key] = _Entry(value=value, expires_at=now + self._ttl)
        # BUG: does not purge expired entries before evicting live LRU entries
        while len(self._items) > self._maxsize:
            self._items.popitem(last=False)

    def __len__(self) -> int:
        return len(self._items)
