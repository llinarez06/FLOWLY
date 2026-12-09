"""Alertas: documentos vencidos y por vencer."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, get_db, require_permission
from app.modules.alerts import service
from app.modules.alerts.schemas import ExpiringResponse

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("/expiring", response_model=ExpiringResponse)
def expiring(
    dias: int = Query(default=30, ge=1, le=3650),
    incluir_vencidos: bool = True,
    caso_id: UUID | None = None,
    limit: int = Query(default=500, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    current: CurrentUser = Depends(require_permission("alertas", "leer")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.expiring(
        db,
        current.tenant_id,
        dias=dias,
        incluir_vencidos=incluir_vencidos,
        caso_id=caso_id,
        limit=limit,
        offset=offset,
    )
