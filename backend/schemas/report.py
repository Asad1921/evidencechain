"""Pydantic schemas for forensic report records."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from models.enums import ReportFormat


class ReportRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    report_code: str
    evidence_id: uuid.UUID | None
    case_id: uuid.UUID | None
    generated_by_id: uuid.UUID
    report_format: ReportFormat
    report_sha256: str
    audit_chain_status: str
    integrity_status: str
    generated_at: datetime
