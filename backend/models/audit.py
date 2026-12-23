"""Tamper-evident hash-chained and HMAC-signed Audit Log model."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AuditLog(Base):
    """Append-only cryptographic hash chain recording all security-relevant actions.

    Security rationale:
    - Each row binds to the previous row via `previous_hash` (genesis uses 64 '0's),
      creating a SHA-256 hash chain (`entry_hash`).
    - `signature` stores an HMAC-SHA256 tag over `entry_hash` using the server's
      secret `AUDIT_SIGNING_KEY_HEX`, so an attacker without the signing key cannot
      silently recompute a valid chain after modifying an entry.
    - No update/delete endpoints exist; PostgreSQL triggers enforce append-only
      behavior (with an explicit guarded flag ONLY for the academic DEMO tamper tool).
    """

    __tablename__ = "audit_log"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sequence_index: Mapped[int] = mapped_column(Integer, unique=True, index=True, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    actor_username: Mapped[str | None] = mapped_column(String(50), nullable=True)
    actor_role: Mapped[str | None] = mapped_column(String(32), nullable=True)

    action: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)

    previous_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    entry_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    signature: Mapped[str] = mapped_column(String(256), nullable=False)
    signature_algorithm: Mapped[str] = mapped_column(String(32), nullable=False, default="HMAC-SHA256")
