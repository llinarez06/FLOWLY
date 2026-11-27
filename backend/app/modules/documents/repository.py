from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.modules.documents.models import Document


def list_documents(
    db: Session,
    tenant_id: UUID,
    *,
    case_id: UUID | None = None,
    category_id: UUID | None = None,
    limit: int = 200,
) -> Sequence[Document]:
    stmt = select(Document).where(Document.tenant_id == tenant_id)
    if case_id is not None:
        stmt = stmt.where(Document.caso_id == case_id)
    if category_id is not None:
        stmt = stmt.where(Document.categoria_id == category_id)
    stmt = (
        stmt.order_by(Document.created_at.desc())
        .limit(limit)
        .options(joinedload(Document.categoria), joinedload(Document.caso))
    )
    return db.execute(stmt).unique().scalars().all()


def get(db: Session, tenant_id: UUID, document_id: UUID) -> Document | None:
    stmt = (
        select(Document)
        .where(Document.id == document_id, Document.tenant_id == tenant_id)
        .options(joinedload(Document.categoria), joinedload(Document.caso))
    )
    return db.execute(stmt).unique().scalar_one_or_none()


def create(
    db: Session,
    *,
    tenant_id: UUID,
    caso_id: UUID,
    categoria_id: UUID,
    nombre: str,
    file_name: str,
    storage_key: str,
    mime_type: str,
    size_bytes: int,
    datos: dict[str, Any],
    created_by: UUID | None,
) -> Document:
    document = Document(
        tenant_id=tenant_id,
        caso_id=caso_id,
        categoria_id=categoria_id,
        nombre=nombre,
        file_name=file_name,
        storage_key=storage_key,
        mime_type=mime_type,
        size_bytes=size_bytes,
        datos=datos,
        created_by=created_by,
    )
    db.add(document)
    db.flush()
    return document
