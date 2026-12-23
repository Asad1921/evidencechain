"""Cryptographic hashing utilities using Python standard library hashlib.

Security rationale:
SHA-256 and SHA-512 are computed together at evidence acquisition and during
integrity checks. Using two independent digests from Python's standard hashlib
avoids custom primitives and provides defense-in-depth verification.
"""

import hashlib


def sha256_bytes(data: bytes) -> str:
    """Return lowercase hexadecimal SHA-256 digest of `data`."""
    return hashlib.sha256(data).hexdigest()


def sha512_bytes(data: bytes) -> str:
    """Return lowercase hexadecimal SHA-512 digest of `data`."""
    return hashlib.sha512(data).hexdigest()


def compute_evidence_hashes(data: bytes) -> tuple[str, str]:
    """Compute both (sha256_hex, sha512_hex) over plaintext evidence bytes."""
    return sha256_bytes(data), sha512_bytes(data)
