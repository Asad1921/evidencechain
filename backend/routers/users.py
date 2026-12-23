"""User management (Admin-only) and authenticated directory lookup endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from core.rbac import get_current_user, require_roles
from core.security import hash_password
from models.enums import UserRole
from models.user import User
from schemas.auth import DirectoryEntry, AdminUserCreate, AdminUserUpdate, UserOut
from services.audit_chain import append_audit_event

router = APIRouter(prefix="/users", tags=["Users & RBAC"])


@router.get("/directory", response_model=list[DirectoryEntry])
def list_user_directory(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[User]:
    """Resolve historical names without exposing email addresses or lockout data."""
    return list(db.execute(select(User).order_by(User.full_name.asc())).scalars().all())


@router.get("", response_model=list[UserOut])
def list_all_users(
    _admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> list[User]:
    """Admin-only: list all registered accounts including inactive/locked status."""
    return list(db.execute(select(User).order_by(User.created_at.asc())).scalars().all())


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def admin_create_user(
    payload: AdminUserCreate,
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> User:
    """Admin-only: create a user with an explicit RBAC role."""
    existing = (
        db.execute(
            select(User).where(or_(User.username == payload.username, User.email == payload.email))
        )
        .scalars()
        .first()
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email already exists",
        )

    user = User(
        username=payload.username,
        email=payload.email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    db.flush()
    db.refresh(user)

    append_audit_event(
        db,
        action="USER_CREATED_BY_ADMIN",
        resource_type="user",
        resource_id=str(user.id),
        payload={"username": user.username, "role": user.role.value},
        actor=admin,
    )
    return user


@router.patch("/{user_id}", response_model=UserOut)
def admin_update_user(
    user_id: uuid.UUID,
    payload: AdminUserUpdate,
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> User:
    """Admin-only: change access, reset another user's password or clear lockout."""
    user = db.execute(select(User).where(User.id == user_id).with_for_update()).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    changes: dict[str, str | bool] = {}
    if payload.role is not None and payload.role != user.role:
        if user.id == admin.id:
            raise HTTPException(400, "Administrators cannot change their own role")
        changes["old_role"] = user.role.value
        changes["new_role"] = payload.role.value
        user.role = payload.role

    if payload.is_active is not None and payload.is_active != user.is_active:
        if user.id == admin.id and not payload.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Administrators cannot disable their own account",
            )
        user.is_active = payload.is_active
        changes["is_active"] = payload.is_active

    if payload.new_password is not None:
        if user.id == admin.id:
            raise HTTPException(400, "Use Change password for your own account")
        user.password_hash = hash_password(payload.new_password)
        changes["password_reset"] = True

    if payload.unlock_account or payload.new_password is not None:
        user.failed_login_attempts = 0
        user.locked_until = None
        changes["unlocked"] = True

    if changes:
        if changes.keys() & {"new_role", "is_active", "password_reset"}:
            user.session_version += 1
        db.flush()
        append_audit_event(
            db,
            action="USER_UPDATED_BY_ADMIN",
            resource_type="user",
            resource_id=str(user.id),
            payload=changes,
            actor=admin,
        )
    return user
