"""Casos / expedientes endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, get_db, require_permission
from app.modules.cases import service
from app.modules.cases.models import Case
from app.modules.cases.schemas import CaseCreate, CaseDetail, CaseRead, CaseUpdate

router = APIRouter(prefix="/cases", tags=["cases"])


@router.get("", response_model=list[CaseRead])
def list_cases(
    definicion_id: UUID | None = None,
    activa: bool | None = None,
    current: CurrentUser = Depends(require_permission("entidades", "leer")),
    db: Session = Depends(get_db),
) -> list[Case]:
    return list(
        service.list_cases(db, current.tenant_id, definicion_id=definicion_id, activa=activa)
    )


@router.post("", response_model=CaseRead, status_code=status.HTTP_201_CREATED)
def create_case(
    payload: CaseCreate,
    current: CurrentUser = Depends(require_permission("entidades", "crear")),
    db: Session = Depends(get_db),
) -> Case:
    return service.create_case(
        db,
        tenant_id=current.tenant_id,
        definicion_id=payload.definicion_id,
        codigo=payload.codigo,
        nombre=payload.nombre,
        datos=payload.datos,
        actor=current,
    )


@router.get("/{case_id}", response_model=CaseDetail)
def get_case(
    case_id: UUID,
    current: CurrentUser = Depends(require_permission("entidades", "leer")),
    db: Session = Depends(get_db),
) -> CaseDetail:
    case = service.get_case_or_404(db, current.tenant_id, case_id)
    result = CaseDetail.model_validate(service.detail(case))
    service.register_view(db, case, current)
    return result


@router.patch("/{case_id}", response_model=CaseRead)
def update_case(
    case_id: UUID,
    payload: CaseUpdate,
    current: CurrentUser = Depends(require_permission("entidades", "editar")),
    db: Session = Depends(get_db),
) -> Case:
    case = service.get_case_or_404(db, current.tenant_id, case_id)
    return service.update_case(
        db,
        case,
        nombre=payload.nombre,
        datos=payload.datos,
        activa=payload.activa,
        actor=current,
    )


@router.delete("/{case_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_case(
    case_id: UUID,
    current: CurrentUser = Depends(require_permission("entidades", "eliminar")),
    db: Session = Depends(get_db),
) -> None:
    case = service.get_case_or_404(db, current.tenant_id, case_id)
    service.deactivate_case(db, case, actor=current)
