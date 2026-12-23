"""Case management REST endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from core.rbac import get_current_user, require_roles
from models.case import Case
from models.enums import UserRole
from models.user import User
from schemas.case import CaseDetails, CaseCreate, CaseOut, CaseStatusUpdate
from services.audit_chain import append_audit_event

router = APIRouter(prefix="/cases", tags=["Cases"])
MANAGERS = (UserRole.ADMIN, UserRole.INVESTIGATOR, UserRole.EVIDENCE_CUSTODIAN)


def check_lead(db, lead_id):
    lead = db.get(User, lead_id)
    if not lead or not lead.is_active or lead.role not in MANAGERS:
        raise HTTPException(422, "Select an active case manager as lead")


def _to_case_out(case: Case) -> CaseOut:
    return CaseOut(
        id=case.id,
        case_number=case.case_number,
        title=case.title,
        description=case.description,
        status=case.status,
        lead_investigator_id=case.lead_investigator_id,
        created_by_id=case.created_by_id,
        created_at=case.created_at,
        updated_at=case.updated_at,
        evidence_count=len(case.evidence_items),
    )


@router.get("", response_model=list[CaseOut])
def list_cases(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CaseOut]:
    """List all forensic cases."""
    cases = db.execute(select(Case).order_by(Case.created_at.desc())).scalars().all()
    return [_to_case_out(c) for c in cases]


@router.post("", response_model=CaseOut, status_code=status.HTTP_201_CREATED)
def create_case(
    payload: CaseCreate,
    current_user: User = Depends(require_roles(*MANAGERS)),
    db: Session = Depends(get_db),
) -> CaseOut:
    """Create a new investigation case."""
    existing = db.execute(
        select(Case).where(Case.case_number == payload.case_number)
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Case number '{payload.case_number}' already exists",
        )

    lead_id = payload.lead_investigator_id or current_user.id
    check_lead(db, lead_id)

    case = Case(
        case_number=payload.case_number,
        title=payload.title,
        description=payload.description,
        lead_investigator_id=lead_id,
        created_by_id=current_user.id,
    )
    db.add(case)
    db.flush()
    db.refresh(case)

    append_audit_event(
        db,
        action="CASE_CREATED",
        resource_type="case",
        resource_id=str(case.id),
        payload={"case_number": case.case_number, "title": case.title},
        actor=current_user,
    )
    return _to_case_out(case)


@router.get("/{case_id}", response_model=CaseOut)
def get_case(
    case_id: uuid.UUID,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CaseOut:
    """Retrieve details for a single case."""
    case = db.execute(select(Case).where(Case.id == case_id)).scalar_one_or_none()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return _to_case_out(case)


@router.patch("/{case_id}/status", response_model=CaseOut)
def update_case_status(
    case_id: uuid.UUID,
    payload: CaseStatusUpdate,
    current_user: User = Depends(require_roles(*MANAGERS)),
    db: Session = Depends(get_db),
) -> CaseOut:
    """Update a case's lifecycle status (OPEN, IN_PROGRESS, CLOSED, ARCHIVED)."""
    case = db.execute(select(Case).where(Case.id == case_id)).scalar_one_or_none()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

    if case.status == payload.status:
        return _to_case_out(case)
    old_status = case.status.value
    case.status = payload.status
    db.flush()
    db.refresh(case)

    append_audit_event(
        db,
        action="CASE_STATUS_UPDATED",
        resource_type="case",
        resource_id=str(case.id),
        payload={
            "case_number": case.case_number,
            "old_status": old_status,
            "new_status": case.status.value,
        },
        actor=current_user,
    )
    return _to_case_out(case)


@router.patch("/{case_id}", response_model=CaseOut)
def update_case(
    case_id: uuid.UUID,
    payload: CaseDetails,
    current_user: User = Depends(require_roles(*MANAGERS)),
    db: Session = Depends(get_db),
) -> CaseOut:
    """Edit case details without changing the case number or evidence records."""
    case = db.scalar(select(Case).where(Case.id == case_id).with_for_update())
    if not case:
        raise HTTPException(404, "Case not found")
    lead = payload.lead_investigator_id or case.lead_investigator_id or current_user.id
    check_lead(db, lead)
    changes = {}
    for name, value in (
        ("title", payload.title),
        ("description", payload.description),
        ("lead_investigator_id", lead),
    ):
        if getattr(case, name) != value:
            changes[name] = True
            setattr(case, name, value)
    if changes:
        db.flush()
        append_audit_event(
            db,
            action="CASE_UPDATED",
            resource_type="case",
            resource_id=str(case.id),
            payload={
                "case_number": case.case_number,
                "fields": sorted(changes),
                "lead_id": str(lead),
            },
            actor=current_user,
        )
    return _to_case_out(case)
