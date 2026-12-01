"""
Precompute the Orbit map: a low-res pixel grid over the UMAP (x, y) embedding.

For each non-empty cell we store the song count, the dominant cluster, and the
top few popular songs, so the frontend can paint the map and do hover lookups
entirely client-side (no server call while the cursor moves).

Writes app/static/orbit_grid.json. Run from the project root:
    .venv\\Scripts\\python.exe src\\build_orbit.py
"""
from __future__ import annotations
import json
from pathlib import Path

import joblib
import pandas as pd

PROC = Path("data/processed")
OUT = Path("app/static/orbit_grid.json")
W, H = 160, 100
TOP_PER_CELL = 5


def main() -> None:
    df = pd.read_parquet(PROC / "tracks_final.parquet")
    names = joblib.load(PROC / "models.joblib")["cluster_names"]

    xmin, xmax = float(df.x.min()), float(df.x.max())
    ymin, ymax = float(df.y.min()), float(df.y.max())
    df["cx"] = ((df.x - xmin) / (xmax - xmin) * (W - 1)).round().astype(int)
    df["cy"] = ((df.y - ymin) / (ymax - ymin) * (H - 1)).round().astype(int)

    cells: dict[str, dict] = {}
    for (cx, cy), g in df.groupby(["cx", "cy"]):
        top = g.sort_values("popularity", ascending=False).head(TOP_PER_CELL)
        cells[f"{cx},{cy}"] = {
            "n": int(len(g)),
            "c": int(g.cluster.mode().iloc[0]),
            "s": [[str(r.track_name)[:40], str(r.artists).split(";")[0][:30],
                   str(r.track_genre)] for r in top.itertuples()],
        }

    # cluster label -> grid centroid, so Orbit can drop one region name per cluster
    labels = []
    for c, g in df.groupby("cluster"):
        labels.append({
            "c": int(c),
            "name": names.get(int(c), f"Cluster {c}"),
            "cx": int(g["cx"].mean().round()),
            "cy": int(g["cy"].mean().round()),
            "n": int(len(g)),
        })

    payload = {
        "W": W, "H": H,
        "bounds": {"xmin": xmin, "xmax": xmax, "ymin": ymin, "ymax": ymax},
        "clusters": {str(c): names.get(int(c), f"Cluster {c}") for c in df.cluster.unique()},
        "labels": labels,
        "cells": cells,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    json.dump(payload, OUT.open("w", encoding="utf-8"), separators=(",", ":"))
    kb = OUT.stat().st_size / 1024
    print(f"wrote {OUT}  ({len(cells)} cells, {kb:.0f} KB)")


if __name__ == "__main__":
    main()
