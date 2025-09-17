# TMDB Movie Library (Backend-Only)

Modular Python package implementing a movie library using custom data structures (HashMap, Trie, Graph, Heaps, Stack/Queue) and a simple TMDB API client for ingestion.

This package was split from a single-file script into organized modules.

## Features
- Title prefix search (Trie)
- Top-N by rating/popularity (Min-heap)
- Related/recommendations via graph traversal
- Watchlists (Queue)
- Undo/redo (Stack)
- TMDB ingestion with lightweight LRU cache
- Offline snapshot save/load (JSON)

## Quick start
1. Ensure Python 3.9+ and install dependency:

```bash
pip install -r requirements.txt
```


2. Start the program:

**Option 1: Run the CLI demo (search, top-N, recommendations).**
The snapshot will be created in the current folder unless changed via `--snapshot`.

```bash
python cli.py --demo
# Or ingest first (requires TMDB_API_KEY):
python cli.py --ingest --target 800 --snapshot movies_snapshot.json
```

**Option 2: Use the interactive shell script (macOS/Linux):**

```bash
./run-interactive.command
```

If you get a permissions error, make the script executable:

```bash
chmod +x run-interactive.command
```

## Code layout
- `movie_library/`
  - `models.py` — core dataclasses like `Movie`
  - `cache.py` — simple `LRUCache`
  - `ds/` — data structures: `hashmap.py`, `trie.py`, `graph.py`, `topn.py`, `stack_queue.py`
  - `tmdb_client.py` — TMDB API client
  - `library.py` — orchestrates ingestion, indexing, search, recommendations, watchlists
- `cli.py` — small argparse entry point mirroring the original demo

## Notes
- This product uses the TMDB API but is not certified by TMDB.
- The package is backend-only; no frontend included yet.
