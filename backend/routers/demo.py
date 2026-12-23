"""DEMO ONLY endpoints for academic exhibition of tampering detection.

Security rationale:
- Strictly restricted to ADMIN users AND guarded by `ALLOW_DEMO_TAMPER=true`.
- Clearly labeled DEMO ONLY; never enabled in a real forensic production deployment.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from core.config import get_settings
from core.rbac import require_roles
from models.enums import UserRole
from models.evidence import EvidenceItem
from models.user import User
from schemas.audit import TamperAuditRequest, TamperResultOut
from services.audit_chain import append_audit_event, simulate_audit_tamper, verify_audit_chain
from services.crypto_storage import corrupt_encrypted_file_demo

router = APIRouter(prefix="/demo", tags=["DEMO ONLY Tamper Simulation"])


def _ensure_demo_enabled() -> None:
    if not get_settings().ALLOW_DEMO_TAMPER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo tamper simulation is disabled in this environment",
        )


@router.post("/tamper-audit", response_model=TamperResultOut)
def demo_tamper_audit_record(
    payload: TamperAuditRequest,
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> TamperResultOut:
    """DEMO ONLY (Admin): Alter an audit_log payload directly in DB to trigger chain break."""
    _ensure_demo_enabled()

    try:
        tamper_info = simulate_audit_tamper(
            db,
            sequence_index=payload.sequence_index,
            tamper_note=payload.tamper_note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    # Append a subsequent audit event documenting that the demo simulation ran;
    # earlier broken link at `tampered_sequence_index` remains detectable!
    append_audit_event(
        db,
        action="DEMO_TAMPER_AUDIT_EXECUTED",
        resource_type="audit_log",
        resource_id=tamper_info["tampered_entry_id"],
        payload={
            "demo_only": True,
            "target_sequence_index": tamper_info["tampered_sequence_index"],
        },
        actor=admin,
    )

    verification = verify_audit_chain(db)
    return TamperResultOut(
        **tamper_info,
        verification_after_tamper={
            "status": verification["status"],
            "valid": verification["valid"],
            "first_broken_index": verification["first_broken_index"],
            "first_broken_id": verification["first_broken_id"],
            "failure_reason": verification["failure_reason"],
        },
    )


@router.post("/corrupt-evidence/{evidence_id}")
def demo_corrupt_evidence_blob(
    evidence_id: uuid.UUID,
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> dict:
    """DEMO ONLY (Admin): Corrupt 1 byte of the stored encrypted `.enc` file to trigger GCM auth failure."""
    _ensure_demo_enabled()

    evidence = db.execute(select(EvidenceItem).where(EvidenceItem.id == evidence_id)).scalar_one_or_none()
    if evidence is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence item not found")

    try:
        corruption_details = corrupt_encrypted_file_demo(encrypted_file_path=evidence.encrypted_file_path)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    append_audit_event(
        db,
        action="DEMO_CORRUPT_EVIDENCE_EXECUTED",
        resource_type="evidence_item",
        resource_id=str(evidence.id),
        payload={"demo_only": True, "evidence_code": evidence.evidence_code, **corruption_details},
        actor=admin,
    )

    return {
        "demo_only": True,
        "evidence_id": str(evidence.id),
        "evidence_code": evidence.evidence_code,
        "message": "Encrypted evidence blob corrupted for demo. Run integrity verification to observe AES-GCM tag failure.",
        **corruption_details,
    }
