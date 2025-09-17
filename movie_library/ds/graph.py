from __future__ import annotations

from collections import defaultdict, deque
from typing import Dict, List, Set


class MovieGraph:
    def __init__(self):
        self.adj: Dict[int, Set[int]] = defaultdict(set)

    def add_edge(self, a: int, b: int) -> None:
        if a == b:
            return
        self.adj[a].add(b)
        self.adj[b].add(a)

    def neighbors(self, a: int) -> Set[int]:
        return self.adj.get(a, set())

    def bfs_related(self, start_id: int, max_depth: int = 2, max_results: int = 25) -> List[int]:
        visited = {start_id}
        q = deque([(start_id, 0)])
        results: List[int] = []
        while q and len(results) < max_results:
            node, depth = q.popleft()
            if depth > 0:
                results.append(node)
            if depth == max_depth:
                continue
            for nei in self.adj.get(node, []):
                if nei not in visited:
                    visited.add(nei)
                    q.append((nei, depth + 1))
        return results[:max_results]
