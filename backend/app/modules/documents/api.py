"""Documentos endpoints: carga multipart, listado, descarga, OCR, vencimiento y borrado."""

from __future__ import annotations

from datetime import date
from typing import Any
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from fastapi.responses import RedirectResponse, Response, StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import CurrentUser, get_db, require_permission
from app.core.rate_limit import limiter
from app.modules.documents import service
from app.modules.documents.models import Document, DocumentVersion
from app.modules.documents.schemas import (
    DocumentRead,
    DocumentUpdate,
    DocumentVersionRead,
    ExpiryUpdate,
    OcrRequest,
)

# SEC-06: solo tipos estrictamente seguros se entregan con Content-Disposition: inline.
_SAFE_INLINE_MIMES = frozenset({"application/pdf", "image/png", "image/jpeg", "image/webp"})

router = APIRouter(tags=["documents"])


@router.get("/documents", response_model=list[DocumentRead])
def list_all_documents(
    caso_id: UUID | None = Query(default=None),
    categoria_id: UUID | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
    current: CurrentUser = Depends(require_permission("documentos", "leer")),
    db: Session = Depends(get_db),
) -> list[Document]:
    return list(
        service.list_documents(
            db,
            current.tenant_id,
            case_id=caso_id,
            category_id=categoria_id,
            limit=limit,
        )
    )


@router.get("/cases/{case_id}/documents", response_model=list[DocumentRead])
def list_case_documents(
    case_id: UUID,
    categoria_id: UUID | None = Query(default=None),
    current: CurrentUser = Depends(require_permission("documentos", "leer")),
    db: Session = Depends(get_db),
) -> list[Document]:
    return list(
        service.list_documents(db, current.tenant_id, case_id=case_id, category_id=categoria_id)
    )


@router.post(
    "/cases/{case_id}/categories/{category_id}/documents",
    response_model=DocumentRead,
    status_code=status.HTTP_201_CREATED,
)
def upload_document(
    case_id: UUID,
    category_id: UUID,
    file: UploadFile = File(...),
    nombre: str | None = Form(default=None),
    datos: str = Form(default="{}"),
    ocr: bool = Form(default=False),
    fecha_vencimiento: date | None = Form(default=None),
    current: CurrentUser = Depends(require_permission("documentos", "crear")),
    db: Session = Depends(get_db),
) -> Document:
    return service.upload(
        db,
        tenant_id=current.tenant_id,
        case_id=case_id,
        category_id=category_id,
        upload=file,
        nombre=nombre,
        metadata_raw=datos,
        actor=current,
        run_ocr=ocr,
        fecha_vencimiento=fecha_vencimiento,
    )


@router.get("/documents/{document_id}", response_model=DocumentRead)
def get_document(
    document_id: UUID,
    current: CurrentUser = Depends(require_permission("documentos", "leer")),
    db: Session = Depends(get_db),
) -> DocumentRead:
    document = service.get_document_or_404(db, current.tenant_id, document_id)
    result = DocumentRead.model_validate(document)
    service.register_view(db, document, current)
    return result


@router.get("/documents/{document_id}/download", response_model=None)
def download_document(
    document_id: UUID,
    current: CurrentUser = Depends(require_permission("documentos", "descargar")),
    db: Session = Depends(get_db),
) -> Response:
    document = service.get_document_or_404(db, current.tenant_id, document_id)
    file_name, mime = document.file_name, document.mime_type
    if settings.STORAGE_DOWNLOAD_MODE == "presigned":
        url = service.presigned_download(db, document, current)
        if url:
            return RedirectResponse(url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)
    chunks = service.open_download(db, document, current)
    return StreamingResponse(
        chunks,
        media_type=mime,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(file_name)}",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/documents/{document_id}/preview", response_model=None)
def preview_document(
    document_id: UUID,
    current: CurrentUser = Depends(require_permission("documentos", "descargar")),
    db: Session = Depends(get_db),
) -> Response:
    """Archivo vigente en línea (imagen o PDF) para el visor del pop-up.

    Siempre pasa por el backend (nunca enlace prefirmado) para no exponer
    URLs de storage al navegador y poder auditar la visualización.
    """
    document = service.get_document_or_404(db, current.tenant_id, document_id)
    file_name, mime = document.file_name, document.mime_type
    chunks = service.open_preview(db, document, current)
    disposition = "inline" if mime in _SAFE_INLINE_MIMES else "attachment"
    return StreamingResponse(
        chunks,
        media_type=mime,
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(file_name)}",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/documents/{document_id}/replace", response_model=DocumentRead)
def replace_document_file(
    document_id: UUID,
    file: UploadFile = File(...),
    fecha_vencimiento: date = Form(...),
    current: CurrentUser = Depends(require_permission("documentos", "versionar")),
    db: Session = Depends(get_db),
) -> Document:
    """Sube una versión nueva del archivo con un vencimiento vigente."""
    document = service.get_document_or_404(db, current.tenant_id, document_id)
    return service.replace_file(db, document, file, fecha_vencimiento, current)


@router.get("/documents/{document_id}/versions", response_model=list[DocumentVersionRead])
def list_document_versions(
    document_id: UUID,
    current: CurrentUser = Depends(require_permission("documentos", "leer")),
    db: Session = Depends(get_db),
) -> list[DocumentVersion]:
    document = service.get_document_or_404(db, current.tenant_id, document_id)
    return list(service.list_versions(db, document))


@router.get("/documents/{document_id}/versions/{version}/download", response_model=None)
def download_document_version(
    document_id: UUID,
    version: int,
    current: CurrentUser = Depends(require_permission("documentos", "descargar")),
    db: Session = Depends(get_db),
) -> Response:
    document = service.get_document_or_404(db, current.tenant_id, document_id)
    row = service.get_version_or_404(db, document, version)
    file_name, mime = row.file_name, row.mime_type
    chunks = service.open_version_download(db, document, row, current)
    return StreamingResponse(
        chunks,
        media_type=mime,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(file_name)}",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/documents/{document_id}/ocr", response_model=DocumentRead)
@limiter.limit(settings.OCR_RATE_LIMIT)
def run_document_ocr(
    request: Request,
    document_id: UUID,
    payload: OcrRequest | None = None,
    current: CurrentUser = Depends(require_permission("documentos", "editar")),
    db: Session = Depends(get_db),
) -> Document:
    document = service.get_document_or_404(db, current.tenant_id, document_id)
    apply = payload.aplicar_vencimiento if payload else True
    return service.run_ocr(db, document, current, apply_expiry=apply)


@router.patch("/documents/{document_id}", response_model=DocumentRead)
def update_document(
    document_id: UUID,
    payload: DocumentUpdate,
    current: CurrentUser = Depends(require_permission("documentos", "editar")),
    db: Session = Depends(get_db),
) -> Document:
    document = service.get_document_or_404(db, current.tenant_id, document_id)
    return service.update_document(
        db,
        document,
        nombre=payload.nombre,
        datos=payload.datos,
        fecha_vencimiento=payload.fecha_vencimiento,
        update_expiry="fecha_vencimiento" in payload.model_fields_set,
        actor=current,
    )


@router.put("/documents/{document_id}/expiry", response_model=DocumentRead)
def set_document_expiry(
    document_id: UUID,
    payload: ExpiryUpdate,
    current: CurrentUser = Depends(require_permission("documentos", "editar")),
    db: Session = Depends(get_db),
) -> Document:
    document = service.get_document_or_404(db, current.tenant_id, document_id)
    return service.set_expiry(db, document, payload.fecha_vencimiento, current)


@router.post("/documents/{document_id}/verify-integrity")
def verify_document_integrity(
    document_id: UUID,
    current: CurrentUser = Depends(require_permission("documentos", "leer")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    document = service.get_document_or_404(db, current.tenant_id, document_id)
    return service.verify_integrity(db, document, current)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: UUID,
    current: CurrentUser = Depends(require_permission("documentos", "eliminar")),
    db: Session = Depends(get_db),
) -> None:
    document = service.get_document_or_404(db, current.tenant_id, document_id)
    service.delete_document(db, document, current)
