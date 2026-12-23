"""Cryptographic security utilities for passwords, JWTs, and HMAC signatures.

Security rationale:
- Passwords use Argon2id via `argon2-cffi`, which is memory-hard and resists GPU
  and ASIC brute-force attacks better than legacy SHA/bcrypt hashes.
- JWT access tokens carry minimal claims (`sub`, `role`, `exp`, `iat`, `jti`)
  and expire automatically.
- Audit log signatures use PyCA `cryptography`'s HMAC-SHA256 with constant-time
  verification (`hmac.verify`) to prevent timing side-channel leaks.
"""

import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, hmac

from core.config import get_settings

# Argon2id with safe OWASP-aligned defaults (time_cost=3, memory_cost=65536 KiB)
_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=2,
    hash_len=32,
    salt_len=16,
)


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password with Argon2id and a unique random salt."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a password against its stored Argon2id digest."""
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def create_access_token(
    *, subject: str, username: str, role: str, session_version: int
) -> tuple[str, int]:
    """Create a signed JWT access token. Returns (token, expires_in_seconds)."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires_delta = timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    expire_at = now + expires_delta

    payload: dict[str, Any] = {
        "sub": subject,
        "ver": session_version,
        "username": username,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int(expire_at.timestamp()),
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, int(expires_delta.total_seconds())


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token. Raises jwt.PyJWTError on failure."""
    settings = get_settings()
    return jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        options={"require": ["sub", "exp", "iat", "role"]},
    )


def sign_hmac_sha256(message: bytes, key_hex: str | None = None) -> str:
    """Compute an HMAC-SHA256 hex tag using PyCA cryptography.

    Why HMAC-SHA256: Binding each audit entry's SHA-256 hash with a server-side
    secret key prevents an attacker who gains database write access (without
    the server key) from silently rewriting and re-hashing the entire chain.
    """
    settings = get_settings()
    key = bytes.fromhex(key_hex or settings.AUDIT_SIGNING_KEY_HEX)
    h = hmac.HMAC(key, hashes.SHA256())
    h.update(message)
    return h.finalize().hex()


def verify_hmac_sha256(message: bytes, signature_hex: str, key_hex: str | None = None) -> bool:
    """Verify an HMAC-SHA256 hex tag in constant time using PyCA cryptography."""
    settings = get_settings()
    key = bytes.fromhex(key_hex or settings.AUDIT_SIGNING_KEY_HEX)
    try:
        sig_bytes = bytes.fromhex(signature_hex)
    except ValueError:
        return False

    h = hmac.HMAC(key, hashes.SHA256())
    h.update(message)
    try:
        h.verify(sig_bytes)
        return True
    except InvalidSignature:
        return False


def constant_time_equals(a: str, b: str) -> bool:
    """Compare two hex digests in constant time to avoid timing side-channels."""
    return secrets.compare_digest(a.encode("utf-8"), b.encode("utf-8"))
