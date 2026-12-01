"""
Melo backend (FastAPI).

Loads the recommender and artifacts ONCE at startup (never per request) and serves:

  accounts (session cookie, see app/auth.py)
    POST   /api/auth/signup     {username, password} -> creates account + logs in
    POST   /api/auth/login      {username, password}
    POST   /api/auth/logout
    GET    /api/auth/me         current user (401 if logged out)

  catalog
    GET    /api/artists                 artist grid (name, genre, image path)
    GET    /api/artists/search?q=       search every artist in the catalog
    POST   /api/mood                    {text} -> parsed mood (matched moods, targets)

  playlists (login required)
    POST   /api/recommend       {mode, artists, vibe, freshness} -> builds a mix of up
                                to 15 tracks AND saves it to the user's stash
                                mode "artists": only songs by the picked artist(s)
                                mode "fresh":   other artists, `freshness` (0-1) out
    GET    /api/mixes                    my stash
    PATCH  /api/mixes/{id}               {name?, is_public?}
    DELETE /api/mixes/{id}
    POST   /api/mixes/{id}/tracks        {track, artist, genre} add a song (orbit map)
    POST   /api/mixes/{id}/tune          {track_id, action: like|skip|unlike|unskip}
                                         learn from a heart / skip and re-tune the mix
                                         (hearted songs stay, skipped ones are replaced)
    POST   /api/mixes/import             {mixes:[...]} one-time import of an old
                                         browser-only stash
    GET    /api/likes  /  POST /api/likes {track_id, liked}

  people (login required)
    GET    /api/people?q=                   find people by username (newest if no q)
    GET    /api/people/{username}           profile: archetype, top artists, radar,
                                            public mixes (all mixes if it's you)
    GET    /api/people/{username}/mixes/{id}  one of their public mixes
    GET    /api/compare/{username}          me vs them: match %, radar, shared
                                            artists, songs to swap, map positions

Static pixel UI (index.html + css/js) and precomputed data (orbit_grid.json)
are mounted at /.

Run from the project root:
    uvicorn app.main:app --reload
"""
from __future__ import annotations
import json
import mimetypes
import random
import re
import secrets
import sys
import time
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from recommend import RecSys, _norm_title  # noqa: E402
from grid import select_grid_artists       # noqa: E402
from mood import MoodModel                 # noqa: E402
from app import auth                       # noqa: E402
from app.store import Store                # noqa: E402
from app.social import Taste               # noqa: E402

STATIC = Path(__file__).resolve().parent / "static"
IMG_MAP = STATIC / "artist_images.json"
ORBIT_GRID = STATIC / "orbit_grid.json"
MAX_MIXES = 500
MAX_TRACKS_PER_MIX = 60

# Windows' registry often lacks web-font types; StaticFiles uses this table
mimetypes.add_type("font/woff2", ".woff2")

app = FastAPI(title="Melo")

# ---- load everything once -------------------------------------------------
rs = RecSys()
db = Store()
print(f"[melo] accounts database: {db.path}")
# the 150-artist picker grid: computed once, then cached (saves startup memory)
GRID_CACHE = ROOT / "data" / "processed" / "grid.json"
if GRID_CACHE.exists():
    _grid = json.loads(GRID_CACHE.read_text(encoding="utf-8"))
else:
    _grid = select_grid_artists(rs.df)
    GRID_CACHE.write_text(json.dumps(_grid, ensure_ascii=False, indent=1), encoding="utf-8")
_mood = MoodModel(list(rs.genre_cols))
# every primary artist in the catalog, for search (name, track count, top genre),
# built from arrays the recommender already holds
_n_tracks = np.bincount(rs.track_artist, minlength=len(rs.artist_names))
_all_artists = pd.DataFrame({
    "name": rs.artist_names,
    "tracks": _n_tracks,
    "pop": np.bincount(rs.track_artist, weights=rs.pop, minlength=len(rs.artist_names)) / np.maximum(_n_tracks, 1),
    "genre": np.asarray(rs.genre_cols, dtype=object)[np.asarray(rs.P.argmax(axis=1)).ravel()],
})
_all_artists["_lc"] = _all_artists["name"].str.lower()
_all_artists["_rank"] = _all_artists["pop"] + _all_artists["tracks"].clip(upper=50)
# catalog lookup for likes / tuning: track_id -> row (compact, shared with the recommender)
_row_by_id = rs.rows


def _find_song(artist: str, track: str) -> int | None:
    """A catalog song by artist + title (for adding songs from the orbit map)."""
    primary = artist.split(";")[0].strip()
    name = rs.resolve_artist(primary)
    rows = rs._artist_rows(name) if name else rs.rows_featuring(primary)
    key = _norm_title(track)
    titles = rs.df["_norm_title"].to_numpy()[rows] if len(rows) else []
    hit = [int(r) for r, t in zip(rows, titles) if t == key]
    return hit[0] if hit else None
_img_map = json.loads(IMG_MAP.read_text(encoding="utf-8")) if IMG_MAP.exists() else {}
_orbit = json.loads(ORBIT_GRID.read_text(encoding="utf-8"))
_B, _W, _H = _orbit["bounds"], _orbit["W"], _orbit["H"]
_taste = None  # built below, needs _to_cell

# folder look: dominant cluster -> pastel color; vibe -> sticker; mode -> badge
_COLORS = ["pink", "purple", "sage", "sky", "brown"]
_STICKER_BY_MOOD = {
    "cloud-rain": {"sad", "heartbreak", "melancholy", "lonely", "rainy", "late night",
                   "anxious", "tired", "winter", "autumn", "dark"},
    "disco": {"party", "euphoric", "summer", "workout", "confident", "chaotic", "gaming",
              "shower", "bass", "loud", "retro"},
    "book": {"study", "coding", "meditation", "cafe", "lofi", "instrumental", "sleep",
             "calm", "forest", "morning"},
}


def _sticker(parsed: dict | None) -> str:
    if parsed and parsed.get("matches"):
        top = parsed["matches"][0]["mood"]
        for sticker, moods in _STICKER_BY_MOOD.items():
            if top in moods:
                return sticker
    return "sun"


def _mix_name(vibe: str, artists: list[str]) -> str:
    words = re.findall(r"[a-z0-9]+", vibe.lower())[:3] or \
        re.findall(r"[a-z0-9]+", artists[0].lower())[:2] or ["mix"]
    return f"{'-'.join(words)}-{random.randint(1, 99):02d}"


def _to_cell(x: float, y: float) -> dict:
    cx = round((x - _B["xmin"]) / (_B["xmax"] - _B["xmin"]) * (_W - 1))
    cy = round((y - _B["ymin"]) / (_B["ymax"] - _B["ymin"]) * (_H - 1))
    return {"cx": int(min(max(cx, 0), _W - 1)), "cy": int(min(max(cy, 0), _H - 1))}


def _track_dict(i: int, why: str = "") -> dict:
    r = rs.df.loc[i]
    return {"track_id": r["track_id"], "track": r["track_name"], "artist": r["artists"],
            "genre": r["track_genre"], "cluster": int(r["cluster"]), "score": 0.0, "why": why,
            "x": float(r["x"]), "y": float(r["y"]),
            "spotify_url": "https://open.spotify.com/search/"
                           + f"{r['track_name']} {r['_primary']}".replace(" ", "%20")}


def _new_mix_id() -> str:
    return "mix_" + secrets.token_hex(8)


_taste = Taste(rs, _row_by_id, _to_cell)


def _person(username: str) -> dict:
    row = db.user_by_name((username or "").strip().lower())
    if not row:
        raise HTTPException(404, "no one by that name")
    return {"id": row["id"], "username": row["username"], "created_at": row["created_at"]}


def _taste_of(user_id: int, as_viewer: int) -> dict:
    """Profile from what the viewer is allowed to see: all mixes for yourself,
    only public mixes for anyone else. Hearted songs always count (they're shown
    as public on your profile)."""
    mixes = db.list_mixes(user_id, public_only=(user_id != as_viewer))
    return _taste.profile(mixes, db.list_likes(user_id))


# ---- request bodies ----------------------------------------------------------
class Credentials(BaseModel):
    username: str = Field(max_length=40)
    password: str = Field(max_length=200)


class RecRequest(BaseModel):
    mode: Literal["artists", "fresh"] = "fresh"
    artists: list[str] = Field(min_length=1, max_length=10)
    vibe: str = Field(default="", max_length=300)
    freshness: float = Field(default=0.5, ge=0.0, le=1.0)


class MoodRequest(BaseModel):
    text: str = Field(max_length=300)


class MixPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    is_public: bool | None = None


class AddTrack(BaseModel):
    track: str = Field(max_length=200)
    artist: str = Field(max_length=200)
    genre: str = Field(default="", max_length=60)


class TuneRequest(BaseModel):
    track_id: str = Field(max_length=40)
    action: Literal["like", "skip", "unlike", "unskip"]


class LikeRequest(BaseModel):
    track_id: str = Field(max_length=40)
    liked: bool = True


class ImportRequest(BaseModel):
    mixes: list[dict] = Field(max_length=50)


# ---- accounts --------------------------------------------------------------------
@app.post("/api/auth/signup")
def signup(body: Credentials, request: Request, response: Response):
    return auth.signup(db, request, response, body.username, body.password)


@app.post("/api/auth/login")
def login(body: Credentials, request: Request, response: Response):
    return auth.login(db, request, response, body.username, body.password)


@app.post("/api/auth/logout")
def logout(request: Request, response: Response):
    auth.logout(db, request, response)
    return {"ok": True}


@app.get("/api/auth/me")
def me(request: Request):
    return auth.require_user(db, request)


# ---- catalog -----------------------------------------------------------------------
@app.get("/api/artists")
def artists():
    return [{"name": a["name"], "genre": a["genre"],
             "image": _img_map.get(a["name"])} for a in _grid]


@app.get("/api/artists/search")
def artist_search(q: str = "", limit: int = 40):
    q = q.strip().lower()[:60]
    if len(q) < 2:
        return []
    hit = _all_artists[_all_artists["_lc"].str.contains(q, regex=False)].copy()
    hit["_starts"] = hit["_lc"].str.startswith(q)
    hit = hit.sort_values(["_starts", "_rank"], ascending=False).head(min(limit, 60))
    return [{"name": r.name, "genre": r.genre, "tracks": int(r.tracks),
             "image": _img_map.get(r.name)} for r in hit.itertuples()]


@app.post("/api/mood")
def mood(req: MoodRequest):
    return _mood.parse(req.text)


# ---- playlists -----------------------------------------------------------------------
@app.post("/api/recommend")
def recommend(req: RecRequest, request: Request):
    user = auth.require_user(db, request)
    if db.count_mixes(user["id"]) >= MAX_MIXES:
        raise HTTPException(400, f"your stash is full ({MAX_MIXES} mixes), delete a few first")
    parsed = _mood.parse(req.vibe) if req.vibe.strip() else None
    try:
        if req.mode == "artists":
            out = rs.recommend_artists(req.artists, parsed)
        else:
            out = rs.recommend_fresh(req.artists, parsed, req.freshness)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    m = out["meters"]
    badge = ("vinyl" if req.mode == "artists" else
             "spark" if req.freshness >= 0.67 else "moon" if m["calm"] >= 0.6 else "cloud")
    data = {
        "artists": req.artists, "moodText": req.vibe.strip(), "mood": parsed,
        "freshness": out.get("freshness"), "lanes": out.get("lanes"),
        "yourGenres": out.get("your_genres"), "short": out.get("short", False),
        "tracks": out["playlist"],
        "meters": {k: int(round(v * 5)) for k, v in m.items()}, "metersRaw": m,
        "mainstream": out["mainstream"], "archetype": out["archetype"],
        "cluster": out["cluster"],
        "orbitPos": _to_cell(out["orbit_xy"]["x"], out["orbit_xy"]["y"]),
        "folderStyle": {"color": _COLORS[out["cluster"] % len(_COLORS)],
                        "sticker": _sticker(parsed), "badge": badge},
    }
    return db.add_mix(user["id"], _new_mix_id(), _mix_name(req.vibe, req.artists),
                      out["mode"], data)


@app.get("/api/mixes")
def my_mixes(request: Request):
    return db.list_mixes(auth.require_user(db, request)["id"])


@app.patch("/api/mixes/{mix_id}")
def edit_mix(mix_id: str, body: MixPatch, request: Request):
    user = auth.require_user(db, request)
    mix = db.update_mix(user["id"], mix_id, name=body.name.strip() if body.name else None,
                        is_public=body.is_public)
    if not mix:
        raise HTTPException(404, "mix not found")
    return mix


@app.delete("/api/mixes/{mix_id}")
def delete_mix(mix_id: str, request: Request):
    user = auth.require_user(db, request)
    if not db.delete_mix(user["id"], mix_id):
        raise HTTPException(404, "mix not found")
    return {"ok": True}


@app.post("/api/mixes/{mix_id}/tracks")
def add_track(mix_id: str, body: AddTrack, request: Request):
    user = auth.require_user(db, request)
    mix = db.get_mix(user["id"], mix_id)
    if not mix:
        raise HTTPException(404, "mix not found")
    tracks = mix.get("tracks", [])
    if len(tracks) >= MAX_TRACKS_PER_MIX:
        raise HTTPException(400, "this mix is full")
    i = _find_song(body.artist, body.track)
    if i is None:
        raise HTTPException(404, "couldn't find that song in the catalog")
    t = _track_dict(int(i), "found drifting on the orbit map")
    if any(x.get("track_id") == t["track_id"] for x in tracks):
        raise HTTPException(409, f'"{t["track"]}" is already in {mix["name"]}')
    data = {k: v for k, v in mix.items() if k not in ("id", "name", "createdAt", "mode", "isPublic")}
    data["tracks"] = tracks + [t]
    return db.update_mix(user["id"], mix_id, data=data)


@app.post("/api/mixes/{mix_id}/tune")
def tune_mix(mix_id: str, body: TuneRequest, request: Request):
    """Live learning: every heart / skip updates the mix's feedback and re-runs the
    recommender with it (Rocchio feedback, see src/recommend.py). Hearted songs stay
    in place, skipped songs are swapped out, other songs stay only if they still rank."""
    user = auth.require_user(db, request)
    mix = db.get_mix(user["id"], mix_id)
    if not mix:
        raise HTTPException(404, "mix not found")
    if mix.get("mode") not in ("artists", "fresh") or not mix.get("artists"):
        raise HTTPException(400, "this mix can't be tuned (it was imported from an old version)")
    if body.track_id not in _row_by_id:
        raise HTTPException(404, "unknown song")
    fb = mix.get("feedback") or {"liked": [], "disliked": []}
    liked, skipped = list(fb.get("liked", [])), list(fb.get("disliked", []))
    tid = body.track_id
    liked = [t for t in liked if t != tid]
    skipped = [t for t in skipped if t != tid]
    if body.action == "like":
        liked.append(tid)
    elif body.action == "skip":
        skipped.append(tid)
    # hearts in your own mix are hearts everywhere
    if body.action in ("like", "unlike"):
        r = rs.df.loc[_row_by_id[tid]]
        db.set_like(user["id"], tid, body.action == "like",
                    {"track": r["track_name"], "artist": r["artists"], "genre": r["track_genre"]})
    fb = {"liked": liked[-30:], "disliked": skipped[-60:]}

    tracks = mix.get("tracks") or []
    parsed = _mood.parse(mix.get("moodText") or "") if (mix.get("moodText") or "").strip() else None
    k = len(tracks) + 10
    try:
        if mix["mode"] == "artists":
            out = rs.recommend_artists(mix["artists"], parsed, k=k, feedback=fb)
        else:
            out = rs.recommend_fresh(mix["artists"], parsed, mix.get("freshness") or 0.5, k=k, feedback=fb)
    except ValueError as e:
        raise HTTPException(400, str(e))

    ranked = out["playlist"]
    ranked_ids = {t["track_id"] for t in ranked[:len(tracks)]}
    current_ids = {t["track_id"] for t in tracks}
    fill = [t for t in ranked if t["track_id"] not in current_ids and t["track_id"] not in skipped]
    new_tracks, fresh_ids = [], []
    for t in tracks:
        t_id = t.get("track_id")
        keep = t_id in liked or (t_id not in skipped and t_id in ranked_ids)
        if keep or not fill:
            if t_id in skipped and not fill:
                continue                         # nothing to swap in: just drop it
            new_tracks.append(t | ({"why": "you hearted this"} if t_id in liked else {}))
        else:
            nt = fill.pop(0)
            nt["why"] = "learned from your hearts · " + nt["why"]
            new_tracks.append(nt)
            fresh_ids.append(nt["track_id"])

    data = {k2: v for k2, v in mix.items() if k2 not in ("id", "name", "createdAt", "mode", "isPublic")}
    learned = out.get("learned") or []
    data.update({"tracks": new_tracks, "feedback": fb, "learned": learned,
                 "tuneRounds": int(mix.get("tuneRounds") or 0) + 1})
    saved = db.update_mix(user["id"], mix_id, data=data)
    return saved | {"changed": fresh_ids}


@app.post("/api/mixes/import")
def import_mixes(body: ImportRequest, request: Request):
    """One-time move of a stash that used to live only in this browser."""
    user = auth.require_user(db, request)
    room = MAX_MIXES - db.count_mixes(user["id"])
    done = 0
    for raw in body.mixes[:max(room, 0)]:
        tracks = []
        for t in (raw.get("tracks") or [])[:MAX_TRACKS_PER_MIX]:
            tid = str(t.get("track_id") or "")
            if tid in _row_by_id:
                tracks.append(_track_dict(int(_row_by_id[tid]), str(t.get("why") or "")[:200]))
        if not tracks:
            continue
        name = str(raw.get("name") or "imported mix")[:60]
        created = raw.get("createdAt")
        created = float(created) / 1000 if isinstance(created, (int, float)) and created > 0 else time.time()
        idx = np.array([_row_by_id[t["track_id"]] for t in tracks])
        cl = int(rs.df.loc[idx, "cluster"].mode().iloc[0])
        data = {"artists": [str(a)[:100] for a in (raw.get("artists") or [])][:10],
                "moodText": str(raw.get("moodText") or "")[:300], "tracks": tracks,
                "archetype": rs.cluster_names.get(cl, f"Cluster {cl}"), "cluster": cl,
                "orbitPos": _to_cell(float(rs.df.loc[idx, "x"].mean()), float(rs.df.loc[idx, "y"].mean())),
                "folderStyle": {"color": _COLORS[cl % len(_COLORS)], "sticker": "sun", "badge": "vinyl"}}
        db.add_mix(user["id"], _new_mix_id(), name, "imported", data, created_at=min(created, time.time()))
        done += 1
    return {"imported": done}


@app.get("/api/likes")
def my_likes(request: Request):
    return db.list_likes(auth.require_user(db, request)["id"])


@app.post("/api/likes")
def like(body: LikeRequest, request: Request):
    user = auth.require_user(db, request)
    i = _row_by_id.get(body.track_id)
    if i is None:
        raise HTTPException(404, "unknown song")
    r = rs.df.loc[i]
    db.set_like(user["id"], body.track_id, body.liked,
                {"track": r["track_name"], "artist": r["artists"], "genre": r["track_genre"]})
    return {"ok": True, "liked": body.liked}


def _asset_version() -> str:
    """Changes whenever any script / stylesheet changes, so browsers can't keep
    running an old cached copy after an update."""
    newest = max(f.stat().st_mtime_ns for d in ("js", "css") for f in (STATIC / d).iterdir())
    return format(newest // 1_000_000, "x")


@app.get("/", include_in_schema=False)
@app.get("/index.html", include_in_schema=False)
def index():
    html = (STATIC / "index.html").read_text(encoding="utf-8").replace("__V__", _asset_version())
    return Response(html, media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-cache"})


@app.middleware("http")
async def revalidate_static(request: Request, call_next):
    """Make browsers re-check UI files on every load (cheap 304 if unchanged), so an
    updated app never runs with a stale cached script."""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


# ---- people ------------------------------------------------------------------------
@app.get("/api/people")
def people(request: Request, q: str = ""):
    me = auth.require_user(db, request)
    q = re.sub(r"[^a-z0-9_.]", "", q.strip().lower())[:20]
    out = []
    for u in db.find_users(q, limit=30):
        out.append({"username": u["username"], "mixes": u["mixes"],
                    "joined": int(u["created_at"] * 1000), "isMe": u["id"] == me["id"]})
    return out


@app.get("/api/people/{username}")
def person(username: str, request: Request):
    me = auth.require_user(db, request)
    p = _person(username)
    is_me = p["id"] == me["id"]
    mixes = db.list_mixes(p["id"], public_only=not is_me)
    prof = _taste.public(_taste_of(p["id"], me["id"]))
    likes = db.list_likes(p["id"])
    return {
        "username": p["username"], "joined": int(p["created_at"] * 1000), "isMe": is_me,
        "taste": prof, "likes": len(likes),
        "recentHearts": [{"track": l["track"], "artist": l["artist"]} for l in likes[:5]],
        "mixes": [{k: m.get(k) for k in ("id", "name", "createdAt", "mode", "isPublic",
                                          "moodText", "folderStyle", "archetype")}
                  | {"songs": len(m.get("tracks") or [])} for m in mixes],
    }


@app.get("/api/people/{username}/mixes/{mix_id}")
def person_mix(username: str, mix_id: str, request: Request):
    me = auth.require_user(db, request)
    p = _person(username)
    mix = db.visible_mix(p["id"], mix_id, me["id"])
    if not mix:
        raise HTTPException(404, "that mix is private or gone")
    return mix | {"owner": p["username"]}


@app.get("/api/compare/{username}")
def compare(username: str, request: Request):
    me = auth.require_user(db, request)
    p = _person(username)
    if p["id"] == me["id"]:
        raise HTTPException(400, "that's you! pick someone else to compare with")
    mine = _taste_of(me["id"], me["id"])
    theirs = _taste_of(p["id"], me["id"])
    base = {"me": me["username"], "them": p["username"],
            "meTaste": _taste.public(mine), "themTaste": _taste.public(theirs)}
    if mine["empty"] or theirs["empty"]:
        who = "you" if mine["empty"] else p["username"]
        return base | {"empty": True,
                       "reason": f"{who} need{'' if who == 'you' else 's'} at least one public mix or hearted song first"}
    my_ids = {t.get("track_id") for m in db.list_mixes(me["id"]) for t in m.get("tracks") or []}
    my_ids |= {l["track_id"] for l in db.list_likes(me["id"])}
    return base | {"empty": False} | _taste.compare(mine, theirs, my_ids)


app.mount("/", StaticFiles(directory=str(STATIC), html=True), name="static")
