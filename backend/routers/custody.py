"""Chain of custody lifecycle and integrity verification REST endpoints."""

import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from core.config import get_settings
from core.rbac import get_current_user, require_roles
from core.validation import sanitize_filename
from models.custody import CustodyEvent
from models.enums import CustodyEventType, UserRole
from models.evidence import EvidenceItem
from models.examination import ExaminationNote
from models.user import User
from routers.evidence import _user_names_map
from schemas.evidence import (
    AccessEventRequest,
    CandidateVerificationOut,
    CustodyEventOut,
    ExaminationNoteOut,
    ExamineRequest,
    TransferRequest,
    VerificationOut,
)
from services.audit_chain import append_audit_event
from services.custody import (
    record_custody_event,
    verify_candidate_copy,
    verify_stored_evidence_integrity,
)

router = APIRouter(prefix="/evidence", tags=["Chain of Custody & Verification"])


def _get_evidence_or_404(db: Session, evidence_id: uuid.UUID) -> EvidenceItem:
    evidence = db.execute(
        select(EvidenceItem).where(EvidenceItem.id == evidence_id)
    ).scalar_one_or_none()
    if evidence is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence item not found")
    return evidence


@router.get("/{evidence_id}/custody", response_model=list[CustodyEventOut])
def get_custody_timeline(
    evidence_id: uuid.UUID,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CustodyEventOut]:
    """Return chronological chain-of-custody events for an evidence item."""
    evidence = _get_evidence_or_404(db, evidence_id)
    names = _user_names_map(db)
    events = (
        db.execute(
            select(CustodyEvent)
            .where(CustodyEvent.evidence_id == evidence.id)
            .order_by(CustodyEvent.sequence_number.asc())
        )
        .scalars()
        .all()
    )

    return [
        CustodyEventOut(
            id=c.id,
            evidence_id=c.evidence_id,
            sequence_number=c.sequence_number,
            event_type=c.event_type,
            actor_id=c.actor_id,
            actor_role=c.actor_role,
            actor_name=names.get(c.actor_id),
            from_user_id=c.from_user_id,
            from_user_name=names.get(c.from_user_id) if c.from_user_id else None,
            to_user_id=c.to_user_id,
            to_user_name=names.get(c.to_user_id) if c.to_user_id else None,
            reason=c.reason,
            tool_used=c.tool_used,
            notes=c.notes,
            evidence_hash_sha256=c.evidence_hash_sha256,
            occurred_at=c.occurred_at,
        )
        for c in events
    ]


@router.post(
    "/{evidence_id}/transfer", response_model=CustodyEventOut, status_code=status.HTTP_201_CREATED
)
def transfer_custody(
    evidence_id: uuid.UUID,
    payload: TransferRequest,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.INVESTIGATOR, UserRole.EVIDENCE_CUSTODIAN)
    ),
    db: Session = Depends(get_db),
) -> CustodyEventOut:
    """Transfer evidence custody from the current custodian to another active user."""
    evidence = db.scalar(
        select(EvidenceItem).where(EvidenceItem.id == evidence_id).with_for_update()
    )
    if evidence is None:
        raise HTTPException(404, "Evidence item not found")
    to_user = db.execute(select(User).where(User.id == payload.to_user_id)).scalar_one_or_none()
    if to_user is None or not to_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target custodian user not found or inactive",
        )

    if evidence.current_custodian_id == to_user.id:
        raise HTTPException(409, "Select someone other than the current custodian")
    from_user_id = evidence.current_custodian_id
    event = record_custody_event(
        db,
        evidence=evidence,
        event_type=CustodyEventType.TRANSFERRED,
        actor=current_user,
        from_user_id=from_user_id,
        to_user_id=to_user.id,
        reason=payload.reason.strip(),
        notes=payload.notes.strip() if payload.notes else None,
        evidence_hash_sha256=evidence.sha256_hash,
        commit=False,
    )

    append_audit_event(
        db,
        action="CUSTODY_TRANSFERRED",
        resource_type="evidence_item",
        resource_id=str(evidence.id),
        payload={
            "evidence_code": evidence.evidence_code,
            "from_user_id": str(from_user_id) if from_user_id else None,
            "to_user_id": str(to_user.id),
            "to_username": to_user.username,
            "reason": payload.reason.strip(),
            "sequence_number": event.sequence_number,
        },
        actor=current_user,
        commit=True,
    )

    db.refresh(event)
    names = _user_names_map(db)
    return CustodyEventOut(
        id=event.id,
        evidence_id=event.evidence_id,
        sequence_number=event.sequence_number,
        event_type=event.event_type,
        actor_id=event.actor_id,
        actor_role=event.actor_role,
        actor_name=names.get(event.actor_id),
        from_user_id=event.from_user_id,
        from_user_name=names.get(event.from_user_id) if event.from_user_id else None,
        to_user_id=event.to_user_id,
        to_user_name=names.get(event.to_user_id) if event.to_user_id else None,
        reason=event.reason,
        tool_used=event.tool_used,
        notes=event.notes,
        evidence_hash_sha256=event.evidence_hash_sha256,
        occurred_at=event.occurred_at,
    )


@router.post(
    "/{evidence_id}/access", response_model=CustodyEventOut, status_code=status.HTTP_201_CREATED
)
def log_custody_access_or_storage(
    evidence_id: uuid.UUID,
    payload: AccessEventRequest,
    current_user: User = Depends(
        require_roles(
            UserRole.ADMIN,
            UserRole.INVESTIGATOR,
            UserRole.EVIDENCE_CUSTODIAN,
            UserRole.ANALYST,
        )
    ),
    db: Session = Depends(get_db),
) -> CustodyEventOut:
    """Record an ACCESSED, STORED, or RELEASED custody event."""
    if payload.event_type not in {
        CustodyEventType.ACCESSED,
        CustodyEventType.STORED,
        CustodyEventType.RELEASED,
    }:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only ACCESSED, STORED, or RELEASED are valid for this endpoint",
        )

    if (
        payload.event_type in {CustodyEventType.STORED, CustodyEventType.RELEASED}
        and current_user.role == UserRole.ANALYST
    ):
        append_audit_event(
            db,
            action="ACCESS_DENIED",
            resource_type="evidence_item",
            resource_id=str(evidence_id),
            payload={"reason": "Analyst attempted STORED/RELEASED transition"},
            actor=current_user,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Admin, Investigator, or Evidence Custodian can record STORED or RELEASED events",
        )

    evidence = _get_evidence_or_404(db, evidence_id)
    if payload.to_user_id is not None:
        recipient = db.get(User, payload.to_user_id)
        if recipient is None or not recipient.is_active:
            raise HTTPException(404, "The recipient is missing or inactive")
    event = record_custody_event(
        db,
        evidence=evidence,
        event_type=payload.event_type,
        actor=current_user,
        to_user_id=payload.to_user_id,
        reason=payload.reason.strip(),
        notes=payload.notes.strip() if payload.notes else None,
        evidence_hash_sha256=evidence.sha256_hash,
        commit=False,
    )
    append_audit_event(
        db,
        action=f"CUSTODY_{payload.event_type.value}",
        resource_type="evidence_item",
        resource_id=str(evidence.id),
        payload={
            "evidence_code": evidence.evidence_code,
            "reason": payload.reason.strip(),
            "sequence_number": event.sequence_number,
        },
        actor=current_user,
        commit=True,
    )

    db.refresh(event)
    names = _user_names_map(db)
    return CustodyEventOut(
        id=event.id,
        evidence_id=event.evidence_id,
        sequence_number=event.sequence_number,
        event_type=event.event_type,
        actor_id=event.actor_id,
        actor_role=event.actor_role,
        actor_name=names.get(event.actor_id),
        from_user_id=event.from_user_id,
        from_user_name=names.get(event.from_user_id) if event.from_user_id else None,
        to_user_id=event.to_user_id,
        to_user_name=names.get(event.to_user_id) if event.to_user_id else None,
        reason=event.reason,
        tool_used=event.tool_used,
        notes=event.notes,
        evidence_hash_sha256=event.evidence_hash_sha256,
        occurred_at=event.occurred_at,
    )


@router.post(
    "/{evidence_id}/examine", response_model=ExaminationNoteOut, status_code=status.HTTP_201_CREATED
)
def log_examination(
    evidence_id: uuid.UUID,
    payload: ExamineRequest,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.ANALYST, UserRole.INVESTIGATOR)
    ),
    db: Session = Depends(get_db),
) -> ExaminationNoteOut:
    """Record a forensic examination note on a working copy plus an EXAMINED custody event."""
    evidence = _get_evidence_or_404(db, evidence_id)

    event = record_custody_event(
        db,
        evidence=evidence,
        event_type=CustodyEventType.EXAMINED,
        actor=current_user,
        reason=f"Forensic examination using {payload.tool_name.strip()}",
        tool_used=f"{payload.tool_name.strip()} {payload.tool_version or ''}".strip()[:200],
        notes=payload.findings.strip(),
        evidence_hash_sha256=payload.working_copy_hash_sha256 or evidence.sha256_hash,
        commit=False,
    )

    note = ExaminationNote(
        evidence_id=evidence.id,
        custody_event_id=event.id,
        analyst_id=current_user.id,
        tool_name=payload.tool_name.strip(),
        tool_version=payload.tool_version.strip() if payload.tool_version else None,
        findings=payload.findings.strip(),
        working_copy_hash_sha256=payload.working_copy_hash_sha256,
    )
    db.add(note)
    db.flush()

    append_audit_event(
        db,
        action="EVIDENCE_EXAMINED",
        resource_type="evidence_item",
        resource_id=str(evidence.id),
        payload={
            "evidence_code": evidence.evidence_code,
            "tool_name": note.tool_name,
            "examination_note_id": str(note.id),
            "sequence_number": event.sequence_number,
        },
        actor=current_user,
        commit=True,
    )
    db.refresh(note)
    names = _user_names_map(db)
    return ExaminationNoteOut(
        id=note.id,
        evidence_id=note.evidence_id,
        custody_event_id=note.custody_event_id,
        analyst_id=note.analyst_id,
        analyst_name=names.get(note.analyst_id),
        tool_name=note.tool_name,
        tool_version=note.tool_version,
        findings=note.findings,
        working_copy_hash_sha256=note.working_copy_hash_sha256,
        examined_at=note.examined_at,
    )


@router.post("/{evidence_id}/verify", response_model=VerificationOut)
def verify_evidence_integrity(
    evidence_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VerificationOut:
    """Verify stored evidence: check AES-256-GCM tag and re-compute SHA-256 & SHA-512.

    Allowed for all authenticated roles including read-only AUDITOR.
    """
    evidence = _get_evidence_or_404(db, evidence_id)
    result = verify_stored_evidence_integrity(
        db, evidence=evidence, actor=current_user, log_event=True
    )
    return VerificationOut(**result)


@router.post("/{evidence_id}/verify-copy", response_model=CandidateVerificationOut)
async def verify_uploaded_candidate_copy(
    evidence_id: uuid.UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CandidateVerificationOut:
    """Compare an uploaded candidate copy against registered SHA-256 & SHA-512 hashes."""
    settings = get_settings()
    evidence = _get_evidence_or_404(db, evidence_id)
    clean_name = sanitize_filename(file.filename)
    candidate_bytes = await file.read(settings.MAX_UPLOAD_SIZE_BYTES + 1)

    if len(candidate_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Candidate file cannot be empty"
        )
    if len(candidate_bytes) > settings.MAX_UPLOAD_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Candidate file exceeds {settings.MAX_UPLOAD_SIZE_BYTES} bytes",
        )

    result = verify_candidate_copy(
        db,
        evidence=evidence,
        candidate_bytes=candidate_bytes,
        candidate_filename=clean_name,
        actor=current_user,
    )
    return CandidateVerificationOut(**result)
