# Melo: a vibe-driven music recommender

Pick an artist (or a few), type the vibe in your own words ("rainy night drive",
"just got dumped lol"), and Melo builds a playlist that fits, in one of two modes:

- **Only my artists**: songs by the chosen artist(s) only, picked to fit the vibe.
- **Fresh finds**: new artists in the same scene and vibe, with a freshness dial that
  pushes part of the playlist into neighbouring genres.

Every song shows why it was picked. People have accounts, a saved stash, public
profiles, and can compare tastes with a match score, overlaid taste radars and songs
to swap. The UI is a cozy pixel handheld with a cat.

Expo checklist and demo script: [expo/DEMO.md](expo/DEMO.md). Full write-up:
[report/Melo-Report.pdf](report/Melo-Report.pdf).

## The AI/ML inside
- **Semantic vibe reading**: free text is embedded with a small offline sentence
  model (model2vec) and matched to ~45 mood anchors, blended into audio targets.
- **Content-based hybrid scoring**: audio features + TF-IDF over genre/artist tokens
  + per-artist genre profiles ("scene"), z-scored and mixed per mode.
- **Controlled exploration**: the freshness dial sets a quota of "fresh lane"
  songs from neighbouring genres (co-occurrence + sound similarity, language-aware).
- **MMR re-ranking** for variety, vectorised (~1,000x faster than the naive loop).
- **K-Means** taste archetypes and a **PCA → UMAP** taste map, fit on samples to
  run in 6 GB of RAM.
- **Live learning from hearts**: Rocchio relevance feedback. Each ♥ / ✕ moves the
  target sound toward hearted songs and away from skipped ones, and the playlist
  re-tunes on the spot, saying what it learned ("more acoustic, slower").
- **Taste comparison**: scene, sound and artist similarity between two people.
- **Honest evaluation**: genre-blind held-out users with bootstrap CIs, plus an
  independent gradient-boosted mood judge trained on human mood tags.

## Data
Spotify removed audio-feature access for new apps in late 2024, so Melo uses two
public datasets with the same nine audio features, merged and de-duplicated:
- [Spotify Tracks Dataset](https://huggingface.co/datasets/maharshipandya/spotify-tracks-dataset) → `data/raw/dataset.csv`
- [Spotify 1 Million Tracks](https://www.kaggle.com/datasets/amitanshjoshi/spotify-1million-tracks) → `data/raw/spotify_data.csv`

Result: 457,633 tracks, 51,311 artists (8,024 with 15+ songs), 114 genres.

## Setup
```
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
```
`requirements.txt` is only what the app needs to run (what the server installs);
`requirements-dev.txt` adds the tools for rebuilding data, evaluations and the report.

The repo ships the processed data the app needs (`data/processed/`, `data/models/`),
so the app runs straight after setup. The raw datasets are only needed to rebuild it.

## Build pipeline (run in order, from the project root)
```
.venv\Scripts\python src\preprocess.py        # merge + clean -> tracks_clean.parquet
.venv\Scripts\python src\build_artifacts.py   # features, clusters, UMAP (~6 min)
.venv\Scripts\python src\fetch_images.py      # Deezer artist photos (needs internet)
.venv\Scripts\python src\build_orbit.py       # taste-map grid
.venv\Scripts\python src\build_cat.py         # shape the map like the cat
.venv\Scripts\python src\evaluate.py          # core engine evaluation
.venv\Scripts\python src\evaluate_modes.py    # vibe text + both modes evaluation
.venv\Scripts\python src\evaluate_feedback.py # does learning from hearts help?
.venv\Scripts\python report\make_figs.py      # report figures
.venv\Scripts\python report\build_report.py   # report/Melo-Report.pdf
```
The embedding model is saved in `data/models/` the first time `src/mood.py` runs.

## Run
Development (this laptop only, auto-reload):
```
.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```
Expo (every device on the same Wi-Fi; open the printed address on a phone):
```
.\expo.ps1
```
Demo accounts: `.venv\Scripts\python src\seed_demo.py` (passwords go to
`expo/demo_accounts.local.txt`).

## Deploy to Render
The repo includes a Render blueprint ([render.yaml](render.yaml)).
1. On [render.com](https://render.com): **New → Blueprint**, connect GitHub and pick this repo.
2. Render reads `render.yaml`: a Python web service on the **Standard** plan (2 GB RAM;
   the app needs ~1.3 GB, so the 512 MB free/starter plans won't run it) with a 1 GB
   persistent disk at `/var/data` for the accounts database.
3. Click **Apply**. The first build takes a few minutes; the app is live at
   `https://melo-xxxx.onrender.com` once the health check (`/api/artists`) passes.

Settings it uses: `MELO_DB=/var/data/melo.db` (accounts survive restarts),
`MELO_SECURE_COOKIES=1` (HTTPS-only login cookie), `HF_HUB_OFFLINE=1` (vibe model
ships in the repo). Demo accounts are local-only; on Render people sign up themselves.

Accounts live in `%LOCALAPPDATA%\melo\melo.db`, outside OneDrive on purpose (cloud
sync can corrupt a live SQLite file). Override with the `MELO_DB` environment variable.

## API (all JSON; everything except auth, artists and mood needs a login)
| Endpoint | Method | What |
|---|---|---|
| `/api/auth/signup`, `/login`, `/logout`, `/me` | POST/GET | accounts (bcrypt, HttpOnly session cookie) |
| `/api/artists`, `/api/artists/search?q=` | GET | artist grid, search all 51k artists |
| `/api/mood` | POST | read a vibe: matched moods + audio targets |
| `/api/recommend` | POST | `{mode, artists, vibe, freshness}` → playlist, saved to stash |
| `/api/mixes`, `/api/mixes/{id}` | GET/PATCH/DELETE | my stash; rename, public/private |
| `/api/mixes/{id}/tune` | POST | `{track_id, action: like/skip/unlike/unskip}` → learn + re-tuned mix |
| `/api/mixes/{id}/tracks`, `/api/mixes/import` | POST | add a song; import an old browser stash |
| `/api/likes` | GET/POST | hearted songs |
| `/api/people`, `/api/people/{user}`, `/api/people/{user}/mixes/{id}` | GET | search, profiles, public mixes |
| `/api/compare/{user}` | GET | match score, radars, shared artists, songs to swap |

## Project layout
```
melo/
├── app/
│   ├── main.py            FastAPI routes
│   ├── auth.py            passwords, sessions, rate limits
│   ├── store.py           SQLite: users, sessions, mixes, likes
│   ├── social.py          taste profiles + comparison
│   └── static/            pixel UI (splash, auth, mode, mix, stash, orbit, people)
├── src/
│   ├── preprocess.py      merge + clean both datasets
│   ├── build_artifacts.py features, TF-IDF, K-Means, UMAP
│   ├── recommend.py       both modes, scoring signals, MMR, explanations
│   ├── mood.py            vibe text -> audio targets
│   ├── grid.py            the 150-artist picker grid
│   ├── evaluate.py        core engine evaluation (genre-blind)
│   ├── evaluate_modes.py  mood judge, vibe text, both modes
│   ├── evaluate_feedback.py  simulated listeners hearting / skipping
│   └── seed_demo.py       expo demo accounts
├── report/                report builder + figures
├── expo/DEMO.md           expo checklist, demo script, judge Q&A
├── expo.ps1               expo launcher
└── data/                  raw/ (datasets, not committed), processed/, models/
```
