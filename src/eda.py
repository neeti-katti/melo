"""
EDA plots for the report. Runs off data/processed/tracks_clean.parquet and writes
PNGs to data/processed/ : genre counts, audio-feature distributions, correlations.

Run:  python src/eda.py
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PROC = Path("data/processed")
AUDIO = ["danceability", "energy", "loudness", "speechiness", "acousticness",
         "instrumentalness", "liveness", "valence", "tempo"]


def main() -> None:
    df = pd.read_parquet(PROC / "tracks_clean.parquet")

    # top genres
    top = df["track_genre"].value_counts().head(20)
    plt.figure(figsize=(7, 5))
    top[::-1].plot(kind="barh", color="#7c5cff")
    plt.title("Top 20 genres by track count"); plt.xlabel("tracks")
    plt.tight_layout(); plt.savefig(PROC / "eda_genres.png", dpi=120); plt.close()

    # feature distributions
    fig, axes = plt.subplots(3, 3, figsize=(11, 9))
    for ax, f in zip(axes.ravel(), AUDIO):
        ax.hist(df[f], bins=40, color="#19d3a2"); ax.set_title(f)
    plt.suptitle("Audio feature distributions"); plt.tight_layout()
    plt.savefig(PROC / "eda_features.png", dpi=120); plt.close()

    # correlation heatmap
    corr = df[AUDIO].corr()
    plt.figure(figsize=(7, 6))
    plt.imshow(corr, cmap="coolwarm", vmin=-1, vmax=1)
    plt.xticks(range(len(AUDIO)), AUDIO, rotation=90)
    plt.yticks(range(len(AUDIO)), AUDIO)
    for i in range(len(AUDIO)):
        for j in range(len(AUDIO)):
            plt.text(j, i, f"{corr.iloc[i, j]:.2f}", ha="center", va="center",
                     fontsize=7, color="black")
    plt.title("Audio feature correlations"); plt.colorbar(shrink=.8)
    plt.tight_layout(); plt.savefig(PROC / "eda_corr.png", dpi=120); plt.close()

    print("wrote eda_genres.png, eda_features.png, eda_corr.png")


if __name__ == "__main__":
    main()
