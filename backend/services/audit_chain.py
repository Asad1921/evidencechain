"""Tamper-evident hash chain and HMAC-SHA256 signature service for AuditLog.

Security rationale:
Every security-critical action (auth, denials, evidence upload, custody transfer,
verification, reports) is appended to `audit_log`. Each entry embeds:
1. A monotonic `sequence_index` (1, 2, 3, ...) to detect deletions or reordering.
2. `previous_hash` linking to the prior entry's `entry_hash` (genesis = 64 zeros).
3. `entry_hash` = SHA-256 over canonicalized entry fields + `previous_hash`.
4. `signature` = HMAC-SHA256 over `entry_hash` using `AUDIT_SIGNING_KEY_HEX`.

Verification walks the entire table from index 1 upward and reports the exact
first broken index/ID if any field was modified, deleted, or reordered.
"""

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from core.security import constant_time_equals, sign_hmac_sha256, verify_hmac_sha256
from models.audit import AuditLog
from models.user import User
from services.hashing import sha256_bytes

GENESIS_PREVIOUS_HASH = "0" * 64


def normalize_utc_iso(dt: datetime) -> str:
    """Normalize any naive or aware datetime to canonical UTC ISO-8601 string.

    Why: SQLite strips tzinfo on round-trip while PostgreSQL preserves it.
    Always normalizing to UTC ISO-8601 ensures identical hash inputs across DBs.
    """
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat()


def canonicalize_payload(payload: dict[str, Any] | None) -> str:
    """Serialize payload dict deterministically with sorted keys and no extra whitespace."""
    return json.dumps(payload or {}, sort_keys=True, separators=(",", ":"), default=str)


def compute_audit_entry_hash(
    *,
    sequence_index: int,
    timestamp: datetime,
    actor_id: uuid.UUID | None,
    actor_username: str | None,
    actor_role: str | None,
    action: str,
    resource_type: str,
    resource_id: str | None,
    payload_json: str,
    previous_hash: str,
) -> str:
    """Compute SHA-256 over the canonical representation of an audit entry."""
    canonical = "|".join(
        [
            str(sequence_index),
            normalize_utc_iso(timestamp),
            str(actor_id) if actor_id else "",
            actor_username or "",
            actor_role or "",
            action,
            resource_type,
            resource_id or "",
            payload_json,
            previous_hash,
        ]
    )
    return sha256_bytes(canonical.encode("utf-8"))


def append_audit_event(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    payload: dict[str, Any] | None = None,
    actor: User | None = None,
    actor_username: str | None = None,
    actor_role: str | None = None,
    commit: bool = True,
) -> AuditLog:
    """Append a new hash-chained and HMAC-signed entry to `audit_log`."""
    # Serialize the head lookup and append across concurrent PostgreSQL writers.
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(212026)"))
    latest = db.execute(
        select(AuditLog).order_by(AuditLog.sequence_index.desc()).limit(1)
    ).scalar_one_or_none()

    next_index = 1 if latest is None else latest.sequence_index + 1
    prev_hash = GENESIS_PREVIOUS_HASH if latest is None else latest.entry_hash
    now = datetime.now(timezone.utc)

    resolved_actor_id = actor.id if actor else None
    resolved_username = actor.username if actor else actor_username
    resolved_role = actor.role.value if actor else actor_role
    payload_json = canonicalize_payload(payload)

    entry_hash = compute_audit_entry_hash(
        sequence_index=next_index,
        timestamp=now,
        actor_id=resolved_actor_id,
        actor_username=resolved_username,
        actor_role=resolved_role,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        payload_json=payload_json,
        previous_hash=prev_hash,
    )
    signature = sign_hmac_sha256(entry_hash.encode("utf-8"))

    entry = AuditLog(
        sequence_index=next_index,
        timestamp=now,
        actor_id=resolved_actor_id,
        actor_username=resolved_username,
        actor_role=resolved_role,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        payload_json=payload_json,
        previous_hash=prev_hash,
        entry_hash=entry_hash,
        signature=signature,
        signature_algorithm="HMAC-SHA256",
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    else:
        db.flush()
    return entry


def verify_audit_chain(db: Session) -> dict[str, Any]:
    """Recompute every hash link and HMAC signature in `audit_log`.

    Returns a structured verification report identifying the exact first broken
    `sequence_index` and entry ID if tampering, deletion, or reordering occurred.
    """
    rows = db.execute(select(AuditLog).order_by(AuditLog.sequence_index.asc())).scalars().all()
    total = len(rows)

    if total == 0:
        return {
            "valid": True,
            "status": "VALID",
            "total_entries": 0,
            "verified_count": 0,
            "first_broken_index": None,
            "first_broken_id": None,
            "failure_reason": None,
            "blocks": [],
        }

    expected_prev_hash = GENESIS_PREVIOUS_HASH
    first_broken_index: int | None = None
    first_broken_id: str | None = None
    failure_reason: str | None = None
    verified_count = 0
    blocks: list[dict[str, Any]] = []

    for expected_index, row in enumerate(rows, start=1):
        block_valid = True
        reason: str | None = None

        if row.signature_algorithm != "HMAC-SHA256":
            block_valid = False
            reason = "Unexpected authentication algorithm"
        elif row.sequence_index != expected_index:
            block_valid = False
            reason = (
                f"Sequence gap or reordering detected: expected index {expected_index}, "
                f"found {row.sequence_index}"
            )
        elif not constant_time_equals(row.previous_hash, expected_prev_hash):
            block_valid = False
            reason = "Previous hash pointer mismatch (broken chain link)"
        else:
            recomputed = compute_audit_entry_hash(
                sequence_index=row.sequence_index,
                timestamp=row.timestamp,
                actor_id=row.actor_id,
                actor_username=row.actor_username,
                actor_role=row.actor_role,
                action=row.action,
                resource_type=row.resource_type,
                resource_id=row.resource_id,
                payload_json=row.payload_json,
                previous_hash=row.previous_hash,
            )
            if not constant_time_equals(row.entry_hash, recomputed):
                block_valid = False
                reason = "Entry SHA-256 hash mismatch (record data altered)"
            elif not verify_hmac_sha256(row.entry_hash.encode("utf-8"), row.signature):
                block_valid = False
                reason = "HMAC-SHA256 signature verification failed"

        if block_valid and first_broken_index is None:
            verified_count += 1
        elif not block_valid and first_broken_index is None:
            first_broken_index = row.sequence_index
            first_broken_id = str(row.id)
            failure_reason = reason

        blocks.append(
            {
                "id": str(row.id),
                "sequence_index": row.sequence_index,
                "action": row.action,
                "actor_username": row.actor_username,
                "timestamp": normalize_utc_iso(row.timestamp),
                "previous_hash": row.previous_hash,
                "entry_hash": row.entry_hash,
                "valid": block_valid
                and (first_broken_index is None or row.sequence_index < first_broken_index),
                "reason": reason,
            }
        )

        # Advance expected_prev_hash to stored entry_hash so downstream blocks
        # accurately reflect whether their own link to the preceding block holds.
        expected_prev_hash = row.entry_hash

    is_valid = first_broken_index is None
    return {
        "valid": is_valid,
        "status": "VALID" if is_valid else "BROKEN",
        "total_entries": total,
        "verified_count": verified_count,
        "first_broken_index": first_broken_index,
        "first_broken_id": first_broken_id,
        "failure_reason": failure_reason,
        "blocks": blocks,
    }


def simulate_audit_tamper(
    db: Session,
    *,
    sequence_index: int | None = None,
    tamper_note: str = "DEMO_TAMPERED_PAYLOAD",
) -> dict[str, Any]:
    """DEMO ONLY: Directly mutate an audit_log row in SQL without updating hashes.

    Why: Demonstrates live during the course exhibition that altering even one
    character of a stored audit record immediately breaks the hash chain at that
    exact sequence index.
    """
    if sequence_index is None:
        target = db.execute(
            select(AuditLog).order_by(AuditLog.sequence_index.asc()).limit(1)
        ).scalar_one_or_none()
    else:
        target = db.execute(
            select(AuditLog).where(AuditLog.sequence_index == sequence_index)
        ).scalar_one_or_none()

    if target is None:
        raise ValueError("Target audit log entry not found")

    original_payload = target.payload_json
    tampered_payload = json.dumps(
        {
            "tampered_demo": True,
            "injected_note": tamper_note,
            "original_length": len(original_payload),
        },
        sort_keys=True,
        separators=(",", ":"),
    )

    from sqlalchemy import update as sa_update

    if db.bind and db.bind.dialect.name == "postgresql":
        db.execute(text("SET LOCAL evidencechain.allow_demo_tamper = 'on'"))

    db.execute(
        sa_update(AuditLog).where(AuditLog.id == target.id).values(payload_json=tampered_payload)
    )
    db.commit()

    return {
        "demo_only": True,
        "tampered_sequence_index": target.sequence_index,
        "tampered_entry_id": str(target.id),
        "original_payload": original_payload,
        "tampered_payload": tampered_payload,
    }
