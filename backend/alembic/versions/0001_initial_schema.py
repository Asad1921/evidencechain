"""Initial EvidenceChain schema and PostgreSQL append-only safeguards.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-14 00:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. users
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("username", sa.String(length=50), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "role",
            sa.Enum(
                "ADMIN",
                "INVESTIGATOR",
                "EVIDENCE_CUSTODIAN",
                "ANALYST",
                "AUDITOR",
                name="user_role_enum",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("failed_login_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_username", "users", ["username"], unique=True)
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    # 2. cases
    op.create_table(
        "cases",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("case_number", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "OPEN",
                "IN_PROGRESS",
                "CLOSED",
                "ARCHIVED",
                name="case_status_enum",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("lead_investigator_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_by_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["lead_investigator_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_cases_case_number", "cases", ["case_number"], unique=True)

    # 3. evidence_items
    op.create_table(
        "evidence_items",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("evidence_code", sa.String(length=64), nullable=False),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("source_device", sa.String(length=200), nullable=False),
        sa.Column("acquisition_method", sa.String(length=120), nullable=False),
        sa.Column("acquisition_location", sa.String(length=200), nullable=False),
        sa.Column("acquired_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("acquired_by_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=127), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("sha512_hash", sa.String(length=128), nullable=False),
        sa.Column("encrypted_file_path", sa.String(length=500), nullable=False),
        sa.Column("encryption_nonce", sa.String(length=64), nullable=False),
        sa.Column("encryption_algorithm", sa.String(length=32), nullable=False),
        sa.Column("current_custodian_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("current_status", sa.String(length=32), nullable=False),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_verification_status", sa.String(length=32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["acquired_by_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"]),
        sa.ForeignKeyConstraint(["current_custodian_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_evidence_items_evidence_code", "evidence_items", ["evidence_code"], unique=True)
    op.create_index("ix_evidence_items_case_id", "evidence_items", ["case_id"], unique=False)

    # 4. custody_events
    op.create_table(
        "custody_events",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("evidence_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column(
            "event_type",
            sa.Enum(
                "ACQUIRED",
                "TRANSFERRED",
                "ACCESSED",
                "EXAMINED",
                "STORED",
                "RELEASED",
                "VERIFIED",
                name="custody_event_type_enum",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_role", sa.String(length=32), nullable=False),
        sa.Column("from_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("to_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("reason", sa.String(length=300), nullable=True),
        sa.Column("tool_used", sa.String(length=200), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("evidence_hash_sha256", sa.String(length=64), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence_items.id"]),
        sa.ForeignKeyConstraint(["from_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["to_user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("evidence_id", "sequence_number", name="uq_custody_evidence_seq"),
    )
    op.create_index("ix_custody_events_evidence_id", "custody_events", ["evidence_id"], unique=False)

    # 5. examination_notes
    op.create_table(
        "examination_notes",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("evidence_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("custody_event_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("analyst_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tool_name", sa.String(length=150), nullable=False),
        sa.Column("tool_version", sa.String(length=64), nullable=True),
        sa.Column("findings", sa.Text(), nullable=False),
        sa.Column("working_copy_hash_sha256", sa.String(length=64), nullable=True),
        sa.Column("examined_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["analyst_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["custody_event_id"], ["custody_events.id"]),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence_items.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_examination_notes_evidence_id", "examination_notes", ["evidence_id"], unique=False)

    # 6. audit_log
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sequence_index", sa.Integer(), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("actor_username", sa.String(length=50), nullable=True),
        sa.Column("actor_role", sa.String(length=32), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=False),
        sa.Column("resource_id", sa.String(length=64), nullable=True),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("previous_hash", sa.String(length=64), nullable=False),
        sa.Column("entry_hash", sa.String(length=64), nullable=False),
        sa.Column("signature", sa.String(length=256), nullable=False),
        sa.Column("signature_algorithm", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_log_sequence_index", "audit_log", ["sequence_index"], unique=True)
    op.create_index("ix_audit_log_action", "audit_log", ["action"], unique=False)

    # 7. report_records
    op.create_table(
        "report_records",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("report_code", sa.String(length=64), nullable=False),
        sa.Column("evidence_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("generated_by_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "report_format",
            sa.Enum("PDF", "JSON", name="report_format_enum", native_enum=False),
            nullable=False,
        ),
        sa.Column("report_sha256", sa.String(length=64), nullable=False),
        sa.Column("audit_chain_status", sa.String(length=32), nullable=False),
        sa.Column("integrity_status", sa.String(length=32), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"]),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence_items.id"]),
        sa.ForeignKeyConstraint(["generated_by_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_report_records_report_code", "report_records", ["report_code"], unique=True)

    # PostgreSQL DB-level append-only safeguard for custody_events and audit_log.
    # Prevents accidental or unauthorized SQL UPDATE/DELETE on forensic logs.
    # For the academic DEMO ONLY tamper simulation, an explicit transaction-local
    # setting (`evidencechain.allow_demo_tamper = 'on'`) is checked ONLY on audit_log UPDATE.
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            """
            CREATE OR REPLACE FUNCTION prevent_custody_mutation()
            RETURNS TRIGGER AS $$
            BEGIN
                RAISE EXCEPTION 'custody_events is append-only; UPDATE and DELETE are prohibited';
            END;
            $$ LANGUAGE plpgsql;

            CREATE TRIGGER trg_custody_events_immutable
            BEFORE UPDATE OR DELETE ON custody_events
            FOR EACH ROW EXECUTE FUNCTION prevent_custody_mutation();

            CREATE OR REPLACE FUNCTION prevent_audit_mutation()
            RETURNS TRIGGER AS $$
            BEGIN
                IF TG_OP = 'UPDATE' AND current_setting('evidencechain.allow_demo_tamper', true) = 'on' THEN
                    RETURN NEW;
                END IF;
                RAISE EXCEPTION 'audit_log is append-only; UPDATE and DELETE are prohibited';
            END;
            $$ LANGUAGE plpgsql;

            CREATE TRIGGER trg_audit_log_immutable
            BEFORE UPDATE OR DELETE ON audit_log
            FOR EACH ROW EXECUTE FUNCTION prevent_audit_mutation();
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            """
            DROP TRIGGER IF EXISTS trg_audit_log_immutable ON audit_log;
            DROP FUNCTION IF EXISTS prevent_audit_mutation();
            DROP TRIGGER IF EXISTS trg_custody_events_immutable ON custody_events;
            DROP FUNCTION IF EXISTS prevent_custody_mutation();
            """
        )

    op.drop_index("ix_report_records_report_code", table_name="report_records")
    op.drop_table("report_records")

    op.drop_index("ix_audit_log_action", table_name="audit_log")
    op.drop_index("ix_audit_log_sequence_index", table_name="audit_log")
    op.drop_table("audit_log")

    op.drop_index("ix_examination_notes_evidence_id", table_name="examination_notes")
    op.drop_table("examination_notes")

    op.drop_index("ix_custody_events_evidence_id", table_name="custody_events")
    op.drop_table("custody_events")

    op.drop_index("ix_evidence_items_case_id", table_name="evidence_items")
    op.drop_index("ix_evidence_items_evidence_code", table_name="evidence_items")
    op.drop_table("evidence_items")

    op.drop_index("ix_cases_case_number", table_name="cases")
    op.drop_table("cases")

    op.drop_index("ix_users_email", table_name="users")
    op.drop_index("ix_users_username", table_name="users")
    op.drop_table("users")
