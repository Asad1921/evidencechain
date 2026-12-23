"""Load a synthetic history into an empty lab. Never add demo users to an existing database."""

import getpass
import secrets
import io
import sys
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image, ImageDraw
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from sqlalchemy import select

from app.database import SessionLocal
from core.security import hash_password
from models.case import Case
from models.enums import CaseStatus, CustodyEventType as Event, UserRole
from models.evidence import EvidenceItem
from models.examination import ExaminationNote
from models.user import User
from services.audit_chain import append_audit_event
from services.crypto_storage import encrypt_and_store_evidence
from services.custody import record_custody_event, verify_stored_evidence_integrity
from services.hashing import compute_evidence_hashes

PROFILES = [
    ("admin", "Ayesha Tariq", UserRole.ADMIN),
    ("investigator", "Bilal Khan", UserRole.INVESTIGATOR),
    ("custodian", "Sana Malik", UserRole.EVIDENCE_CUSTODIAN),
    ("analyst", "Hamza Raza", UserRole.ANALYST),
    ("auditor", "Zainab Noor", UserRole.AUDITOR),
]


def _make_synthetic_png() -> bytes:
    """Render the controlled timeline supplied with the case as a console capture."""
    img = Image.new("RGB", (970, 302), color=(12, 31, 37))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, 970, 54], fill=(21, 52, 60))
    draw.text(
        (28, 17),
        "WS-04     /     Authentication events     /     10 Dec 2026",
        font_size=18,
        fill="#dce8ec",
    )
    for x, heading in ((28, "TIME (UTC)"), (224, "SOURCE"), (454, "SERVICE"), (640, "RESULT")):
        draw.text((x, 84), heading, font_size=15, fill="#79ddc0")
    for i, stamp in enumerate(("08:14:22", "08:14:29")):
        y = 127 + i * 40
        draw.text((28, y), stamp, font_size=18, fill="#edf4f4")
        draw.text((224, y), "198.51.100.42", font_size=18, fill="#edf4f4")
        draw.text((454, y), "sshd[4102]", font_size=18, fill="#edf4f4")
        draw.text((640, y), "Failed sign-in", font_size=18, fill="#ffc37f")
    draw.line((28, 222, 942, 222), fill="#36555c")
    draw.text(
        (28, 247),
        "CASE-2026-001     /     Two events     /     Controlled scenario",
        font_size=15,
        fill="#9fb4bb",
    )
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_synthetic_pdf() -> bytes:
    """Generate the case brief from the same two fictional events as the log."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter, invariant=1)
    c.setTitle("Incident brief | CASE-2026-001")
    c.setAuthor("EvidenceChain")
    c.setFillColorRGB(0.04, 0.17, 0.19)
    c.rect(0, 650, 612, 142, fill=1, stroke=0)
    c.setFont("Helvetica-Bold", 11)
    c.setFillColorRGB(0.52, 0.93, 0.80)
    c.drawString(52, 744, "EVIDENCECHAIN     /     CASE-2026-001")
    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica-Bold", 24)
    c.drawString(52, 693, "Authentication incident brief")
    c.setFillColorRGB(0.07, 0.18, 0.21)
    for y, heading, lines in [
        (
            594,
            "Observation",
            [
                "On 10 December 2026, the authentication log on SRV-02 recorded two failed",
                "SSH sign-ins from 198.51.100.42 at 08:14:22 and 08:14:29 UTC.",
            ],
        ),
        (
            474,
            "Scope",
            [
                "The events were seven seconds apart. Neither event establishes successful",
                "access or identifies the person who initiated the connection.",
            ],
        ),
        (
            354,
            "Evidence for review",
            [
                "EVD-2026-0001     Authentication log from SRV-02",
                "EVD-2026-0002     Terminal capture from WS-04",
            ],
        ),
        (
            234,
            "Review request",
            [
                "Compare the terminal timestamps with the log. Verify the registered hashes",
                "and document each transfer before releasing a working copy.",
            ],
        ),
    ]:
        c.setFont("Helvetica-Bold", 15)
        c.drawString(52, y, heading)
        c.setFont("Helvetica", 12)
        for i, line in enumerate(lines):
            c.drawString(52, y - 26 - i * 20, line)
    c.setStrokeColorRGB(0.79, 0.85, 0.86)
    c.line(52, 83, 560, 83)
    c.setFont("Helvetica", 9)
    c.drawString(52, 60, "EvidenceChain     /     Controlled scenario")
    c.drawRightString(560, 60, "1 of 1")
    c.showPage()
    c.save()
    return buf.getvalue()


def seed(password=None):
    with SessionLocal() as db:
        if db.scalar(select(User.id).limit(1)):
            print("Existing workspace detected. Accounts and records retained.")
            return
        if password is None:
            print("Choose a new password for the admin account (8–128 characters).")
            password = getpass.getpass("Administrator password (hidden): ")
            if password != getpass.getpass("Repeat password: "):
                sys.exit("Passwords differ. Run setup again.")
        if not 8 <= len(password) <= 128:
            sys.exit("Choose 8–128 characters and run setup again.")
        users = {}
        for username, name, role in PROFILES:
            user = User(
                username=username,
                full_name=name,
                role=role,
                email=f"{username}@example.test",
                # Only the administrator has an assigned password on first launch.
                # The other identities appear in historical custody records.
                password_hash=hash_password(
                    password if role == UserRole.ADMIN else secrets.token_urlsafe(40)
                ),
            )
            db.add(user)
            users[username] = user
        db.flush()
        now = datetime.now(timezone.utc)
        opened = now - timedelta(days=6)
        case = Case(
            case_number="CASE-2026-001",
            title="SSH sign-in review",
            description="Review two failed sign-ins on SRV-02 against the terminal capture and incident brief.",
            status=CaseStatus.IN_PROGRESS,
            lead_investigator_id=users["investigator"].id,
            created_by_id=users["investigator"].id,
            created_at=opened,
            updated_at=opened,
        )
        db.add(case)
        db.flush()
        append_audit_event(
            db,
            action="CASE_CREATED",
            resource_type="case",
            resource_id=str(case.id),
            actor=users["investigator"],
            payload={"case_number": case.case_number, "title": case.title},
            commit=False,
        )

        samples = [
            (
                "EVD-2026-0001",
                "ssh-auth-2026-12-10.log",
                "text/plain",
                (
                    b"2026-12-10T08:14:22Z sshd[4102]: Failed password for invalid user testuser from 198.51.100.42 port 51234\n"
                    b"2026-12-10T08:14:29Z sshd[4102]: Failed password for invalid user testuser from 198.51.100.42 port 51234\n"
                    b"2026-12-10T08:15:01Z kernel: Synthetic audit log boundary marker\n"
                ),
                "SRV-02",
                "Read-only log export",
                "Server room · Rack B",
                "Authentication events from SRV-02 on 10 December 2026.",
            ),
            (
                "EVD-2026-0002",
                "terminal-WS-04.png",
                "image/png",
                _make_synthetic_png(),
                "WS-04",
                "Read-only snapshot",
                "Operations centre · Desk 04",
                "Terminal capture showing two failed sign-ins during the review period.",
            ),
            (
                "EVD-2026-0003",
                "incident-brief-001.pdf",
                "application/pdf",
                _make_synthetic_pdf(),
                "Mail archive",
                "Read-only archive export",
                "Evidence vault A",
                "Incident brief documenting the review scope and related evidence.",
            ),
        ]

        # The controlled case retains the original three evidence types and SSH timeline.
        # Each stored check is run against the encrypted bytes before recording its result.
        for sample, days_ago in zip(samples, [5, 3, 1], strict=True):
            register_fixture(db, users, case, now - timedelta(days=days_ago), sample)
        db.commit()
        print("Created CASE-2026-001 with three evidence records.")


def register_fixture(db, users, case, date, sample):
    code, name, mime, raw, device, method, location, description = sample
    owner = users["custodian"]
    sha256, sha512 = compute_evidence_hashes(raw)
    identifier = uuid.uuid4()
    path, nonce = encrypt_and_store_evidence(plaintext=raw, evidence_id=str(identifier))
    item = EvidenceItem(
        id=identifier,
        evidence_code=code,
        case_id=case.id,
        description=description,
        source_device=device,
        acquisition_method=method,
        acquisition_location=location,
        acquired_at=date,
        created_at=date,
        acquired_by_id=owner.id,
        original_filename=name,
        mime_type=mime,
        file_size_bytes=len(raw),
        sha256_hash=sha256,
        sha512_hash=sha512,
        encrypted_file_path=path,
        encryption_nonce=nonce,
        current_custodian_id=owner.id,
    )
    db.add(item)
    db.flush()

    def event(kind, actor, reason, seconds, **extra):
        return record_custody_event(
            db,
            evidence=item,
            event_type=kind,
            actor=actor,
            reason=reason,
            occurred_at=date + timedelta(seconds=seconds),
            commit=False,
            **extra,
        )

    event(
        Event.ACQUIRED,
        owner,
        "Initial acquisition and sealing",
        0,
        to_user_id=owner.id,
        notes=f"{method} · {location}",
    )
    if code == "EVD-2026-0001":
        analyst = users["analyst"]
        event(
            Event.TRANSFERRED,
            owner,
            "Assigned for log timeline examination",
            86400,
            from_user_id=owner.id,
            to_user_id=analyst.id,
        )
        findings = "Two failed SSH sign-ins from 198.51.100.42 occurred seven seconds apart."
        note = event(
            Event.EXAMINED,
            analyst,
            "Reviewed SSH sign-in times",
            2 * 86400 + 1800,
            tool_used="Log viewer 1.0",
            notes=findings,
        )
        db.add(
            ExaminationNote(
                evidence_id=item.id,
                custody_event_id=note.id,
                analyst_id=analyst.id,
                tool_name="Log viewer",
                tool_version="1.0",
                findings=findings,
                examined_at=note.occurred_at,
                working_copy_hash_sha256=sha256,
            )
        )
    # The memo is deliberately left pending for the live verification exercise.
    if code != "EVD-2026-0003":
        elapsed = 5 * 86400 if code == "EVD-2026-0001" else 86400
        result = verify_stored_evidence_integrity(db, evidence=item, log_event=False)
        item.last_verification_status = result["status"]
        item.last_verified_at = date + timedelta(seconds=elapsed)
        event(
            Event.VERIFIED,
            users["auditor"],
            "Stored copy integrity check",
            elapsed,
            notes=result["message"],
        )
    append_audit_event(
        db,
        action="EVIDENCE_IMPORTED",
        actor=owner,
        resource_type="evidence_item",
        resource_id=str(item.id),
        payload={
            "evidence_code": item.evidence_code,
            "filename": name,
            "sha256": sha256,
            "sha512": sha512,
            "synthetic": True,
        },
        commit=False,
    )


if __name__ == "__main__":
    seed()
