"""Pytest fixtures providing isolated per-test SQLite databases and temporary storage."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

import os
import secrets

for key in ("EVIDENCE_MASTER_KEY_HEX", "AUDIT_SIGNING_KEY_HEX", "JWT_SECRET_KEY"):
    os.environ[key] = secrets.token_hex(32)
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["ALLOW_SELF_REGISTRATION"] = "true"

from app.database import Base, get_db
from app.main import app
from core.config import get_settings
from core.rate_limit import auth_rate_limiter
from core.security import hash_password
from models.enums import UserRole
from models.user import User


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[dict, None, None]:
    """Configure an isolated DB file and encrypted evidence storage directory per test."""
    db_path = tmp_path / "test_evidencechain.db"
    storage_dir = tmp_path / "evidence_storage"
    storage_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("EVIDENCE_STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("EVIDENCE_MASTER_KEY_HEX", "a1" * 32)
    monkeypatch.setenv("AUDIT_SIGNING_KEY_HEX", "b2" * 32)
    monkeypatch.setenv("JWT_SECRET_KEY", "test-jwt-secret-key-at-least-32-bytes-long")
    monkeypatch.setenv("ALLOW_DEMO_TAMPER", "true")
    monkeypatch.setenv("MAX_FAILED_LOGINS", "3")
    get_settings.cache_clear()
    auth_rate_limiter.reset()

    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk_pragma(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    Base.metadata.create_all(bind=engine)

    def _override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db

    # Seed one user for each RBAC role
    db = TestingSessionLocal()
    users_by_role: dict[str, User] = {}
    role_specs = [
        ("admin_demo", UserRole.ADMIN, "Admin Demo"),
        ("investigator_demo", UserRole.INVESTIGATOR, "Investigator Demo"),
        ("custodian_demo", UserRole.EVIDENCE_CUSTODIAN, "Custodian Demo"),
        ("analyst_demo", UserRole.ANALYST, "Analyst Demo"),
        ("auditor_demo", UserRole.AUDITOR, "Auditor Demo"),
    ]
    for uname, role, fname in role_specs:
        u = User(
            username=uname,
            email=f"{uname}@evidencechain.local",
            full_name=fname,
            password_hash=hash_password("DemoPass#2026"),
            role=role,
            is_active=True,
        )
        db.add(u)
        users_by_role[role.value] = u
    db.commit()
    for u in users_by_role.values():
        db.refresh(u)

    client = TestClient(app)

    try:
        yield {
            "client": client,
            "db": db,
            "SessionLocal": TestingSessionLocal,
            "storage_dir": storage_dir,
            "users": users_by_role,
        }
    finally:
        db.close()
        app.dependency_overrides.clear()
        engine.dispose()
        get_settings.cache_clear()
