"""
TMDB Movie Library Management System (Backend-Only)
==================================================

A single-file, DSA-forward Python implementation of a movie library using
The Movie Database (TMDB) API for ingestion and local data structures for
fast search, recommendations, and user features.

- No frontend yet (by design). Clean API-style class interfaces.
- Uses custom DSA: HashMap (chaining), Trie (title prefix search), Graph
  (adjacency list + BFS), Stack/Queue (watchlists & undo), Min/Max Heaps
  (top-N queries), and an LRU cache for API calls.
- Stores a local JSON snapshot so the app runs offline after ingestion.

Usage (quick start)
-------------------
1) pip install -r requirements (requests only) OR ensure 'requests' is installed.
2) export TMDB_API_KEY=... (create API key at https://www.themoviedb.org/)
3) python movie_library.py  # runs a small demo if desired

Attribution: This product uses the TMDB API but is not endorsed or certified by TMDB.

"""
from __future__ import annotations

import os
import re
import json
import time
import math
import heapq
import string
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple, Iterable, Any
from collections import OrderedDict, defaultdict, deque

try:
    import requests
except Exception as e:
    requests = None  # allow import without requests for static analysis

# -----------------------------
# Models
# -----------------------------
@dataclass
class Movie:
    id: int
    title: str
    overview: str = ""
    release_date: str = ""
    vote_average: float = 0.0
    popularity: float = 0.0
    genres: List[str] = field(default_factory=list)

    def key(self) -> str:
        return f"{self.id}:{self.title.lower()}"


# -----------------------------
# LRU Cache (for API responses)
# -----------------------------
class LRUCache:
    def __init__(self, capacity: int = 256):
        self.capacity = capacity
        self._data = OrderedDict()

    def get(self, key: str) -> Optional[Any]:
        if key not in self._data:
            return None
        self._data.move_to_end(key)
        return self._data[key]

    def set(self, key: str, value: Any) -> None:
        if key in self._data:
            self._data.move_to_end(key)
        self._data[key] = value
        if len(self._data) > self.capacity:
            self._data.popitem(last=False)


# -----------------------------
# HashMap with chaining
# -----------------------------
class HashMap:
    """Simple educational HashMap using separate chaining."""
    def __init__(self, bucket_count: int = 2048):
        self.bucket_count = bucket_count
        self.buckets: List[List[Tuple[str, Movie]]] = [[] for _ in range(bucket_count)]
        self.size = 0

    def _bucket_index(self, key: str) -> int:
        return hash(key) % self.bucket_count

    def put(self, key: str, value: Movie) -> None:
        idx = self._bucket_index(key)
        bucket = self.buckets[idx]
        for i, (k, _) in enumerate(bucket):
            if k == key:
                bucket[i] = (key, value)
                return
        bucket.append((key, value))
        self.size += 1

    def get(self, key: str) -> Optional[Movie]:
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

    def values(self) -> Iterable[Movie]:
        for bucket in self.buckets:
            for _, v in bucket:
                yield v


# -----------------------------
# Trie for title prefix search
# -----------------------------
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
            node.movie_ids.add(movie_id)  # allow prefix lookups to return IDs
        node.is_end = True

    def prefix_search(self, prefix: str) -> Set[int]:
        node = self.root
        for ch in self._normalize(prefix):
            if ch not in node.children:
                return set()
            node = node.children[ch]
        return set(node.movie_ids)


# -----------------------------
# Graph for related movies
# -----------------------------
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


# -----------------------------
# Heaps for top-N
# -----------------------------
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


# -----------------------------
# Stack & Queue
# -----------------------------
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


# -----------------------------
# TMDB API Client
# -----------------------------
class TMDBClient:
    BASE = "https://api.themoviedb.org/3"

    def __init__(self, api_key: Optional[str] = None, rate_limit_sleep: float = 0.25):
        self.api_key = api_key or os.getenv("TMDB_API_KEY")
        if not self.api_key:
            raise RuntimeError("TMDB_API_KEY not set")
        if requests is None:
            raise RuntimeError("'requests' package not installed. pip install requests")
        self.rate_limit_sleep = rate_limit_sleep
        self.cache = LRUCache(512)

    def _get(self, path: str, params: Dict[str, Any]) -> Dict[str, Any]:
        params = dict(params)
        params["api_key"] = self.api_key
        key = f"GET:{path}:{json.dumps(params, sort_keys=True)}"
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        url = f"{self.BASE}{path}"
        resp = requests.get(url, params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        self.cache.set(key, data)
        time.sleep(self.rate_limit_sleep)
        return data

    # Popular / Discover / Search
    def fetch_popular(self, page: int = 1) -> List[Dict[str, Any]]:
        data = self._get("/movie/popular", {"page": page})
        return data.get("results", [])

    def fetch_discover(self, with_genres: Optional[str] = None, year: Optional[int] = None, page: int = 1) -> List[Dict[str, Any]]:
        params = {"page": page, "sort_by": "popularity.desc"}
        if with_genres:
            params["with_genres"] = with_genres
        if year:
            params["primary_release_year"] = year
        data = self._get("/discover/movie", params)
        return data.get("results", [])

    def get_movie(self, movie_id: int) -> Dict[str, Any]:
        return self._get(f"/movie/{movie_id}", {"append_to_response": "credits,similar"})

    def get_genre_map(self) -> Dict[int, str]:
        data = self._get("/genre/movie/list", {})
        return {g["id"]: g["name"] for g in data.get("genres", [])}


# -----------------------------
# Library: orchestrates DSA + ingestion + features
# -----------------------------
class MovieLibrary:
    def __init__(self, snapshot_path: str = "movies_snapshot.json"):
        self.snapshot_path = snapshot_path
        self.movies = HashMap(8192)         # id:title key -> Movie
        self.by_id: Dict[int, Movie] = {}   # direct lookup by id
        self.titles = TitleTrie()
        self.graph = MovieGraph()
        self.undo_stack = Stack()
        self.redo_stack = Stack()
        self.watchlists: Dict[str, Queue] = defaultdict(Queue)  # user_id -> Queue of movie_ids
        self.genre_index: Dict[str, Set[int]] = defaultdict(set)

    # -------------------------
    # Persistence
    # -------------------------
    def save_snapshot(self) -> None:
        data = {
            "movies": [m.__dict__ for m in self.by_id.values()],
            "edges": [(a, list(bs)) for a, bs in self.graph.adj.items()],
            "genre_index": {k: list(v) for k, v in self.genre_index.items()},
        }
        with open(self.snapshot_path, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def load_snapshot(self) -> None:
        if not os.path.exists(self.snapshot_path):
            return
        with open(self.snapshot_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.by_id.clear()
        self.graph = MovieGraph()
        self.genre_index = defaultdict(set)
        for md in data.get("movies", []):
            m = Movie(**md)
            self._index_movie(m)
        for a, bs in data.get("edges", []):
            for b in bs:
                self.graph.add_edge(int(a), int(b))
        for g, ids in data.get("genre_index", {}).items():
            self.genre_index[g] = set(ids)

    # -------------------------
    # Indexing helpers
    # -------------------------
    def _index_movie(self, m: Movie) -> None:
        self.by_id[m.id] = m
        self.movies.put(m.key(), m)
        self.titles.insert(m.title, m.id)
        for g in m.genres:
            self.genre_index[g].add(m.id)

    def _unindex_movie(self, movie_id: int) -> None:
        m = self.by_id.pop(movie_id, None)
        if m:
            self.movies.delete(m.key())
            # note: for simplicity we leave trie nodes; a full remove is possible but more complex
            for g in m.genres:
                self.genre_index[g].discard(movie_id)

    # -------------------------
    # CRUD
    # -------------------------
    def add_movie(self, m: Movie) -> None:
        self._index_movie(m)
        self.undo_stack.push(("delete", m.id))
        self.redo_stack = Stack()  # clear redo on new op

    def remove_movie(self, movie_id: int) -> None:
        if movie_id in self.by_id:
            snapshot = self.by_id[movie_id].__dict__.copy()
            self._unindex_movie(movie_id)
            self.undo_stack.push(("add", snapshot))
            self.redo_stack = Stack()

    def undo(self) -> None:
        if len(self.undo_stack) == 0:
            return
        op, payload = self.undo_stack.pop()
        if op == "delete":
            mid = int(payload)
            self._unindex_movie(mid)
            self.redo_stack.push(("add", None))  # cannot redo without snapshot; keep simple
        elif op == "add":
            m = Movie(**payload)
            self._index_movie(m)
            self.redo_stack.push(("delete", m.id))

    # -------------------------
    # Search
    # -------------------------
    def search_by_title_prefix(self, prefix: str, limit: int = 20) -> List[Movie]:
        ids = self.titles.prefix_search(prefix)
        return sorted((self.by_id[i] for i in ids), key=lambda m: m.popularity, reverse=True)[:limit]

    def search_by_genre(self, genre: str, limit: int = 50) -> List[Movie]:
        ids = self.genre_index.get(genre, set())
        return sorted((self.by_id[i] for i in ids), key=lambda m: m.popularity, reverse=True)[:limit]

    def top_n_by_rating(self, n: int = 10) -> List[Movie]:
        t = TopN(n, key=lambda m: m.vote_average)
        for m in self.by_id.values():
            t.push(m)
        return t.get()

    def top_n_by_popularity(self, n: int = 10) -> List[Movie]:
        t = TopN(n, key=lambda m: m.popularity)
        for m in self.by_id.values():
            t.push(m)
        return t.get()

    # -------------------------
    # Recommendations
    # -------------------------
    def build_graph_edges_by_genre_overlap(self) -> None:
        # Connect movies that share at least one genre (limited to avoid full quadratic cost)
        for genre, ids in self.genre_index.items():
            ids_list = list(ids)
            # Sample to avoid huge cliques; you can tune this
            if len(ids_list) > 500:
                ids_list = random.sample(ids_list, 500)
            for i in range(len(ids_list)):
                for j in range(i + 1, min(len(ids_list), i + 30)):
                    self.graph.add_edge(ids_list[i], ids_list[j])

    def build_graph_edges_from_similar(self, similar_map: Dict[int, List[int]]) -> None:
        for a, bs in similar_map.items():
            for b in bs:
                self.graph.add_edge(a, b)

    def related_movies(self, movie_id: int, max_depth: int = 2, k: int = 20) -> List[Movie]:
        ids = self.graph.bfs_related(movie_id, max_depth=max_depth, max_results=100)
        # Rank by a simple score: rating then popularity
        scored = sorted((self.by_id[i] for i in ids if i in self.by_id and i != movie_id),
                        key=lambda m: (m.vote_average, m.popularity), reverse=True)
        return scored[:k]

    # -------------------------
    # Watchlists
    # -------------------------
    def add_to_watchlist(self, user_id: str, movie_id: int) -> None:
        self.watchlists[user_id].enqueue(movie_id)

    def pop_next_to_watch(self, user_id: str) -> Optional[Movie]:
        if len(self.watchlists[user_id]) == 0:
            return None
        mid = self.watchlists[user_id].dequeue()
        return self.by_id.get(mid)

    # -------------------------
    # Ingestion from TMDB
    # -------------------------
    def ingest_from_tmdb(self, client: TMDBClient, target_count: int = 1200,
                         use_popular: bool = True,
                         genre_sample: bool = True,
                         years: Optional[List[int]] = None) -> None:
        """
        Pull ~target_count movies into the library and index them.
        - use_popular: page through /movie/popular
        - genre_sample: mix in /discover by genres for diversity
        - years: optional list of years to sample
        """
        genre_map = client.get_genre_map()
        inv_genres = {v: k for k, v in genre_map.items()}

        seen: Set[int] = set(self.by_id.keys())
        def to_movie(raw: Dict[str, Any]) -> Movie:
            gs = [genre_map.get(gid, str(gid)) for gid in raw.get("genre_ids", [])]
            return Movie(
                id=raw["id"],
                title=raw.get("title") or raw.get("name", ""),
                overview=raw.get("overview", ""),
                release_date=raw.get("release_date", ""),
                vote_average=float(raw.get("vote_average", 0.0) or 0.0),
                popularity=float(raw.get("popularity", 0.0) or 0.0),
                genres=gs,
            )

        # 1) Popular pages
        page = 1
        while use_popular and len(seen) < target_count:
            for raw in client.fetch_popular(page=page):
                if raw["id"] in seen:
                    continue
                m = to_movie(raw)
                self.add_movie(m)
                seen.add(m.id)
            page += 1
            if page > 50:  # safety bound
                break

        # 2) Genre-based sampling across years
        if genre_sample:
            genre_ids = list(inv_genres.values())
            if years is None:
                years = list(range(2010, 2025))
            random.shuffle(genre_ids)
            random.shuffle(years)
            for gid in genre_ids:
                for y in years:
                    if len(seen) >= target_count:
                        break
                    for page in range(1, 3):
                        for raw in client.fetch_discover(with_genres=str(gid), year=y, page=page):
                            if raw["id"] in seen:
                                continue
                            m = to_movie(raw)
                            self.add_movie(m)
                            seen.add(m.id)
                        if len(seen) >= target_count:
                            break
                if len(seen) >= target_count:
                    break

        # 3) Enrich graph via /movie/{id}?append_to_response=similar
        similar_map: Dict[int, List[int]] = {}
        for mid in list(seen)[: min(300, len(seen))]:  # cap enrichment for speed
            try:
                details = client.get_movie(mid)
                similars = [r["id"] for r in details.get("similar", {}).get("results", [])]
                similar_map[mid] = similars
            except Exception:
                continue
        self.build_graph_edges_by_genre_overlap()
        self.build_graph_edges_from_similar(similar_map)

    # -------------------------
    # Pretty helpers for demos
    # -------------------------
    def describe_movie(self, m: Movie) -> str:
        g = ", ".join(m.genres[:3])
        return f"{m.title} (⭐ {m.vote_average:.1f}, pop {m.popularity:.0f}) — {g}"


# -----------------------------
# Optional CLI Demo
# -----------------------------
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="TMDB Movie Library (DSA)")
    parser.add_argument("--snapshot", default="movies_snapshot.json")
    parser.add_argument("--ingest", action="store_true", help="Ingest from TMDB (requires TMDB_API_KEY)")
    parser.add_argument("--target", type=int, default=800, help="Target movie count to ingest")
    parser.add_argument("--demo", action="store_true", help="Run a tiny demo: search & recommend")
    args = parser.parse_args()

    lib = MovieLibrary(snapshot_path=args.snapshot)
    lib.load_snapshot()

    if args.ingest:
        client = TMDBClient()
        lib.ingest_from_tmdb(client, target_count=args.target)
        lib.save_snapshot()
        print(f"Ingested. Snapshot saved to {args.snapshot}. Movies: {len(lib.by_id)}")

    if args.demo:
        # Demo prefix search
        for q in ["star", "the god", "mad max", "spider"]:
            hits = lib.search_by_title_prefix(q, limit=5)
            print(f"\nQuery: '{q}' → {len(hits)} hits")
            for h in hits:
                print("  ", lib.describe_movie(h))
        # Demo top-N
        print("\nTop rated:")
        for m in lib.top_n_by_rating(5):
            print("  ", lib.describe_movie(m))
        # Demo recommendations (pick a random movie in library)
        if lib.by_id:
            any_movie_id = next(iter(lib.by_id.keys()))
            recs = lib.related_movies(any_movie_id, max_depth=2, k=5)
            print(f"\nRelated to {lib.by_id[any_movie_id].title}:")
            for r in recs:
                print("  ", lib.describe_movie(r))
        else:
            print("No movies loaded. Run with --ingest first.")
