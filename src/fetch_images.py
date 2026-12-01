"""
Phase 4.5: Fetch real artist photos from Deezer's free public API (no key needed).

For each grid artist it queries Deezer, downloads the photo into
app/static/artist_images/<slug>.jpg, and writes app/static/artist_images.json
mapping artist name -> local image path (or null when Deezer has no match, so the
frontend can fall back to a colored initial-avatar).
"""
from __future__ import annotations
from pathlib import Path
import json
import re
import time
import requests
import pandas as pd

from grid import select_grid_artists

FINAL = Path("data/processed/tracks_final.parquet")
IMG_DIR = Path("app/static/artist_images")
MAP_FILE = Path("app/static/artist_images.json")
DEEZER = "https://api.deezer.com/search/artist"


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "artist"


def fetch_one(session: requests.Session, name: str) -> str | None:
    try:
        r = session.get(DEEZER, params={"q": name, "limit": 1}, timeout=10)
        r.raise_for_status()
        data = r.json().get("data", [])
        if not data:
            return None
        url = data[0].get("picture_big") or data[0].get("picture_medium")
        if not url:
            return None
        img = session.get(url, timeout=10)
        img.raise_for_status()
        fn = IMG_DIR / f"{slug(name)}.jpg"
        fn.write_bytes(img.content)
        return f"artist_images/{fn.name}"
    except Exception as e:  # network hiccup / no match -> fall back to avatar
        print(f"  ! {name}: {e}")
        return None


def main() -> None:
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_parquet(FINAL)
    artists = select_grid_artists(df)
    session = requests.Session()
    session.headers.update({"User-Agent": "melo-coursework/1.0"})

    # reuse photos already on disk; only query Deezer for new artists
    mapping: dict[str, str | None] = (json.loads(MAP_FILE.read_text(encoding="utf-8"))
                                      if MAP_FILE.exists() else {})
    hits = 0
    for i, a in enumerate(artists, 1):
        if mapping.get(a["name"]) and (IMG_DIR.parent / mapping[a["name"]]).exists():
            hits += 1
            continue
        path = fetch_one(session, a["name"])
        mapping[a["name"]] = path
        hits += path is not None
        print(f"[{i:>2}/{len(artists)}] {a['name']:<30} {'ok' if path else 'fallback'}")
        time.sleep(0.25)  # be polite to the public API

    MAP_FILE.write_text(json.dumps(mapping, indent=2, ensure_ascii=False),
                        encoding="utf-8")
    print(f"\n{hits}/{len(artists)} images fetched -> {IMG_DIR}")
    print(f"map -> {MAP_FILE}")


if __name__ == "__main__":
    main()
