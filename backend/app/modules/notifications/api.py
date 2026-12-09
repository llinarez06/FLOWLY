"""Endpoints del centro de notificaciones."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, get_current_user, get_db
from app.modules.notifications import service
from app.modules.notifications.schemas import (
    MarkReadRequest,
    MarkReadResponse,
    NotificationsResponse,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=NotificationsResponse)
def list_notifications(
    limit: int = Query(default=80, ge=1, le=200),
    current: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.list_for_user(db, current, limit=limit)


@router.post("/read", response_model=MarkReadResponse)
def mark_notifications_read(
    payload: MarkReadRequest,
    current: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    return service.mark_read(db, current, keys=payload.keys, mark_all=payload.mark_all)
