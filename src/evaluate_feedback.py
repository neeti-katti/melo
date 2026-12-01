"""
Phase 6+: does live learning from hearts actually help?

Simulated listeners, run through the REAL app API (temporary database):
  - each listener has a HIDDEN mood they really want (sad / calm / chill / hype / happy)
  - half of them type a vibe that matches it, half type a different one
    ("the words got me close, my hearts get me the rest of the way")
  - each round they look at the playlist and, like a person would,
      heart the 2 songs that best fit their hidden mood
      skip the 1 song that fits it worst
    (judged by the independent mood judge from evaluate_modes.py)
  - after every round we measure the share of the playlist that fits the hidden mood

Control: the same listeners with no learning (the round-0 playlist never changes).

Outputs: data/processed/eval_feedback.csv, feedback_rounds.png
Run:  python src/evaluate_feedback.py     (takes a few minutes)
"""
from __future__ import annotations
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "src"))
os.environ["MELO_DB"] = os.path.join(tempfile.mkdtemp(), "feedback_eval.db")
sys.stdout.reconfigure(encoding="utf-8")

from fastapi.testclient import TestClient   # noqa: E402
from app.main import app, rs                # noqa: E402
import evaluate_modes as em                 # noqa: E402
from grid import select_grid_artists        # noqa: E402

PROC = ROOT / "data" / "processed"
N_USERS, ROUNDS, LIKES, SKIPS = 40, 3, 2, 1
RNG = np.random.default_rng(11)


def main() -> None:
    judge, _ = em.train_judge(rs)
    cls_idx = {c: i for i, c in enumerate(judge.classes_)}
    row = dict(zip(rs.df["track_id"].values, range(len(rs.df))))
    grid = select_grid_artists(rs.df)
    names = [a["name"] for a in grid]

    def fit(ids, cls):
        p = judge.predict_proba(rs.X_audio[[row[t] for t in ids]])[:, cls_idx[cls]]
        return p

    c = TestClient(app)
    assert c.post("/api/auth/signup", json={"username": "sim_listener", "password": "simulate-123"}).status_code == 200
    res = []
    for u in range(N_USERS):
        hidden = em.CLASSES[u % 5]
        typed = hidden if u % 2 == 0 else em.CLASSES[(u + 1 + RNG.integers(4)) % 5]
        if typed == hidden:
            typed = em.CLASSES[(em.CLASSES.index(hidden) + 2) % 5] if u % 2 else hidden
        mode = "fresh" if u % 4 != 3 else "artists"
        seeds = list(RNG.choice(names, 1 if mode == "artists" else 2, replace=False))
        vibe = em.PHRASES[typed][RNG.integers(len(em.PHRASES[typed]))]
        r = c.post("/api/recommend", json={"mode": mode, "artists": seeds, "vibe": vibe, "freshness": 0.5})
        if r.status_code != 200:
            continue
        mix = r.json()
        ids = [t["track_id"] for t in mix["tracks"]]
        start = float((judge.predict(rs.X_audio[[row[t] for t in ids]]) == hidden).mean())
        res.append({"user": u, "mode": mode, "match": typed == hidden, "round": 0,
                    "hit": start, "control": start})
        acted = set()
        for rd in range(1, ROUNDS + 1):
            p = fit(ids, hidden)
            order = np.argsort(-p)
            likes = [ids[j] for j in order if ids[j] not in acted][:LIKES]
            skips = [ids[j] for j in order[::-1] if ids[j] not in acted][:SKIPS]
            for t in likes:
                mix = c.post(f"/api/mixes/{mix['id']}/tune", json={"track_id": t, "action": "like"}).json()
                acted.add(t)
            for t in skips:
                mix = c.post(f"/api/mixes/{mix['id']}/tune", json={"track_id": t, "action": "skip"}).json()
                acted.add(t)
            ids = [t["track_id"] for t in mix["tracks"]]
            hit = float((judge.predict(rs.X_audio[[row[t] for t in ids]]) == hidden).mean())
            res.append({"user": u, "mode": mode, "match": typed == hidden, "round": rd,
                        "hit": hit, "control": start})
        print(f"user {u:>2} {mode:<7} typed {typed:<5} wants {hidden:<5}: "
              + " -> ".join(f"{x['hit']:.0%}" for x in res[-(ROUNDS + 1):]))

    d = pd.DataFrame(res)
    summ = d.groupby("round")[["hit", "control"]].mean()
    by = d.pivot_table(index="round", columns="match", values="hit", aggfunc="mean")
    by.columns = ["typed a different vibe" if not c else "typed the same vibe" for c in by.columns]
    out = summ.join(by)
    print("\nshare of the playlist matching what the listener really wants:")
    print(out.round(3).to_string())
    out.round(3).to_csv(PROC / "eval_feedback.csv")

    plt.figure(figsize=(6.2, 3.6))
    plt.plot(out.index, out["hit"], "o-", color="#e05a8a", lw=2.5, label="with live learning (all)")
    for col, st in [("typed the same vibe", "--"), ("typed a different vibe", ":")]:
        if col in out:
            plt.plot(out.index, out[col], st, color="#e05a8a", lw=1.4, label=col)
    plt.plot(out.index, out["control"], "s-", color="#bbbbbb", lw=2, label="no learning")
    plt.xticks(out.index, [f"round {r}" for r in out.index])
    plt.ylabel("playlist matching the hidden mood"); plt.ylim(0, 1)
    plt.title("Learning from hearts: 2 hearts + 1 skip per round"); plt.grid(alpha=.3)
    plt.legend(frameon=False, fontsize=8); plt.tight_layout()
    plt.savefig(PROC / "feedback_rounds.png", dpi=130); plt.close()
    print("\nwrote eval_feedback.csv, feedback_rounds.png")


if __name__ == "__main__":
    main()
