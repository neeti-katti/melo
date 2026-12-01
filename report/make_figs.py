# -*- coding: utf-8 -*-
"""
make_figs.py - report figures in the pastel-report palette (rose accent, brown
text, white, thin, no chartjunk). Reads the evaluation outputs in data/processed/
(run src/evaluate.py and src/evaluate_modes.py first). Writes report/figs/*.png.
    .venv\\Scripts\\python.exe report\\make_figs.py
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
FIGS = ROOT / "report" / "figs"
FIGS.mkdir(parents=True, exist_ok=True)

ROSE, ROSE_L, INK, BROWN_SOFT, HAIR = "#B5486A", "#EBC3D0", "#3D2F2B", "#8C7A74", "#E7DCD9"
LILAC, SAGE, GREY = "#8E7CC3", "#6E9E7B", "#C9BFBC"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9,
    "text.color": INK, "axes.labelcolor": INK, "axes.edgecolor": HAIR,
    "xtick.color": BROWN_SOFT, "ytick.color": BROWN_SOFT,
    "axes.titlecolor": INK, "axes.linewidth": 0.8, "figure.facecolor": "white",
    "axes.facecolor": "white", "axes.grid": True, "grid.color": ROSE_L,
    "grid.alpha": 0.5, "grid.linewidth": 0.6,
})


def style(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(FIGS / name, dpi=150)
    plt.close(fig)
    print(name)


def genre_fig():
    df = pd.read_parquet(PROC / "tracks_final.parquet", columns=["track_genre"])
    top = df["track_genre"].value_counts().head(12).iloc[::-1]
    fig, ax = plt.subplots(figsize=(7.2, 3.1))
    ax.barh(top.index, top.values, color=ROSE, height=0.72)
    ax.set_xlabel("tracks"); ax.grid(axis="y", visible=False); style(ax)
    save(fig, "genres.png")


def core_eval_fig():
    t = pd.read_csv(PROC / "eval_results.csv")
    t = t[t.Part == "headline"]
    ci = t.Precision_CI95.str.strip("[]").str.split(",", expand=True).astype(float)
    p = t["Precision@15"].values
    err = np.vstack([p - ci[0].values, ci[1].values - p])
    fig, ax = plt.subplots(figsize=(7.2, 3.2))
    colors = [ROSE if "ours" in m else (LILAC if m.startswith("Hybrid") else GREY) for m in t.Method]
    ax.barh(t.Method, p, xerr=err, color=colors, height=0.66, capsize=3,
            error_kw={"ecolor": INK, "elinewidth": 0.8})
    ax.axvline(p[0], color=BROWN_SOFT, ls=":", lw=1)
    ax.invert_yaxis(); ax.grid(axis="y", visible=False)
    ax.set_xlabel("Precision@15 on 400 held-out users, genre-blind (95% bootstrap CI)")
    style(ax); save(fig, "core_eval.png")


def tune_figs():
    # sweep values from the latest src/evaluate.py run (tune set, 150 users),
    # as printed in that run's log
    alphas = [0.0, 0.1, 0.2, 0.3, 0.5, 0.7, 0.9, 1.0]
    ndcg = [0.171, 0.210, 0.210, 0.210, 0.195, 0.161, 0.109, 0.083]
    fig, ax = plt.subplots(figsize=(6.4, 2.8))
    ax.plot(alphas, ndcg, "-o", color=ROSE, markeredgecolor="white", markersize=7, lw=2)
    ax.axvline(0.2, color=BROWN_SOFT, ls=":", lw=1)
    ax.set_xlabel("alpha  (0 = artist text only  ->  1 = audio only)"); ax.set_ylabel("NDCG@15")
    ax.margins(x=0.04, y=0.2); style(ax); save(fig, "tune_alpha.png")


def mood_fig():
    m = pd.read_csv(PROC / "eval_mood.csv")
    classes = ["sad", "calm", "chill", "hype", "happy"]
    cols = classes + sorted(c for c in m.predicted.unique() if c not in classes)
    cm = pd.crosstab(m.expected, m.predicted).reindex(index=classes, columns=cols, fill_value=0)
    fig, ax = plt.subplots(figsize=(5.6, 3.6))
    ax.imshow(cm.values, cmap=matplotlib.colors.LinearSegmentedColormap.from_list("r", ["#FFFFFF", ROSE]))
    ax.set_xticks(range(len(cols)), cols); ax.set_yticks(range(len(classes)), classes)
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            v = cm.values[i, j]
            if v:
                ax.text(j, i, v, ha="center", va="center", color="white" if v > 6 else INK)
    ax.set_xlabel("what the mood model read"); ax.set_ylabel("what the phrase meant")
    ax.grid(False); save(fig, "mood_confusion.png")


def artists_fig():
    # per-mood numbers from the latest src/evaluate_modes.py run
    classes = ["sad", "calm", "chill", "hype", "happy"]
    vals = {"ours": [0.356, 0.090, 0.278, 0.492, 0.013],
            "most popular": [0.313, 0.066, 0.177, 0.418, 0.027],
            "random": [0.279, 0.078, 0.183, 0.415, 0.043]}
    x = np.arange(len(classes)); w = 0.26
    fig, ax = plt.subplots(figsize=(6.8, 3.0))
    for k, (lab, c) in enumerate([("ours", ROSE), ("most popular", LILAC), ("random", GREY)]):
        ax.bar(x + (k - 1) * w, vals[lab], w, color=c, label=lab)
    ax.set_xticks(x, classes); ax.set_ylabel("vibe hit (judge)")
    ax.grid(axis="x", visible=False); ax.legend(frameon=False); style(ax)
    save(fig, "artists_mode.png")


def fresh_fig():
    d = pd.read_csv(PROC / "eval_fresh_mode.csv")
    ours = d[d.method == "ours"]
    pop = d[d.method == "popular in your genre"].iloc[0]
    fig, ax = plt.subplots(figsize=(6.8, 3.2))
    for col, c, lab in [("vibe_hit", ROSE, "vibe hit"), ("new_lane", LILAC, "new-lane share"),
                        ("serendipity", SAGE, "serendipity")]:
        ax.plot(ours.freshness, ours[col], "-o", color=c, label=lab, lw=2, markeredgecolor="white", markersize=7)
    ax.axhline(pop.vibe_hit, color=ROSE, ls=":", lw=1.1)
    ax.text(1.0, pop.vibe_hit + 0.015, "baseline vibe hit", color=ROSE, ha="right", fontsize=7.5)
    ax.set_xlabel("freshness dial"); ax.set_ylabel("share of the 15-song playlist")
    ax.set_ylim(0, 0.7); ax.legend(frameon=False, loc="upper left"); style(ax)
    save(fig, "fresh_tradeoff.png")


def feedback_fig():
    d = pd.read_csv(PROC / "eval_feedback.csv")
    fig, ax = plt.subplots(figsize=(6.8, 3.0))
    ax.plot(d["round"], d["hit"], "-o", color=ROSE, lw=2.4, markeredgecolor="white", markersize=8,
            label="with live learning")
    ax.plot(d["round"], d["typed the same vibe"], "--", color=ROSE, lw=1.2, label="typed the right vibe")
    ax.plot(d["round"], d["typed a different vibe"], ":", color=ROSE, lw=1.4, label="typed a different vibe")
    ax.plot(d["round"], d["control"], "-s", color=GREY, lw=2, label="no learning")
    ax.set_xticks(d["round"], [f"round {r}" for r in d["round"]])
    ax.set_ylabel("matches the hidden mood"); ax.set_ylim(0, 0.75)
    ax.legend(frameon=False, fontsize=8, loc="upper left"); style(ax)
    save(fig, "feedback_rounds.png")


if __name__ == "__main__":
    genre_fig(); core_eval_fig(); tune_figs(); mood_fig(); artists_fig(); fresh_fig(); feedback_fig()
    print("done")
