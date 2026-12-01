"""
Phase 1: Clean + merge the two raw Spotify datasets.

Sources (data/raw/):
  dataset.csv        Kaggle "Spotify Tracks Dataset" (~114k rows, 114 genres,
                     multi-artist credits, all eras)
  spotify_data.csv   Kaggle "Spotify 1 Million Tracks" (~1.16M rows, 82 genres,
                     2000-2023, single artist name)

Both carry the same Spotify audio features, so they are mapped onto one schema,
merged, and de-duplicated. On a track_id collision the original dataset's row
wins (it has the full multi-artist credit and album name).

Writes data/processed/tracks_clean.parquet and prints counts for the report.
"""
from pathlib import Path
import re
import pandas as pd

RAW_A = Path("data/raw/dataset.csv")
RAW_B = Path("data/raw/spotify_data.csv")
OUT = Path("data/processed/tracks_clean.parquet")
MIN_POP = 20

COLS = ["track_id", "artists", "album_name", "track_name", "popularity", "duration_ms",
        "explicit", "year", "danceability", "energy", "key", "loudness", "mode",
        "speechiness", "acousticness", "instrumentalness", "liveness", "valence",
        "tempo", "time_signature", "track_genre", "source"]


def _primary(a: str) -> str:
    return re.split(r"[;,/&]", str(a))[0].strip().lower()


def _norm_title(name: str) -> str:
    t = str(name).lower()
    t = re.sub(r"\(.*?\)|\[.*?\]", "", t)
    t = re.sub(r"\s-\s.*$", "", t)
    t = re.sub(r"feat.*$", "", t)
    return re.sub(r"[^a-z0-9]", "", t)


def load_a() -> pd.DataFrame:
    a = pd.read_csv(RAW_A)
    a = a.drop(columns=[c for c in a.columns if c.startswith("Unnamed")], errors="ignore")
    a["year"] = pd.NA
    a["source"] = "tracks114k"
    return a


def load_b() -> pd.DataFrame:
    b = pd.read_csv(RAW_B)
    b = b.drop(columns=[c for c in b.columns if c.startswith("Unnamed")], errors="ignore")
    b = b.rename(columns={"artist_name": "artists", "genre": "track_genre"})
    b["album_name"] = ""
    b["explicit"] = pd.NA
    b["source"] = "tracks1m"
    return b


def main() -> None:
    a, b = load_a(), load_b()
    print(f"raw  tracks114k : {len(a):>9,}")
    print(f"raw  tracks1m   : {len(b):>9,}")
    df = pd.concat([a[COLS], b[COLS]], ignore_index=True)
    before = len(df)

    df = df.dropna(subset=["artists", "track_name"])
    # source A first, then most popular -> A wins id collisions
    df["_src_rank"] = (df["source"] != "tracks114k").astype(int)
    df = df.sort_values(["_src_rank", "popularity"], ascending=[True, False])
    df = df.drop_duplicates(subset="track_id")
    # same song re-released (remasters, compilations) -> keep one per artist+title
    df["_key"] = df["artists"].map(_primary) + "|" + df["track_name"].map(_norm_title)
    df = df.sort_values("popularity", ascending=False).drop_duplicates(subset="_key")

    df = df[df["popularity"] >= MIN_POP]                  # drop obscure tracks
    df = df[df["duration_ms"].between(60_000, 600_000)]   # 1-10 min only
    df = df.drop(columns=["_src_rank", "_key"]).reset_index(drop=True)
    df["explicit"] = df["explicit"].astype("boolean")
    df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int16")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT, index=False)

    prim = df["artists"].map(_primary)
    per_artist = prim.value_counts()
    print(f"merged          : {before:>9,}")
    print(f"after cleaning  : {len(df):>9,}  "
          f"(from 114k: {(df.source == 'tracks114k').sum():,}, from 1M: {(df.source == 'tracks1m').sum():,})")
    print(f"unique artists  : {per_artist.size:>9,}")
    print(f"artists >= 15 tracks : {(per_artist >= 15).sum():,}")
    print(f"genres          : {df['track_genre'].nunique():>9,}")
    print(f"wrote -> {OUT}")


if __name__ == "__main__":
    main()
