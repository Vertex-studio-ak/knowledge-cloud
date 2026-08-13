"""Password hashing, JWT sessions, and API-key generation/verification.

Note on bcrypt: passlib 1.7.4 is incompatible with bcrypt 5.x (it reads
`bcrypt.__about__`, removed in 5.0) and rejects passwords over 72 bytes. We call
bcrypt directly and SHA-256 pre-hash the password, which both sidesteps the
72-byte limit and keeps full entropy for long passphrases.
"""
from __future__ import annotations

from typing import Optional

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from ..config import JWT_ALG, SECRET_KEY, SESSION_TTL_HOURS

BCRYPT_ROUNDS = 12
API_KEY_PREFIX = "kc_live_"


# --- passwords ------------------------------------------------------------
def _prepare(password: str) -> bytes:
    """SHA-256 -> base64 so any-length password fits bcrypt's 72-byte input."""
    return base64.b64encode(hashlib.sha256(password.encode("utf-8")).digest())


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_prepare(password), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(_prepare(password), password_hash.encode())
    except (ValueError, TypeError):
        return False


# --- session tokens -------------------------------------------------------
def create_session_token(user_id: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=SESSION_TTL_HOURS)).timestamp()),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=JWT_ALG)


def decode_session_token(token: str) -> Optional[str]:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[JWT_ALG])
        return payload.get("sub")
    except jwt.PyJWTError:
        return None


# --- API keys -------------------------------------------------------------
def generate_api_key() -> tuple[str, str, str]:
    """Return (plaintext, prefix, sha256_hash). Plaintext is shown once, never stored."""
    raw = secrets.token_urlsafe(32)                 # 256 bits of entropy
    plaintext = f"{API_KEY_PREFIX}{raw}"
    return plaintext, plaintext[:16], hash_api_key(plaintext)


def hash_api_key(plaintext: str) -> str:
    return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()


def api_keys_match(candidate_hash: str, stored_hash: str) -> bool:
    return hmac.compare_digest(candidate_hash, stored_hash)
