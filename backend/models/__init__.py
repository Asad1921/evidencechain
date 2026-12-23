"""SQLAlchemy ORM models package.

Importing this package registers all models on Base.metadata for Alembic.
"""

from app.database import Base
from models.audit import AuditLog
from models.case import Case
from models.custody import CustodyEvent
from models.enums import CaseStatus, CustodyEventType, ReportFormat, UserRole, VerificationStatus
from models.evidence import EvidenceItem
from models.examination import ExaminationNote
from models.report import ReportRecord
from models.user import User

__all__ = [
    "Base",
    "User",
    "Case",
    "EvidenceItem",
    "CustodyEvent",
    "ExaminationNote",
    "AuditLog",
    "ReportRecord",
    "UserRole",
    "CaseStatus",
    "CustodyEventType",
    "VerificationStatus",
    "ReportFormat",
]
