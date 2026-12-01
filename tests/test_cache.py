import threading
import time

from fastapi.testclient import TestClient

from core.cache import LRUCache
from server import RESULTS, app

client = TestClient(app)


def test_lru_evicts_least_recently_used():
    c = LRUCache(maxsize=2)
    c.get_or_compute("a", lambda: 1)
    c.get_or_compute("b", lambda: 2)
    c.get_or_compute("a", lambda: 99)          # hit: "a" becomes most recent
    c.get_or_compute("c", lambda: 3)           # evicts "b"
    assert c.get_or_compute("a", lambda: 0) == 1
    assert c.get_or_compute("b", lambda: 42) == 42
    assert len(c) == 2 and c.hits == 2


def test_key_ignores_dict_order():
    assert LRUCache.key({"a": 1, "b": 2}) == LRUCache.key({"b": 2, "a": 1})


def test_concurrent_access_is_safe():
    c = LRUCache(maxsize=8)
    out = []
    threads = [threading.Thread(target=lambda i=i: out.append(c.get_or_compute(str(i % 10), lambda: i % 10)))
               for i in range(200)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(out) == 200 and len(c) <= 8


def test_repeated_run_is_served_from_cache():
    RESULTS.clear()
    body = {"dataset": "kerala_districts", "scenario": {"r0": 2.1}}
    t = time.perf_counter()
    first = client.post("/api/run", json=body).json()
    cold = time.perf_counter() - t
    t = time.perf_counter()
    second = client.post("/api/run", json=body).json()
    warm = time.perf_counter() - t
    assert first == second and RESULTS.hits == 1
    assert warm < cold
    # an equivalent request (same values, clamped the same way) shares the entry
    client.post("/api/run", json={"dataset": "kerala_districts", "scenario": {"r0": 2.1, "unknown_field": 5}})
    assert RESULTS.hits == 2
    # a different scenario is computed fresh
    other = client.post("/api/run", json={"dataset": "kerala_districts", "scenario": {"r0": 2.6}}).json()
    assert other["policies"][0]["metrics"]["infections"] != first["policies"][0]["metrics"]["infections"]
