"""
Accounts: password hashing, login sessions, and simple brute-force limits.

- Passwords are hashed with bcrypt (salted, slow by design); the plain password
  is never stored or logged.
- A login creates a random 256-bit session token. The browser gets it in an
  HttpOnly cookie (JavaScript can't read it); the database only stores its
  SHA-256 hash, so a leaked database can't be used to log in.
- Failed logins are rate-limited per (IP, username); sign-ups per IP.
"""
from __future__ import annotations
import hashlib
import os
import re
import secrets
import time
from collections import defaultdict, deque

import bcrypt
from fastapi import HTTPException, Request, Response

from app.store import Store

COOKIE = "melo_sid"
# on a real HTTPS deployment (Render) set MELO_SECURE_COOKIES=1 so the session cookie
# is only ever sent over HTTPS; left off for http://localhost development
SECURE_COOKIES = os.environ.get("MELO_SECURE_COOKIES") == "1"
SESSION_TTL = 30 * 24 * 3600            # 30 days
USERNAME_RE = re.compile(r"^[a-z0-9_.]{3,20}$")
PW_MIN, PW_MAX_BYTES = 8, 72            # bcrypt only reads the first 72 bytes
LOGIN_FAILS, LOGIN_WINDOW = 5, 300      # 5 wrong passwords / 5 min per (ip, user)
SIGNUPS, SIGNUP_WINDOW = 30, 600        # 30 new accounts / 10 min per ip (expo-friendly)
_DUMMY_HASH = bcrypt.hashpw(b"not-a-real-password", bcrypt.gensalt())


class Limiter:
    def __init__(self, limit: int, window: float):
        self.limit, self.window = limit, window
        self.hits: dict[str, deque] = defaultdict(deque)

    def blocked(self, key: str) -> bool:
        q, now = self.hits[key], time.time()
        while q and q[0] < now - self.window:
            q.popleft()
        return len(q) >= self.limit

    def hit(self, key: str) -> None:
        self.hits[key].append(time.time())

    def clear(self, key: str) -> None:
        self.hits.pop(key, None)


login_limiter = Limiter(LOGIN_FAILS, LOGIN_WINDOW)
signup_limiter = Limiter(SIGNUPS, SIGNUP_WINDOW)


def _ip(request: Request) -> str:
    return request.client.host if request.client else "?"


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def clean_username(raw: str) -> str:
    u = (raw or "").strip().lower()
    if not USERNAME_RE.match(u):
        raise HTTPException(400, "username: 3-20 characters, letters, numbers, _ or .")
    return u


def check_password(pw: str, username: str) -> bytes:
    b = (pw or "").encode("utf-8")
    if len(pw or "") < PW_MIN:
        raise HTTPException(400, f"password needs at least {PW_MIN} characters")
    if len(b) > PW_MAX_BYTES:
        raise HTTPException(400, "password is too long (max 72 bytes)")
    if pw.strip().lower() == username:
        raise HTTPException(400, "password can't be your username")
    return b


def _start_session(store: Store, response: Response, user_id: int) -> None:
    token = secrets.token_urlsafe(32)
    store.add_session(_token_hash(token), user_id, SESSION_TTL)
    response.set_cookie(COOKIE, token, max_age=SESSION_TTL, httponly=True,
                        samesite="lax", path="/", secure=SECURE_COOKIES)


def signup(store: Store, request: Request, response: Response,
           username: str, password: str) -> dict:
    ip = _ip(request)
    if signup_limiter.blocked(ip):
        raise HTTPException(429, "too many new accounts from here, try again in a few minutes")
    u = clean_username(username)
    pw = check_password(password, u)
    user = store.create_user(u, bcrypt.hashpw(pw, bcrypt.gensalt()))
    if not user:
        raise HTTPException(409, "that username is taken")
    signup_limiter.hit(ip)
    _start_session(store, response, user["id"])
    return user


def login(store: Store, request: Request, response: Response,
          username: str, password: str) -> dict:
    u = (username or "").strip().lower()
    key = f"{_ip(request)}|{u}"
    if login_limiter.blocked(key):
        raise HTTPException(429, "too many wrong tries, wait a few minutes")
    row = store.user_by_name(u) if USERNAME_RE.match(u) else None
    pw = (password or "").encode("utf-8")[:PW_MAX_BYTES]
    # always run bcrypt, so response time doesn't reveal whether the user exists
    ok = bcrypt.checkpw(pw, row["pw_hash"] if row else _DUMMY_HASH) and row is not None
    if not ok:
        login_limiter.hit(key)
        raise HTTPException(401, "wrong username or password")
    login_limiter.clear(key)
    _start_session(store, response, row["id"])
    return {"id": row["id"], "username": row["username"]}


def logout(store: Store, request: Request, response: Response) -> None:
    token = request.cookies.get(COOKIE)
    if token:
        store.drop_session(_token_hash(token))
    response.delete_cookie(COOKIE, path="/")


def current_user(store: Store, request: Request) -> dict | None:
    token = request.cookies.get(COOKIE)
    return store.session_user(_token_hash(token)) if token else None


def require_user(store: Store, request: Request) -> dict:
    user = current_user(store, request)
    if not user:
        raise HTTPException(401, "please log in")
    return user
