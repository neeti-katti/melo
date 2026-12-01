"""
Phase 6: Offline evaluation + tuning.

Simulates users with a known "true taste" (a cluster), feeds a few of their
artists in as quiz picks, holds out the rest of their liked songs, and measures
how well each method recovers them. Compares baselines and plots hit rate vs the
lam (MMR) and alpha (hybrid mix) knobs.

Outputs:
  data/processed/eval_results.csv   baseline comparison table
  data/processed/tune_lam.png       hit rate vs lam
  data/processed/tune_alpha.png     hit rate vs alpha

Run:  python src/evaluate.py
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.metrics.pairwise import cosine_similarity

from recommend import RecSys, _primary_artist

PROC = Path("data/processed")
N_USERS = 300
LIKED = 30
N_PICK_ARTISTS = 5
K = 15
RNG = np.random.default_rng(42)


def make_users(rs: RecSys, n: int) -> list[dict]:
    users = []
    clusters = rs.df["cluster"].unique()
    for _ in range(n):
        c = RNG.choice(clusters)
        pool = rs.df.index[rs.df["cluster"] == c].values
        if len(pool) < LIKED + 5:
            continue
        liked = RNG.choice(pool, LIKED, replace=False)
        pick_rows = RNG.choice(liked, N_PICK_ARTISTS, replace=False)
        artists = list({_primary_artist(rs.df.at[i, "artists"]) for i in pick_rows})
        heldout = set(rs.df.loc[[i for i in liked if i not in pick_rows], "track_id"])
        users.append({"artists": artists, "heldout": heldout})
    return users


def recommend_list(rs: RecSys, u: dict, method: str, alpha: float, lam: float) -> list[int]:
    """Return row indices of a method's top-K for one user (no seed exclusion)."""
    if method == "random":
        return RNG.choice(len(rs.df), K, replace=False).tolist()
    if method == "popularity":
        return rs.df["popularity"].nlargest(K).index.tolist()

    taste_audio, taste_tfidf, _, _ = rs.build_taste(u["artists"], {})
    if method == "audio":          # cosine, audio only, no MMR
        sims = rs._scores(taste_audio, taste_tfidf, alpha=1.0)
        return np.argsort(-sims)[:K].tolist()
    if method == "audio_mmr":      # cosine audio only + MMR
        sims = rs._scores(taste_audio, taste_tfidf, alpha=1.0)
        cand = np.argsort(-sims)[:200].tolist()
        return rs._mmr(cand, sims, K, lam, max_per_artist=K)
    if method == "hybrid_mmr":     # full system
        sims = rs._scores(taste_audio, taste_tfidf, alpha=alpha)
        cand = np.argsort(-sims)[:200].tolist()
        return rs._mmr(cand, sims, K, lam, max_per_artist=K)
    raise ValueError(method)


def metrics(rs: RecSys, users: list[dict], method: str,
            alpha: float = 0.7, lam: float = 0.7) -> dict:
    hits, precisions, diversities, genres = [], [], [], []
    recommended_ids: set[str] = set()
    for u in users:
        idx = recommend_list(rs, u, method, alpha, lam)
        ids = rs.df.loc[idx, "track_id"].tolist()
        recommended_ids.update(ids)
        inter = len(set(ids) & u["heldout"])
        hits.append(1 if inter > 0 else 0)
        precisions.append(inter / K)
        sub = rs.X[idx]
        sim = cosine_similarity(sub)
        iu = np.triu_indices(len(idx), k=1)
        diversities.append(float((1 - sim[iu]).mean()))
        genres.append(rs.df.loc[idx, "track_genre"].nunique())
    return {
        "method": method,
        "HitRate@15": round(float(np.mean(hits)), 3),
        "Precision@15": round(float(np.mean(precisions)), 3),
        "IntraListDiversity": round(float(np.mean(diversities)), 3),
        "Coverage": round(len(recommended_ids) / len(rs.df), 3),
        "GenreSpread": round(float(np.mean(genres)), 2),
    }


def main() -> None:
    rs = RecSys()
    users = make_users(rs, N_USERS)
    print(f"simulated {len(users)} users\n")

    rows = []
    for m, label in [("random", "Random"), ("popularity", "Popularity-only"),
                     ("audio", "Cosine (audio) only"), ("audio_mmr", "Cosine + MMR"),
                     ("hybrid_mmr", "Hybrid (audio+TF-IDF) + MMR")]:
        r = metrics(rs, users, m)
        r["label"] = label
        rows.append(r)
        print(f"{label:<30} HR={r['HitRate@15']:.3f}  P={r['Precision@15']:.3f}  "
              f"div={r['IntraListDiversity']:.3f}  cov={r['Coverage']:.3f}  "
              f"genres={r['GenreSpread']:.2f}")
    table = pd.DataFrame(rows)[["label", "HitRate@15", "Precision@15",
                                "IntraListDiversity", "Coverage", "GenreSpread"]]
    table.to_csv(PROC / "eval_results.csv", index=False)

    # --- tuning: hit rate vs lam ---
    lams = [0.3, 0.5, 0.7, 0.9, 1.0]
    hr_lam = [metrics(rs, users, "hybrid_mmr", lam=l)["HitRate@15"] for l in lams]
    plt.figure(figsize=(5, 3.5))
    plt.plot(lams, hr_lam, "o-")
    plt.xlabel("lambda (MMR: relevance vs diversity)"); plt.ylabel("Hit Rate@15")
    plt.title("Hit Rate vs lambda"); plt.grid(alpha=0.3); plt.tight_layout()
    plt.savefig(PROC / "tune_lam.png", dpi=120); plt.close()

    # --- tuning: hit rate vs alpha ---
    alphas = [0.3, 0.5, 0.7, 0.9, 1.0]
    hr_a = [metrics(rs, users, "hybrid_mmr", alpha=a)["HitRate@15"] for a in alphas]
    plt.figure(figsize=(5, 3.5))
    plt.plot(alphas, hr_a, "o-", color="darkorange")
    plt.xlabel("alpha (audio vs TF-IDF mix)"); plt.ylabel("Hit Rate@15")
    plt.title("Hit Rate vs alpha"); plt.grid(alpha=0.3); plt.tight_layout()
    plt.savefig(PROC / "tune_alpha.png", dpi=120); plt.close()

    print(f"\nwrote {PROC/'eval_results.csv'}, tune_lam.png, tune_alpha.png")


if __name__ == "__main__":
    main()
