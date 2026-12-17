from ttlcache import TTLCache
from ttlcache.clock import Clock

class FakeClock(Clock):
    def __init__(self, t: float = 0.0) -> None:
        self.t = t
    def now(self) -> float:
        return self.t

def test_basic_put_get() -> None:
    c: TTLCache[str, int] = TTLCache(maxsize=2, ttl_seconds=10.0, clock=FakeClock(0.0))
    c.put("a", 1)
    assert c.get("a") == 1

def test_lru_eviction_when_all_fresh() -> None:
    c: TTLCache[str, int] = TTLCache(maxsize=2, ttl_seconds=10.0, clock=FakeClock(0.0))
    c.put("a", 1)
    c.put("b", 2)
    assert c.get("a") == 1
    c.put("c", 3)
    assert c.get("b") is None
    assert c.get("a") == 1
    assert c.get("c") == 3
