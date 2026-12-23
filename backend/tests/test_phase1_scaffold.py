"""Phase 1 verification tests: config validation, ORM metadata, Alembic migration, and health API."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, inspect

from app.main import app
from core.config import Settings
from models import Base


def test_all_required_tables_registered_in_orm():
    expected_tables = {
        "users",
        "cases",
        "evidence_items",
        "custody_events",
        "examination_notes",
        "audit_log",
        "report_records",
    }
    assert expected_tables.issubset(set(Base.metadata.tables.keys()))


def test_settings_rejects_invalid_crypto_key_length():
    with pytest.raises(ValidationError):
        Settings(EVIDENCE_MASTER_KEY_HEX="abcd", AUDIT_SIGNING_KEY_HEX="1" * 64)


def test_settings_rejects_non_hex_crypto_key():
    with pytest.raises(ValidationError):
        Settings(EVIDENCE_MASTER_KEY_HEX="z" * 64, AUDIT_SIGNING_KEY_HEX="1" * 64)


def test_alembic_upgrade_creates_all_tables(tmp_path: Path):
    db_file = tmp_path / "alembic_test.db"
    backend_dir = Path(__file__).resolve().parents[1]

    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"

    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"Alembic failed:\n{result.stdout}\n{result.stderr}"

    test_engine = create_engine(env["DATABASE_URL"])
    tables = set(inspect(test_engine).get_table_names())
    assert {
        "users",
        "cases",
        "evidence_items",
        "custody_events",
        "examination_notes",
        "audit_log",
        "report_records",
        "alembic_version",
    }.issubset(tables)


def test_health_endpoint_and_security_headers():
    client = TestClient(app)
    response = client.get("/api/v1/health")
    assert response.status_code == 200

    body = response.json()
    assert body["status"] == "ok"
    assert body["module"] == "EvidenceChain"
    assert body["project_number"] == 21
    assert body["course"] == "CSC-252 Information Security"
    assert body["database"] == "ok"

    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["cache-control"] == "no-store"
