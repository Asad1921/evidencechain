"""Evidence registration, metadata retrieval, and in-memory encrypted download endpoints."""

import mimetypes
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import lazyload
from sqlalchemy.orm import Session

from app.database import get_db
from core.config import get_settings
from core.rbac import get_current_user, require_roles
from core.validation import validate_upload_file
from models.case import Case
from models.enums import CaseStatus, CustodyEventType, UserRole
from models.evidence import EvidenceItem
from models.user import User
from schemas.evidence import CustodyEventOut, EvidenceDetailOut, EvidenceOut, ExaminationNoteOut
from services.audit_chain import append_audit_event
from services.crypto_storage import (
    EvidenceDecryptionError,
    decrypt_evidence_in_memory,
    encrypt_and_store_evidence,
)
from services.custody import record_custody_event
from services.hashing import compute_evidence_hashes

router = APIRouter(prefix="/evidence", tags=["Evidence"])


def _user_names_map(db: Session) -> dict[uuid.UUID, str]:
    rows = db.execute(select(User.id, User.full_name, User.username)).all()
    return {r.id: f"{r.full_name} (@{r.username})" for r in rows}


def serialize_evidence(ev: EvidenceItem, user_names: dict[uuid.UUID, str]) -> EvidenceOut:
    return EvidenceOut(
        id=ev.id,
        evidence_code=ev.evidence_code,
        case_id=ev.case_id,
        case_number=ev.case.case_number if ev.case else None,
        description=ev.description,
        source_device=ev.source_device,
        acquisition_method=ev.acquisition_method,
        acquisition_location=ev.acquisition_location,
        acquired_at=ev.acquired_at,
        acquired_by_id=ev.acquired_by_id,
        acquired_by_name=user_names.get(ev.acquired_by_id),
        original_filename=ev.original_filename,
        mime_type=ev.mime_type,
        file_size_bytes=ev.file_size_bytes,
        sha256_hash=ev.sha256_hash,
        sha512_hash=ev.sha512_hash,
        encryption_algorithm=ev.encryption_algorithm,
        encryption_nonce=ev.encryption_nonce,
        current_custodian_id=ev.current_custodian_id,
        current_custodian_name=(
            user_names.get(ev.current_custodian_id) if ev.current_custodian_id else None
        ),
        current_status=ev.current_status,
        last_verified_at=ev.last_verified_at,
        last_verification_status=ev.last_verification_status,
        created_at=ev.created_at,
    )


def serialize_evidence_detail(
    ev: EvidenceItem, user_names: dict[uuid.UUID, str]
) -> EvidenceDetailOut:
    base = serialize_evidence(ev, user_names)
    custody_out = [
        CustodyEventOut(
            id=c.id,
            evidence_id=c.evidence_id,
            sequence_number=c.sequence_number,
            event_type=c.event_type,
            actor_id=c.actor_id,
            actor_role=c.actor_role,
            actor_name=user_names.get(c.actor_id),
            from_user_id=c.from_user_id,
            from_user_name=user_names.get(c.from_user_id) if c.from_user_id else None,
            to_user_id=c.to_user_id,
            to_user_name=user_names.get(c.to_user_id) if c.to_user_id else None,
            reason=c.reason,
            tool_used=c.tool_used,
            notes=c.notes,
            evidence_hash_sha256=c.evidence_hash_sha256,
            occurred_at=c.occurred_at,
        )
        for c in sorted(ev.custody_events, key=lambda item: item.sequence_number)
    ]
    exam_out = [
        ExaminationNoteOut(
            id=n.id,
            evidence_id=n.evidence_id,
            custody_event_id=n.custody_event_id,
            analyst_id=n.analyst_id,
            analyst_name=user_names.get(n.analyst_id),
            tool_name=n.tool_name,
            tool_version=n.tool_version,
            findings=n.findings,
            working_copy_hash_sha256=n.working_copy_hash_sha256,
            examined_at=n.examined_at,
        )
        for n in sorted(ev.examination_notes, key=lambda item: item.examined_at)
    ]
    return EvidenceDetailOut(
        **base.model_dump(), custody_events=custody_out, examination_notes=exam_out
    )


@router.get("", response_model=list[EvidenceOut])
def list_evidence(
    case_id: uuid.UUID | None = None,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[EvidenceOut]:
    """List registered evidence items, optionally filtered by `case_id`."""
    stmt = (
        select(EvidenceItem)
        .options(lazyload(EvidenceItem.custody_events), lazyload(EvidenceItem.examination_notes))
        .order_by(EvidenceItem.created_at.desc())
    )
    if case_id is not None:
        stmt = stmt.where(EvidenceItem.case_id == case_id)
    items = db.execute(stmt).scalars().all()
    names = _user_names_map(db)
    return [serialize_evidence(item, names) for item in items]


@router.post("", response_model=EvidenceDetailOut, status_code=status.HTTP_201_CREATED)
async def register_evidence(
    case_id: uuid.UUID = Form(...),
    description: str = Form(..., min_length=5, max_length=2000),
    source_device: str = Form(..., min_length=2, max_length=200),
    acquisition_method: str = Form(..., min_length=2, max_length=120),
    acquisition_location: str = Form(..., min_length=2, max_length=200),
    acquired_at: datetime | None = Form(default=None),
    notes: str | None = Form(default=None, max_length=2000),
    file: UploadFile = File(...),
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.INVESTIGATOR, UserRole.EVIDENCE_CUSTODIAN)
    ),
    db: Session = Depends(get_db),
) -> EvidenceDetailOut:
    """Register an authorized evidence file. Calculate SHA-256 and SHA-512,
    encrypt at rest with AES-256-GCM, and record initial ACQUIRED custody event.
    """
    case = db.execute(select(Case).where(Case.id == case_id).with_for_update()).scalar_one_or_none()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    if case.status in (CaseStatus.CLOSED, CaseStatus.ARCHIVED):
        raise HTTPException(409, "Reopen the case before registering evidence")

    if any(
        len(s.strip()) < minimum
        for s, minimum in (
            (description, 5),
            (source_device, 2),
            (acquisition_method, 2),
            (acquisition_location, 2),
        )
    ):
        raise HTTPException(422, "Complete all acquisition fields with meaningful text")
    raw_bytes = await file.read(get_settings().MAX_UPLOAD_SIZE_BYTES + 1)
    clean_filename, _ext = validate_upload_file(file.filename, raw_bytes)
    guessed_mime, _ = mimetypes.guess_type(clean_filename)
    mime_type = file.content_type or guessed_mime or "application/octet-stream"

    # Compute SHA-256 and SHA-512 over original plaintext bytes BEFORE encryption
    sha256_hex, sha512_hex = compute_evidence_hashes(raw_bytes)

    evidence_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    acquired_ts = acquired_at if acquired_at is not None else now
    if acquired_ts.tzinfo is None:
        acquired_ts = acquired_ts.replace(tzinfo=timezone.utc)

    if acquired_ts > now:
        raise HTTPException(422, "Acquisition time must not be in the future")

    evidence_code = f"EVD-{now.strftime('%Y%m%d')}-{str(evidence_id)[:8].upper()}"

    # Encrypt in memory and write ONLY ciphertext to disk
    rel_path, nonce_hex = encrypt_and_store_evidence(
        plaintext=raw_bytes,
        evidence_id=str(evidence_id),
    )

    evidence = EvidenceItem(
        id=evidence_id,
        evidence_code=evidence_code,
        case_id=case.id,
        description=description.strip(),
        source_device=source_device.strip(),
        acquisition_method=acquisition_method.strip(),
        acquisition_location=acquisition_location.strip(),
        acquired_at=acquired_ts.astimezone(timezone.utc),
        acquired_by_id=current_user.id,
        original_filename=clean_filename,
        mime_type=mime_type[:127],
        file_size_bytes=len(raw_bytes),
        sha256_hash=sha256_hex,
        sha512_hash=sha512_hex,
        encrypted_file_path=rel_path,
        encryption_nonce=nonce_hex,
        encryption_algorithm="AES-256-GCM",
        current_custodian_id=current_user.id,
        current_status=CustodyEventType.ACQUIRED.value,
        last_verified_at=None,
        last_verification_status=None,
    )
    db.add(evidence)
    db.flush()

    record_custody_event(
        db,
        evidence=evidence,
        event_type=CustodyEventType.ACQUIRED,
        actor=current_user,
        to_user_id=current_user.id,
        reason="Initial forensic evidence acquisition & registration",
        notes=notes or f"Acquired from {source_device} via {acquisition_method}",
        evidence_hash_sha256=sha256_hex,
        commit=False,
    )

    append_audit_event(
        db,
        action="EVIDENCE_REGISTERED",
        resource_type="evidence_item",
        resource_id=str(evidence.id),
        payload={
            "evidence_code": evidence.evidence_code,
            "case_number": case.case_number,
            "filename": clean_filename,
            "size_bytes": len(raw_bytes),
            "sha256": sha256_hex,
            "sha512": sha512_hex,
            "encryption": "AES-256-GCM",
        },
        actor=current_user,
        commit=True,
    )

    db.refresh(evidence)
    names = _user_names_map(db)
    return serialize_evidence_detail(evidence, names)


@router.get("/{evidence_id}", response_model=EvidenceDetailOut)
def get_evidence_detail(
    evidence_id: uuid.UUID,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EvidenceDetailOut:
    """Return full evidence metadata, cryptographic hashes, custody timeline, and notes."""
    evidence = db.execute(
        select(EvidenceItem).where(EvidenceItem.id == evidence_id)
    ).scalar_one_or_none()
    if evidence is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence item not found")
    names = _user_names_map(db)
    return serialize_evidence_detail(evidence, names)


@router.get("/{evidence_id}/download")
def download_working_copy(
    evidence_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(
            UserRole.ADMIN,
            UserRole.INVESTIGATOR,
            UserRole.EVIDENCE_CUSTODIAN,
            UserRole.ANALYST,
        )
    ),
    db: Session = Depends(get_db),
) -> Response:
    """Decrypt stored evidence strictly in memory and return a working copy.

    Security & forensic rationale:
    - Original stored ciphertext remains immutable on disk ("work on copies").
    - Auditors are read-only for metadata/verification and receive 403 here.
    - Every download records an ACCESSED custody event and an audit log entry.
    - If AES-256-GCM authentication fails, download is aborted with HTTP 409.
    """
    evidence = db.execute(
        select(EvidenceItem).where(EvidenceItem.id == evidence_id)
    ).scalar_one_or_none()
    if evidence is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence item not found")

    try:
        plaintext = decrypt_evidence_in_memory(
            encrypted_file_path=evidence.encrypted_file_path,
            nonce_hex=evidence.encryption_nonce,
            evidence_id=str(evidence.id),
        )
    except EvidenceDecryptionError as exc:
        append_audit_event(
            db,
            action="EVIDENCE_DOWNLOAD_FAILED_GCM",
            resource_type="evidence_item",
            resource_id=str(evidence.id),
            payload={"evidence_code": evidence.evidence_code, "error": str(exc)},
            actor=current_user,
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Evidence integrity error: {exc}",
        )

    record_custody_event(
        db,
        evidence=evidence,
        event_type=CustodyEventType.ACCESSED,
        actor=current_user,
        reason="Working copy downloaded for forensic review",
        notes=f"In-memory AES-256-GCM decryption succeeded for working copy download",
        evidence_hash_sha256=evidence.sha256_hash,
        commit=False,
    )
    append_audit_event(
        db,
        action="EVIDENCE_WORKING_COPY_DOWNLOADED",
        resource_type="evidence_item",
        resource_id=str(evidence.id),
        payload={"evidence_code": evidence.evidence_code, "filename": evidence.original_filename},
        actor=current_user,
        commit=True,
    )

    return Response(
        content=plaintext,
        media_type=evidence.mime_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="copy_{evidence.original_filename}"',
            "X-Evidence-SHA256": evidence.sha256_hash,
        },
    )
