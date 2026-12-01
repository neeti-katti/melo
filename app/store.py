"""
SQLite storage for accounts, sessions, saved mixes and liked songs.

The database lives OUTSIDE the project folder by default
(%LOCALAPPDATA%/melo/melo.db, or ~/.melo/melo.db), because the project sits in a
OneDrive folder and cloud-syncing a live SQLite file can lock or corrupt it.
Override with the MELO_DB environment variable.

Tables
  users     id, username (unique, case-insensitive), pw_hash (bcrypt), created_at
  sessions  token_hash (sha256 of the cookie token), user_id, created_at, expires_at
  mixes     id, user_id, name, created_at, mode, is_public, data (JSON: tracks etc.)
  likes     user_id, track_id, track, artist, genre, created_at
"""
from __future__ import annotations
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path


def default_db_path() -> Path:
    if os.environ.get("MELO_DB"):
        return Path(os.environ["MELO_DB"])
    base = os.environ.get("LOCALAPPDATA")
    return (Path(base) / "melo" if base else Path.home() / ".melo") / "melo.db"


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id          INTEGER PRIMARY KEY,
  username    TEXT NOT NULL UNIQUE COLLATE NOCASE,
  pw_hash     BLOB NOT NULL,
  created_at  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash  TEXT PRIMARY KEY,
  user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at  REAL NOT NULL,
  expires_at  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS mixes (
  id          TEXT PRIMARY KEY,
  user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name        TEXT NOT NULL,
  created_at  REAL NOT NULL,
  mode        TEXT,
  is_public   INTEGER NOT NULL DEFAULT 1,
  data        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS mixes_user ON mixes(user_id, created_at DESC);
CREATE TABLE IF NOT EXISTS likes (
  user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  track_id    TEXT NOT NULL,
  track       TEXT, artist TEXT, genre TEXT,
  created_at  REAL NOT NULL,
  PRIMARY KEY (user_id, track_id)
);
"""


class Store:
    def __init__(self, path: Path | None = None):
        self.path = Path(path or default_db_path())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def _db(self):
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys = ON")
        try:
            yield c
            c.commit()
        finally:
            c.close()

    # ---- users ------------------------------------------------------------------
    def create_user(self, username: str, pw_hash: bytes) -> dict | None:
        try:
            with self._db() as c:
                cur = c.execute("INSERT INTO users (username, pw_hash, created_at) VALUES (?,?,?)",
                                (username, pw_hash, time.time()))
                return {"id": cur.lastrowid, "username": username}
        except sqlite3.IntegrityError:
            return None  # username taken

    def user_by_name(self, username: str) -> sqlite3.Row | None:
        with self._db() as c:
            return c.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()

    def find_users(self, q: str = "", limit: int = 30) -> list[dict]:
        """Username search (prefix matches first), or newest members when q is empty.
        Includes how many PUBLIC mixes each person has."""
        sql = """SELECT u.id, u.username, u.created_at,
                        (SELECT COUNT(*) FROM mixes m WHERE m.user_id = u.id AND m.is_public = 1) AS mixes
                 FROM users u"""
        with self._db() as c:
            if q:
                esc = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                rows = c.execute(sql + """ WHERE u.username LIKE ? ESCAPE '\\'
                                 ORDER BY (u.username LIKE ? ESCAPE '\\') DESC, u.username LIMIT ?""",
                                 (f"%{esc}%", f"{esc}%", limit))
            else:
                rows = c.execute(sql + " ORDER BY u.created_at DESC LIMIT ?", (limit,))
            return [dict(r) for r in rows]

    # ---- sessions -----------------------------------------------------------------
    def add_session(self, token_hash: str, user_id: int, ttl: float) -> None:
        now = time.time()
        with self._db() as c:
            c.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
            c.execute("INSERT INTO sessions VALUES (?,?,?,?)", (token_hash, user_id, now, now + ttl))

    def session_user(self, token_hash: str) -> dict | None:
        with self._db() as c:
            r = c.execute("""SELECT u.id, u.username FROM sessions s JOIN users u ON u.id = s.user_id
                             WHERE s.token_hash = ? AND s.expires_at > ?""",
                          (token_hash, time.time())).fetchone()
            return dict(r) if r else None

    def drop_session(self, token_hash: str) -> None:
        with self._db() as c:
            c.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))

    # ---- mixes ----------------------------------------------------------------------
    @staticmethod
    def _mix(r: sqlite3.Row) -> dict:
        d = json.loads(r["data"])
        d.update({"id": r["id"], "name": r["name"], "createdAt": int(r["created_at"] * 1000),
                  "mode": r["mode"], "isPublic": bool(r["is_public"])})
        return d

    def count_mixes(self, user_id: int) -> int:
        with self._db() as c:
            return c.execute("SELECT COUNT(*) FROM mixes WHERE user_id = ?", (user_id,)).fetchone()[0]

    def add_mix(self, user_id: int, mix_id: str, name: str, mode: str | None, data: dict,
                is_public: bool = True, created_at: float | None = None) -> dict:
        with self._db() as c:
            c.execute("INSERT INTO mixes VALUES (?,?,?,?,?,?,?)",
                      (mix_id, user_id, name, created_at or time.time(), mode, int(is_public),
                       json.dumps(data, ensure_ascii=False)))
            return self._mix(c.execute("SELECT * FROM mixes WHERE id = ?", (mix_id,)).fetchone())

    def list_mixes(self, user_id: int, public_only: bool = False) -> list[dict]:
        q = "SELECT * FROM mixes WHERE user_id = ?" + (" AND is_public = 1" if public_only else "")
        with self._db() as c:
            return [self._mix(r) for r in c.execute(q + " ORDER BY created_at DESC", (user_id,))]

    def get_mix(self, user_id: int, mix_id: str) -> dict | None:
        with self._db() as c:
            r = c.execute("SELECT * FROM mixes WHERE id = ? AND user_id = ?", (mix_id, user_id)).fetchone()
            return self._mix(r) if r else None

    def visible_mix(self, owner_id: int, mix_id: str, viewer_id: int) -> dict | None:
        """A mix as seen by `viewer_id`: always for the owner, else only if public."""
        with self._db() as c:
            r = c.execute("SELECT * FROM mixes WHERE id = ? AND user_id = ? AND (is_public = 1 OR user_id = ?)",
                          (mix_id, owner_id, viewer_id)).fetchone()
            return self._mix(r) if r else None

    def update_mix(self, user_id: int, mix_id: str, name: str | None = None,
                   is_public: bool | None = None, data: dict | None = None) -> dict | None:
        sets, args = [], []
        if name is not None:
            sets.append("name = ?"); args.append(name)
        if is_public is not None:
            sets.append("is_public = ?"); args.append(int(is_public))
        if data is not None:
            sets.append("data = ?"); args.append(json.dumps(data, ensure_ascii=False))
        if sets:
            with self._db() as c:
                c.execute(f"UPDATE mixes SET {', '.join(sets)} WHERE id = ? AND user_id = ?",
                          (*args, mix_id, user_id))
        return self.get_mix(user_id, mix_id)

    def delete_mix(self, user_id: int, mix_id: str) -> bool:
        with self._db() as c:
            return c.execute("DELETE FROM mixes WHERE id = ? AND user_id = ?",
                             (mix_id, user_id)).rowcount > 0

    # ---- likes ------------------------------------------------------------------------
    def set_like(self, user_id: int, track_id: str, liked: bool, meta: dict | None = None) -> None:
        with self._db() as c:
            if liked:
                m = meta or {}
                c.execute("""INSERT OR REPLACE INTO likes VALUES (?,?,?,?,?,?)""",
                          (user_id, track_id, m.get("track"), m.get("artist"), m.get("genre"), time.time()))
            else:
                c.execute("DELETE FROM likes WHERE user_id = ? AND track_id = ?", (user_id, track_id))

    def list_likes(self, user_id: int) -> list[dict]:
        with self._db() as c:
            return [dict(r) for r in c.execute(
                "SELECT track_id, track, artist, genre, created_at FROM likes WHERE user_id = ? "
                "ORDER BY created_at DESC", (user_id,))]
