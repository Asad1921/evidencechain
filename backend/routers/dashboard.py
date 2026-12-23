"""Dashboard summary metrics and recent activity endpoint."""

from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from core.rbac import get_current_user
from models.audit import AuditLog
from models.case import Case
from models.custody import CustodyEvent
from models.evidence import EvidenceItem
from models.user import User
from services.audit_chain import normalize_utc_iso, verify_audit_chain

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/stats")
def get_dashboard_stats(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Return aggregated counts, integrity distribution, audit chain health, and recent logs."""
    total_cases = db.execute(select(func.count(Case.id))).scalar_one()
    total_evidence = db.execute(select(func.count(EvidenceItem.id))).scalar_one()
    total_custody_events = db.execute(select(func.count(CustodyEvent.id))).scalar_one()
    total_users = db.execute(select(func.count(User.id))).scalar_one()

    evidence_items = db.execute(
        select(EvidenceItem.last_verification_status, EvidenceItem.current_status)
    ).all()
    integrity_counts = {"MATCH": 0, "MISMATCH": 0, "GCM_AUTH_FAILED": 0, "UNVERIFIED": 0}
    status_counts: dict[str, int] = {}

    for ev in evidence_items:
        v_status = ev.last_verification_status or "UNVERIFIED"
        integrity_counts[v_status] = integrity_counts.get(v_status, 0) + 1
        status_counts[ev.current_status] = status_counts.get(ev.current_status, 0) + 1

    # UTC calendar days include quiet dates, so all charts share the same axis.
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    start = today - timedelta(days=29)
    days = {
        (start + timedelta(days=i))
        .date()
        .isoformat(): {"events": 0, "evidence": 0, "cases": 0, "checks": 0}
        for i in range(30)
    }
    for field, key in [
        (Case.created_at, "cases"),
        (EvidenceItem.created_at, "evidence"),
        (CustodyEvent.occurred_at, "events"),
    ]:
        for ts in db.scalars(select(field).where(field >= start)):
            day = normalize_utc_iso(ts)[:10]
            if day in days:
                days[day][key] += 1
    for ts in db.scalars(
        select(CustodyEvent.occurred_at).where(
            CustodyEvent.occurred_at >= start, CustodyEvent.event_type == "VERIFIED"
        )
    ):
        day = normalize_utc_iso(ts)[:10]
        if day in days:
            days[day]["checks"] += 1

    audit_summary = verify_audit_chain(db)

    recent_audit = (
        db.execute(select(AuditLog).order_by(AuditLog.sequence_index.desc()).limit(10))
        .scalars()
        .all()
    )

    return {
        "activity": [{"date": date, **values} for date, values in days.items()],
        "counts": {
            "checks": db.scalar(
                select(func.count(CustodyEvent.id)).where(CustodyEvent.event_type == "VERIFIED")
            ),
            "cases": total_cases,
            "evidence_items": total_evidence,
            "custody_events": total_custody_events,
            "users": total_users,
            "audit_entries": audit_summary["total_entries"],
        },
        "integrity_summary": integrity_counts,
        "custody_status_breakdown": status_counts,
        "audit_chain": {
            "status": audit_summary["status"],
            "valid": audit_summary["valid"],
            "total_entries": audit_summary["total_entries"],
            "verified_count": audit_summary["verified_count"],
            "first_broken_index": audit_summary["first_broken_index"],
        },
        "recent_activity": [
            {
                "id": str(row.id),
                "sequence_index": row.sequence_index,
                "action": row.action,
                "actor_username": row.actor_username,
                "actor_role": row.actor_role,
                "resource_type": row.resource_type,
                "resource_id": row.resource_id,
                "timestamp": normalize_utc_iso(row.timestamp),
            }
            for row in recent_audit
        ],
    }


@router.get("/custody")
def custody_register(
    _current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[dict]:
    """Custody events across all cases. Details remain available on each record."""
    stmt = (
        select(
            CustodyEvent, EvidenceItem.evidence_code, EvidenceItem.original_filename, User.full_name
        )
        .join(EvidenceItem, EvidenceItem.id == CustodyEvent.evidence_id)
        .join(User, User.id == CustodyEvent.actor_id)
        .order_by(CustodyEvent.occurred_at.desc(), CustodyEvent.sequence_number.desc())
    )
    return [
        dict(
            id=event.id,
            event_type=event.event_type,
            evidence_id=event.evidence_id,
            actor_name=name,
            actor_role=event.actor_role,
            reason=event.reason,
            occurred_at=normalize_utc_iso(event.occurred_at),
            evidence_code=code,
            filename=filename,
            sequence_number=event.sequence_number,
        )
        for event, code, filename, name in db.execute(stmt)
    ]
