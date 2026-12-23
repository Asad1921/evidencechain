"""Domain enumerations for EvidenceChain models and schemas."""

from enum import Enum


class UserRole(str, Enum):
    """RBAC roles enforced across all REST endpoints."""
    ADMIN = "ADMIN"
    INVESTIGATOR = "INVESTIGATOR"
    EVIDENCE_CUSTODIAN = "EVIDENCE_CUSTODIAN"
    ANALYST = "ANALYST"
    AUDITOR = "AUDITOR"


class CaseStatus(str, Enum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    CLOSED = "CLOSED"
    ARCHIVED = "ARCHIVED"


class CustodyEventType(str, Enum):
    """Canonical lifecycle events for digital evidence chain of custody."""
    ACQUIRED = "ACQUIRED"
    TRANSFERRED = "TRANSFERRED"
    ACCESSED = "ACCESSED"
    EXAMINED = "EXAMINED"
    STORED = "STORED"
    RELEASED = "RELEASED"
    VERIFIED = "VERIFIED"


class VerificationStatus(str, Enum):
    MATCH = "MATCH"
    MISMATCH = "MISMATCH"
    GCM_AUTH_FAILED = "GCM_AUTH_FAILED"


class ReportFormat(str, Enum):
    PDF = "PDF"
    JSON = "JSON"
