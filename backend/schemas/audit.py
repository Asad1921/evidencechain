"""Pydantic schemas for tamper-evident audit chain and DEMO ONLY tamper simulation."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AuditEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sequence_index: int
    timestamp: datetime
    actor_id: uuid.UUID | None
    actor_username: str | None
    actor_role: str | None
    action: str
    resource_type: str
    resource_id: str | None
    payload_json: str
    previous_hash: str
    entry_hash: str
    signature: str
    signature_algorithm: str


class AuditBlockStatus(BaseModel):
    id: str
    sequence_index: int
    action: str
    actor_username: str | None
    timestamp: str
    previous_hash: str
    entry_hash: str
    valid: bool
    reason: str | None


class AuditVerifyOut(BaseModel):
    valid: bool
    status: str
    total_entries: int
    verified_count: int
    first_broken_index: int | None
    first_broken_id: str | None
    failure_reason: str | None
    blocks: list[AuditBlockStatus]


class TamperAuditRequest(BaseModel):
    sequence_index: int | None = Field(default=None, ge=1)
    tamper_note: str = Field(default="DEMO_ALTERED_AUDIT_RECORD", min_length=3, max_length=200)


class TamperResultOut(BaseModel):
    demo_only: bool
    tampered_sequence_index: int
    tampered_entry_id: str
    original_payload: str
    tampered_payload: str
    verification_after_tamper: dict[str, Any]
