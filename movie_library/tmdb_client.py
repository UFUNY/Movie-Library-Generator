from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, List, Optional

try:
    import requests
except Exception:
    requests = None  # allow import without requests for static analysis

from .cache import LRUCache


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
