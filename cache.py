from collections import OrderedDict
from copy import deepcopy
from threading import RLock
from typing import Dict, Generic, Hashable, Optional, TypeVar


Key = TypeVar("Key", bound=Hashable)
Value = TypeVar("Value")


class LRUCache(Generic[Key, Value]):
    """A small thread-safe LRU cache that copies values at its boundaries."""

    def __init__(self, max_size: int = 128) -> None:
        if max_size < 1:
            raise ValueError("max_size must be at least 1.")
        self.max_size = max_size
        self._items: OrderedDict[Key, Value] = OrderedDict()
        self._hits = 0
        self._misses = 0
        self._lock = RLock()

    def get(self, key: Key) -> Optional[Value]:
        with self._lock:
            if key not in self._items:
                self._misses += 1
                return None

            self._hits += 1
            self._items.move_to_end(key)
            return deepcopy(self._items[key])

    def put(self, key: Key, value: Value) -> None:
        with self._lock:
            self._items[key] = deepcopy(value)
            self._items.move_to_end(key)
            if len(self._items) > self.max_size:
                self._items.popitem(last=False)

    def clear(self) -> None:
        """Remove all entries while retaining lifetime hit/miss counters."""
        with self._lock:
            self._items.clear()

    @property
    def size(self) -> int:
        with self._lock:
            return len(self._items)

    @property
    def hits(self) -> int:
        with self._lock:
            return self._hits

    @property
    def misses(self) -> int:
        with self._lock:
            return self._misses

    @property
    def stats(self) -> Dict[str, int]:
        with self._lock:
            return {
                "hits": self._hits,
                "misses": self._misses,
                "current_size": len(self._items),
                "max_size": self.max_size,
            }
