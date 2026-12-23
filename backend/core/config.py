"""Application configuration loaded from environment variables.

Security rationale:
All secrets (database credentials, AES-256-GCM master key, HMAC signing key,
and JWT secret) MUST come from environment variables / .env rather than source
code so credentials are never committed to version control.
"""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings validated at startup by Pydantic."""

    APP_NAME: str = "EvidenceChain"
    APP_ENV: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    # Default to local SQLite only if DATABASE_URL is not overridden by .env / Docker
    DATABASE_URL: str = "sqlite:///./evidencechain_dev.db"

    # 32-byte (64 hex chars) keys required for AES-256-GCM and HMAC-SHA256
    EVIDENCE_MASTER_KEY_HEX: str
    AUDIT_SIGNING_KEY_HEX: str
    JWT_SECRET_KEY: str

    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    EVIDENCE_STORAGE_DIR: str = "./evidence_storage"
    MAX_UPLOAD_SIZE_BYTES: int = 26_214_400  # 25 MiB
    ALLOWED_UPLOAD_EXTENSIONS: str = ".txt,.log,.json,.csv,.pdf,.png,.jpg,.jpeg,.bin,.xml"

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    MAX_FAILED_LOGINS: int = 5
    LOCKOUT_MINUTES: int = 15

    # Only enable tamper simulation endpoint in controlled demo/dev environments
    ALLOW_DEMO_TAMPER: bool = False
    ALLOW_SELF_REGISTRATION: bool = False

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("EVIDENCE_MASTER_KEY_HEX", "AUDIT_SIGNING_KEY_HEX")
    @classmethod
    def validate_256bit_hex_key(cls, value: str) -> str:
        """Ensure symmetric/HMAC keys decode to exactly 32 bytes (256 bits)."""
        cleaned = value.strip()
        try:
            raw = bytes.fromhex(cleaned)
        except ValueError as exc:
            raise ValueError("Cryptographic key must be valid hexadecimal") from exc
        if len(raw) != 32:
            raise ValueError("Cryptographic key must be exactly 32 bytes (64 hex characters)")
        return cleaned

    @field_validator("JWT_SECRET_KEY")
    @classmethod
    def validate_session_key(cls, value: str) -> str:
        if len(value) < 32:
            raise ValueError("Use a random session secret of at least 32 characters")
        return value

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def allowed_extensions_set(self) -> set[str]:
        return {
            ext.strip().lower()
            for ext in self.ALLOWED_UPLOAD_EXTENSIONS.split(",")
            if ext.strip()
        }

    @property
    def storage_path(self) -> Path:
        path = Path(self.EVIDENCE_STORAGE_DIR).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    """Cache settings instance so environment parsing happens once."""
    return Settings()
