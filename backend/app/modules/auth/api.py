"""Auth endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import CurrentUser, get_current_user, get_db
from app.core.rate_limit import limiter
from app.modules.auth import service
from app.modules.auth.schemas import (
    ChangePasswordRequest,
    LoginRequest,
    RefreshRequest,
    TokenPair,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenPair)
@limiter.limit(settings.LOGIN_RATE_LIMIT)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> TokenPair:
    access, refresh, expires, must_change = service.login(
        db, tenant_slug=payload.tenant_slug, email=payload.email, password=payload.password
    )
    return TokenPair(
        access_token=access,
        refresh_token=refresh,
        expires_in=expires,
        must_change_password=must_change,
    )


@router.post("/refresh", response_model=TokenPair)
@limiter.limit(settings.REFRESH_RATE_LIMIT)
def refresh(payload: RefreshRequest, request: Request, db: Session = Depends(get_db)) -> TokenPair:
    access, new_refresh, expires = service.refresh(db, refresh_token=payload.refresh_token)
    return TokenPair(
        access_token=access,
        refresh_token=new_refresh,
        expires_in=expires,
        must_change_password=False,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(payload: RefreshRequest) -> None:
    service.logout(refresh_token=payload.refresh_token)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    payload: ChangePasswordRequest,
    current: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    service.change_password(
        db,
        user_id=current.id,
        current_password=payload.current_password,
        new_password=payload.new_password,
    )


@router.get("/me")
def me(current: CurrentUser = Depends(get_current_user)) -> dict[str, object]:
    return {
        "id": str(current.id),
        "tenant_id": str(current.tenant_id),
        "email": current.email,
        "full_name": current.full_name,
        "role_ids": [str(r) for r in current.role_ids],
        "is_super_admin": current.is_super_admin,
    }
