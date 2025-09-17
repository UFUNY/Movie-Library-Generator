from __future__ import annotations

import re
from typing import Dict, Set


class TrieNode:
    __slots__ = ("children", "movie_ids", "is_end")

    def __init__(self):
        self.children: Dict[str, TrieNode] = {}
        self.movie_ids: Set[int] = set()
        self.is_end = False


class TitleTrie:
    def __init__(self):
        self.root = TrieNode()

    @staticmethod
    def _normalize(s: str) -> str:
        s = s.lower()
        return re.sub(r"[^a-z0-9 ]+", "", s)

    def insert(self, title: str, movie_id: int) -> None:
        node = self.root
        for ch in self._normalize(title):
            if ch not in node.children:
                node.children[ch] = TrieNode()
            node = node.children[ch]
            node.movie_ids.add(movie_id)
        node.is_end = True

    def prefix_search(self, prefix: str) -> Set[int]:
        node = self.root
        for ch in self._normalize(prefix):
            if ch not in node.children:
                return set()
            node = node.children[ch]
        return set(node.movie_ids)
