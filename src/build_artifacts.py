"""
Phase 2: Feature engineering + precomputed artifacts (scaled for ~460k tracks).

From data/processed/tracks_clean.parquet this builds and saves to data/processed/:
  - X_audio.npy          scaled audio features (dense cosine side of the hybrid)
  - genre_idx.npy        per-track genre code (int16). The full matrix
                         X = [audio | GENRE_WEIGHT * one_hot(genre)] is never stored;
                         RecSys.x_rows() rebuilds rows on demand (saves ~250 MB RAM)
  - tfidf.npz            TF-IDF over genre + artist tokens (text side of the hybrid)
  - tracks_final.parquet cleaned tracks + cluster id + 2D (x, y) map coords
  - models.joblib        scaler, pca, kmeans, tfidf vectorizer, cluster names, column order
  - models_umap.joblib   the fitted UMAP model (only needed to rebuild the map; not deployed)

Memory-aware: K-Means and UMAP are FIT on a random sample, then every track is
assigned / projected in chunks. Takes several minutes; never run per request.
"""
from pathlib import Path
import re
import time
import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import MinMaxScaler
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
import umap

PROC = Path("data/processed")
AUDIO = ["danceability", "energy", "loudness", "speechiness", "acousticness",
         "instrumentalness", "liveness", "valence", "tempo"]
GENRE_WEIGHT = 0.5
N_CLUSTERS = 10
RANDOM_STATE = 42
FIT_SAMPLE_KMEANS = 120_000
FIT_SAMPLE_UMAP = 60_000
CHUNK = 50_000


def _artist_tokens(artists: str) -> str:
    """'Tove Lo;Alesso' -> 'tove_lo alesso' so each artist is one TF-IDF token."""
    toks = []
    for p in re.split(r"[;,/&]", str(artists)):
        p = re.sub(r"[^a-z0-9 ]", "", p.strip().lower())
        if p:
            toks.append(p.replace(" ", "_"))
    return " ".join(toks)


def x_rows(X_audio: np.ndarray, genre_idx: np.ndarray, n_genres: int,
           rows: np.ndarray) -> np.ndarray:
    """[audio | GENRE_WEIGHT * one-hot(genre)] for the given row indices."""
    out = np.zeros((len(rows), X_audio.shape[1] + n_genres), dtype=np.float32)
    out[:, :X_audio.shape[1]] = X_audio[rows]
    out[np.arange(len(rows)), X_audio.shape[1] + genre_idx[rows]] = GENRE_WEIGHT
    return out


def name_clusters(df: pd.DataFrame) -> dict[int, str]:
    """Auto-label each cluster from its dominant genre + sonic profile."""
    mood = lambda v: "Upbeat" if v >= 0.55 else ("Melancholic" if v <= 0.4 else "Mellow")
    drive = lambda e: "High-Energy" if e >= 0.65 else ("Laid-Back" if e <= 0.4 else "Steady")
    names: dict[int, str] = {}
    for c, g in df.groupby("cluster"):
        top_genre = g["track_genre"].mode().iloc[0].replace("-", " ").title()
        e, v, a = g["energy"].mean(), g["valence"].mean(), g["acousticness"].mean()
        texture = "Acoustic " if a >= 0.5 else ""
        names[int(c)] = f"{drive(e)} {mood(v)} {texture}{top_genre}".replace("  ", " ").strip()
    return names


def main() -> None:
    t0 = time.time()
    rng = np.random.default_rng(RANDOM_STATE)
    df = pd.read_parquet(PROC / "tracks_clean.parquet")
    n = len(df)
    print(f"tracks: {n:,}")

    # --- dense audio side ----------------------------------------------------
    scaler = MinMaxScaler()
    X_audio = scaler.fit_transform(df[AUDIO].astype(float)).astype(np.float32)

    # --- genre codes (one-hot built on demand) -------------------------------
    genre_cols = sorted(df["track_genre"].unique())
    gmap = {g: i for i, g in enumerate(genre_cols)}
    genre_idx = df["track_genre"].map(gmap).to_numpy(np.int16)
    G = len(genre_cols)

    # --- text side: TF-IDF over genre + artist tokens ------------------------
    corpus = (df["track_genre"].str.replace("-", "_", regex=False) + " "
              + df["artists"].map(_artist_tokens))
    tfidf = TfidfVectorizer(token_pattern=r"[a-z0-9_]+", min_df=2, dtype=np.float32)
    X_tfidf = tfidf.fit_transform(corpus)
    print(f"tfidf {X_tfidf.shape}  ({time.time() - t0:.0f}s)")

    # --- clusters: fit on a sample, assign everyone in chunks ----------------
    fit_rows = rng.choice(n, min(FIT_SAMPLE_KMEANS, n), replace=False)
    kmeans = KMeans(n_clusters=N_CLUSTERS, n_init=4, random_state=RANDOM_STATE)
    kmeans.fit(x_rows(X_audio, genre_idx, G, fit_rows))
    cluster = np.empty(n, dtype=np.int16)
    for s in range(0, n, CHUNK):
        r = np.arange(s, min(s + CHUNK, n))
        cluster[r] = kmeans.predict(x_rows(X_audio, genre_idx, G, r))
    df["cluster"] = cluster
    print(f"kmeans done ({time.time() - t0:.0f}s)")

    # --- 2D map: PCA -> UMAP, fit on a sample, project everyone in chunks ----
    pca = PCA(n_components=20, random_state=RANDOM_STATE)
    pca.fit(x_rows(X_audio, genre_idx, G, fit_rows))
    umap_rows = fit_rows[:FIT_SAMPLE_UMAP]
    reducer = umap.UMAP(n_components=2, n_neighbors=30, min_dist=0.1,
                        random_state=RANDOM_STATE, low_memory=True)
    reducer.fit(pca.transform(x_rows(X_audio, genre_idx, G, umap_rows)))
    print(f"umap fit on {len(umap_rows):,} ({time.time() - t0:.0f}s); projecting all ...")
    coords = np.empty((n, 2), dtype=np.float32)
    for s in range(0, n, CHUNK):
        r = np.arange(s, min(s + CHUNK, n))
        coords[r] = reducer.transform(pca.transform(x_rows(X_audio, genre_idx, G, r)))
        print(f"  projected {r[-1] + 1:,}/{n:,} ({time.time() - t0:.0f}s)")
    df["x"], df["y"] = coords[:, 0], coords[:, 1]

    cluster_names = name_clusters(df)
    df["cluster_name"] = df["cluster"].map(cluster_names)

    # --- save ----------------------------------------------------------------
    np.save(PROC / "X_audio.npy", X_audio)
    np.save(PROC / "genre_idx.npy", genre_idx)
    from scipy import sparse
    sparse.save_npz(PROC / "tfidf.npz", X_tfidf.tocsr())
    df.to_parquet(PROC / "tracks_final.parquet", index=False)
    # runtime models (small, deployed) and the UMAP model (big, only for rebuilding the map)
    joblib.dump({
        "scaler": scaler, "pca": pca, "kmeans": kmeans,
        "tfidf": tfidf, "AUDIO": AUDIO, "genre_cols": genre_cols,
        "genre_weight": GENRE_WEIGHT, "cluster_names": cluster_names,
    }, PROC / "models.joblib")
    joblib.dump({"reducer": reducer}, PROC / "models_umap.joblib")
    # the app itself only needs these small settings (no scikit-learn at runtime)
    import json
    (PROC / "meta.json").write_text(json.dumps({
        "AUDIO": AUDIO, "genre_cols": list(genre_cols), "genre_weight": GENRE_WEIGHT,
        "cluster_names": {str(k): v for k, v in cluster_names.items()}}, indent=1), encoding="utf-8")
    (PROC / "grid.json").unlink(missing_ok=True)   # artist grid is rebuilt on next app start

    print(f"X_audio {X_audio.shape} | genres {G} | tfidf {X_tfidf.shape}")
    print("cluster names:")
    for c in sorted(cluster_names):
        print(f"  {c:>2}  {cluster_names[c]:<40} ({int((df['cluster'] == c).sum()):,} tracks)")
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
