from __future__ import annotations

from collections import deque
from typing import Any, List


class Stack:
    def __init__(self):
        self._data: List[Any] = []

    def push(self, x: Any) -> None:
        self._data.append(x)

    def pop(self) -> Any:
        return self._data.pop()

    def peek(self) -> Any:
        return self._data[-1] if self._data else None

    def __len__(self) -> int:
        return len(self._data)


class Queue:
    def __init__(self):
        self._data = deque()

    def enqueue(self, x: Any) -> None:
        self._data.append(x)

    def dequeue(self) -> Any:
        return self._data.popleft()

    def __len__(self) -> int:
        return len(self._data)
