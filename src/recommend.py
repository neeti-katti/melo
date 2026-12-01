"""
Phase 3: Recommendation logic (two modes, vibe text instead of a quiz).

A RecSys object loads the precomputed artifacts once and exposes:
  recommend_artists(artists, mood)          "only my artists": songs BY the picked
                                            artist(s), ranked by fit to the vibe
  recommend_fresh(artists, mood, freshness) "fresh finds": songs by OTHER artists
                                            that match the taste + vibe, pushed
                                            `freshness` (0-1) out of the comfort zone

Signals (each z-scored over the candidate set, then mixed with mode weights):
  vibe  - closeness to the vibe's audio targets (from mood.py), only on the
          features the vibe actually talks about
  sound - closeness to the picked artists' average sound, pulled toward the vibe
  scene - each artist has a genre profile (share of their tracks per genre).
          The user profile is the mean of the picked artists' profiles; a track
          scores by how similar its artist's profile is. This separates e.g.
          US pop/country from Indian or Latin pop even though all say "pop".
          freshness slides from "same scene" to "neighbouring scenes"
          (genres that co-occur with yours across artists, excluding your own).
  pop   - similar level of mainstream-ness as the picked artists (fresh mode
          leans slightly less mainstream as freshness rises)
  + a small bonus for artists who have collaborated with the picks.
Then MMR re-ranks for variety (lower lambda = more variety).

Live learning from hearts (Rocchio relevance feedback). Both modes accept
feedback = {"liked": [track_id], "disliked": [track_id]}:
  - the "sound" target moves toward the hearted songs' average and away from the
    skipped ones:  t' = t + 0.7 (mean_liked - t) - 0.3 (mean_skipped - t)
  - a new "fb" signal rewards closeness to the hearted songs (and distance from
    the skipped ones), weight W_FEEDBACK
  - fresh mode also pulls the scene toward the hearted artists' genres
  - skipped songs are never picked again
The change in target is reported back in plain words ("more acoustic, slower").

The legacy hybrid (build_taste + _scores) is kept for the offline evaluation.
"""
from __future__ import annotations
from collections import defaultdict
from pathlib import Path
import json
import math
import re
import numpy as np
import pandas as pd
from scipy import sparse
# note: scikit-learn / joblib are NOT needed to run the app (keeps memory small
# enough for a 512 MB server); only the offline build + evaluation scripts use them

PROC = Path("data/processed")
# the only song-table columns the app reads (the parquet has 26)
RUNTIME_COLS = ["track_id", "artists", "track_name", "popularity", "year",
                "track_genre", "cluster", "x", "y"]
TOP_TRACKS_PER_ARTIST = 20  # seed tracks sampled per picked artist
VIBE_PULL = 0.6             # how hard the vibe pulls the "sound" target

# mode weights over the z-scored signals
W_ARTISTS = {"vibe": 0.60, "sound": 0.15, "pop": 0.25}
W_ARTISTS_NO_VIBE = {"sound": 0.40, "pop": 0.60}
W_FRESH = {"vibe": 0.25, "sound": 0.30, "scene": 0.35, "pop": 0.10}
COLLAB_BONUS = 0.3
W_FEEDBACK = 0.45                 # weight of "sounds like what you hearted"
ROCCHIO_LIKE, ROCCHIO_SKIP = 0.7, 0.3
SCENE_PULL = 0.6                  # how far hearted artists pull the scene (fresh mode)
# plain words for what the feedback changed: feature -> (went down, went up)
LEARN_WORDS = {
    "energy": ("calmer", "more energetic"), "valence": ("moodier", "happier"),
    "acousticness": ("more electronic", "more acoustic"), "danceability": ("less dancey", "more danceable"),
    "instrumentalness": ("more vocals", "more instrumental"), "speechiness": ("less rap", "more rap"),
    "tempo": ("slower", "faster"), "loudness": ("softer", "louder"), "liveness": ("more studio", "more live"),
}
OTHER_REGION_PENALTY = 0.1
FRESH_SHARE = 0.6           # at freshness 1, ~60% of the playlist is from new lanes  # fresh mode rarely jumps into a language you didn't pick

# language / region families: audio features can't hear language, so "fresh"
# neighbours stay in the user's own regions plus global genres
REGIONS = {
    "indian": ["indian", "pop-film"], "korean": ["k-pop"],
    "japanese": ["j-pop", "j-rock", "j-idol", "j-dance", "anime"],
    "chinese": ["cantopop", "mandopop"], "malay": ["malay"], "turkish": ["turkish"],
    "iranian": ["iranian"], "french": ["french"], "german": ["german"], "swedish": ["swedish"],
    "latin": ["latin", "latino", "reggaeton", "spanish", "salsa", "tango"],
    "brazil": ["brazil", "mpb", "pagode", "sertanejo", "forro", "samba"],
}
POOL = 300

# plain-words labels for explanations: feature -> (low word, high word)
FEAT_WORDS = {
    "energy": ("low energy", "high energy"), "valence": ("moody", "upbeat"),
    "acousticness": ("electronic", "acoustic"), "danceability": ("laid-back", "danceable"),
    "instrumentalness": ("vocal", "instrumental"), "speechiness": ("sung", "rap-heavy"),
    "tempo": ("slow", "fast"), "loudness": ("quiet", "loud"), "liveness": ("studio", "live"),
}


def _primary_artist(artists: str) -> str:
    return re.split(r"[;,/&]", str(artists))[0].strip()


def _norm_title(name: str) -> str:
    """Collapse near-duplicate titles: drop (From ...), '- Male', 'feat ...', etc."""
    t = str(name).lower()
    t = re.sub(r"\(.*?\)|\[.*?\]", "", t)
    t = re.sub(r"\s-\s.*$", "", t)
    t = re.sub(r"feat.*$", "", t)
    return re.sub(r"[^a-z0-9]", "", t)


def _row_normalize(M: sparse.csr_matrix, norm: str) -> sparse.csr_matrix:
    """Scale each row of a sparse matrix to unit l1 / l2 norm (sklearn-free)."""
    M = sparse.csr_matrix(M, dtype=np.float32, copy=True)
    vals = np.abs(M.data) if norm == "l1" else M.data * M.data
    n = np.add.reduceat(vals, M.indptr[:-1]) if M.nnz else np.zeros(M.shape[0], np.float32)
    n[np.diff(M.indptr) == 0] = 0
    n = np.sqrt(n) if norm == "l2" else n
    n[n == 0] = 1
    M.data /= np.repeat(n, np.diff(M.indptr)).astype(np.float32)
    return M


class RowLookup:
    """track_id -> row number. A sorted fixed-width byte array searched with binary
    search: same answers as a dict, a fraction of the memory for 458k ids."""

    def __init__(self, ids):
        a = np.asarray(ids, dtype=object).astype("S")
        self.order = np.argsort(a, kind="stable").astype(np.int32)
        self.keys = a[self.order]
        self._w = self.keys.dtype.itemsize

    def get(self, tid, default=None):
        if not isinstance(tid, str):
            return default
        try:
            k = tid.encode("ascii")
        except UnicodeEncodeError:
            return default
        if not k or len(k) > self._w:
            return default
        i = int(np.searchsorted(self.keys, k))
        if i < len(self.keys) and self.keys[i] == k:
            return int(self.order[i])
        return default

    def __contains__(self, tid) -> bool:
        return self.get(tid) is not None

    def __getitem__(self, tid) -> int:
        r = self.get(tid)
        if r is None:
            raise KeyError(tid)
        return r


def _z(x: np.ndarray) -> np.ndarray:
    s = x.std()
    return (x - x.mean()) / s if s > 1e-9 else np.zeros_like(x)


class RecSys:
    def __init__(self, proc: Path = PROC):
        self.df = pd.read_parquet(proc / "tracks_final.parquet", columns=RUNTIME_COLS)
        self.df["cluster"] = self.df["cluster"].astype(np.int16)
        self.df["x"] = self.df["x"].astype(np.float32)
        self.df["y"] = self.df["y"].astype(np.float32)
        self.X_audio = np.load(proc / "X_audio.npy")
        self.genre_idx = np.load(proc / "genre_idx.npy")
        self.tfidf = sparse.load_npz(proc / "tfidf.npz")
        meta = self._load_meta(proc)
        self.AUDIO = meta["AUDIO"]
        self.genre_cols = meta["genre_cols"]
        self.genre_weight = meta["genre_weight"]
        self.cluster_names = meta["cluster_names"]
        self.feat_idx = {f: i for i, f in enumerate(self.AUDIO)}
        self._G = len(self.genre_cols)
        self.df["_primary"] = self.df["artists"].map(_primary_artist)
        self.df["_norm_title"] = self.df["track_name"].map(_norm_title)
        self.pop = self.df["popularity"].to_numpy(np.float32)
        self.rows = RowLookup(self.df["track_id"].to_numpy())   # track_id -> row

        # artist -> row indices, for fast seed lookup
        self._by_artist: dict[str, np.ndarray] = self.df.groupby("_primary").indices
        self._by_artist_lc = {a.lower(): a for a in self._by_artist}
        # lower-case credited artist (incl. features) -> rows, for exclusion.
        # Most songs have one artist (= the primary); only split the multi-artist ones.
        credit: dict[str, list] = defaultdict(list)
        for name, rows in self._by_artist.items():
            credit[name.strip().lower()].append(rows)
        artists = self.df["artists"].to_numpy(dtype=object)
        multi = np.flatnonzero(self.df["artists"].str.contains(r"[;,/&]", regex=True).to_numpy())
        for i in multi:
            for part in re.split(r"\s*[;,/&]\s*", str(artists[i]).lower())[1:]:
                part = part.strip()
                if part:
                    credit[part].append(np.array([i]))
        self._credit_rows: dict[str, np.ndarray] = {
            a: np.unique(np.concatenate(v)) for a, v in credit.items()}
        del credit, artists
        self._build_scene()

    @staticmethod
    def _load_meta(proc: Path) -> dict:
        """Small settings (feature order, genre list, cluster names). Uses meta.json;
        falls back to (and writes) it from models.joblib, which needs scikit-learn."""
        f = proc / "meta.json"
        if not f.exists():
            import joblib
            m = joblib.load(proc / "models.joblib")
            f.write_text(json.dumps({
                "AUDIO": m["AUDIO"], "genre_cols": list(m["genre_cols"]),
                "genre_weight": float(m["genre_weight"]),
                "cluster_names": {str(k): v for k, v in m["cluster_names"].items()},
            }, indent=1), encoding="utf-8")
        meta = json.loads(f.read_text(encoding="utf-8"))
        meta["cluster_names"] = {int(k): v for k, v in meta["cluster_names"].items()}
        return meta

    # ---- scene: artist genre profiles ---------------------------------------
    def _build_scene(self) -> None:
        names = list(self._by_artist)
        aid_of = {a: i for i, a in enumerate(names)}
        self.artist_names, self._aid_map = names, aid_of
        self.track_artist = self.df["_primary"].map(aid_of).to_numpy(np.int32)
        counts = sparse.csr_matrix(
            (np.ones(len(self.df), dtype=np.float32), (self.track_artist, self.genre_idx)),
            shape=(len(names), self._G))
        self.P = _row_normalize(counts, "l2")                # artist x genre, cosine-ready
        # genre neighbours = 50% "artists who play both" + 50% "sounds alike"
        share = _row_normalize(counts, "l1")
        S = (share.T @ share).toarray()                      # genre co-occurrence
        np.fill_diagonal(S, 0.0)
        S /= np.maximum(S.sum(axis=1, keepdims=True), 1e-9)
        C = np.vstack([self.X_audio[self.genre_idx == g].mean(axis=0) for g in range(self._G)])
        D = np.sqrt(((C[:, None, :] - C[None, :, :]) ** 2).sum(-1))
        K = np.exp(-D / 0.05)
        np.fill_diagonal(K, 0.0)
        K /= np.maximum(K.sum(axis=1, keepdims=True), 1e-9)
        self.genre_adj = 0.5 * S + 0.5 * K
        self.genre_region = np.array(["global"] * self._G, dtype=object)
        for reg, gs in REGIONS.items():
            for g in gs:
                if g in self.genre_cols:
                    self.genre_region[self.genre_cols.index(g)] = reg

    def _profile(self, aids: list[int]) -> np.ndarray:
        u = np.asarray(self.P[aids].mean(axis=0)).ravel()
        return u / max(np.linalg.norm(u), 1e-9)

    # ---- the [audio | genre one-hot] matrix, built on demand ----------------
    def x_rows(self, rows) -> np.ndarray:
        rows = np.asarray(rows, dtype=int)
        d = self.X_audio.shape[1]
        out = np.zeros((len(rows), d + self._G), dtype=np.float32)
        out[:, :d] = self.X_audio[rows]
        out[np.arange(len(rows)), d + self.genre_idx[rows]] = self.genre_weight
        return out

    # ---- artist lookup ------------------------------------------------------
    def rows_featuring(self, artist: str) -> np.ndarray:
        """Every track that credits this artist (primary or featured)."""
        return self._credit_rows.get(artist.strip().lower(), np.array([], dtype=int))

    def resolve_artist(self, name: str) -> str | None:
        """Exact (case-insensitive) primary-artist name, or None."""
        if name in self._by_artist:
            return name
        return self._by_artist_lc.get(name.strip().lower())

    def _resolve_all(self, artists: list[str]) -> list[str]:
        out, missing = [], []
        for a in artists:
            r = self.resolve_artist(a)
            if r is None and len(self.rows_featuring(a)):
                r = a.strip()
            (out if r else missing).append(r or a)
        if not out:
            raise ValueError(f"none of these artists are in the catalog: {', '.join(missing)}")
        return list(dict.fromkeys(out))

    def _artist_rows(self, name: str) -> np.ndarray:
        return self._by_artist.get(name, self.rows_featuring(name))

    def _exclusion_mask(self, artists: list[str]) -> np.ndarray:
        mask = np.ones(len(self.df), dtype=bool)
        for a in artists:
            mask[self.rows_featuring(a)] = False
        return mask

    @staticmethod
    def _top_candidates(sims: np.ndarray, mask: np.ndarray, pool: int) -> list[int]:
        allowed = np.flatnonzero(mask)
        k = min(pool, len(allowed))
        if k == 0:
            return []
        part = allowed[np.argpartition(-sims[allowed], k - 1)[:k]]
        return part[np.argsort(-sims[part], kind="stable")].tolist()

    # ---- seeds + legacy hybrid (used by the offline evaluation) --------------
    def _seed_indices(self, artists: list[str]) -> np.ndarray:
        idx: list[int] = []
        for a in artists:
            name = self.resolve_artist(a)
            rows = self._by_artist[name] if name else self.rows_featuring(a)
            if len(rows):
                top = rows[np.argsort(-self.pop[rows], kind="stable")[:TOP_TRACKS_PER_ARTIST]]
                idx.extend(top.tolist())
        return np.array(sorted(set(idx)), dtype=int)

    def build_taste(self, artists: list[str], sliders: dict[str, float] | None = None):
        seeds = self._seed_indices(artists)
        if len(seeds) == 0:
            raise ValueError("none of the picked artists were found in the catalog")
        taste_audio = self.X_audio[seeds].mean(axis=0).astype(float)
        taste_X = self.x_rows(seeds).mean(axis=0).astype(float)
        taste_tfidf = np.asarray(self.tfidf[seeds].mean(axis=0)).ravel()
        return taste_audio, taste_tfidf, taste_X, seeds

    def _scores(self, taste_audio, taste_tfidf, alpha: float) -> np.ndarray:
        from sklearn.metrics.pairwise import cosine_similarity   # evaluation only
        audio_sim = cosine_similarity(taste_audio.reshape(1, -1), self.X_audio).ravel()
        text_sim = cosine_similarity(taste_tfidf.reshape(1, -1), self.tfidf).ravel()
        return alpha * audio_sim + (1 - alpha) * text_sim

    # ---- MMR with a per-artist cap -----------------------------------------
    def _mmr(self, cand: list[int], sims: np.ndarray, k: int, lam: float,
             max_per_artist: int, feats: np.ndarray | None = None) -> list[int]:
        """Vectorised MMR: keeps a running max-similarity-to-selected per candidate,
        so each step is one matrix-vector product instead of a loop of sklearn calls."""
        selected: list[int] = []
        per_artist: dict[str, int] = {}
        seen_titles: set[str] = set()
        cand = np.asarray(list(cand), dtype=int)
        if len(cand) == 0:
            return selected
        V = (self.x_rows(cand) if feats is None else feats[cand]).astype(np.float64)
        V /= np.linalg.norm(V, axis=1, keepdims=True).clip(min=1e-12)
        rel = sims[cand].astype(np.float64)
        red = np.full(len(cand), -np.inf)      # max cosine to anything selected
        alive = np.ones(len(cand), dtype=bool)
        while len(selected) < k and alive.any():
            score = rel.copy() if not selected else lam * rel - (1 - lam) * red
            score[~alive] = -np.inf
            j = int(np.argmax(score))
            alive[j] = False
            best = int(cand[j])
            a = self.df.at[best, "_primary"]
            title = self.df.at[best, "_norm_title"]
            if per_artist.get(a, 0) >= max_per_artist or title in seen_titles:
                continue
            per_artist[a] = per_artist.get(a, 0) + 1
            seen_titles.add(title)
            selected.append(best)
            red = np.maximum(red, V @ V[j])
        return selected

    # ---- signals --------------------------------------------------------------
    def _vibe_fit(self, rows: np.ndarray, targets: dict[str, float]) -> np.ndarray | None:
        feats = [f for f in targets if f in self.feat_idx]
        if not feats:
            return None
        cols = [self.feat_idx[f] for f in feats]
        tv = np.array([targets[f] for f in feats], dtype=np.float32)
        d = self.X_audio[np.ix_(rows, cols)] - tv
        return -np.sqrt((d * d).mean(axis=1))

    def _sound_target(self, seeds: np.ndarray, targets: dict[str, float]) -> np.ndarray:
        t = self.X_audio[seeds].mean(axis=0).astype(np.float32)
        for f, v in targets.items():
            if f in self.feat_idx:
                i = self.feat_idx[f]
                t[i] = (1 - VIBE_PULL) * t[i] + VIBE_PULL * v
        return t

    def _sound_fit(self, rows: np.ndarray, target: np.ndarray) -> np.ndarray:
        d = self.X_audio[rows] - target
        return -np.sqrt((d * d).mean(axis=1))

    # ---- learning from hearts / skips ------------------------------------------
    def _feedback_rows(self, feedback: dict | None) -> tuple[np.ndarray, np.ndarray]:
        if not feedback:
            return np.array([], dtype=int), np.array([], dtype=int)
        conv = lambda ids: np.array(sorted({r for r in (self.rows.get(t) for t in ids or []) if r is not None}),
                                    dtype=int)
        return conv(feedback.get("liked")), conv(feedback.get("disliked"))

    def _rocchio(self, target: np.ndarray, liked: np.ndarray, skipped: np.ndarray) -> np.ndarray:
        t = target.astype(np.float64).copy()
        if len(liked):
            t += ROCCHIO_LIKE * (self.X_audio[liked].mean(axis=0) - target)
        if len(skipped):
            t -= ROCCHIO_SKIP * (self.X_audio[skipped].mean(axis=0) - target)
        return np.clip(t, 0.0, 1.0).astype(np.float32)

    def _fb_signal(self, rows: np.ndarray, liked: np.ndarray, skipped: np.ndarray) -> np.ndarray:
        sig = np.zeros(len(rows))
        if len(liked):
            sig += self._sound_fit(rows, self.X_audio[liked].mean(axis=0))
        if len(skipped):
            sig -= 0.5 * self._sound_fit(rows, self.X_audio[skipped].mean(axis=0))
        return sig

    def learned_words(self, before: np.ndarray, after: np.ndarray, n: int = 3) -> list[str]:
        d = after.astype(np.float64) - before
        order = np.argsort(-np.abs(d))
        out = []
        for j in order[:n]:
            if abs(d[j]) < 0.03:
                break
            lo, hi = LEARN_WORDS.get(self.AUDIO[j], (f"less {self.AUDIO[j]}", f"more {self.AUDIO[j]}"))
            out.append(hi if d[j] > 0 else lo)
        return out

    def _collaborators(self, artists: list[str]) -> set[int]:
        picked = {a.lower() for a in artists}
        out: set[int] = set()
        for a in artists:
            for credit in self.df["artists"].values[self.rows_featuring(a)]:
                for c in re.split(r"\s*[;,/&]\s*", str(credit)):
                    c = c.strip()
                    if c and c.lower() not in picked and c in self._by_artist:
                        out.add(self._aid(c))
        return out

    def _aid(self, name: str) -> int:
        return self._aid_map[name]

    def _describe(self, i: int, feats: list[str]) -> str:
        words = []
        for f in feats:
            lo, hi = FEAT_WORDS.get(f, (f"low {f}", f"high {f}"))
            v = float(self.X_audio[i, self.feat_idx[f]])
            if v >= 0.6:
                words.append(hi)
            elif v <= 0.4:
                words.append(lo)
        return " · ".join(words[:3])

    # ---- public: mode 1, only my artists --------------------------------------
    def recommend_artists(self, artists: list[str], mood: dict | None = None,
                          k: int = 15, feedback: dict | None = None) -> dict:
        names = self._resolve_all(artists)
        targets = (mood or {}).get("targets") or {}
        rows = np.unique(np.concatenate([self._artist_rows(a) for a in names]))
        seeds = self._seed_indices(names)
        liked, skipped = self._feedback_rows(feedback)

        base = self._sound_target(seeds, targets)
        tuned = self._rocchio(base, liked, skipped)
        sig = {"sound": self._sound_fit(rows, tuned),
               "pop": self.pop[rows].astype(np.float64)}
        vf = self._vibe_fit(rows, targets)
        if vf is not None:
            sig["vibe"] = vf
        w = dict(W_ARTISTS if vf is not None else W_ARTISTS_NO_VIBE)
        if len(liked) or len(skipped):
            sig["fb"], w["fb"] = self._fb_signal(rows, liked, skipped), W_FEEDBACK
        score = np.zeros(len(self.df))
        score[rows] = sum(w[s] * _z(sig[s]) for s in w)
        rows = rows[~np.isin(rows, skipped)]          # skipped songs never come back

        cand = rows[np.argsort(-score[rows], kind="stable")][:POOL].tolist()
        cap = k if len(names) == 1 else max(2, math.ceil(1.5 * k / len(names)))
        chosen = self._mmr(cand, score, k, lam=0.85, max_per_artist=cap, feats=self.X_audio)

        vibe_feats = sorted(targets, key=lambda f: -abs(targets[f] - 0.5))
        why = {}
        for i in chosen:
            d = self._describe(i, vibe_feats) if vibe_feats else ""
            why[i] = f"fits your vibe: {d}" if d else (
                "one of their most-played" if self.pop[i] >= np.percentile(self.pop[rows], 75)
                else "a deeper cut from their catalogue")
        out = self._package(chosen, score, why)
        out.update({"mode": "artists", "available": int(len(rows)),
                    "short": len(chosen) < k, "learned": self.learned_words(base, tuned)})
        return out

    # ---- public: mode 2, fresh finds ------------------------------------------
    def recommend_fresh(self, artists: list[str], mood: dict | None = None,
                        freshness: float = 0.5, k: int = 15, feedback: dict | None = None) -> dict:
        names = self._resolve_all(artists)
        f = float(np.clip(freshness, 0.0, 1.0))
        targets = (mood or {}).get("targets") or {}
        seeds = self._seed_indices(names)
        liked, skipped = self._feedback_rows(feedback)
        mask = self._exclusion_mask(names)
        mask[skipped] = False                          # skipped songs never come back
        rows = np.flatnonzero(mask)

        # scene: same-scene vs neighbouring-scene similarity of each artist
        u = self._profile([self._aid(a) for a in names if a in self._by_artist] or
                          [int(self.track_artist[s]) for s in seeds[:1]])
        if len(liked):                                 # hearted artists pull the scene
            u = u + SCENE_PULL * self._profile(list(self.track_artist[liked]))
            u /= max(np.linalg.norm(u), 1e-9)
        u_adj = u @ self.genre_adj
        mine = set(self.genre_region[u > 0.05]) | {"global"}
        u_adj = u_adj * np.where(np.isin(self.genre_region, list(mine)), 1.0, OTHER_REGION_PENALTY)
        u_adj /= max(np.linalg.norm(u_adj), 1e-9)
        # freshness = a gradual mix: your scene -> your scene + its neighbours
        mix = (1 - 0.7 * f) * u + 0.7 * f * u_adj
        mix /= max(np.linalg.norm(mix), 1e-9)
        scene_artist = np.asarray(self.P @ mix).ravel()

        seed_pop = float(self.pop[seeds].mean())
        pop_target = seed_pop - 15.0 * f
        base = self._sound_target(seeds, targets)
        tuned = self._rocchio(base, liked, skipped)
        sig = {
            "sound": self._sound_fit(rows, tuned),
            "scene": scene_artist[self.track_artist[rows]],
            "pop": -np.abs(self.pop[rows] - pop_target),
        }
        vf = self._vibe_fit(rows, targets)
        w = dict(W_FRESH)
        if len(liked) or len(skipped):
            sig["fb"], w["fb"] = self._fb_signal(rows, liked, skipped), W_FEEDBACK
        if vf is not None:
            sig["vibe"] = vf
        else:
            w.pop("vibe")
        score = np.full(len(self.df), -np.inf)
        score[rows] = sum(w[s] * _z(sig[s]) for s in w)
        collab = self._collaborators(names)
        if collab:
            hit = np.isin(self.track_artist[rows], list(collab))
            score[rows[hit]] += COLLAB_BONUS * (1 - f)

        # two lanes: "your lane" = your main genres, "fresh lane" = everything else.
        # freshness sets the fresh lane's share of the playlist (0 -> 0%, 1 -> ~60%)
        order = np.argsort(-u)[:3]
        top_genres = set(order[u[order] > 0.15].tolist()) or {int(order[0])}
        in_lane = np.isin(self.genre_idx, list(top_genres))
        k_fresh = int(round(k * FRESH_SHARE * f))
        lam = 0.85 - 0.35 * f
        cap = 1 if f >= 0.5 else 2
        lane = self._mmr(self._top_candidates(score, mask & in_lane, POOL), score,
                         k - k_fresh, lam=lam, max_per_artist=cap, feats=self.X_audio)
        not_lane_artist = ~np.isin(self.track_artist, self.track_artist[lane])
        fresh = self._mmr(self._top_candidates(score, mask & ~in_lane & not_lane_artist, POOL),
                          score, k - len(lane), lam=lam, max_per_artist=cap, feats=self.X_audio)
        if len(lane) + len(fresh) < k:          # thin fresh lane -> top up from yours
            taken = np.isin(self.track_artist, self.track_artist[lane + fresh])
            lane += self._mmr(self._top_candidates(score, mask & in_lane & ~taken, POOL), score,
                              k - len(lane) - len(fresh), lam=lam, max_per_artist=cap,
                              feats=self.X_audio)
        # spread the fresh picks evenly through the playlist
        chosen, step = list(lane), (len(lane) + len(fresh)) / max(len(fresh), 1)
        for n, i in enumerate(fresh):
            chosen.insert(min(int(round((n + 0.5) * step)), len(chosen)), i)

        # explanations: nearest picked artist by sound + same / new scene
        seed_means = {a: self.X_audio[self._artist_rows(a)].mean(axis=0) for a in names}
        why = {}
        for i in chosen:
            near_a = min(seed_means, key=lambda a: float(((self.X_audio[i] - seed_means[a]) ** 2).sum()))
            g = self.genre_cols[int(self.genre_idx[i])]
            lane_txt = f"in your lane ({g})" if int(self.genre_idx[i]) in top_genres else f"fresh lane: {g}"
            tag = " · collab circle" if collab and int(self.track_artist[i]) in collab else ""
            why[i] = f"sounds like {near_a} · {lane_txt}{tag}"
        out = self._package(chosen, score, why)
        out.update({"mode": "fresh", "freshness": f,
                    "lanes": {"yours": len(lane), "fresh": len(fresh)},
                    "your_genres": [self.genre_cols[g] for g in sorted(top_genres)],
                    "learned": self.learned_words(base, tuned)})
        return out

    # ---- shared response shape --------------------------------------------------
    def _package(self, chosen: list[int], score: np.ndarray, why: dict[int, str]) -> dict:
        if not chosen:
            raise ValueError("no songs matched; try another artist or vibe")
        playlist = []
        for i in chosen:
            r = self.df.loc[i]
            playlist.append({
                "track_id": r["track_id"], "track": r["track_name"], "artist": r["artists"],
                "genre": r["track_genre"], "cluster": int(r["cluster"]),
                "year": None if pd.isna(r["year"]) else int(r["year"]),
                "score": round(float(score[i]), 4), "why": why.get(i, ""),
                "x": float(r["x"]), "y": float(r["y"]),
                "spotify_url": "https://open.spotify.com/search/"
                               + f"{r['track_name']} {_primary_artist(r['artists'])}".replace(" ", "%20"),
            })
        idx = np.array(chosen, dtype=int)
        mean_feat = lambda f: float(self.X_audio[idx, self.feat_idx[f]].mean())
        dom = int(self.df.loc[idx, "cluster"].mode().iloc[0])
        return {
            "playlist": playlist,
            "meters": {"hype": round(mean_feat("energy"), 3), "joy": round(mean_feat("valence"), 3),
                       "calm": round(mean_feat("acousticness"), 3)},
            "mainstream": round(float(self.pop[idx].mean()) / 100, 3),
            "archetype": self.cluster_names.get(dom, f"Cluster {dom}"),
            "cluster": dom,
            "orbit_xy": {"x": float(self.df.loc[idx, "x"].mean()),
                         "y": float(self.df.loc[idx, "y"].mean())},
        }


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    rs = RecSys()
    for mode, arts in [("artists", ["Mitski"]), ("fresh", ["Taylor Swift", "Mitski"])]:
        res = (rs.recommend_artists(arts) if mode == "artists"
               else rs.recommend_fresh(arts, freshness=0.5))
        print(f"\n== {mode} {arts} -> {res['archetype']}")
        for t in res["playlist"]:
            print(f"  {t['track'][:32]:<32} {t['artist'][:22]:<22} {t['genre']:<14} {t['why']}")
