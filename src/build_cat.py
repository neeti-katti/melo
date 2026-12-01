"""
Shape the Orbit map like the running cat.

Reads the cat PNG, reduces it to a small pixel mask (background / fill / outline
/ ears), then warps the UMAP taste-space into the cat's body: every "fill" pixel
is mapped to the nearest catalog point, so the cat's body becomes the taste map
(coloured by cluster) and hover still finds real songs.

Merges a "cat" block into app/static/orbit_grid.json. Run from the project root:
    .venv\\Scripts\\python.exe src\\build_cat.py
"""
from __future__ import annotations
import json
from collections import deque
from pathlib import Path

import matplotlib.image as mpimg
import numpy as np
import pandas as pd
from scipy.ndimage import binary_dilation, zoom
from scipy.spatial import cKDTree

PROC = Path("data/processed")
OUT = Path("app/static/orbit_grid.json")
IMG = Path("data/cat.png")
CATW = 104            # target mask width (height follows the image aspect)
OUTLINE_LUM = 0.58    # below this = dark outline


def main() -> None:
    grid = json.loads(OUT.read_text(encoding="utf-8"))
    B, W, H = grid["bounds"], grid["W"], grid["H"]

    df = pd.read_parquet(PROC / "tracks_final.parquet")
    df["cx"] = ((df.x - B["xmin"]) / (B["xmax"] - B["xmin"]) * (W - 1)).round().astype(int)
    df["cy"] = ((df.y - B["ymin"]) / (B["ymax"] - B["ymin"]) * (H - 1)).round().astype(int)

    img = mpimg.imread(str(IMG))[..., :3].astype(float)
    if img.max() > 1: img = img / 255.0
    H0, W0 = img.shape[:2]
    small = zoom(img, (CATW / W0, CATW / W0, 1), order=1)
    ch, cw = small.shape[:2]
    r, g, b = small[..., 0], small[..., 1], small[..., 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b

    ear = (r > 0.80) & (g > 0.45) & (g < 0.76) & (b > 0.50) & (b < 0.84) & ((r - g) > 0.12)
    outline = (lum < OUTLINE_LUM) & (~ear)
    outline = binary_dilation(outline, iterations=1)          # close thin gaps
    light = (~outline) & (~ear)

    # flood fill the background inward from the border (only across light pixels)
    bg = np.zeros((ch, cw), bool)
    dq = deque()
    for x in range(cw):
        for y in (0, ch - 1):
            if light[y, x] and not bg[y, x]: bg[y, x] = True; dq.append((y, x))
    for y in range(ch):
        for x in (0, cw - 1):
            if light[y, x] and not bg[y, x]: bg[y, x] = True; dq.append((y, x))
    while dq:
        y, x = dq.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < ch and 0 <= nx < cw and light[ny, nx] and not bg[ny, nx]:
                bg[ny, nx] = True; dq.append((ny, nx))

    fill = light & (~bg)
    mask = np.zeros((ch, cw), int)
    mask[fill] = 1; mask[outline] = 2; mask[ear] = 3

    # crop to the cat's bounding box so it fills the frame
    ys, xs = np.where(mask > 0)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    mask = mask[y0:y1, x0:x1]
    ch, cw = mask.shape

    # warp each fill pixel -> UMAP coord -> nearest catalog point -> its map cell
    tree = cKDTree(df[["x", "y"]].values)
    xr, yr = B["xmax"] - B["xmin"], B["ymax"] - B["ymin"]
    fy, fx = np.where(mask == 1)
    us = (fx + 0.5) / cw
    vs = (fy + 0.5) / ch
    uxs = B["xmin"] + us * xr
    uys = B["ymin"] + (1 - vs) * yr           # flip so "up" on the cat = up in UMAP
    _, idx = tree.query(np.column_stack([uxs, uys]))
    catcells = {}
    cxv, cyv = df["cx"].values, df["cy"].values
    for yy, xx, ii in zip(fy, fx, idx):
        catcells[f"{xx},{yy}"] = f"{cxv[ii]},{cyv[ii]}"

    rows = ["".join(str(v) for v in mask[y]) for y in range(ch)]
    grid["cat"] = {"W": int(cw), "H": int(ch), "mask": rows, "cells": catcells}
    OUT.write_text(json.dumps(grid, separators=(",", ":")), encoding="utf-8")

    # ascii sanity preview (downsampled)
    glyph = {0: " ", 1: ".", 2: "#", 3: "o"}
    step = max(1, cw // 70)
    print(f"cat {cw}x{ch}  fill={int((mask == 1).sum())}  cells={len(catcells)}  "
          f"{OUT.stat().st_size // 1024} KB")
    for y in range(0, ch, step):
        print("".join(glyph[mask[y, x]] for x in range(0, cw, step)))


if __name__ == "__main__":
    main()
