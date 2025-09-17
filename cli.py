from __future__ import annotations

import argparse

from movie_library.library import MovieLibrary
from movie_library.tmdb_client import TMDBClient


def interactive(lib: MovieLibrary) -> None:
    def clear():
        # Simple clear for most terminals
        print("\033c", end="")

    def wait():
        input("\nPress Enter to continue...")

    def list_genres() -> list[str]:
        return sorted(lib.genre_index.keys())

    def show_movies_of_genre(g: str) -> None:
        page = 0
        page_size = 10
        # Highest to lowest by rating (vote_average)
        movies = sorted((lib.by_id[i] for i in lib.genre_index.get(g, set())),
                        key=lambda m: (m.vote_average, m.popularity), reverse=True)
        if not movies:
            print(f"No movies found for genre: {g}")
            wait()
            return
        while True:
            clear()
            print(f"Genre: {g} — page {page + 1}")
            start = page * page_size
            chunk = movies[start:start + page_size]
            for i, m in enumerate(chunk, start=1):
                print(f"{start + i:>3}. {m.title}  ⭐ {m.vote_average:.1f}  (pop {m.popularity:.0f})")
            print("\n[n] next page  [p] prev page  [h] home  [q] quit")
            cmd = input("> ").strip().lower()
            if cmd == "n":
                if start + page_size < len(movies):
                    page += 1
                else:
                    print("No more pages.")
                    wait()
            elif cmd == "p":
                if page > 0:
                    page -= 1
            elif cmd == "h":
                return
            elif cmd == "q":
                raise SystemExit(0)

    # Ensure we have some data
    if not lib.by_id:
        clear()
        print("Welcome to the TMDB Movie Library!")
        print("No movies loaded yet. Use --ingest to fetch data from TMDB first.")
        return

    while True:
        clear()
        print("Welcome to the TMDB Movie Library!")
        print("Pick a genre to browse (highest to lowest rating).\n")
        genres = list_genres()
        if not genres:
            print("No genre index available. Try ingesting more data.")
            return
        for i, g in enumerate(genres, start=1):
            print(f"{i:>2}. {g}")
        print("\nEnter number to open, or [q] quit:")
        choice = input("> ").strip().lower()
        if choice == "q":
            break
        if not choice.isdigit():
            continue
        idx = int(choice) - 1
        if 0 <= idx < len(genres):
            show_movies_of_genre(genres[idx])


def main() -> None:
    parser = argparse.ArgumentParser(description="TMDB Movie Library (DSA)")
    parser.add_argument("--snapshot", default="movies_snapshot.json")
    parser.add_argument("--ingest", action="store_true", help="Ingest from TMDB (requires TMDB_API_KEY)")
    parser.add_argument("--target", type=int, default=800, help="Target movie count to ingest")
    parser.add_argument("--demo", action="store_true", help="Run a tiny demo: search & recommend")
    parser.add_argument("--interactive", action="store_true", help="Interactive: welcome screen + genres + paging")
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

    if args.interactive:
        interactive(lib)


if __name__ == "__main__":
    main()
