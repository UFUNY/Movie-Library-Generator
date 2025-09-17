from __future__ import annotations

from dataclasses import dataclass, field
from typing import List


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
