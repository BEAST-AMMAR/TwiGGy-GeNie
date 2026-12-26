"""Password hashing (argon2id) and opaque SHA-256 token utilities."""

from __future__ import annotations

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError, ValueError):
        return False


def generate_opaque_token(prefix: str = "tg") -> tuple[str, str]:
    """Return (plaintext_token, sha256_hash). Only the hash is stored in the DB."""
    raw = f"{prefix}_{secrets.token_urlsafe(32)}"
    return raw, hash_token(raw)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_confirmation_id() -> str:
    return f"cfm_{secrets.token_urlsafe(18)}"


def generate_share_code() -> str:
    return secrets.token_hex(4).upper()
