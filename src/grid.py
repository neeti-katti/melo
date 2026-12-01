"""
Shared helper: choose the ~150 artists shown in the artist-picker grid.

Picks popular, high-track-count artists while capping how many come from any one
genre, so the grid is spread across the catalog instead of all pop. Used by both
the image fetcher and the API so they agree on the same artist list.
"""
from __future__ import annotations
import re
import pandas as pd

N_ARTISTS = 150
MAX_PER_GENRE = 4
MIN_TRACKS = 10   # enough material for an 'only these artists' playlist


def _primary(artists: str) -> str:
    return re.split(r"[;,/&]", str(artists))[0].strip()


def select_grid_artists(df: pd.DataFrame, n: int = N_ARTISTS) -> list[dict]:
    d = df.copy()
    d["_primary"] = d["artists"].map(_primary)
    agg = (d.groupby("_primary")
             .agg(tracks=("track_id", "size"),
                  pop=("popularity", "mean"),
                  genre=("track_genre", lambda s: s.mode().iloc[0]))
             .reset_index())
    agg = agg[agg["tracks"] >= MIN_TRACKS]
    # score blends popularity and how much material the artist has
    agg["rank"] = agg["pop"] * 0.7 + agg["tracks"].clip(upper=30) / 30 * 100 * 0.3
    agg = agg.sort_values("rank", ascending=False)

    picked: list[dict] = []
    per_genre: dict[str, int] = {}
    for _, r in agg.iterrows():
        if len(picked) >= n:
            break
        g = r["genre"]
        if per_genre.get(g, 0) >= MAX_PER_GENRE:
            continue
        per_genre[g] = per_genre.get(g, 0) + 1
        picked.append({"name": r["_primary"], "genre": g,
                       "popularity": round(float(r["pop"]), 1)})
    return picked
