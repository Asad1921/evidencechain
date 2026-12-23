"""Input validation and filename sanitization helpers.

Security rationale:
User-supplied filenames can contain path traversal sequences (`../`), null bytes,
or shell/OS metacharacters. We sanitize filenames for metadata display and NEVER
use user-supplied filenames when writing encrypted blobs to disk.
"""

import re
from pathlib import Path

from fastapi import HTTPException, status

from core.config import get_settings

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(raw_filename: str | None) -> str:
    """Strip directory paths and normalize a filename to safe ASCII characters."""
    if not raw_filename or "\x00" in raw_filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename",
        )

    # Extract only the final path component across both POSIX and Windows separators
    name_only = Path(raw_filename.replace("\\", "/")).name.strip()
    if not name_only or name_only in {".", ".."} or ".." in name_only:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename: path traversal characters are not permitted",
        )

    sanitized = _SAFE_FILENAME_RE.sub("_", name_only).strip("._")
    if not sanitized:
        sanitized = "evidence_file.bin"
    return sanitized[:200]


def validate_upload_file(filename: str | None, content: bytes) -> tuple[str, str]:
    """Validate file size, non-emptiness, and allowed extension.

    Returns (sanitized_filename, extension_lowercase).
    """
    settings = get_settings()
    clean_name = sanitize_filename(filename)

    if len(content) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded evidence file cannot be empty",
        )

    if len(content) > settings.MAX_UPLOAD_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_BYTES} bytes",
        )

    ext = Path(clean_name).suffix.lower()
    if ext not in settings.allowed_extensions_set:
        allowed_str = ", ".join(sorted(settings.allowed_extensions_set))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file extension '{ext or 'none'}'. Allowed: {allowed_str}",
        )

    return clean_name, ext
