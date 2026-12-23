"""Forensic PDF and JSON report download and history endpoints."""

import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from core.rbac import get_current_user
from models.case import Case
from models.enums import ReportFormat
from models.evidence import EvidenceItem
from models.report import ReportRecord
from models.user import User
from schemas.report import ReportRecordOut
from services.reports import (
    build_case_report_payload,
    build_evidence_report_payload,
    persist_report_record,
    render_case_pdf,
    render_evidence_pdf,
)

router = APIRouter(prefix="/reports", tags=["Forensic Reports"])


@router.get("", response_model=list[ReportRecordOut])
def list_report_records(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ReportRecord]:
    """List previously generated forensic report metadata records."""
    return list(
        db.execute(select(ReportRecord).order_by(ReportRecord.generated_at.desc()).limit(100))
        .scalars()
        .all()
    )


@router.get("/evidence/{evidence_id}")
def generate_evidence_report(
    evidence_id: uuid.UUID,
    format: ReportFormat = Query(default=ReportFormat.PDF),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Generate and download a forensic PDF or JSON report for an evidence item."""
    evidence = db.execute(
        select(EvidenceItem).where(EvidenceItem.id == evidence_id)
    ).scalar_one_or_none()
    if evidence is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence item not found")

    case = db.execute(select(Case).where(Case.id == evidence.case_id)).scalar_one_or_none()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent case not found")

    report_data = build_evidence_report_payload(
        db, evidence=evidence, case=case, generated_by=current_user
    )
    pdf_bytes = render_evidence_pdf(report_data) if format == ReportFormat.PDF else None
    persist_report_record(
        db,
        report_code=report_data["report_metadata"]["report_code"],
        report_sha256=report_data["report_sha256"],
        report_format=format,
        audit_chain_status=report_data["audit_chain_verification"]["status"],
        integrity_status=report_data["integrity_verification"]["status"],
        generated_by=current_user,
        evidence_id=evidence.id,
        case_id=case.id,
    )

    if format == ReportFormat.JSON:
        content = json.dumps(report_data, indent=2).encode("utf-8")
        return Response(
            content=content,
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="{evidence.evidence_code}_forensic_report.json"',
                "X-Report-SHA256": report_data["report_sha256"],
            },
        )

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{evidence.evidence_code}_forensic_report.pdf"',
            "X-Report-SHA256": report_data["report_sha256"],
        },
    )


@router.get("/case/{case_id}")
def generate_case_report(
    case_id: uuid.UUID,
    format: ReportFormat = Query(default=ReportFormat.PDF),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Generate and download a forensic summary PDF or JSON report for an entire case."""
    case = db.execute(select(Case).where(Case.id == case_id)).scalar_one_or_none()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

    report_data = build_case_report_payload(db, case=case, generated_by=current_user)
    pdf_bytes = render_case_pdf(report_data) if format == ReportFormat.PDF else None
    persist_report_record(
        db,
        report_code=report_data["report_metadata"]["report_code"],
        report_sha256=report_data["report_sha256"],
        report_format=format,
        audit_chain_status=report_data["audit_chain_verification"]["status"],
        integrity_status=report_data["overall_integrity_status"],
        generated_by=current_user,
        case_id=case.id,
    )

    if format == ReportFormat.JSON:
        content = json.dumps(report_data, indent=2).encode("utf-8")
        return Response(
            content=content,
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="{case.case_number}_case_report.json"',
                "X-Report-SHA256": report_data["report_sha256"],
            },
        )

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{case.case_number}_case_report.pdf"',
            "X-Report-SHA256": report_data["report_sha256"],
        },
    )
