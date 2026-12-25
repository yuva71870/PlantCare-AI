"""Lightweight authentication helpers using Python's standard library.

Uses PBKDF2-HMAC-SHA256 password hashing and HMAC-SHA256 signed bearer tokens
so no external auth dependency is required.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from fastapi import Header, HTTPException

from features import connect


TOKEN_TTL_SECONDS = 7 * 24 * 3600


def _secret_key() -> bytes:
    configured = os.getenv("PLANTCARE_AUTH_SECRET", "").strip()
    if configured:
        return configured.encode("utf-8")
    # Stable per-process fallback when no env secret is configured.
    return _DEFAULT_SECRET


_DEFAULT_SECRET = secrets.token_bytes(32)


def init_auth_table():
    with connect() as con:
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, expected = stored_hash.split("$", 1)
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return hmac.compare_digest(digest, expected)


def create_access_token(user_id: int, username: str) -> str:
    payload = {
        "sub": user_id,
        "username": username,
        "exp": int(time.time()) + TOKEN_TTL_SECONDS,
    }
    raw = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
    sig = hmac.new(_secret_key(), raw.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def decode_access_token(token: str) -> dict:
    try:
        raw, sig = token.split(".", 1)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid authentication token.") from exc
    expected = hmac.new(_secret_key(), raw.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        raise HTTPException(status_code=401, detail="Invalid authentication signature.")
    try:
        payload = json.loads(base64.urlsafe_b64decode(raw.encode("ascii")).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Malformed authentication token.") from exc
    if payload.get("exp", 0) < int(time.time()):
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")
    return payload


def get_optional_user(authorization: str | None = Header(default=None)) -> dict | None:
    """Return the authenticated user dict if a Bearer token is supplied, else None."""
    if not authorization:
        return None
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Use Bearer token authentication.")
    token = authorization.split(" ", 1)[1].strip()
    payload = decode_access_token(token)
    with connect() as con:
        row = con.execute("SELECT id, username, email, created_at FROM users WHERE id=?", (payload["sub"],)).fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="User account no longer exists.")
    return dict(row)
