"""Forensic Examination Note model for analyst findings on working copies."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ExaminationNote(Base):
    """Structured technical examination log created by an Analyst."""

    __tablename__ = "examination_notes"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    evidence_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("evidence_items.id"), index=True, nullable=False
    )
    custody_event_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("custody_events.id"), nullable=True
    )
    analyst_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    tool_name: Mapped[str] = mapped_column(String(150), nullable=False)
    tool_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    findings: Mapped[str] = mapped_column(Text, nullable=False)
    working_copy_hash_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    examined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    evidence = relationship("EvidenceItem", back_populates="examination_notes")
