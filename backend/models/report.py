"""Forensic Report metadata record model."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from models.enums import ReportFormat


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ReportRecord(Base):
    """Tracks generated PDF/JSON forensic reports and their SHA-256 digests."""

    __tablename__ = "report_records"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    report_code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    evidence_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("evidence_items.id"), nullable=True
    )
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cases.id"), nullable=True
    )
    generated_by_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    report_format: Mapped[ReportFormat] = mapped_column(
        Enum(ReportFormat, name="report_format_enum", native_enum=False),
        nullable=False,
    )
    report_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    audit_chain_status: Mapped[str] = mapped_column(String(32), nullable=False)
    integrity_status: Mapped[str] = mapped_column(String(32), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
