"""Users, sessions, roles (spec section 8) and the station check."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from typing import Dict, Optional

from .db import Database

ROLES = ("viewer", "operator", "admin")
ROLE_RANK = {r: i for i, r in enumerate(ROLES)}
ITERATIONS = 200_000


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


def has_role(user: Dict, role: str) -> bool:
    return ROLE_RANK[user["role"]] >= ROLE_RANK[role]


class Auth:
    def __init__(self, db: Database, session_hours: float):
        self.db = db
        self.session_seconds = session_hours * 3600

    def create_user(self, username: str, password: str, role: str, language: str = "de",
                    by: Optional[str] = None) -> int:
        """BY: who creates the user, for the change log (the password is never logged)."""
        from .changelog import log_change

        if role not in ROLES:
            raise ValueError("role must be one of %s" % ", ".join(ROLES))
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

    def login(self, username: str, password: str) -> Optional[str]:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE username = ? AND active = 1", (username,)).fetchone()
            if row is None or not verify_password(password, row["password_hash"]):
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
            conn.execute("UPDATE sessions SET last_seen = ? WHERE token = ?", (now, token))
            return {"id": row["id"], "username": row["username"], "role": row["role"], "language": row["language"]}
