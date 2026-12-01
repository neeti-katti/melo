"""
Create the expo demo accounts (idempotent: safe to run again).

Six personas with different tastes, each with real mixes built by the recommender
and a few hearted songs, so People / profiles / compare look alive at the booth.
  melo_demo    the presenter's account
  ivy_indie, max_metal, bolly_beats, kai_kpop, lofi_luna    visitors

Passwords are generated once and kept in expo/demo_accounts.local.txt (local only,
never committed). Run from the project root while the app is NOT required:
    .venv\\Scripts\\python.exe src\\seed_demo.py
"""
from __future__ import annotations
import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8")

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, db, rs            # noqa: E402

CREDS = ROOT / "expo" / "demo_accounts.local.txt"
WORDS = ["vinyl", "neon", "cassette", "velvet", "comet", "lilac", "echo", "orbit", "sunset",
         "static", "meadow", "pixel", "tempo", "harbor", "moss", "glow"]

# username -> list of (mode, artists, vibe, freshness, public)
PERSONAS = {
    "melo_demo": [("fresh", ["Taylor Swift", "Mitski"], "rainy night drive", 0.4, True),
                  ("artists", ["Arctic Monkeys"], "3am can't sleep", 0.5, True),
                  ("fresh", ["The Weeknd", "Frank Ocean"], "late night city lights", 0.7, True)],
    "ivy_indie": [("fresh", ["Mitski", "Phoebe Bridgers"], "crying in my car after the breakup", 0.3, True),
                  ("artists", ["girl in red"], "lonely sunday", 0.5, True),
                  ("fresh", ["Cigarettes After Sex"], "dreamy and slow", 0.6, False)],
    "max_metal": [("artists", ["Metallica"], "gym, no mercy", 0.5, True),
                  ("fresh", ["System Of A Down", "Slipknot"], "rage after losing a ranked match", 0.5, True)],
    "bolly_beats": [("artists", ["Arijit Singh"], "just got dumped lol", 0.5, True),
                    ("fresh", ["A.R. Rahman", "Pritam"], "road trip with the windows down", 0.4, True),
                    ("fresh", ["Sidhu Moose Wala", "AP Dhillon"], "gym, no mercy", 0.3, True)],
    "kai_kpop": [("fresh", ["BTS", "Stray Kids"], "summer party", 0.5, True),
                 ("artists", ["ENHYPEN"], "pumped for the big game", 0.5, True)],
    "lofi_luna": [("fresh", ["Joji", "keshi"], "late night study grind", 0.7, True),
                  ("artists", ["TV Girl"], "sunday morning coffee", 0.5, True)],
}
HEARTS_PER_MIX = 2


def load_creds() -> dict[str, str]:
    if not CREDS.exists():
        return {}
    out = {}
    for line in CREDS.read_text(encoding="utf-8").splitlines():
        if ":" in line and not line.startswith("#"):
            u, p = line.split(":", 1)
            out[u.strip()] = p.strip()
    return out


def save_creds(creds: dict[str, str]) -> None:
    CREDS.parent.mkdir(parents=True, exist_ok=True)
    CREDS.write_text("# melo expo demo accounts (local only, do not share or commit)\n" +
                     "".join(f"{u}: {p}\n" for u, p in creds.items()), encoding="utf-8")


def main() -> None:
    creds = load_creds()
    for user in PERSONAS:
        creds.setdefault(user, "-".join(secrets.choice(WORDS) for _ in range(3)) + str(secrets.randbelow(90) + 10))
    save_creds(creds)

    for user, mixes in PERSONAS.items():
        c = TestClient(app)
        r = c.post("/api/auth/login", json={"username": user, "password": creds[user]})
        if r.status_code != 200:
            r = c.post("/api/auth/signup", json={"username": user, "password": creds[user]})
            if r.status_code != 200:
                print(f"! {user}: {r.json().get('detail')}")
                continue
        have = {m.get("moodText") for m in c.get("/api/mixes").json()}
        made = 0
        for mode, artists, vibe, fresh, public in mixes:
            if vibe in have:
                continue
            r = c.post("/api/recommend", json={"mode": mode, "artists": artists, "vibe": vibe, "freshness": fresh})
            if r.status_code != 200:
                print(f"! {user} {artists}: {r.json().get('detail')}")
                continue
            mix = r.json()
            if not public:
                c.patch(f"/api/mixes/{mix['id']}", json={"is_public": False})
            for t in mix["tracks"][:HEARTS_PER_MIX]:
                c.post("/api/likes", json={"track_id": t["track_id"], "liked": True})
            made += 1
        total = len(c.get("/api/mixes").json())
        print(f"{user:<12} {total} mixes ({made} new), {len(c.get('/api/likes').json())} hearts")
        c.post("/api/auth/logout")
    print(f"\npasswords: {CREDS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
