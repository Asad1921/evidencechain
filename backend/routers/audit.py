"""Tamper-evident audit log and cryptographic chain verification endpoints."""

from uuid import UUID
from fastapi import HTTPException, APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from core.rbac import get_current_user
from models.audit import AuditLog
from models.user import User
from schemas.audit import AuditEntryOut, AuditVerifyOut
from services.audit_chain import verify_audit_chain

router = APIRouter(prefix="/audit", tags=["Audit Trail"])


@router.get("", response_model=list[AuditEntryOut])
def list_audit_entries(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AuditLog]:
    """List append-only audit log entries ordered newest-first."""
    return list(
        db.execute(
            select(AuditLog).order_by(AuditLog.sequence_index.desc()).offset(offset).limit(limit)
        )
        .scalars()
        .all()
    )


@router.get("/verify", response_model=AuditVerifyOut)
def verify_audit_log_chain(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuditVerifyOut:
    """Recompute the entire SHA-256 hash chain and HMAC-SHA256 signatures."""
    result = verify_audit_chain(db)
    return AuditVerifyOut(**result)


@router.get("/entries/{entry_id}", response_model=AuditEntryOut)
def audit_entry(
    entry_id: UUID, _current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> AuditLog:
    row = db.get(AuditLog, entry_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Audit entry not found")
    return row
