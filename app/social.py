"""
Taste profiles and taste comparison between two people.

A person's taste is built from the songs they've collected:
  - every song in their (visible) mixes, weight 1
  - every song they hearted, weight 2 (an explicit "I love this")
From those rows we derive
  sound   mean audio features -> the radar chart
  scene   mean artist-genre profile (same scene vectors the recommender uses)
  artists who they pick as seeds and who shows up in their songs
  spot    their position on the taste map (mean UMAP x, y)

Match score (0-100), each part shown to the user:
  scene   50%  cosine similarity of the two scene vectors
  sound   35%  1 - mean absolute radar difference, rescaled (0.25 apart -> 0)
  artists 15%  cosine similarity of the two artist-count vectors
"""
from __future__ import annotations
from collections import Counter
import math
import numpy as np

RADAR = ["energy", "valence", "danceability", "acousticness", "instrumentalness", "speechiness"]
RADAR_LABELS = {"energy": "energy", "valence": "happy", "danceability": "dance",
                "acousticness": "acoustic", "instrumentalness": "instrumental", "speechiness": "rap"}
W_SCENE, W_SOUND, W_ARTISTS = 0.50, 0.35, 0.15
SOUND_SPAN = 0.25
LIKE_WEIGHT = 2.0


def _cos(a: dict | np.ndarray, b: dict | np.ndarray) -> float:
    if isinstance(a, dict):
        keys = set(a) & set(b)
        num = sum(a[k] * b[k] for k in keys)
        den = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
        return num / den if den else 0.0
    den = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(a @ b) / den if den else 0.0


def match_label(score: float) -> str:
    return ("taste twins" if score >= 85 else "same wavelength" if score >= 65 else
            "overlapping orbits" if score >= 45 else "different planets, good trade")


class Taste:
    def __init__(self, rs, row_by_id: dict, to_cell):
        self.rs, self.row_by_id, self.to_cell = rs, row_by_id, to_cell
        self.ridx = [rs.feat_idx[f] for f in RADAR]

    # ---- collect a person's songs -------------------------------------------
    def rows(self, mixes: list[dict], likes: list[dict]):
        """-> row ids, weights, seed artists, {row: number of mixes}, {hearted rows}"""
        w: Counter = Counter()
        in_mixes: Counter = Counter()
        hearted: set[int] = set()
        seeds: list[str] = []
        for m in mixes:
            seeds += [a for a in (m.get("artists") or []) if isinstance(a, str)]
            for t in m.get("tracks") or []:
                i = self.row_by_id.get(t.get("track_id"))
                if i is not None:
                    w[int(i)] += 1.0
                    in_mixes[int(i)] += 1
        for l in likes:
            i = self.row_by_id.get(l.get("track_id"))
            if i is not None:
                w[int(i)] += LIKE_WEIGHT
                hearted.add(int(i))
        idx = np.array(list(w.keys()), dtype=int)
        return idx, np.array([w[i] for i in idx], dtype=float), seeds, in_mixes, hearted

    # ---- one person's profile -------------------------------------------------
    def profile(self, mixes: list[dict], likes: list[dict]) -> dict:
        rs = self.rs
        idx, wt, seeds, in_mixes, hearted = self.rows(mixes, likes)
        if len(idx) == 0:
            return {"empty": True, "songs": 0}
        wn = wt / wt.sum()
        radar = (rs.X_audio[np.ix_(idx, self.ridx)] * wn[:, None]).sum(axis=0)
        aids = rs.track_artist[idx]
        scene = np.asarray(rs.P[aids].multiply(wn[:, None]).sum(axis=0)).ravel()
        scene /= max(np.linalg.norm(scene), 1e-9)
        artists: Counter = Counter()
        for a, w in zip(rs.df["_primary"].values[idx], wt):
            artists[a] += w
        for a in seeds:                      # artists they chose count extra
            r = rs.resolve_artist(a)
            if r:
                artists[r] += 2.0
        clusters = Counter()
        for c, w in zip(rs.df["cluster"].values[idx], wt):
            clusters[int(c)] += w
        dom = clusters.most_common(1)[0][0]
        top_g = np.argsort(-scene)[:4]
        x = float((rs.df["x"].values[idx] * wn).sum())
        y = float((rs.df["y"].values[idx] * wn).sum())
        return {
            "empty": False, "songs": int(len(idx)),
            "radar": {"axes": [RADAR_LABELS[f] for f in RADAR],
                      "values": [round(float(v), 3) for v in radar]},
            "_radar": radar, "_scene": scene, "_artists": dict(artists), "_idx": idx, "_wt": wt,
            "_in_mixes": in_mixes, "_hearted": hearted,
            "topArtists": [a for a, _ in artists.most_common(8)],
            "topGenres": [rs.genre_cols[g] for g in top_g if scene[g] > 0.05],
            "archetype": rs.cluster_names.get(dom, f"Cluster {dom}"),
            "orbitPos": self.to_cell(x, y),
            "mainstream": round(float((rs.pop[idx] * wn).sum()) / 100, 3),
        }

    @staticmethod
    def public(p: dict) -> dict:
        return {k: v for k, v in p.items() if not k.startswith("_")}

    # ---- two people ---------------------------------------------------------------
    def compare(self, me: dict, them: dict, me_mine: set[str]) -> dict:
        """`me_mine`: track_ids already in my mixes or hearts (to find new-to-me songs)."""
        rs = self.rs
        scene = max(0.0, _cos(me["_scene"], them["_scene"]))
        diff = float(np.abs(me["_radar"] - them["_radar"]).mean())
        sound = max(0.0, 1.0 - diff / SOUND_SPAN)
        art = max(0.0, _cos(me["_artists"], them["_artists"]))
        score = round(100 * (W_SCENE * scene + W_SOUND * sound + W_ARTISTS * art))

        shared_artists = sorted(set(me["_artists"]) & set(them["_artists"]),
                                key=lambda a: -(me["_artists"][a] + them["_artists"][a]))[:12]
        g_me = {rs.genre_cols[g]: float(me["_scene"][g]) for g in np.flatnonzero(me["_scene"] > 0.1)}
        g_th = {rs.genre_cols[g]: float(them["_scene"][g]) for g in np.flatnonzero(them["_scene"] > 0.1)}
        shared_genres = sorted(set(g_me) & set(g_th), key=lambda g: -(g_me[g] + g_th[g]))[:6]

        def picks(src: dict, dst: dict, exclude: set[str], n: int, who: str) -> list[dict]:
            """Songs `src` loves that `dst` hasn't got, nearest to dst's sound first."""
            out = []
            tids = rs.df["track_id"].values
            order = np.argsort(-src["_wt"], kind="stable")
            cand = [(int(src["_idx"][k]), float(src["_wt"][k])) for k in order
                    if tids[src["_idx"][k]] not in exclude]
            # among their most-loved, lean toward ones closest to the other person's sound
            def dist(i):
                return float(np.abs(rs.X_audio[i, self.ridx] - dst["_radar"]).mean())
            cand.sort(key=lambda t: (-t[1], dist(t[0])))
            seen_titles = set()
            for i, w in cand:
                key = rs.df.at[i, "_norm_title"]
                if key in seen_titles:
                    continue
                seen_titles.add(key)
                r = rs.df.loc[i]
                out.append({
                    "track_id": r["track_id"], "track": r["track_name"], "artist": r["artists"],
                    "genre": r["track_genre"],
                    "why": (f"in {who} hearts" if i in src["_hearted"] else
                            f"on {src['_in_mixes'][i]} of {who} mixes" if src["_in_mixes"][i] >= 2
                            else f"from {who} stash"),
                    "spotify_url": "https://open.spotify.com/search/"
                                   + f"{r['track_name']} {r['_primary']}".replace(" ", "%20"),
                })
                if len(out) >= n:
                    break
            return out

        them_ids = set(rs.df["track_id"].values[them["_idx"]])
        return {
            "score": score, "label": match_label(score),
            "parts": {"scene": round(100 * scene), "sound": round(100 * sound),
                      "artists": round(100 * art)},
            "weights": {"scene": W_SCENE, "sound": W_SOUND, "artists": W_ARTISTS},
            "sharedArtists": shared_artists, "sharedGenres": shared_genres,
            "sharedSongs": len(them_ids & me_mine),
            "forYou": picks(them, me, me_mine, 10, "their"),
            "forThem": picks(me, them, them_ids, 6, "your"),
        }
