"""Casos de uso del OCR: vista previa (sin guardar) y lectura de un documento."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.storage import StorageError, get_storage
from app.domain.id_documents import parse_id_document
from app.modules.documents.models import Document
from app.modules.ocr.engine import OcrUnavailableError, extract_text

OCR_MAX_BYTES = 15 * 1024 * 1024
TEXT_KEEP = 4000


def analyze_bytes(data: bytes, mime_type: str) -> dict[str, Any]:
    if not settings.OCR_ENABLED:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail="OCR deshabilitado")
    try:
        text, method = extract_text(data, mime_type)
    except OcrUnavailableError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:  # timeout de pytesseract
        raise HTTPException(
            status.HTTP_504_GATEWAY_TIMEOUT, detail=f"El OCR tardó demasiado: {exc}"
        ) from exc
    parsed = parse_id_document(text).as_dict()
    parsed["metodo"] = method
    parsed["texto"] = text[:TEXT_KEEP]
    return parsed


def analyze_document(db: Session, document: Document, *, apply_expiry: bool = True) -> Document:
    """Lee el archivo del storage, ejecuta OCR y guarda el resultado en el documento.

    La fecha de vencimiento solo se aplica si no fue fijada manualmente.
    No hace commit (lo hace quien orquesta, junto con la auditoría).
    """
    try:
        data = get_storage().read_bytes(document.storage_key, OCR_MAX_BYTES)
    except StorageError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Archivo no encontrado") from exc
    try:
        result = analyze_bytes(data, document.mime_type)
    except HTTPException:
        document.ocr_estado = "error"
        document.ocr_at = datetime.now(UTC)
        raise
    document.ocr_estado = "completado" if result.get("fecha_vencimiento") else "sin_fecha"
    document.ocr_tipo = result["tipo"]
    document.ocr_texto = result.pop("texto")
    document.ocr_datos = result
    document.ocr_at = datetime.now(UTC)
    if apply_expiry and result.get("fecha_vencimiento") and document.vencimiento_origen != "manual":
        document.fecha_vencimiento = datetime.fromisoformat(result["fecha_vencimiento"]).date()
        document.vencimiento_origen = "ocr"
    return document
