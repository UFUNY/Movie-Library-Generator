from __future__ import annotations

import heapq
from typing import Any, List, Tuple


class TopN:
    """Keep top-N items by a key function using a min-heap."""

    def __init__(self, n: int, key=lambda x: x):
        self.n = n
        self.key = key
        self._heap: List[Tuple[float, Any]] = []

    def push(self, item: Any) -> None:
        k = self.key(item)
        if len(self._heap) < self.n:
            heapq.heappush(self._heap, (k, item))
        else:
            if k > self._heap[0][0]:
                heapq.heapreplace(self._heap, (k, item))

    def get(self) -> List[Any]:
        return [x for _, x in sorted(self._heap, key=lambda t: -t[0])]
