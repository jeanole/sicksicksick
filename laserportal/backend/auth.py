"""Users, sessions, roles (spec section 8) and the station check."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sqlite3
import threading
import time
from typing import Dict, Optional

from .db import Database

ROLES = ("viewer", "operator", "admin")
ROLE_RANK = {r: i for i, r in enumerate(ROLES)}
ITERATIONS = 200_000
LAST_SEEN_EVERY = 60.0  # seconds between writes of a session's last_seen


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return "pbkdf2_sha256$%d$%s$%s" % (ITERATIONS, salt.hex(), digest.hex())


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt, digest = stored.split("$")
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    calc = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iterations))
    return hmac.compare_digest(calc.hex(), digest)


# Checked against when the user name is unknown (same cost as a real check; matches no password).
_DUMMY_HASH = "pbkdf2_sha256$%d$%s$%s" % (ITERATIONS, "00" * 16, "00" * 32)


class TooManyAttempts(Exception):
    """Too many wrong passwords from this PC just now."""


def has_role(user: Dict, role: str) -> bool:
    return ROLE_RANK[user["role"]] >= ROLE_RANK[role]


class Auth:
    def __init__(self, db: Database, session_hours: float):
        self.db = db
        self.session_seconds = session_hours * 3600
        self._fails: Dict = {}
        self._fails_lock = threading.Lock()

    def create_user(self, username: str, password: str, role: str, language: str = "de",
                    by: Optional[str] = None) -> int:
        """BY: who creates the user, for the change log (the password is never logged)."""
        from .changelog import log_change

        if role not in ROLES:
            raise ValueError("role must be one of %s" % ", ".join(ROLES))
        if language not in ("de", "en"):  # the screens and messages exist in these two only
            raise ValueError("language must be de or en")
        if len(password) < 8:
            raise ValueError("password must have at least 8 characters")
        with self.db.connect() as conn:
            if conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
                raise ValueError("user %s exists already" % username)
            cur = conn.execute(
                "INSERT INTO users (username, password_hash, role, language) VALUES (?, ?, ?, ?)",
                (username, hash_password(password), role, language),
            )
            log_change(conn, by or "system", "user", username, "create", None,
                       {"role": role, "language": language, "active": True})
            return cur.lastrowid

    # Wrong passwords: after this many within FAIL_WINDOW seconds, from one PC for one user name (or
    # from one PC in all), further tries wait until the window has passed (TooManyAttempts).
    FAIL_WINDOW = 60.0
    FAILS_PER_USER = 5
    FAILS_PER_CLIENT = 20

    def _recent_fails(self, key) -> list:
        now = time.time()
        fails = [t for t in self._fails.get(key, []) if now - t < self.FAIL_WINDOW]
        if fails:
            self._fails[key] = fails
        else:
            self._fails.pop(key, None)
        return fails

    def check_rate(self, username: str, client: str) -> None:
        with self._fails_lock:
            if (len(self._recent_fails((client, username.lower()))) >= self.FAILS_PER_USER
                    or len(self._recent_fails((client, None))) >= self.FAILS_PER_CLIENT):
                raise TooManyAttempts()

    def _failed(self, username: str, client: str) -> None:
        with self._fails_lock:
            now = time.time()
            for key in ((client, username.lower()), (client, None)):
                self._fails.setdefault(key, []).append(now)
            if len(self._fails) > 10000:  # many PCs or names: keep memory bounded
                self._fails.clear()

    def login(self, username: str, password: str, client: str = "") -> Optional[str]:
        self.check_rate(username, client)
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE username = ? AND active = 1", (username,)).fetchone()
            # An unknown name costs the same hashing time as a known one: the answer time must not
            # tell which user names exist.
            ok = verify_password(password, row["password_hash"] if row is not None else _DUMMY_HASH)
            if row is None or not ok:
                self._failed(username, client)
                return None
            token = secrets.token_urlsafe(32)
            now = time.time()
            conn.execute("INSERT INTO sessions VALUES (?, ?, ?, ?)", (token, row["id"], now, now))
            return token

    def logout(self, token: str) -> None:
        with self.db.connect() as conn:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))

    def user_for(self, token: Optional[str]) -> Optional[Dict]:
        if not token:
            return None
        now = time.time()
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT u.id, u.username, u.role, u.language, s.last_seen FROM sessions s "
                "JOIN users u ON u.id = s.user_id WHERE s.token = ? AND u.active = 1",
                (token,),
            ).fetchone()
            if row is None:
                return None
            if now - row["last_seen"] > self.session_seconds:
                conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
                return None
            # Signing in is a read: the time last seen is written at most once a minute, and never
            # waited for. A long write (a big CSV import) must not hold up every request, Stop included.
            if now - row["last_seen"] > LAST_SEEN_EVERY:
                try:
                    conn.execute("PRAGMA busy_timeout = 100")
                    conn.execute("UPDATE sessions SET last_seen = ? WHERE token = ?", (now, token))
                    conn.commit()
                except sqlite3.OperationalError:  # locked: next time
                    conn.rollback()
            return {"id": row["id"], "username": row["username"], "role": row["role"], "language": row["language"]}
