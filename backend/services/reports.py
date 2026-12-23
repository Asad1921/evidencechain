"""Forensic Report generation service (PDF via ReportLab and JSON).

Security rationale:
- Reports summarize evidence metadata, cryptographic hashes, chronological custody
  timeline, examination notes, live integrity verification status, and audit
  chain verification status.
- Secret keys, encryption master keys, and plaintext passwords are NEVER included.
- Every generated report includes a deterministic SHA-256 `report_sha256` digest
  and is logged to both `report_records` and `audit_log`.
"""

import io
from html import escape
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import CondPageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from models.case import Case
from models.enums import ReportFormat
from models.evidence import EvidenceItem
from models.report import ReportRecord
from models.user import User
from services.audit_chain import append_audit_event, normalize_utc_iso, verify_audit_chain
from services.custody import verify_stored_evidence_integrity
from services.hashing import sha256_bytes


def _user_lookup_map(db: Session) -> dict[uuid.UUID, str]:
    users = db.execute(select(User.id, User.username, User.full_name, User.role)).all()
    return {row.id: f"{row.full_name} (@{row.username}, {row.role.value})" for row in users}


def build_evidence_report_payload(
    db: Session,
    *,
    evidence: EvidenceItem,
    case: Case,
    generated_by: User,
) -> dict[str, Any]:
    """Assemble structured forensic report JSON for a single evidence item."""
    user_map = _user_lookup_map(db)
    now = datetime.now(timezone.utc)
    report_code = f"RPT-{now.strftime('%Y%m%d%H%M%S')}-{str(uuid.uuid4())[:6].upper()}"

    # Perform non-mutating live integrity verification and audit chain verification
    integrity = verify_stored_evidence_integrity(db, evidence=evidence, actor=None, log_event=False)
    audit_status = verify_audit_chain(db)

    custody_rows = [
        {
            "sequence_number": ev.sequence_number,
            "event_type": ev.event_type.value,
            "actor": user_map.get(ev.actor_id, str(ev.actor_id)),
            "actor_role": ev.actor_role,
            "from_user": user_map.get(ev.from_user_id) if ev.from_user_id else None,
            "to_user": user_map.get(ev.to_user_id) if ev.to_user_id else None,
            "reason": ev.reason,
            "tool_used": ev.tool_used,
            "notes": ev.notes,
            "evidence_hash_sha256": ev.evidence_hash_sha256,
            "occurred_at": normalize_utc_iso(ev.occurred_at),
        }
        for ev in sorted(evidence.custody_events, key=lambda item: item.sequence_number)
    ]

    exam_rows = [
        {
            "id": str(note.id),
            "analyst": user_map.get(note.analyst_id, str(note.analyst_id)),
            "tool_name": note.tool_name,
            "tool_version": note.tool_version,
            "findings": note.findings,
            "working_copy_hash_sha256": note.working_copy_hash_sha256,
            "examined_at": normalize_utc_iso(note.examined_at),
        }
        for note in sorted(evidence.examination_notes, key=lambda item: item.examined_at)
    ]

    body: dict[str, Any] = {
        "report_metadata": {
            "report_code": report_code,
            "system": "EvidenceChain — Digital Evidence Management",
            "generated_at": now.isoformat(),
            "generated_by": f"{generated_by.full_name} (@{generated_by.username}, {generated_by.role.value})",
        },
        "case": {
            "id": str(case.id),
            "case_number": case.case_number,
            "title": case.title,
            "status": case.status.value,
            "description": case.description,
        },
        "evidence": {
            "id": str(evidence.id),
            "evidence_code": evidence.evidence_code,
            "description": evidence.description,
            "source_device": evidence.source_device,
            "acquisition_method": evidence.acquisition_method,
            "acquisition_location": evidence.acquisition_location,
            "acquired_at": normalize_utc_iso(evidence.acquired_at),
            "acquired_by": user_map.get(evidence.acquired_by_id, str(evidence.acquired_by_id)),
            "current_custodian": (
                user_map.get(evidence.current_custodian_id)
                if evidence.current_custodian_id
                else None
            ),
            "current_status": evidence.current_status,
            "original_filename": evidence.original_filename,
            "mime_type": evidence.mime_type,
            "file_size_bytes": evidence.file_size_bytes,
            "sha256_hash": evidence.sha256_hash,
            "sha512_hash": evidence.sha512_hash,
            "encryption_algorithm": evidence.encryption_algorithm,
            "encryption_nonce_hex": evidence.encryption_nonce,
        },
        "integrity_verification": integrity,
        "audit_chain_verification": {
            "status": audit_status["status"],
            "valid": audit_status["valid"],
            "total_entries": audit_status["total_entries"],
            "verified_count": audit_status["verified_count"],
            "first_broken_index": audit_status["first_broken_index"],
            "failure_reason": audit_status["failure_reason"],
        },
        "custody_timeline": custody_rows,
        "examination_notes": exam_rows,
    }

    canonical_report = json.dumps(body, sort_keys=True, separators=(",", ":"), default=str)
    body["report_sha256"] = sha256_bytes(canonical_report.encode("utf-8"))
    return body


def build_case_report_payload(
    db: Session,
    *,
    case: Case,
    generated_by: User,
) -> dict[str, Any]:
    """Assemble structured forensic report JSON covering an entire Case and its evidence items."""
    user_map = _user_lookup_map(db)
    now = datetime.now(timezone.utc)
    report_code = f"RPT-CASE-{now.strftime('%Y%m%d%H%M%S')}-{str(uuid.uuid4())[:6].upper()}"

    audit_status = verify_audit_chain(db)
    evidence_summaries = []
    overall_integrity = "MATCH"

    for item in sorted(case.evidence_items, key=lambda e: e.created_at):
        integrity = verify_stored_evidence_integrity(db, evidence=item, actor=None, log_event=False)
        if integrity["status"] != "MATCH":
            overall_integrity = integrity["status"]
        evidence_summaries.append(
            {
                "id": str(item.id),
                "evidence_code": item.evidence_code,
                "original_filename": item.original_filename,
                "file_size_bytes": item.file_size_bytes,
                "sha256_hash": item.sha256_hash,
                "sha512_hash": item.sha512_hash,
                "current_status": item.current_status,
                "custody_event_count": len(item.custody_events),
                "examination_count": len(item.examination_notes),
                "integrity_status": integrity["status"],
                "gcm_authenticated": integrity["gcm_authenticated"],
            }
        )

    if not evidence_summaries:
        overall_integrity = "NO_EVIDENCE"

    body: dict[str, Any] = {
        "report_metadata": {
            "report_code": report_code,
            "system": "EvidenceChain — Digital Evidence Management",
            "generated_at": now.isoformat(),
            "generated_by": f"{generated_by.full_name} (@{generated_by.username}, {generated_by.role.value})",
        },
        "case": {
            "id": str(case.id),
            "case_number": case.case_number,
            "title": case.title,
            "status": case.status.value,
            "description": case.description,
            "lead_investigator": (
                user_map.get(case.lead_investigator_id) if case.lead_investigator_id else None
            ),
            "created_at": normalize_utc_iso(case.created_at),
        },
        "overall_integrity_status": overall_integrity,
        "audit_chain_verification": {
            "status": audit_status["status"],
            "valid": audit_status["valid"],
            "total_entries": audit_status["total_entries"],
            "verified_count": audit_status["verified_count"],
            "first_broken_index": audit_status["first_broken_index"],
            "failure_reason": audit_status["failure_reason"],
        },
        "evidence_items": evidence_summaries,
    }

    canonical_report = json.dumps(body, sort_keys=True, separators=(",", ":"), default=str)
    body["report_sha256"] = sha256_bytes(canonical_report.encode("utf-8"))
    return body


def page_footer(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(colors.HexColor("#436469"))
    canvas.setFont("Helvetica", 8)
    canvas.drawString(40, 21, "EvidenceChain    /    Digital Forensics")
    canvas.drawRightString(letter[0] - 40, 21, f"Page {doc.page}")
    canvas.restoreState()


def render_evidence_pdf(report_data: dict[str, Any]) -> bytes:
    """Render an evidence forensic report dictionary into a formatted ReportLab PDF."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=0.55 * inch,
        rightMargin=0.55 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
        title=f"Forensic Report - {report_data['evidence']['evidence_code']}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "EC_Title",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=colors.HexColor("#102a30"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "EC_Sub",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#475569"),
        spaceAfter=12,
    )
    section_style = ParagraphStyle(
        "EC_Sec",
        parent=styles["Heading2"],
        fontSize=11,
        textColor=colors.HexColor("#0f766e"),
        spaceBefore=10,
        spaceAfter=6,
    )
    mono_style = ParagraphStyle(
        "EC_Mono", parent=styles["Normal"], fontName="Courier", fontSize=7.5, leading=9.5
    )
    body_style = ParagraphStyle("EC_Body", parent=styles["Normal"], fontSize=8.5, leading=11)

    elements: list[Any] = []
    meta = report_data["report_metadata"]
    case = report_data["case"]
    ev = report_data["evidence"]
    integ = report_data["integrity_verification"]
    audit = report_data["audit_chain_verification"]

    elements.append(
        Paragraph("EvidenceChain — Forensic Evidence &amp; Chain of Custody Report", title_style)
    )
    elements.append(
        Paragraph(
            f"Report Code: <b>{meta['report_code']}</b> | Generated (UTC): {meta['generated_at']}<br/>"
            f"Prepared By: {escape(meta['generated_by'])} | {meta['system']}",
            subtitle_style,
        )
    )

    # Status Banner Table
    integ_ok = integ["status"] == "MATCH"
    audit_ok = audit["valid"]
    banner_table = Table(
        [
            [
                Paragraph(f"<b>Evidence Integrity:</b> {integ['status']}", body_style),
                Paragraph(
                    f"<b>AES-256-GCM Tag:</b> {'AUTHENTICATED' if integ['gcm_authenticated'] else 'FAILED'}",
                    body_style,
                ),
                Paragraph(
                    f"<b>Audit Hash Chain:</b> {audit['status']} ({audit['verified_count']}/{audit['total_entries']})",
                    body_style,
                ),
            ]
        ],
        colWidths=[2.3 * inch, 2.4 * inch, 2.7 * inch],
    )
    banner_table.setStyle(
        TableStyle(
            [
                (
                    "BACKGROUND",
                    (0, 0),
                    (-1, -1),
                    colors.HexColor("#f0fdf4" if (integ_ok and audit_ok) else "#fef2f2"),
                ),
                (
                    "BOX",
                    (0, 0),
                    (-1, -1),
                    1,
                    colors.HexColor("#16a34a" if (integ_ok and audit_ok) else "#dc2626"),
                ),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(banner_table)

    # Case & Evidence Metadata
    elements.append(Paragraph("1. Case &amp; Evidence Acquisition Details", section_style))
    meta_rows = [
        ["Case", f"{case['case_number']} — {case['title']} ({case['status']})"],
        ["Evidence Code", ev["evidence_code"]],
        ["Description", Paragraph(escape(ev["description"]), body_style)],
        ["Source Device", ev["source_device"]],
        ["Acquisition Method", ev["acquisition_method"]],
        ["Acquisition Location", ev["acquisition_location"]],
        ["Acquired At (UTC)", ev["acquired_at"]],
        ["Acquired By", ev["acquired_by"]],
        ["Current Custodian", ev["current_custodian"] or "Unassigned / Vault"],
        [
            "Original Filename",
            f"{ev['original_filename']} ({ev['mime_type']}, {ev['file_size_bytes']} bytes)",
        ],
        [
            "Encryption at Rest",
            f"{ev['encryption_algorithm']} (Nonce: {ev['encryption_nonce_hex']})",
        ],
    ]
    meta_rows = [
        [k, Paragraph(escape(v), body_style) if isinstance(v, str) else v] for k, v in meta_rows
    ]
    meta_table = Table(meta_rows, splitInRow=1, colWidths=[1.8 * inch, 5.6 * inch])
    meta_table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f8fafc")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(meta_table)

    # Cryptographic Hashes
    elements.append(Paragraph("2. Cryptographic Integrity Hashes", section_style))
    hash_rows = [
        ["Registered SHA-256", Paragraph(ev["sha256_hash"], mono_style)],
        [
            "Computed SHA-256",
            Paragraph(integ["computed_sha256"] or "N/A (GCM Auth Failed)", mono_style),
        ],
        ["Registered SHA-512", Paragraph(ev["sha512_hash"], mono_style)],
        [
            "Computed SHA-512",
            Paragraph(integ["computed_sha512"] or "N/A (GCM Auth Failed)", mono_style),
        ],
        ["Verification Message", Paragraph(integ["message"], body_style)],
    ]
    hash_table = Table(hash_rows, colWidths=[1.8 * inch, 5.6 * inch])
    hash_table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f8fafc")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(hash_table)

    # Keep a long timeline together on a fresh page when space is limited.
    if len(report_data["custody_timeline"]) > 3:
        elements.append(CondPageBreak(5.25 * inch))
    elements.append(Paragraph("3. Chronological Chain of Custody Timeline", section_style))
    custody_table_rows = [
        ["#", "Event", "Time (UTC)", "Actor & Role", "Details / Notes", "SHA-256 prefix"]
    ]
    for item in report_data["custody_timeline"]:
        detail_parts = []
        if item["from_user"] or item["to_user"]:
            detail_parts.append(
                f"From {item['from_user']} to {item['to_user'] or 'unassigned'}"
                if item["from_user"]
                else f"To {item['to_user']}"
            )
        if item["tool_used"]:
            detail_parts.append(f"Tool: {item['tool_used']}")
        if item["reason"]:
            detail_parts.append(f"Reason: {item['reason']}")
        if item["notes"]:
            detail_parts.append(item["notes"])
        custody_table_rows.append(
            [
                str(item["sequence_number"]),
                "CHECKED" if item["event_type"] == "VERIFIED" else item["event_type"],
                Paragraph(item["occurred_at"][:19].replace("T", "<br/>"), mono_style),
                Paragraph(escape(item["actor"]), body_style),
                Paragraph(escape(" | ".join(detail_parts) or "-"), body_style),
                Paragraph(
                    (
                        item["evidence_hash_sha256"][:12] + "..."
                        if len(item["evidence_hash_sha256"]) == 64
                        else "Unavailable"
                    ),
                    mono_style,
                ),
            ]
        )

    custody_table = Table(
        custody_table_rows,
        colWidths=[0.32 * inch, 1.09 * inch, 1.00 * inch, 1.45 * inch, 2.40 * inch, 1.14 * inch],
        repeatRows=1,
        splitInRow=1,
    )
    custody_table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#102a30")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(custody_table)

    # Examination Notes
    if report_data["examination_notes"]:
        elements.append(Paragraph("4. Forensic Examination Notes", section_style))
        exam_rows = [["Examined At (UTC)", "Analyst", "Tool", "Findings"]]
        for note in report_data["examination_notes"]:
            tool = f"{note['tool_name']} {note['tool_version'] or ''}".strip()
            exam_rows.append(
                [
                    Paragraph(note["examined_at"][:19].replace("T", "<br/>"), mono_style),
                    Paragraph(escape(note["analyst"]), body_style),
                    Paragraph(escape(tool), body_style),
                    Paragraph(escape(note["findings"]), body_style),
                ]
            )
        exam_table = Table(
            exam_rows,
            colWidths=[1.4 * inch, 1.6 * inch, 1.3 * inch, 3.1 * inch],
            repeatRows=1,
            splitInRow=1,
        )
        exam_table.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        elements.append(exam_table)

    elements.append(Spacer(1, 14))
    elements.append(
        Paragraph(
            f"<b>Report Content SHA-256 Digest:</b> <font face='Courier'>{report_data['report_sha256']}</font>",
            body_style,
        )
    )

    doc.build(elements, onFirstPage=page_footer, onLaterPages=page_footer)
    return buffer.getvalue()


def render_case_pdf(report_data: dict[str, Any]) -> bytes:
    """Render a case-level summary forensic report into a ReportLab PDF."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=0.55 * inch,
        rightMargin=0.55 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
        title=f"Case Forensic Report - {report_data['case']['case_number']}",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("EC_CTitle", parent=styles["Heading1"], fontSize=16, spaceAfter=4)
    sub_style = ParagraphStyle(
        "EC_CSub",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#475569"),
        spaceAfter=10,
    )
    section_style = ParagraphStyle(
        "EC_CSec",
        parent=styles["Heading2"],
        fontSize=11,
        textColor=colors.HexColor("#0f766e"),
        spaceBefore=10,
        spaceAfter=6,
    )
    body_style = ParagraphStyle("EC_CBody", parent=styles["Normal"], fontSize=8.5, leading=11)
    mono_style = ParagraphStyle(
        "EC_CMono", parent=styles["Normal"], fontName="Courier", fontSize=7.5, leading=9.5
    )

    meta = report_data["report_metadata"]
    case = report_data["case"]
    audit = report_data["audit_chain_verification"]

    elements: list[Any] = [
        Paragraph(f"EvidenceChain — Case Forensic Summary ({case['case_number']})", title_style),
        Paragraph(
            f"Report Code: <b>{meta['report_code']}</b> | Generated: {meta['generated_at']}<br/>"
            f"Prepared By: {escape(meta['generated_by'])}",
            sub_style,
        ),
        Paragraph("Case Overview", section_style),
    ]

    case_table = Table(
        [
            ["Case Number", Paragraph(escape(case["case_number"]), body_style)],
            ["Title", Paragraph(escape(case["title"]), body_style)],
            ["Status", case["status"]],
            [
                "Lead Investigator",
                Paragraph(escape(case["lead_investigator"] or "Unassigned"), body_style),
            ],
            ["Overall Integrity", report_data["overall_integrity_status"]],
            [
                "Audit Chain Status",
                f"{audit['status']} ({audit['verified_count']}/{audit['total_entries']} entries)",
            ],
        ],
        colWidths=[1.8 * inch, 5.6 * inch],
    )
    case_table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f8fafc")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(case_table)

    elements.append(Paragraph("Registered Evidence Items", section_style))
    ev_rows = [["Code", "Filename", "Size (B)", "Status", "Integrity", "SHA-256 (Prefix)"]]
    for item in report_data["evidence_items"]:
        ev_rows.append(
            [
                Paragraph(item["evidence_code"], mono_style),
                Paragraph(item["original_filename"], body_style),
                str(item["file_size_bytes"]),
                Paragraph(item["current_status"], body_style),
                Paragraph(item["integrity_status"], body_style),
                Paragraph(item["sha256_hash"][:20] + "...", mono_style),
            ]
        )
    ev_table = Table(
        ev_rows,
        colWidths=[1.2 * inch, 1.8 * inch, 0.8 * inch, 1.0 * inch, 1.1 * inch, 1.5 * inch],
        repeatRows=1,
        splitInRow=1,
    )
    ev_table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#102a30")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(ev_table)
    elements.append(Spacer(1, 14))
    elements.append(
        Paragraph(
            f"<b>Report Content SHA-256 Digest:</b> <font face='Courier'>{report_data['report_sha256']}</font>",
            body_style,
        )
    )

    doc.build(elements, onFirstPage=page_footer, onLaterPages=page_footer)
    return buffer.getvalue()


def persist_report_record(
    db: Session,
    *,
    report_code: str,
    report_sha256: str,
    report_format: ReportFormat,
    audit_chain_status: str,
    integrity_status: str,
    generated_by: User,
    evidence_id: uuid.UUID | None = None,
    case_id: uuid.UUID | None = None,
) -> ReportRecord:
    """Save report generation metadata and append an audit log entry."""
    rec = ReportRecord(
        report_code=report_code,
        evidence_id=evidence_id,
        case_id=case_id,
        generated_by_id=generated_by.id,
        report_format=report_format,
        report_sha256=report_sha256,
        audit_chain_status=audit_chain_status,
        integrity_status=integrity_status,
        generated_at=datetime.now(timezone.utc),
    )
    db.add(rec)
    append_audit_event(
        db,
        action="REPORT_GENERATED",
        resource_type="evidence_item" if evidence_id else "case",
        resource_id=str(evidence_id or case_id),
        payload={
            "report_code": report_code,
            "format": report_format.value,
            "report_sha256": report_sha256,
            "integrity_status": integrity_status,
            "audit_chain_status": audit_chain_status,
        },
        actor=generated_by,
        commit=True,
    )
    db.refresh(rec)
    return rec
