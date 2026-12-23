"""AES-256-GCM authenticated encryption at rest for evidence files.

Security rationale:
- Evidence files are NEVER written to disk in plaintext.
- Each evidence file is encrypted with AES-256-GCM using the server master key
  (`EVIDENCE_MASTER_KEY_HEX`) and a fresh 96-bit (12-byte) cryptographic random
  nonce generated via `os.urandom(12)`. Never reuse a nonce with the same key.
- AES-GCM provides both confidentiality and an authentication tag: any single-bit
  modification to the ciphertext or nonce causes `InvalidTag` during decryption,
  proving storage tampering before hashing even runs.
- Decryption occurs strictly in memory; plaintext is never written back to disk.
- Stored filenames use generated UUIDs inside `settings.storage_path`, preventing
  path-traversal attacks from user-supplied filenames.
"""

import os
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from core.config import get_settings


class EvidenceDecryptionError(Exception):
    """Raised when AES-256-GCM authentication tag verification fails or file is missing."""
    pass


def _get_aesgcm() -> AESGCM:
    settings = get_settings()
    key_bytes = bytes.fromhex(settings.EVIDENCE_MASTER_KEY_HEX)
    return AESGCM(key_bytes)


def _resolve_safe_storage_path(relative_path: str) -> Path:
    """Resolve `relative_path` inside `settings.storage_path` and block path traversal."""
    settings = get_settings()
    base_dir = settings.storage_path
    target = (base_dir / relative_path).resolve()
    if not target.is_relative_to(base_dir):
        raise ValueError("Invalid evidence storage path (traversal detected)")
    return target


def encrypt_and_store_evidence(
    *,
    plaintext: bytes,
    evidence_id: str,
    associated_data: bytes | None = None,
) -> tuple[str, str]:
    """Encrypt `plaintext` with AES-256-GCM and store ciphertext on disk.

    Returns (relative_storage_path, nonce_hex).
    """
    aesgcm = _get_aesgcm()
    nonce = os.urandom(12)  # 96-bit NIST-recommended GCM nonce
    aad = associated_data if associated_data is not None else evidence_id.encode("utf-8")

    ciphertext = aesgcm.encrypt(nonce, plaintext, aad)

    relative_path = f"{evidence_id}.enc"
    target_path = _resolve_safe_storage_path(relative_path)
    target_path.write_bytes(ciphertext)

    return relative_path, nonce.hex()


def decrypt_evidence_in_memory(
    *,
    encrypted_file_path: str,
    nonce_hex: str,
    evidence_id: str,
    associated_data: bytes | None = None,
) -> bytes:
    """Read ciphertext from disk and decrypt in memory with AES-256-GCM.

    Raises EvidenceDecryptionError if the file is missing or the GCM
    authentication tag check fails (indicating tampering or corruption).
    """
    target_path = _resolve_safe_storage_path(encrypted_file_path)
    if not target_path.exists():
        raise EvidenceDecryptionError("Encrypted evidence blob not found on storage volume")

    ciphertext = target_path.read_bytes()
    try:
        nonce = bytes.fromhex(nonce_hex)
    except ValueError as exc:
        raise EvidenceDecryptionError("Malformed encryption nonce") from exc

    aesgcm = _get_aesgcm()
    aad = associated_data if associated_data is not None else evidence_id.encode("utf-8")
    try:
        return aesgcm.decrypt(nonce, ciphertext, aad)
    except InvalidTag as exc:
        raise EvidenceDecryptionError(
            "AES-256-GCM authentication tag verification failed: stored ciphertext was tampered or corrupted"
        ) from exc


def corrupt_encrypted_file_demo(*, encrypted_file_path: str) -> dict[str, str | int]:
    """DEMO ONLY: Flip bytes inside a stored encrypted `.enc` file to simulate storage tampering.

    Used during presentations to prove that both AES-GCM tag verification and
    cryptographic re-hashing reject modified evidence files.
    """
    target_path = _resolve_safe_storage_path(encrypted_file_path)
    if not target_path.exists():
        raise FileNotFoundError("Encrypted evidence file not found")

    data = bytearray(target_path.read_bytes())
    if len(data) == 0:
        raise ValueError("Encrypted evidence file is empty")

    # Flip bits near the middle of the ciphertext payload
    offset = len(data) // 2
    original_byte = data[offset]
    data[offset] = original_byte ^ 0xFF
    target_path.write_bytes(bytes(data))

    return {
        "file_path": encrypted_file_path,
        "modified_offset": offset,
        "original_byte_hex": f"{original_byte:02x}",
        "corrupted_byte_hex": f"{data[offset]:02x}",
    }
