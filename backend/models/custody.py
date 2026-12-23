"""Append-only Chain of Custody event ledger per evidence item."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from models.enums import CustodyEventType


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CustodyEvent(Base):
    """Immutable custody transition / access / verification record.

    Forensic rationale:
    Every interaction with an evidence item (acquisition, transfer, access,
    examination, storage, release, verification) is appended with a monotonic
    per-evidence `sequence_number`, UTC timestamp, actor identity + role at the
    time of the event, and the evidence SHA-256 hash observed at that step.
    Application routes never expose update or delete operations for these rows,
    and PostgreSQL triggers enforce append-only immutability at the DB level.
    """

    __tablename__ = "custody_events"
    __table_args__ = (
        UniqueConstraint("evidence_id", "sequence_number", name="uq_custody_evidence_seq"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    evidence_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("evidence_items.id"), index=True, nullable=False
    )
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[CustodyEventType] = mapped_column(
        Enum(CustodyEventType, name="custody_event_type_enum", native_enum=False),
        nullable=False,
    )
    actor_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)

    from_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    to_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True
    )

    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    tool_used: Mapped[str | None] = mapped_column(String(200), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_hash_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    evidence = relationship("EvidenceItem", back_populates="custody_events")
