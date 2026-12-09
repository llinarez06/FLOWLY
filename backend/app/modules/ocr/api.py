"""OCR: vista previa de cédula/RIF antes de cargar el documento."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status

from app.core.config import settings
from app.core.deps import CurrentUser, require_permission
from app.core.file_security import FileRejectedError, inspect_upload
from app.core.rate_limit import limiter
from app.modules.ocr import service
from app.modules.ocr.service import OCR_MAX_BYTES

router = APIRouter(prefix="/ocr", tags=["ocr"])


@router.post("/preview")
@limiter.limit(settings.OCR_RATE_LIMIT)
def preview(
    request: Request,
    file: UploadFile = File(...),
    _: CurrentUser = Depends(require_permission("documentos", "crear")),
) -> dict[str, Any]:
    """Lee tipo, número y vencimiento sin guardar el archivo."""
    name = Path(file.filename or "").name or "archivo"
    try:
        inspected = inspect_upload(file.file, name, max_bytes=OCR_MAX_BYTES)
    except FileRejectedError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    with inspected.stream:
        data = inspected.stream.read()
    try:
        result = service.analyze_bytes(data, inspected.mime_type)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    result.pop("texto", None)
    return result
