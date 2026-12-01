"""
Phase 6: Offline evaluation + tuning (v2, leak-free protocol).

Why v2: the first version simulated users from our own K-Means clusters (built on
the very features the recommender uses -> circular) and asked the model to hit 30
random held-out tracks out of thousands (-> near-zero scores for every method).
The old script is kept as evaluate_legacy.py for comparison.

Protocol: simulated "genre fans"
--------------------------------
Ground truth is the dataset's human-assigned genre label.
  1. Pick a genre g that has >= 8 "pure" artists (>= 5 tracks, >= 80% in g).
  2. The user picks 3-5 of those artists (as in the quiz).
  3. Relevant = any track of genre g by an artist the user did NOT pick
     (picked artists are excluded from recommendations, exactly like the app).

Leak control
------------
The deployed hybrid's TF-IDF contains genre tokens, so it can read the answer
straight off the label (it scores ~100%). The HEADLINE test is therefore
GENRE-BLIND: every model only sees audio features + artist-name tokens, and MMR
diversity is measured in audio space. The full deployed system is reported
separately as a "metadata sanity check", not as the headline.

Users are split into a TUNE set (choose alpha / lambda) and a disjoint TEST set
(report). Precision and NDCG come with 95% bootstrap confidence intervals.

Metrics (K = 15)
  Precision@K   share of the playlist in the user's genre (other artists)
  NDCG@K        same, rank-aware
  HitRate@K     at least one relevant track
  Lift          Precision / Random precision
  ILD           intra-list diversity: mean pairwise cosine distance in AUDIO space
  ArtistSpread  distinct artists per playlist
  Coverage      share of the catalog recommended to anyone
  Novelty       100 - mean popularity (higher = less mainstream)

Outputs (data/processed/):
  eval_results.csv     test-set comparison table
  eval_params.csv      tuned alpha / lambda and set sizes
  tune_alpha.png       NDCG vs alpha (tune set)
  tune_lam.png         precision vs diversity as lambda varies (tune set)
  eval_bars.png        test-set precision with 95% CIs per method

Run:  python src/evaluate.py
"""
from __future__ import annotations
import re
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from recommend import RecSys

PROC = Path("data/processed")
K = 15
POOL = 200
N_TUNE, N_TEST = 150, 400
MIN_TRACKS, MIN_PURITY, MIN_ARTISTS_PER_GENRE = 5, 0.8, 8
ALPHAS = [0.0, 0.1, 0.2, 0.3, 0.5, 0.7, 0.9, 1.0]
LAMS = [0.3, 0.5, 0.7, 0.85, 1.0]
N_BOOT = 1000


def _artist_tokens(artists: str) -> str:
    toks = []
    for p in re.split(r"[;,/&]", str(artists)):
        p = re.sub(r"[^a-z0-9 ]", "", p.strip().lower())
        if p:
            toks.append(p.replace(" ", "_"))
    return " ".join(toks)


# ---- users -------------------------------------------------------------------
def genre_artists(rs: RecSys) -> dict[str, list[str]]:
    g = rs.df.groupby("_primary")["track_genre"].agg(
        n="size", gen=lambda s: s.mode().iloc[0],
        pur=lambda s: (s == s.mode().iloc[0]).mean())
    g = g[(g.n >= MIN_TRACKS) & (g.pur >= MIN_PURITY)]
    out = {gen: sorted(sub.index) for gen, sub in g.groupby("gen")}
    return {k: v for k, v in out.items() if len(v) >= MIN_ARTISTS_PER_GENRE}


def make_users(rs: RecSys, pools: dict[str, list[str]], n: int, seed: int) -> list[dict]:
    rng = np.random.default_rng(seed)
    genres = sorted(pools)
    users = []
    for _ in range(n):
        g = genres[rng.integers(len(genres))]
        picks = list(rng.choice(pools[g], size=int(rng.integers(3, 6)), replace=False))
        mask = rs._exclusion_mask(picks)               # exclude picked artists
        relevant = (rs.df["track_genre"].values == g) & mask
        users.append({"genre": g, "artists": picks, "mask": mask, "relevant": relevant})
    return users


def precompute(rs: RecSys, users: list[dict], tfidf_blind) -> None:
    """Cache each user's similarity vectors once (audio, genre-blind text, full text)."""
    for u in users:
        ta, tt, _, seeds = rs.build_taste(u["artists"], {})
        tb = np.asarray(tfidf_blind[seeds].mean(axis=0))
        u["audio_sim"] = cosine_similarity(ta.reshape(1, -1), rs.X_audio).ravel()
        u["blind_sim"] = cosine_similarity(tb, tfidf_blind).ravel()
        u["full_sim"] = cosine_similarity(tt.reshape(1, -1), rs.tfidf).ravel()


# ---- methods -----------------------------------------------------------------
# name -> (text side, use MMR, MMR feature space)
METHODS = {
    "audio":           (None,   False, None),
    "audio_mmr":       (None,   True,  "audio"),
    "artist_tfidf":    ("blind", False, None),
    "hybrid_blind":    ("blind", False, None),
    "hybrid_blind_mmr": ("blind", True, "audio"),
    "full_system":     ("full",  True,  "full"),
}


def rank(rs: RecSys, u: dict, method: str, alpha: float, lam: float,
         rng: np.random.Generator) -> list[int]:
    allowed = np.flatnonzero(u["mask"])
    if method == "random":
        return rng.choice(allowed, K, replace=False).tolist()
    if method == "popularity":
        pop = rs.df["popularity"].values[allowed]
        return allowed[np.argsort(-pop)[:K]].tolist()
    text, mmr, space = METHODS[method]
    if text is None:
        sims = u["audio_sim"]
    elif method == "artist_tfidf":
        sims = u["blind_sim"]
    else:
        sims = alpha * u["audio_sim"] + (1 - alpha) * u[f"{text}_sim"]
    order = allowed[np.argsort(-sims[allowed], kind="stable")]
    if not mmr:
        return order[:K].tolist()
    feats = rs.X_audio if space == "audio" else None
    return rs._mmr(order[:POOL].tolist(), sims, K, lam, max_per_artist=2, feats=feats)


# ---- metrics -----------------------------------------------------------------
_DISC = 1 / np.log2(np.arange(2, K + 2))


def per_user(rs: RecSys, u: dict, idx: list[int]) -> dict:
    rel = u["relevant"][idx].astype(float)
    dcg = float((rel * _DISC[:len(rel)]).sum())
    idcg = float(_DISC[:min(K, int(u["relevant"].sum()))].sum()) or 1.0
    sim = cosine_similarity(rs.X_audio[idx])
    iu = np.triu_indices(len(idx), k=1)
    return {"prec": rel.mean(), "ndcg": dcg / idcg, "hit": float(rel.any()),
            "ild": float((1 - sim[iu]).mean()),
            "artists": rs.df.loc[idx, "_primary"].nunique(),
            "pop": float(rs.df.loc[idx, "popularity"].mean())}


def boot_ci(x: np.ndarray, rng: np.random.Generator) -> tuple[float, float]:
    means = rng.choice(x, (N_BOOT, len(x)), replace=True).mean(axis=1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def evaluate(rs: RecSys, users: list[dict], method: str, alpha: float = 0.7,
             lam: float = 0.7, ci: bool = False) -> dict:
    rng = np.random.default_rng(0)
    rows, seen = [], set()
    for u in users:
        idx = rank(rs, u, method, alpha, lam, rng)
        seen.update(idx)
        rows.append(per_user(rs, u, idx))
    d = pd.DataFrame(rows)
    out = {"Precision@15": d.prec.mean(), "NDCG@15": d.ndcg.mean(),
           "HitRate@15": d.hit.mean(), "ILD": d.ild.mean(),
           "ArtistSpread": d.artists.mean(),
           "Coverage": len(seen) / len(rs.df), "Novelty": 100 - d["pop"].mean()}
    if ci:
        out["Precision_CI"] = boot_ci(d.prec.values, rng)
        out["NDCG_CI"] = boot_ci(d.ndcg.values, rng)
    return out


# ---- main --------------------------------------------------------------------
def main() -> None:
    rs = RecSys()
    tfidf_blind = TfidfVectorizer(token_pattern=r"[a-z0-9_]+", min_df=2).fit_transform(
        rs.df["artists"].map(_artist_tokens))
    pools = genre_artists(rs)
    tune = make_users(rs, pools, N_TUNE, seed=1)
    test = make_users(rs, pools, N_TEST, seed=2)
    print(f"{len(pools)} genres eligible | tune users {len(tune)} | test users {len(test)}")
    precompute(rs, tune, tfidf_blind); precompute(rs, test, tfidf_blind)

    # 1) tune alpha (genre-blind hybrid, no MMR) on the TUNE set
    a_scores = [evaluate(rs, tune, "hybrid_blind", alpha=a)["NDCG@15"] for a in ALPHAS]
    best_alpha = ALPHAS[int(np.argmax(a_scores))]
    print("alpha sweep:", {a: round(float(s), 3) for a, s in zip(ALPHAS, a_scores)},
          "-> best", best_alpha)

    # 2) tune lambda: the most diverse lambda that keeps >= 95% of the best
    #    precision (diversity is a stated goal, and it is not free)
    lam_res = [evaluate(rs, tune, "hybrid_blind_mmr", alpha=best_alpha, lam=l) for l in LAMS]
    precs = np.array([r["Precision@15"] for r in lam_res])
    ilds = np.array([r["ILD"] for r in lam_res])
    ok = np.flatnonzero(precs >= 0.95 * precs.max())
    best_lam = LAMS[int(ok[np.argmax(ilds[ok])])]
    print("lambda sweep (prec, ild):",
          {l: (round(float(p), 3), round(float(d), 3)) for l, p, d in zip(LAMS, precs, ilds)},
          "-> best", best_lam)

    # 3) report on the held-out TEST set
    methods = [("random", "Random", "headline"),
               ("popularity", "Popularity", "headline"),
               ("audio", "Audio cosine", "headline"),
               ("audio_mmr", "Audio cosine + MMR", "headline"),
               ("artist_tfidf", "Artist TF-IDF only", "headline"),
               ("hybrid_blind", "Hybrid (audio + artist TF-IDF)", "headline"),
               ("hybrid_blind_mmr", "Hybrid + MMR (ours)", "headline"),
               ("full_system", "Deployed system (uses genre tags)", "sanity check")]
    rows = []
    for m, label, part in methods:
        r = evaluate(rs, test, m, alpha=best_alpha if m != "full_system" else 0.7,
                     lam=best_lam if m != "full_system" else 0.7, ci=True)
        r["Method"], r["Part"] = label, part
        rows.append(r)
    rand_p = rows[0]["Precision@15"]
    for r in rows:
        r["Lift"] = r["Precision@15"] / rand_p
        lo, hi = r["Precision_CI"]
        print(f"{r['Method']:<36} P={r['Precision@15']:.3f} [{lo:.3f},{hi:.3f}]  "
              f"lift={r['Lift']:.1f}x  NDCG={r['NDCG@15']:.3f}  HR={r['HitRate@15']:.3f}  "
              f"ILD={r['ILD']:.3f}  artists={r['ArtistSpread']:.1f}  "
              f"cov={r['Coverage']:.3f}  nov={r['Novelty']:.1f}")

    t = pd.DataFrame(rows)
    t["Precision_CI95"] = t.Precision_CI.map(lambda c: f"[{c[0]:.3f}, {c[1]:.3f}]")
    t["NDCG_CI95"] = t.NDCG_CI.map(lambda c: f"[{c[0]:.3f}, {c[1]:.3f}]")
    cols = ["Part", "Method", "Precision@15", "Precision_CI95", "Lift", "NDCG@15",
            "NDCG_CI95", "HitRate@15", "ILD", "ArtistSpread", "Coverage", "Novelty"]
    out = t[cols].copy()
    for c in ["Precision@15", "NDCG@15", "HitRate@15", "ILD", "Coverage"]:
        out[c] = out[c].round(3)
    for c in ["Lift", "ArtistSpread", "Novelty"]:
        out[c] = out[c].round(1)
    out.to_csv(PROC / "eval_results.csv", index=False)
    pd.DataFrame([{"best_alpha": best_alpha, "best_lam": best_lam,
                   "n_tune": len(tune), "n_test": len(test), "n_genres": len(pools)}]
                 ).to_csv(PROC / "eval_params.csv", index=False)

    # ---- plots ---------------------------------------------------------------
    plt.figure(figsize=(5, 3.5))
    plt.plot(ALPHAS, a_scores, "o-", color="darkorange")
    plt.axvline(best_alpha, ls="--", c="gray")
    plt.xlabel("alpha (share of audio vs artist TF-IDF)"); plt.ylabel("NDCG@15 (tune set)")
    plt.title("Hybrid mix: NDCG vs alpha"); plt.grid(alpha=.3); plt.tight_layout()
    plt.savefig(PROC / "tune_alpha.png", dpi=130); plt.close()

    plt.figure(figsize=(5, 3.5))
    plt.plot(ilds, precs, "o-")
    for l, x, y in zip(LAMS, ilds, precs):
        plt.annotate(f"λ={l}", (x, y), textcoords="offset points", xytext=(5, 4), fontsize=8)
    plt.xlabel("Intra-list diversity (audio)"); plt.ylabel("Precision@15 (tune set)")
    plt.title("MMR trade-off: relevance vs diversity"); plt.grid(alpha=.3); plt.tight_layout()
    plt.savefig(PROC / "tune_lam.png", dpi=130); plt.close()

    h = t[t.Part == "headline"]
    plt.figure(figsize=(7, 3.8))
    p = h["Precision@15"].values
    err = np.array([[pi - c[0], c[1] - pi] for pi, c in zip(p, h.Precision_CI)]).T
    colors = ["#e05a8a" if "ours" in m else "#bbb" for m in h.Method]
    plt.barh(h.Method, p, xerr=err, color=colors, capsize=3)
    plt.axvline(rand_p, ls=":", c="k", lw=1)
    plt.gca().invert_yaxis()
    plt.xlabel("Precision@15, held-out users, genre-blind (95% CI)")
    plt.title("Recommender vs baselines"); plt.tight_layout()
    plt.savefig(PROC / "eval_bars.png", dpi=130); plt.close()

    print("\nwrote eval_results.csv, eval_params.csv, tune_alpha.png, tune_lam.png, eval_bars.png")


if __name__ == "__main__":
    main()
