from __future__ import annotations

import json
import os
import random
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Optional, Set

from .models import Movie
from .ds.hashmap import HashMap
from .ds.trie import TitleTrie
from .ds.graph import MovieGraph
from .ds.topn import TopN
from .ds.stack_queue import Stack, Queue


class MovieLibrary:
    def __init__(self, snapshot_path: str = "movies_snapshot.json"):
        self.snapshot_path = snapshot_path
        self.movies = HashMap(8192)  # id:title key -> Movie
        self.by_id: Dict[int, Movie] = {}  # direct lookup by id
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
    def ingest_from_tmdb(self, client, target_count: int = 1200,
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
