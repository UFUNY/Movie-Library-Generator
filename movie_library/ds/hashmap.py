from __future__ import annotations

from typing import Iterable, List, Optional, Tuple, Any


class HashMap:
    """Simple educational HashMap using separate chaining."""

    def __init__(self, bucket_count: int = 2048):
        self.bucket_count = bucket_count
        self.buckets: List[List[Tuple[str, Any]]] = [[] for _ in range(bucket_count)]
        self.size = 0

    def _bucket_index(self, key: str) -> int:
        return hash(key) % self.bucket_count

    def put(self, key: str, value: Any) -> None:
        idx = self._bucket_index(key)
        bucket = self.buckets[idx]
        for i, (k, _) in enumerate(bucket):
            if k == key:
                bucket[i] = (key, value)
                return
        bucket.append((key, value))
        self.size += 1

    def get(self, key: str) -> Optional[Any]:
        idx = self._bucket_index(key)
        for k, v in self.buckets[idx]:
            if k == key:
                return v
        return None

    def delete(self, key: str) -> bool:
        idx = self._bucket_index(key)
        bucket = self.buckets[idx]
        for i, (k, v) in enumerate(bucket):
            if k == key:
                bucket.pop(i)
                self.size -= 1
                return True
        return False

    def values(self) -> Iterable[Any]:
        for bucket in self.buckets:
            for _, v in bucket:
                yield v
