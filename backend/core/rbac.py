"""Authentication and Role-Based Access Control (RBAC) FastAPI dependencies.

Security rationale:
- Every protected endpoint checks both authentication (401 on missing/invalid/expired
  token or inactive user) and authorization (403 when the user's role is not allowed).
- Every denied access attempt (403) is written to the tamper-evident `audit_log`
  so investigators/auditors can detect privilege probing.
"""

import uuid
from typing import Callable

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from core.security import decode_access_token
from models.enums import UserRole
from models.user import User
from services.audit_chain import append_audit_event

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Validate Bearer JWT and load active user from database (401 on failure)."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if user is None or not user.is_active or payload.get("ver") != user.session_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in again to continue",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


def require_roles(*allowed_roles: UserRole) -> Callable[..., User]:
    """Dependency factory enforcing RBAC and auditing all 403 denials."""
    allowed_set = set(allowed_roles)

    def _role_guard(
        request: Request,
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if current_user.role not in allowed_set:
            append_audit_event(
                db,
                action="ACCESS_DENIED",
                resource_type="endpoint",
                resource_id=request.url.path,
                payload={
                    "method": request.method,
                    "path": request.url.path,
                    "required_roles": sorted(r.value for r in allowed_set),
                    "user_role": current_user.role.value,
                },
                actor=current_user,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Access denied for role '{current_user.role.value}'. "
                    f"Required role(s): {', '.join(sorted(r.value for r in allowed_set))}"
                ),
            )
        return current_user

    return _role_guard
