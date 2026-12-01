"""Small LRU cache for analysis results.

The same analysis is often requested twice in a row: the dashboard runs a scenario, then the
report page, a saved scenario or a tab revisit asks for exactly the same thing. Results depend
only on the request (network + scenario + options), so they are cached by a canonical JSON key.

Least-recently-used eviction: an OrderedDict keeps entries in use order; a hit moves the entry to
the end and an insert beyond `maxsize` drops the oldest. Both are O(1). A lock makes it safe for
FastAPI's worker threads. Cached results are shared, so callers must not modify them.
"""
from __future__ import annotations

import json
import threading
from collections import OrderedDict
from typing import Any, Callable


class LRUCache:
    def __init__(self, maxsize: int = 32) -> None:
        self.maxsize = maxsize
        self._data: OrderedDict[str, Any] = OrderedDict()
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    @staticmethod
    def key(*parts: Any) -> str:
        return json.dumps(parts, sort_keys=True, separators=(",", ":"), default=str)

    def get_or_compute(self, key: str, compute: Callable[[], Any]) -> Any:
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)
                self.hits += 1
                return self._data[key]
            self.misses += 1
        value = compute()                  # outside the lock: slow work must not block other requests
        with self._lock:
            self._data[key] = value
            self._data.move_to_end(key)
            while len(self._data) > self.maxsize:
                self._data.popitem(last=False)
        return value

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self.hits = self.misses = 0

    def __len__(self) -> int:
        return len(self._data)
