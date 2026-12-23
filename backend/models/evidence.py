"""Digital Evidence Item model storing cryptographic hashes and encrypted storage metadata."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class EvidenceItem(Base):
    """Represents a registered forensic evidence copy encrypted at rest.

    Security & forensic notes:
    - Original evidence files are never modified; the stored encrypted blob is
      treated as immutable once registered.
    - Both SHA-256 and SHA-512 hashes are computed over the plaintext bytes at
      acquisition time so tampering can be detected across independent digests.
    - The file on disk is encrypted with AES-256-GCM using a unique 96-bit nonce
      stored alongside its metadata; plaintext is never written to disk.
    """

    __tablename__ = "evidence_items"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    evidence_code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cases.id"), index=True, nullable=False
    )

    description: Mapped[str] = mapped_column(Text, nullable=False)
    source_device: Mapped[str] = mapped_column(String(200), nullable=False)
    acquisition_method: Mapped[str] = mapped_column(String(120), nullable=False)
    acquisition_location: Mapped[str] = mapped_column(String(200), nullable=False)
    acquired_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    acquired_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False
    )

    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(127), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)

    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    sha512_hash: Mapped[str] = mapped_column(String(128), nullable=False)

    encrypted_file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    encryption_nonce: Mapped[str] = mapped_column(String(64), nullable=False)
    encryption_algorithm: Mapped[str] = mapped_column(String(32), nullable=False, default="AES-256-GCM")

    current_custodian_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    current_status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACQUIRED")
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_verification_status: Mapped[str | None] = mapped_column(String(32), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    case = relationship("Case", back_populates="evidence_items")
    custody_events = relationship(
        "CustodyEvent",
        back_populates="evidence",
        order_by="CustodyEvent.sequence_number",
        lazy="selectin",
    )
    examination_notes = relationship(
        "ExaminationNote",
        back_populates="evidence",
        order_by="ExaminationNote.examined_at",
        lazy="selectin",
    )
