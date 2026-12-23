"""Pydantic schemas for digital evidence, custody events, examinations, and verification."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from models.enums import CustodyEventType


class CustodyEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_id: uuid.UUID
    sequence_number: int
    event_type: CustodyEventType
    actor_id: uuid.UUID
    actor_role: str
    actor_name: str | None = None
    from_user_id: uuid.UUID | None
    from_user_name: str | None = None
    to_user_id: uuid.UUID | None
    to_user_name: str | None = None
    reason: str | None
    tool_used: str | None
    notes: str | None
    evidence_hash_sha256: str
    occurred_at: datetime


class ExaminationNoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_id: uuid.UUID
    custody_event_id: uuid.UUID | None
    analyst_id: uuid.UUID
    analyst_name: str | None = None
    tool_name: str
    tool_version: str | None
    findings: str
    working_copy_hash_sha256: str | None
    examined_at: datetime


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_code: str
    case_id: uuid.UUID
    case_number: str | None = None
    description: str
    source_device: str
    acquisition_method: str
    acquisition_location: str
    acquired_at: datetime
    acquired_by_id: uuid.UUID
    acquired_by_name: str | None = None
    original_filename: str
    mime_type: str
    file_size_bytes: int
    sha256_hash: str
    sha512_hash: str
    encryption_algorithm: str
    encryption_nonce: str
    current_custodian_id: uuid.UUID | None
    current_custodian_name: str | None = None
    current_status: str
    last_verified_at: datetime | None
    last_verification_status: str | None
    created_at: datetime


class EvidenceDetailOut(EvidenceOut):
    custody_events: list[CustodyEventOut] = []
    examination_notes: list[ExaminationNoteOut] = []


class TransferRequest(BaseModel):
    to_user_id: uuid.UUID
    reason: str = Field(..., min_length=3, max_length=300)
    notes: str | None = Field(default=None, max_length=2000)


class AccessEventRequest(BaseModel):
    event_type: CustodyEventType = CustodyEventType.ACCESSED
    reason: str = Field(..., min_length=3, max_length=300)
    notes: str | None = Field(default=None, max_length=2000)
    to_user_id: uuid.UUID | None = None


class ExamineRequest(BaseModel):
    tool_name: str = Field(..., min_length=2, max_length=150)
    tool_version: str | None = Field(default=None, max_length=64)
    findings: str = Field(..., min_length=5, max_length=5000)
    working_copy_hash_sha256: str | None = Field(default=None, pattern=r"^[a-fA-F0-9]{64}$")


class VerificationOut(BaseModel):
    evidence_id: str
    evidence_code: str
    status: str
    match: bool
    gcm_authenticated: bool
    expected_sha256: str
    computed_sha256: str | None
    expected_sha512: str
    computed_sha512: str | None
    verified_at: str
    message: str


class CandidateVerificationOut(BaseModel):
    evidence_id: str
    evidence_code: str
    candidate_filename: str
    candidate_size_bytes: int
    status: str
    match: bool
    expected_sha256: str
    computed_sha256: str
    expected_sha512: str
    computed_sha512: str
    verified_at: str
    message: str
