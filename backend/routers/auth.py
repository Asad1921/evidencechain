"""Authentication endpoints: register, login (with lockout), and current user profile."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from core.config import get_settings
from core.rate_limit import auth_rate_limiter
from core.rbac import get_current_user
from core.security import create_access_token, hash_password, verify_password
from models.enums import UserRole
from models.user import User
from schemas.auth import ChangePassword, LoginRequest, RegisterRequest, TokenResponse, UserOut
from services.audit_chain import append_audit_event

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register_user(
    payload: RegisterRequest, request: Request, db: Session = Depends(get_db)
) -> User:
    """Register a new user account with the least-privileged AUDITOR role.

    Security rationale:
    Public registration must never allow callers to self-assign elevated roles
    like ADMIN or EVIDENCE_CUSTODIAN. Admins promote accounts via `/users`.
    """
    if not get_settings().ALLOW_SELF_REGISTRATION:
        raise HTTPException(status_code=403, detail="Contact an administrator to create an account")
    client_ip = request.client.host if request.client else "unknown"
    if not auth_rate_limiter.allow(f"register:{client_ip}"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded; please retry shortly",
        )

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
            detail="Username or email is already registered",
        )

    user = User(
        username=payload.username,
        email=payload.email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role=UserRole.AUDITOR,
        is_active=True,
    )
    db.add(user)
    db.flush()
    db.refresh(user)

    append_audit_event(
        db,
        action="USER_REGISTERED",
        resource_type="user",
        resource_id=str(user.id),
        payload={"username": user.username, "assigned_role": user.role.value},
        actor=user,
    )
    return user


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    """Authenticate user with Argon2id verification and brute-force lockout protection."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    client_ip = request.client.host if request.client else "unknown"

    if not auth_rate_limiter.allow(f"login:{client_ip}"):
        append_audit_event(
            db,
            action="LOGIN_RATE_LIMITED",
            resource_type="auth",
            resource_id=payload.username,
            payload={"client_ip": client_ip},
            actor_username=payload.username,
            actor_role="UNKNOWN",
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication requests from this client; please wait",
        )

    user = db.execute(select(User).where(User.username == payload.username)).scalar_one_or_none()
    if user is None:
        append_audit_event(
            db,
            action="LOGIN_FAILED",
            resource_type="auth",
            resource_id=payload.username,
            payload={"reason": "unknown_username", "username": payload.username},
            actor_username=payload.username,
            actor_role="UNKNOWN",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    if not user.is_active:
        append_audit_event(
            db,
            action="LOGIN_FAILED",
            resource_type="user",
            resource_id=str(user.id),
            payload={"reason": "account_disabled"},
            actor=user,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )

    if user.locked_until is not None and _as_utc(user.locked_until) > now:
        append_audit_event(
            db,
            action="LOGIN_BLOCKED_LOCKED",
            resource_type="user",
            resource_id=str(user.id),
            payload={"locked_until": _as_utc(user.locked_until).isoformat()},
            actor=user,
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Account temporarily locked due to repeated failed login attempts",
        )

    if not verify_password(payload.password, user.password_hash):
        user.failed_login_attempts += 1
        locked_triggered = False
        if user.failed_login_attempts >= settings.MAX_FAILED_LOGINS:
            user.locked_until = now + timedelta(minutes=settings.LOCKOUT_MINUTES)
            locked_triggered = True
        db.commit()

        append_audit_event(
            db,
            action="ACCOUNT_LOCKED" if locked_triggered else "LOGIN_FAILED",
            resource_type="user",
            resource_id=str(user.id),
            payload={
                "failed_attempts": user.failed_login_attempts,
                "locked": locked_triggered,
            },
            actor=user,
        )
        if locked_triggered:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed login attempts; account temporarily locked",
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    # Reset failed-attempt counter on successful authentication
    user.failed_login_attempts = 0
    user.locked_until = None
    db.commit()
    db.refresh(user)

    token, expires_in = create_access_token(
        subject=str(user.id),
        username=user.username,
        role=user.role.value,
        session_version=user.session_version,
    )
    append_audit_event(
        db,
        action="USER_LOGIN",
        resource_type="user",
        resource_id=str(user.id),
        payload={"role": user.role.value},
        actor=user,
    )

    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserOut.model_validate(user),
    )


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)) -> User:
    """Return the currently authenticated user's profile."""
    return current_user


@router.post("/change-password")
def change_password(
    payload: ChangePassword,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Rotate the signed-in user's password and revoke all current sessions."""
    user = db.scalar(
        select(User)
        .where(User.id == current_user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    if payload.new_password == payload.current_password:
        raise HTTPException(400, "Choose a different new password")
    user.password_hash = hash_password(payload.new_password)
    user.session_version += 1
    append_audit_event(
        db,
        action="PASSWORD_CHANGED",
        resource_type="user",
        resource_id=str(user.id),
        payload={},
        actor=user,
    )
    return {"message": "Password changed. Sign in again."}
