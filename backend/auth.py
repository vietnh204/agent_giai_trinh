"""Password hashing and signed session cookies (stdlib only)."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time

from fastapi import HTTPException, Request, status

from backend.config import get_settings
from backend.db import session_scope
from backend.db.models import UserORM

_settings = get_settings()
# A key of only "_" is the unfilled .env.example placeholder.
# shortcut: random per-process key logs everyone out on restart; set SESSION_SECRET_KEY when deploying.
_SECRET = (_settings.session_secret_key.strip("_") and _settings.session_secret_key) or secrets.token_hex(32)

_SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_hex, digest_hex = stored.split("$")
        digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), **_SCRYPT)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest.hex(), digest_hex)


def _sign(payload: str) -> str:
    return hmac.new(_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()


def make_session_token(user_ref: str, max_age: int | None = None) -> str:
    expiry = int(time.time()) + (max_age or _settings.session_max_age_seconds)
    payload = f"{user_ref}|{expiry}"
    return f"{payload}|{_sign(payload)}"


def read_session_token(token: str | None) -> str | None:
    """Return the user_ref of a valid, unexpired token, else None."""
    if not token:
        return None
    try:
        user_ref, expiry, sig = token.rsplit("|", 2)
        expired = int(expiry) < time.time()
    except ValueError:
        return None
    if expired or not hmac.compare_digest(sig, _sign(f"{user_ref}|{expiry}")):
        return None
    return user_ref


def optional_user(request: Request) -> UserORM | None:
    user_ref = read_session_token(request.cookies.get(_settings.session_cookie_name))
    if not user_ref:
        return None
    with session_scope() as session:
        return session.query(UserORM).filter_by(user_ref=user_ref).first()


def current_user(request: Request) -> UserORM:
    user = optional_user(request)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Chưa đăng nhập")
    return user
