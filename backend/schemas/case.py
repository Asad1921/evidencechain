"""Pydantic schemas for forensic cases."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from models.enums import CaseStatus


class CaseDetails(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(..., min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    lead_investigator_id: uuid.UUID | None = None


class CaseCreate(CaseDetails):
    case_number: str = Field(..., min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class CaseStatusUpdate(BaseModel):
    status: CaseStatus


class CaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_number: str
    title: str
    description: str | None
    status: CaseStatus
    lead_investigator_id: uuid.UUID | None
    created_by_id: uuid.UUID
    created_at: datetime
    updated_at: datetime
    evidence_count: int = 0
