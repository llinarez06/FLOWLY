from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.modules.cases.models import Case
from app.modules.taxonomy.models import CaseDefinition


def list_cases(
    db: Session,
    tenant_id: UUID,
    *,
    definicion_id: UUID | None = None,
    activa: bool | None = None,
) -> Sequence[Case]:
    stmt = select(Case).where(Case.tenant_id == tenant_id)
    if definicion_id is not None:
        stmt = stmt.where(Case.definicion_id == definicion_id)
    if activa is not None:
        stmt = stmt.where(Case.activa == activa)
    stmt = stmt.order_by(Case.nombre).options(joinedload(Case.definicion))
    return db.execute(stmt).unique().scalars().all()


def get_case(db: Session, tenant_id: UUID, case_id: UUID) -> Case | None:
    stmt = (
        select(Case)
        .where(Case.id == case_id, Case.tenant_id == tenant_id)
        .options(
            joinedload(Case.definicion).selectinload(CaseDefinition.categorias),
        )
    )
    return db.execute(stmt).unique().scalar_one_or_none()


def get_by_code(db: Session, tenant_id: UUID, codigo: str) -> Case | None:
    return db.execute(
        select(Case).where(Case.tenant_id == tenant_id, Case.codigo == codigo)
    ).scalar_one_or_none()


def create(
    db: Session,
    *,
    tenant_id: UUID,
    definicion_id: UUID,
    codigo: str,
    nombre: str,
    datos: dict[str, Any],
) -> Case:
    case = Case(
        tenant_id=tenant_id,
        definicion_id=definicion_id,
        codigo=codigo,
        nombre=nombre,
        datos=datos,
    )
    db.add(case)
    db.flush()
    return case
