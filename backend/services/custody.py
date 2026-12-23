"""Chain of Custody service managing append-only custody transitions and verification."""

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.security import constant_time_equals
from models.custody import CustodyEvent
from models.enums import CustodyEventType, VerificationStatus
from models.evidence import EvidenceItem
from models.user import User
from services.audit_chain import append_audit_event
from services.crypto_storage import EvidenceDecryptionError, decrypt_evidence_in_memory
from services.hashing import compute_evidence_hashes


def record_custody_event(
    db: Session,
    *,
    evidence: EvidenceItem,
    event_type: CustodyEventType,
    actor: User,
    from_user_id: uuid.UUID | None = None,
    to_user_id: uuid.UUID | None = None,
    reason: str | None = None,
    tool_used: str | None = None,
    notes: str | None = None,
    evidence_hash_sha256: str | None = None,
    commit: bool = True,
    occurred_at: datetime | None = None,
) -> CustodyEvent:
    """Append an immutable custody event with monotonic per-evidence sequence number."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(select(EvidenceItem.id).where(EvidenceItem.id == evidence.id).with_for_update())
    max_seq = db.execute(
        select(func.coalesce(func.max(CustodyEvent.sequence_number), 0)).where(
            CustodyEvent.evidence_id == evidence.id
        )
    ).scalar_one()

    event = CustodyEvent(
        evidence_id=evidence.id,
        sequence_number=int(max_seq) + 1,
        event_type=event_type,
        actor_id=actor.id,
        actor_role=actor.role.value,
        from_user_id=from_user_id,
        to_user_id=to_user_id,
        reason=reason,
        tool_used=tool_used,
        notes=notes,
        evidence_hash_sha256=evidence_hash_sha256 or evidence.sha256_hash,
        occurred_at=occurred_at or datetime.now(timezone.utc),
    )
    db.add(event)

    # Update current custodian / workflow status without touching immutable hash/path fields
    evidence.current_status = event_type.value
    if event_type == CustodyEventType.TRANSFERRED and to_user_id is not None:
        evidence.current_custodian_id = to_user_id
    elif event_type == CustodyEventType.RELEASED:
        evidence.current_custodian_id = to_user_id

    if commit:
        db.commit()
        db.refresh(event)
    else:
        db.flush()
    return event


def verify_stored_evidence_integrity(
    db: Session,
    *,
    evidence: EvidenceItem,
    actor: User | None = None,
    log_event: bool = True,
) -> dict[str, Any]:
    """Decrypt stored evidence in memory, verify GCM tag, and compare SHA-256 & SHA-512.

    Security rationale:
    1. AES-256-GCM checks the authentication tag before returning plaintext.
       If the stored ciphertext was modified, `EvidenceDecryptionError` is raised
       and reported as `GCM_AUTH_FAILED`.
    2. Plaintext bytes are re-hashed in memory and compared in constant time
       against the registered SHA-256 and SHA-512 hashes.
    """
    now = datetime.now(timezone.utc)
    computed_sha256: str | None = None
    computed_sha512: str | None = None
    gcm_authenticated = False
    verification_status: VerificationStatus
    message: str

    try:
        plaintext = decrypt_evidence_in_memory(
            encrypted_file_path=evidence.encrypted_file_path,
            nonce_hex=evidence.encryption_nonce,
            evidence_id=str(evidence.id),
        )
        gcm_authenticated = True
        computed_sha256, computed_sha512 = compute_evidence_hashes(plaintext)

        sha256_ok = constant_time_equals(computed_sha256, evidence.sha256_hash)
        sha512_ok = constant_time_equals(computed_sha512, evidence.sha512_hash)

        if sha256_ok and sha512_ok:
            verification_status = VerificationStatus.MATCH
            message = "AES-256-GCM authentication tag valid and SHA-256/SHA-512 hashes match registered digests."
        else:
            verification_status = VerificationStatus.MISMATCH
            message = "Cryptographic hash mismatch detected against registered acquisition digests!"
    except EvidenceDecryptionError as exc:
        verification_status = VerificationStatus.GCM_AUTH_FAILED
        message = str(exc)

    if log_event and actor is not None:
        evidence.last_verified_at = now
        evidence.last_verification_status = verification_status.value

        record_custody_event(
            db,
            evidence=evidence,
            event_type=CustodyEventType.VERIFIED,
            actor=actor,
            reason="Integrity verification check on stored evidence copy",
            notes=f"Result: {verification_status.value}. {message}",
            evidence_hash_sha256=computed_sha256 or "GCM_AUTH_FAILED",
            commit=False,
        )

        append_audit_event(
            db,
            action=(
                "INTEGRITY_VERIFIED"
                if verification_status == VerificationStatus.MATCH
                else "INTEGRITY_VERIFICATION_FAILED"
            ),
            resource_type="evidence_item",
            resource_id=str(evidence.id),
            payload={
                "evidence_code": evidence.evidence_code,
                "status": verification_status.value,
                "gcm_authenticated": gcm_authenticated,
                "expected_sha256": evidence.sha256_hash,
                "computed_sha256": computed_sha256,
            },
            actor=actor,
            commit=True,
        )

    return {
        "evidence_id": str(evidence.id),
        "evidence_code": evidence.evidence_code,
        "status": verification_status.value,
        "match": verification_status == VerificationStatus.MATCH,
        "gcm_authenticated": gcm_authenticated,
        "expected_sha256": evidence.sha256_hash,
        "computed_sha256": computed_sha256,
        "expected_sha512": evidence.sha512_hash,
        "computed_sha512": computed_sha512,
        "verified_at": now.isoformat(),
        "message": message,
    }


def verify_candidate_copy(
    db: Session,
    *,
    evidence: EvidenceItem,
    candidate_bytes: bytes,
    candidate_filename: str,
    actor: User,
) -> dict[str, Any]:
    """Compare an uploaded candidate file copy against registered evidence hashes."""
    now = datetime.now(timezone.utc)
    computed_sha256, computed_sha512 = compute_evidence_hashes(candidate_bytes)
    sha256_ok = constant_time_equals(computed_sha256, evidence.sha256_hash)
    sha512_ok = constant_time_equals(computed_sha512, evidence.sha512_hash)

    verification_status = (
        VerificationStatus.MATCH if (sha256_ok and sha512_ok) else VerificationStatus.MISMATCH
    )
    message = (
        f"Candidate copy '{candidate_filename}' matches registered SHA-256 and SHA-512 hashes."
        if verification_status == VerificationStatus.MATCH
        else f"TAMPER/MISMATCH WARNING: Candidate copy '{candidate_filename}' does NOT match registered hashes."
    )

    record_custody_event(
        db,
        evidence=evidence,
        event_type=CustodyEventType.VERIFIED,
        actor=actor,
        reason=f"Candidate copy verification ({candidate_filename})",
        notes=f"Candidate result: {verification_status.value}. Candidate SHA-256: {computed_sha256}",
        evidence_hash_sha256=computed_sha256,
        commit=False,
    )
    append_audit_event(
        db,
        action="CANDIDATE_COPY_VERIFIED",
        resource_type="evidence_item",
        resource_id=str(evidence.id),
        payload={
            "evidence_code": evidence.evidence_code,
            "candidate_filename": candidate_filename,
            "status": verification_status.value,
            "expected_sha256": evidence.sha256_hash,
            "computed_sha256": computed_sha256,
        },
        actor=actor,
        commit=True,
    )

    return {
        "evidence_id": str(evidence.id),
        "evidence_code": evidence.evidence_code,
        "candidate_filename": candidate_filename,
        "candidate_size_bytes": len(candidate_bytes),
        "status": verification_status.value,
        "match": verification_status == VerificationStatus.MATCH,
        "expected_sha256": evidence.sha256_hash,
        "computed_sha256": computed_sha256,
        "expected_sha512": evidence.sha512_hash,
        "computed_sha512": computed_sha512,
        "verified_at": now.isoformat(),
        "message": message,
    }
