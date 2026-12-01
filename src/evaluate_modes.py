"""
Phase 5: evaluate the vibe text and both playlist modes.

Runs after evaluate.py (which tests the core hybrid recommender, genre-blind).

The referee: an independent MOOD JUDGE
--------------------------------------
Our vibe -> audio targets were hand-written (src/mood.py). To avoid grading our own
homework, we train a separate classifier on HUMAN mood tags that already exist in
the dataset (genres people labelled sad / happy / party / sleep / study / chill...),
using only audio features. It never sees our vibe targets.
  classes: sad, calm (sleep+ambient), chill (chill+study), hype (party+dance+edm+
  hardstyle), happy (happy)
  -> 5-fold cross-validated balanced accuracy is reported (chance = 20%).

1. Mood matching   ~60 free-text vibe phrases written in everyday words (not the
                   anchor descriptions), each labelled with the mood it means.
                   Does mood.py land on that mood? Is gibberish rejected?
2. Only my artists For artists with plenty of songs x every mood x 2 phrases:
                   does our vibe-ranked pick sound more like the vibe (per the
                   judge) than the artist's 15 most popular songs, or 15 random?
3. Fresh finds     Simulated users (1-3 artists + a vibe) at freshness 0 -> 1:
                     vibe hit     share of songs the judge says match the vibe
                     new lane     share from outside the user's main genres
                     serendipity  on-vibe AND new lane AND not something the
                                  "popular in your genre" baseline would give
                   vs baselines "popular in your genre" and random.

Outputs (data/processed/): eval_mood.csv, eval_artists_mode.csv, eval_fresh_mode.csv,
  eval_judge.csv, mood_confusion.png, artists_mode.png, fresh_tradeoff.png
Run:  python src/evaluate_modes.py
"""
from __future__ import annotations
import sys
from collections import Counter
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import confusion_matrix
from sklearn.model_selection import StratifiedKFold, cross_val_score

from recommend import RecSys
from mood import MoodModel

sys.stdout.reconfigure(encoding="utf-8")
PROC = Path("data/processed")
RNG = np.random.default_rng(7)
K = 15
CLASSES = ["sad", "calm", "chill", "hype", "happy"]
JUDGE_GENRES = {"sad": ["sad"], "calm": ["sleep", "ambient"], "chill": ["chill", "study"],
                "hype": ["party", "dance", "edm", "hardstyle"], "happy": ["happy"]}

# which judge class each mood.py anchor belongs to
ANCHOR_CLASS = {
    "sad": "sad", "heartbreak": "sad", "melancholy": "sad", "lonely": "sad", "anxious": "sad",
    "rainy": "sad", "late night": "sad", "dark": "sad",
    "calm": "calm", "tired": "calm", "sleep": "calm", "meditation": "calm", "dreamy": "calm",
    "forest": "calm", "soft": "calm", "winter": "calm",
    "study": "chill", "coding": "chill", "cafe": "chill", "lofi": "chill", "instrumental": "chill",
    "morning": "chill", "bored": "chill", "commute": "chill", "night drive": "chill", "autumn": "chill",
    "euphoric": "hype", "angry": "hype", "confident": "hype", "chaotic": "hype", "party": "hype",
    "workout": "hype", "gaming": "hype", "bass": "hype", "loud": "hype", "rap": "hype",
    "happy": "happy", "hopeful": "happy", "summer": "happy", "cooking": "happy", "shower": "happy",
    "retro": "happy", "main character": "happy", "drive": "happy", "romantic": "happy",
}

# labelled test phrases: everyday wording, written separately from the anchors
PHRASES = {
    "sad": ["crying in my car after the breakup", "she left me on read", "missing someone who isn't coming back",
            "grey sunday and i feel empty", "scrolling old photos of us", "my heart hurts tonight",
            "lost my best friend", "can't stop thinking about him", "everything feels heavy lately",
            "tears on the bus home", "nobody gets me", "the ending of a sad movie"],
    "calm": ["falling asleep in a hammock", "deep breaths, slowing everything down", "long bath with candles",
             "spa day energy", "need to doze off on this flight", "quiet cabin in the snow",
             "floating in a still lake", "winding down before bed", "lullaby for a grown adult",
             "meditating on a mountain top", "moonlight and stillness", "a nap on a lazy afternoon"],
    "chill": ["writing my thesis at 2am", "background music for spreadsheets", "lazy afternoon at a coffee shop",
              "focus mode for coding", "reading in the library", "lo-fi beats for revision",
              "walking to class with headphones in", "drawing in my sketchbook", "chilling on the balcony",
              "late night study grind", "doing homework on a rainy evening", "working from a cafe"],
    "hype": ["pre-game before the club", "deadlift PR day", "running my first 5k", "final boss fight",
             "rage after losing a ranked match", "mosh pit", "bass so loud the windows shake",
             "birthday party turn up", "beast mode", "need pure adrenaline", "pumped for the big game",
             "festival main stage drop"],
    "happy": ["sunny beach day with friends", "road trip with the windows down", "dancing in the kitchen",
              "first day of summer vacation", "good news finally!", "best day ever",
              "singing loudly in the shower", "picnic in the park", "feeling cute today",
              "celebrating passing my exams", "skipping down the street", "golden hour with my crush"],
}
GIBBERISH = ["asdfgh", "qwerty uiop", "zzzz", "lorem ipsum", "1234", "hmm", "xkcd", ".", "idk", "aaaa"]


# ---- the judge ----------------------------------------------------------------------
def train_judge(rs: RecSys):
    idx, y = [], []
    g = rs.df["track_genre"].values
    for c in CLASSES:
        r = np.flatnonzero(np.isin(g, JUDGE_GENRES[c]))
        r = RNG.choice(r, min(len(r), 3000), replace=False)
        idx += r.tolist(); y += [c] * len(r)
    idx, y = np.array(idx), np.array(y)
    judge = HistGradientBoostingClassifier(class_weight="balanced", random_state=0)
    cv = cross_val_score(judge, rs.X_audio[idx], y, scoring="balanced_accuracy",
                         cv=StratifiedKFold(5, shuffle=True, random_state=0))
    judge.fit(rs.X_audio[idx], y)
    print(f"mood judge: 5-fold balanced accuracy {cv.mean():.3f} (+/- {cv.std():.3f}), chance 0.20, "
          f"trained on {len(idx):,} human-tagged tracks")
    pd.DataFrame([{"balanced_accuracy": round(cv.mean(), 3), "std": round(cv.std(), 3),
                   "n_tracks": len(idx), "classes": " / ".join(CLASSES)}]).to_csv(PROC / "eval_judge.csv", index=False)
    return judge, cv.mean()


def vibe_hit(judge, rs, rows, cls) -> tuple[float, float]:
    if len(rows) == 0:
        return np.nan, np.nan
    X = rs.X_audio[np.asarray(rows)]
    pred = judge.predict(X)
    proba = judge.predict_proba(X)[:, list(judge.classes_).index(cls)]
    return float((pred == cls).mean()), float(proba.mean())


# ---- 1. mood matching -------------------------------------------------------------------
def eval_mood(mm: MoodModel):
    rows, y_true, y_pred = [], [], []
    for cls, phrases in PHRASES.items():
        for ph in phrases:
            r = mm.parse(ph)
            score = Counter()
            for m in r["matches"]:
                score[ANCHOR_CLASS.get(m["mood"], "other")] += m["weight"]
            pred = score.most_common(1)[0][0] if score else "none"
            rows.append({"phrase": ph, "expected": cls, "predicted": pred,
                         "matched": ", ".join(f"{m['mood']} {m['weight']:.0%}" for m in r["matches"])})
            y_true.append(cls); y_pred.append(pred)
    acc = float(np.mean(np.array(y_true) == np.array(y_pred)))
    rejected = sum(not mm.parse(g)["confident"] for g in GIBBERISH)
    print(f"\n[1] mood matching: {acc:.1%} of {len(y_true)} phrases land on the intended mood "
          f"(chance 20%); gibberish rejected {rejected}/{len(GIBBERISH)}")
    for r in rows:
        if r["expected"] != r["predicted"]:
            print(f"    miss: {r['phrase']!r} -> {r['predicted']} ({r['matched']})")
    pd.DataFrame(rows).to_csv(PROC / "eval_mood.csv", index=False)

    labels = CLASSES + [c for c in sorted(set(y_pred)) if c not in CLASSES]
    cm = confusion_matrix(y_true, y_pred, labels=labels)[:len(CLASSES)]
    plt.figure(figsize=(5.4, 4))
    plt.imshow(cm, cmap="RdPu")
    plt.xticks(range(len(labels)), labels, rotation=30); plt.yticks(range(len(CLASSES)), CLASSES)
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            if cm[i, j]:
                plt.text(j, i, cm[i, j], ha="center", va="center",
                         color="white" if cm[i, j] > cm.max() / 2 else "black")
    plt.xlabel("mood model's reading"); plt.ylabel("intended mood")
    plt.title(f"Vibe text -> mood: {acc:.0%} correct"); plt.tight_layout()
    plt.savefig(PROC / "mood_confusion.png", dpi=130); plt.close()
    return acc, rejected


# ---- 2. only my artists ------------------------------------------------------------------
def eval_artists(rs: RecSys, mm: MoodModel, judge, grid_artists: list[str]):
    eligible = [a for a in grid_artists if len(rs._artist_rows(a)) >= 40]
    artists = list(RNG.choice(eligible, min(60, len(eligible)), replace=False))
    res = []
    for a in artists:
        rows_all = rs._artist_rows(a)
        popular = rows_all[np.argsort(-rs.pop[rows_all])][:K]
        for cls in CLASSES:
            for ph in RNG.choice(PHRASES[cls], 2, replace=False):
                ours = [_row(rs, t["track_id"])
                        for t in rs.recommend_artists([a], mm.parse(ph))["playlist"]]
                rnd = [vibe_hit(judge, rs, RNG.choice(rows_all, K, replace=False), cls) for _ in range(3)]
                for method, (hit, prob) in [("ours", vibe_hit(judge, rs, ours, cls)),
                                            ("most popular", vibe_hit(judge, rs, popular, cls)),
                                            ("random", tuple(np.nanmean(rnd, axis=0)))]:
                    res.append({"artist": a, "class": cls, "phrase": ph, "method": method,
                                "vibe_hit": hit, "vibe_prob": prob})
    d = pd.DataFrame(res)
    summ = d.groupby("method")[["vibe_hit", "vibe_prob"]].mean()
    by_cls = d.pivot_table(index="class", columns="method", values="vibe_hit", aggfunc="mean").reindex(CLASSES)
    # paired win rate: how often ours beats most-popular for the same artist + phrase
    piv = d.pivot_table(index=["artist", "phrase"], columns="method", values="vibe_prob")
    win = float((piv["ours"] > piv["most popular"]).mean())
    print(f"\n[2] only my artists ({len(artists)} artists x 5 moods x 2 phrases = {len(piv)} playlists)")
    print(summ.round(3).to_string())
    print(f"    ours sounds more like the vibe than the artist's most popular songs in {win:.0%} of cases")
    print(by_cls.round(3).to_string())
    out = summ.reset_index(); out["win_vs_popular"] = np.where(out.method == "ours", round(win, 3), np.nan)
    out.round(3).to_csv(PROC / "eval_artists_mode.csv", index=False)

    ax = by_cls[["ours", "most popular", "random"]].plot.bar(
        figsize=(6.4, 3.6), color=["#e05a8a", "#9c86c8", "#bbbbbb"], width=0.8, edgecolor="#2e2a3b")
    ax.set_ylabel("vibe hit (judge)"); ax.set_xlabel("")
    ax.set_title("Only my artists: does the pick match the vibe?")
    plt.xticks(rotation=0); plt.legend(frameon=False); plt.tight_layout()
    plt.savefig(PROC / "artists_mode.png", dpi=130); plt.close()
    return summ, win


_ROW: dict = {}
def _row(rs, tid):
    if not _ROW:
        _ROW.update(zip(rs.df["track_id"].values, range(len(rs.df))))
    return _ROW[tid]


# ---- 3. fresh finds ---------------------------------------------------------------------------
def eval_fresh(rs: RecSys, mm: MoodModel, judge, grid: list[dict], n_users: int = 100):
    by_genre: dict[str, list[str]] = {}
    for a in grid:
        by_genre.setdefault(a["genre"], []).append(a["name"])
    names = [a["name"] for a in grid]
    genre_of = {a["name"]: a["genre"] for a in grid}
    F = [0.0, 0.25, 0.5, 0.75, 1.0]
    res = []
    for u in range(n_users):
        first = names[RNG.integers(len(names))]
        pool = [x for x in by_genre[genre_of[first]] if x != first] or names
        k = int(RNG.integers(1, 4))
        seeds = [first] + list(RNG.choice(pool, min(k - 1, len(pool)), replace=False))
        cls = CLASSES[u % len(CLASSES)]
        mood = mm.parse(PHRASES[cls][RNG.integers(len(PHRASES[cls]))])
        mask = rs._exclusion_mask(seeds)
        # baselines
        base = rs.recommend_fresh(seeds, mood, 0.0)
        top = set(base["your_genres"])
        in_top = np.isin(rs.df["track_genre"].values, list(top)) & mask
        cand = np.flatnonzero(in_top)
        cand = cand[np.argsort(-rs.pop[cand])]
        popular, seen = [], set()
        for i in cand:
            a = rs.track_artist[i]
            if a not in seen:
                seen.add(a); popular.append(int(i))
            if len(popular) == K:
                break
        obvious = set(popular)
        allowed = np.flatnonzero(mask)
        rand = RNG.choice(allowed, K, replace=False).tolist()

        def metrics(rows, method, f):
            rows = np.asarray(rows)
            hit = judge.predict(rs.X_audio[rows]) == cls
            new_lane = ~np.isin(rs.df["track_genre"].values[rows], list(top))
            not_obvious = ~np.isin(rows, list(obvious))
            res.append({"user": u, "method": method, "freshness": f, "class": cls,
                        "vibe_hit": hit.mean(), "new_lane": new_lane.mean(),
                        "serendipity": (hit & new_lane & not_obvious).mean(),
                        "novelty": 100 - rs.pop[rows].mean()})
        metrics(popular, "popular in your genre", np.nan)
        metrics(rand, "random", np.nan)
        for f in F:
            r = base if f == 0.0 else rs.recommend_fresh(seeds, mood, f)
            metrics([_row(rs, t["track_id"]) for t in r["playlist"]], "ours", f)
    d = pd.DataFrame(res)
    curve = d[d.method == "ours"].groupby("freshness")[["vibe_hit", "new_lane", "serendipity", "novelty"]].mean()
    bases = d[d.method != "ours"].groupby("method")[["vibe_hit", "new_lane", "serendipity", "novelty"]].mean()
    print(f"\n[3] fresh finds ({n_users} simulated users, 1-3 artists + a vibe each)")
    print(curve.round(3).to_string()); print(bases.round(3).to_string())
    out = pd.concat([curve.reset_index().assign(method="ours"),
                     bases.reset_index().assign(freshness=np.nan)], ignore_index=True)
    out[["method", "freshness", "vibe_hit", "new_lane", "serendipity", "novelty"]].round(3).to_csv(
        PROC / "eval_fresh_mode.csv", index=False)

    plt.figure(figsize=(6.4, 3.8))
    for col, c, lab in [("vibe_hit", "#e05a8a", "vibe hit"), ("new_lane", "#9c86c8", "new-lane share"),
                        ("serendipity", "#7fb08a", "serendipity")]:
        plt.plot(curve.index, curve[col], "o-", color=c, label=lab, lw=2)
        plt.axhline(bases.loc["popular in your genre", col], color=c, ls=":", lw=1.2)
    plt.xlabel("freshness dial"); plt.ylabel("share of the playlist")
    plt.title("Fresh finds: new lanes up, vibe kept\n(dotted = 'popular in your genre' baseline)")
    plt.ylim(0, 1); plt.grid(alpha=.3); plt.legend(frameon=False, loc="upper left"); plt.tight_layout()
    plt.savefig(PROC / "fresh_tradeoff.png", dpi=130); plt.close()
    return curve, bases


def main() -> None:
    sys.path.insert(0, "src")
    from grid import select_grid_artists
    rs = RecSys()
    mm = MoodModel(rs.genre_cols)
    judge, _ = train_judge(rs)
    eval_mood(mm)
    grid = select_grid_artists(rs.df)
    eval_artists(rs, mm, judge, [a["name"] for a in grid])
    eval_fresh(rs, mm, judge, grid)
    print("\nwrote eval_mood.csv, eval_artists_mode.csv, eval_fresh_mode.csv, eval_judge.csv + 3 plots")


if __name__ == "__main__":
    main()
