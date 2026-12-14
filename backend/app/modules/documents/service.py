"""Documentos: carga segura, metadata dinámica, OCR, vencimiento, descarga y borrado.

Toda operación queda en la bitácora de auditoría dentro de la misma
transacción que la modifica.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
from collections.abc import Iterator, Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.file_security import FileRejectedError, inspect_upload
from app.core.logging import log
from app.core.storage import StorageError, build_key, get_storage
from app.domain.fields import validate_metadata
from app.modules.audit import service as audit
from app.modules.audit.service import Actor
from app.modules.cases import service as cases
from app.modules.dictionaries import service as dictionaries
from app.modules.documents import repository as repo
from app.modules.documents.models import Document, DocumentVersion
from app.modules.taxonomy import service as taxonomy

REVIEW_STATES = {"pendiente", "en_revision", "aprobado", "rechazado"}
# Formatos que el navegador muestra directamente en el visor.
PREVIEWABLE = ("image/png", "image/jpeg", "image/gif", "image/webp", "application/pdf")


def _parse_metadata(raw: str | None) -> dict[str, Any]:
    if raw is None or not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La metadata no es un JSON válido",
        ) from exc
    if not isinstance(parsed, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La metadata debe ser un objeto JSON",
        )
    return parsed


def _expiry_from_metadata(campos: list[dict[str, Any]], datos: dict[str, Any]) -> date | None:
    """Un campo fecha cuya clave contenga 'venc' o 'vigen' alimenta el vencimiento."""
    for field in campos:
        key = str(field.get("key", ""))
        if field.get("type") == "date" and ("venc" in key or "vigen" in key) and datos.get(key):
            with contextlib.suppress(ValueError):
                return date.fromisoformat(str(datos[key])[:10])
    return None


def list_documents(
    db: Session,
    tenant_id: UUID,
    *,
    case_id: UUID | None = None,
    category_id: UUID | None = None,
    limit: int = 200,
) -> Sequence[Document]:
    return repo.list_documents(db, tenant_id, case_id=case_id, category_id=category_id, limit=limit)


def get_document_or_404(db: Session, tenant_id: UUID, document_id: UUID) -> Document:
    document = repo.get(db, tenant_id, document_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Documento no encontrado")
    return document


def upload(
    db: Session,
    *,
    tenant_id: UUID,
    case_id: UUID,
    category_id: UUID,
    upload: UploadFile,
    nombre: str | None,
    metadata_raw: str | None,
    actor: Actor,
    run_ocr: bool = False,
    fecha_vencimiento: date | None = None,
) -> Document:
    case = cases.get_case_or_404(db, tenant_id, case_id)
    category = taxonomy.get_category_or_404(db, tenant_id, category_id)
    if category.definicion_id != case.definicion_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La categoría no pertenece a la definición del caso",
        )

    original_name = Path(upload.filename or "").name.strip()
    if not original_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="El archivo no tiene nombre"
        )

    metadata = _parse_metadata(metadata_raw)
    resolved_fields = dictionaries.resolve_fields(db, tenant_id, category.campos)
    cleaned, errors = validate_metadata(resolved_fields, metadata)
    if errors:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="; ".join(errors))

    try:
        inspected = inspect_upload(
            upload.file, original_name, max_bytes=settings.MAX_UPLOAD_MB * 1024 * 1024
        )
    except FileRejectedError as exc:
        audit.record_by(
            db,
            actor,
            "documento.rechazado_seguridad",
            "documento",
            caso_id=case_id,
            descripcion=f"Carga bloqueada: {original_name}",
            detalles={"motivo": str(exc), "categoria": category.nombre},
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    storage = get_storage()
    storage_key = build_key(tenant_id, case_id, category_id, inspected.extension)
    try:
        with inspected.stream:
            storage.put(
                storage_key,
                inspected.stream,
                size=inspected.size,
                mime_type=inspected.mime_type,
                sha256=inspected.sha256,
                tenant_id=tenant_id,
            )
    except StorageError as exc:
        log.error("storage.put_failed", error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo guardar el archivo; intente de nuevo",
        ) from exc

    try:
        document = repo.create(
            db,
            tenant_id=tenant_id,
            caso_id=case_id,
            categoria_id=category_id,
            nombre=(nombre or original_name).strip()[:256],
            file_name=original_name[:512],
            storage_key=storage_key,
            mime_type=inspected.mime_type,
            size_bytes=inspected.size,
            datos=cleaned,
            created_by=actor.id,
        )
        document.sha256 = inspected.sha256
        document.storage_driver = storage.driver
        manual = fecha_vencimiento
        from_meta = _expiry_from_metadata(category.campos, cleaned)
        if manual:
            document.fecha_vencimiento, document.vencimiento_origen = manual, "manual"
        elif from_meta:
            document.fecha_vencimiento, document.vencimiento_origen = from_meta, "metadata"
        audit.record_by(
            db,
            actor,
            "documento.cargado",
            "documento",
            entidad_id=document.id,
            caso_id=case_id,
            documento_id=document.id,
            descripcion=f"Cargó «{document.nombre}» en {category.nombre}",
            detalles={
                "archivo": original_name,
                "bytes": inspected.size,
                "sha256": inspected.sha256,
                "mime": inspected.mime_type,
                "storage": storage.driver,
            },
        )
        from app.modules.notifications import service as notifications

        notifications.emit(
            db,
            tenant_id=tenant_id,
            modulo="documentos",
            categoria="documento_cargado",
            severidad="info",
            titulo=f"Documento cargado: {document.nombre}",
            mensaje=f"Categoría {category.nombre} · archivo {original_name}",
            ruta=f"/cases/{case_id}",
            entidad_tipo="documento",
            entidad_id=document.id,
            actor_nombre=actor.full_name,
        )
        db.commit()
    except Exception:
        db.rollback()
        with contextlib.suppress(StorageError):
            storage.delete(storage_key)
        raise
    # Ejecutar OCR fuera de la transacción de auditoría para no retener el lock
    # global del tenant (pg_advisory_xact_lock) durante segundos de rasterizado/Tesseract.
    if run_ocr:
        _run_ocr(db, document, actor, apply_expiry=manual is None)
        db.commit()
    return repo.get(db, tenant_id, document.id) or document


def _run_ocr(db: Session, document: Document, actor: Actor, *, apply_expiry: bool) -> None:
    from app.modules.ocr import service as ocr  # import diferido: OCR es opcional

    try:
        ocr.analyze_document(db, document, apply_expiry=apply_expiry)
    except HTTPException as exc:
        audit.record_by(
            db,
            actor,
            "documento.ocr_fallido",
            "documento",
            entidad_id=document.id,
            caso_id=document.caso_id,
            documento_id=document.id,
            descripcion=f"OCR no disponible para «{document.nombre}»",
            detalles={"error": exc.detail},
        )
        return
    audit.record_by(
        db,
        actor,
        "documento.ocr",
        "documento",
        entidad_id=document.id,
        caso_id=document.caso_id,
        documento_id=document.id,
        descripcion=f"OCR leyó «{document.nombre}» ({document.ocr_tipo})",
        detalles={
            "tipo": document.ocr_tipo,
            "numero": document.ocr_datos.get("numero"),
            "fecha_vencimiento": document.ocr_datos.get("fecha_vencimiento"),
            "confianza": document.ocr_datos.get("confianza"),
        },
    )


def run_ocr(db: Session, document: Document, actor: Actor, *, apply_expiry: bool) -> Document:
    _run_ocr(db, document, actor, apply_expiry=apply_expiry)
    db.commit()
    return repo.get(db, document.tenant_id, document.id) or document


def set_expiry(db: Session, document: Document, value: date | None, actor: Actor) -> Document:
    before = document.fecha_vencimiento
    document.fecha_vencimiento = value
    document.vencimiento_origen = "manual" if value else None
    audit.record_by(
        db,
        actor,
        "documento.vencimiento",
        "documento",
        entidad_id=document.id,
        caso_id=document.caso_id,
        documento_id=document.id,
        descripcion=f"Fijó el vencimiento de «{document.nombre}»",
        detalles={"antes": before, "despues": value},
    )
    db.commit()
    return repo.get(db, document.tenant_id, document.id) or document


def update_document(
    db: Session,
    document: Document,
    *,
    nombre: str | None,
    datos: dict[str, Any] | None,
    fecha_vencimiento: date | None,
    update_expiry: bool,
    actor: Actor,
) -> Document:
    """Edita nombre visible, metadata y/o vencimiento de un documento sin reemplazar el archivo."""
    cambios: dict[str, Any] = {}
    if nombre is not None:
        cleaned_name = nombre.strip()[:256]
        if not cleaned_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El nombre del documento es obligatorio",
            )
        if cleaned_name != document.nombre:
            cambios["nombre"] = {"antes": document.nombre, "despues": cleaned_name}
            document.nombre = cleaned_name
    if datos is not None:
        resolved_fields = dictionaries.resolve_fields(
            db, document.tenant_id, document.categoria.campos
        )
        cleaned, errors = validate_metadata(resolved_fields, datos)
        if errors:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="; ".join(errors)
            )
        changed_keys = sorted(
            k for k in set(cleaned) | set(document.datos) if cleaned.get(k) != document.datos.get(k)
        )
        if changed_keys:
            cambios["metadata"] = changed_keys
        document.datos = cleaned
        if not update_expiry and document.vencimiento_origen != "manual":
            from_meta = _expiry_from_metadata(document.categoria.campos, cleaned)
            if from_meta and from_meta != document.fecha_vencimiento:
                cambios["fecha_vencimiento"] = {
                    "antes": document.fecha_vencimiento,
                    "despues": from_meta,
                }
                document.fecha_vencimiento = from_meta
                document.vencimiento_origen = "metadata"
    if update_expiry and fecha_vencimiento != document.fecha_vencimiento:
        cambios["fecha_vencimiento"] = {
            "antes": document.fecha_vencimiento,
            "despues": fecha_vencimiento,
        }
        document.fecha_vencimiento = fecha_vencimiento
        document.vencimiento_origen = "manual" if fecha_vencimiento else None

    if cambios:
        audit.record_by(
            db,
            actor,
            "documento.editado",
            "documento",
            entidad_id=document.id,
            caso_id=document.caso_id,
            documento_id=document.id,
            descripcion=f"Editó «{document.nombre}»",
            detalles=cambios,
        )
        db.commit()
    return repo.get(db, document.tenant_id, document.id) or document


def set_review_state(
    db: Session,
    document: Document,
    estado: str,
    actor: Actor,
    *,
    comentario: str | None = None,
    tarea_id: UUID | None = None,
) -> None:
    """Cambia el estado de revisión (lo usa el módulo de tareas). No hace commit."""
    if estado not in REVIEW_STATES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f"Estado inválido: {estado}")
    before = document.estado_revision
    document.estado_revision = estado
    if estado in {"aprobado", "rechazado"}:
        document.revisado_por = actor.id
        document.revisado_at = datetime.now(UTC)
    audit.record_by(
        db,
        actor,
        "documento.revisado" if estado in {"aprobado", "rechazado"} else "documento.en_revision",
        "documento",
        entidad_id=document.id,
        caso_id=document.caso_id,
        documento_id=document.id,
        tarea_id=tarea_id,
        descripcion=f"«{document.nombre}»: {before} → {estado}",
        detalles={"antes": before, "despues": estado, "comentario": comentario},
    )


def open_download(db: Session, document: Document, actor: Actor) -> Iterator[bytes]:
    """Abre el archivo para streaming, verificando integridad y registrando el acceso."""
    storage = get_storage()
    try:
        chunks = storage.iter_chunks(document.storage_key)
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Archivo no encontrado en storage"
        ) from exc
    audit.record_by(
        db,
        actor,
        "documento.descargado",
        "documento",
        entidad_id=document.id,
        caso_id=document.caso_id,
        documento_id=document.id,
        descripcion=f"Descargó «{document.nombre}»",
        detalles={"archivo": document.file_name},
    )
    db.commit()
    return chunks


def presigned_download(db: Session, document: Document, actor: Actor) -> str | None:
    url = get_storage().presigned_url(document.storage_key, document.file_name, document.mime_type)
    if url:
        audit.record_by(
            db,
            actor,
            "documento.descargado",
            "documento",
            entidad_id=document.id,
            caso_id=document.caso_id,
            documento_id=document.id,
            descripcion=f"Descargó «{document.nombre}» (enlace temporal)",
            detalles={"ttl_segundos": settings.S3_PRESIGNED_TTL_SECONDS},
        )
        db.commit()
    return url


def verify_integrity(db: Session, document: Document, actor: Actor) -> dict[str, Any]:
    """Recalcula el SHA-256 del objeto almacenado y lo compara con el registrado."""
    digest = hashlib.sha256()
    try:
        for chunk in get_storage().iter_chunks(document.storage_key):
            digest.update(chunk)
    except StorageError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Archivo no encontrado") from exc
    actual = digest.hexdigest()
    ok = document.sha256 is None or actual == document.sha256
    audit.record_by(
        db,
        actor,
        "documento.integridad",
        "documento",
        entidad_id=document.id,
        caso_id=document.caso_id,
        documento_id=document.id,
        descripcion=f"Verificó integridad de «{document.nombre}»: {'OK' if ok else 'ALTERADO'}",
        detalles={"registrado": document.sha256, "calculado": actual},
    )
    db.commit()
    return {"integro": ok, "sha256_registrado": document.sha256, "sha256_actual": actual}


def replace_file(
    db: Session,
    document: Document,
    upload: UploadFile,
    fecha_vencimiento: date,
    actor: Actor,
    *,
    today: date | None = None,
) -> Document:
    """Sustituye el archivo por uno nuevo con un vencimiento vigente.

    El archivo anterior no se borra: queda registrado en ``documento_versiones``
    con su ubicación, hash y vencimiento, y el cambio queda en la auditoría.
    El documento vuelve a «pendiente» de revisión porque su contenido cambió.
    """
    ref = today or date.today()
    if fecha_vencimiento <= ref:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La nueva fecha de vencimiento debe ser posterior a hoy para que el "
            "documento quede vigente",
        )
    original_name = Path(upload.filename or "").name.strip()
    if not original_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="El archivo no tiene nombre"
        )
    try:
        inspected = inspect_upload(
            upload.file, original_name, max_bytes=settings.MAX_UPLOAD_MB * 1024 * 1024
        )
    except FileRejectedError as exc:
        audit.record_by(
            db,
            actor,
            "documento.rechazado_seguridad",
            "documento",
            entidad_id=document.id,
            caso_id=document.caso_id,
            documento_id=document.id,
            descripcion=f"Actualización bloqueada: {original_name}",
            detalles={"motivo": str(exc), "documento": document.nombre},
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    storage = get_storage()
    storage_key = build_key(
        document.tenant_id, document.caso_id, document.categoria_id, inspected.extension
    )
    try:
        with inspected.stream:
            storage.put(
                storage_key,
                inspected.stream,
                size=inspected.size,
                mime_type=inspected.mime_type,
                sha256=inspected.sha256,
                tenant_id=document.tenant_id,
            )
    except StorageError as exc:
        log.error("storage.put_failed", error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo guardar el archivo; intente de nuevo",
        ) from exc

    try:
        last_replaced = db.execute(
            select(func.max(DocumentVersion.reemplazado_at)).where(
                DocumentVersion.documento_id == document.id
            )
        ).scalar_one()
        previous = {
            "version": document.version,
            "archivo": document.file_name,
            "sha256": document.sha256,
            "fecha_vencimiento": document.fecha_vencimiento,
        }
        db.add(
            DocumentVersion(
                tenant_id=document.tenant_id,
                documento_id=document.id,
                version=document.version,
                file_name=document.file_name,
                storage_key=document.storage_key,
                storage_driver=document.storage_driver,
                mime_type=document.mime_type,
                size_bytes=document.size_bytes,
                sha256=document.sha256,
                fecha_vencimiento=document.fecha_vencimiento,
                cargado_at=last_replaced or document.created_at,
                reemplazado_por=actor.id,
            )
        )
        document.version = document.version + 1
        document.file_name = original_name[:512]
        document.storage_key = storage_key
        document.storage_driver = storage.driver
        document.mime_type = inspected.mime_type
        document.size_bytes = inspected.size
        document.sha256 = inspected.sha256
        document.fecha_vencimiento = fecha_vencimiento
        document.vencimiento_origen = "manual"
        document.estado_revision = "pendiente"
        document.revisado_por = None
        document.revisado_at = None
        document.ocr_estado = None
        document.ocr_tipo = None
        document.ocr_datos = {}
        document.ocr_texto = None
        document.ocr_at = None
        audit.record_by(
            db,
            actor,
            "documento.actualizado",
            "documento",
            entidad_id=document.id,
            caso_id=document.caso_id,
            documento_id=document.id,
            descripcion=(
                f"Actualizó «{document.nombre}» a la versión {document.version}, "
                f"vigente hasta {fecha_vencimiento.isoformat()}"
            ),
            detalles={
                "antes": previous,
                "despues": {
                    "version": document.version,
                    "archivo": document.file_name,
                    "sha256": document.sha256,
                    "fecha_vencimiento": fecha_vencimiento,
                },
                "storage": storage.driver,
            },
        )
        from app.modules.notifications import service as notifications

        notifications.emit(
            db,
            tenant_id=document.tenant_id,
            modulo="documentos",
            categoria="documento_cargado",
            severidad="info",
            titulo=f"Documento actualizado (v{document.version}): {document.nombre}",
            mensaje=f"Nueva versión vigente hasta {fecha_vencimiento.isoformat()}",
            ruta=f"/cases/{document.caso_id}",
            entidad_tipo="documento",
            entidad_id=document.id,
            actor_nombre=actor.full_name,
        )
        db.commit()
    except Exception:
        db.rollback()
        with contextlib.suppress(StorageError):
            storage.delete(storage_key)
        raise
    return repo.get(db, document.tenant_id, document.id) or document


def open_preview(db: Session, document: Document, actor: Actor) -> Iterator[bytes]:
    """Abre el archivo vigente para mostrarlo en el visor (imágenes y PDF)."""
    if document.mime_type not in PREVIEWABLE:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Este formato no se puede previsualizar; descárguelo para verlo",
        )
    try:
        chunks = get_storage().iter_chunks(document.storage_key)
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Archivo no encontrado en storage"
        ) from exc
    if not audit.recently_recorded(
        db, document.tenant_id, actor.id, "documento.previsualizado", document.id
    ):
        audit.record_by(
            db,
            actor,
            "documento.previsualizado",
            "documento",
            entidad_id=document.id,
            caso_id=document.caso_id,
            documento_id=document.id,
            descripcion=f"Visualizó «{document.nombre}» (versión {document.version})",
            detalles={"archivo": document.file_name, "version": document.version},
        )
        db.commit()
    return chunks


def list_versions(db: Session, document: Document) -> Sequence[DocumentVersion]:
    stmt = (
        select(DocumentVersion)
        .where(
            DocumentVersion.tenant_id == document.tenant_id,
            DocumentVersion.documento_id == document.id,
        )
        .order_by(DocumentVersion.version.desc())
    )
    return db.execute(stmt).scalars().all()


def get_version_or_404(db: Session, document: Document, version: int) -> DocumentVersion:
    row = db.execute(
        select(DocumentVersion).where(
            DocumentVersion.tenant_id == document.tenant_id,
            DocumentVersion.documento_id == document.id,
            DocumentVersion.version == version,
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Versión no encontrada")
    return row


def open_version_download(
    db: Session, document: Document, row: DocumentVersion, actor: Actor
) -> Iterator[bytes]:
    try:
        chunks = get_storage().iter_chunks(row.storage_key)
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Archivo no encontrado en storage"
        ) from exc
    audit.record_by(
        db,
        actor,
        "documento.descargado",
        "documento",
        entidad_id=document.id,
        caso_id=document.caso_id,
        documento_id=document.id,
        descripcion=f"Descargó la versión {row.version} de «{document.nombre}»",
        detalles={"archivo": row.file_name, "version": row.version},
    )
    db.commit()
    return chunks


def register_view(db: Session, document: Document, actor: Actor) -> None:
    if audit.recently_recorded(
        db, document.tenant_id, actor.id, "documento.visualizado", document.id
    ):
        return
    audit.record_by(
        db,
        actor,
        "documento.visualizado",
        "documento",
        entidad_id=document.id,
        caso_id=document.caso_id,
        documento_id=document.id,
        descripcion=f"Consultó la ficha de «{document.nombre}»",
    )
    db.commit()


def delete_document(db: Session, document: Document, actor: Actor) -> None:
    storage_keys = [document.storage_key, *(v.storage_key for v in list_versions(db, document))]
    audit.record_by(
        db,
        actor,
        "documento.eliminado",
        "documento",
        entidad_id=document.id,
        caso_id=document.caso_id,
        documento_id=document.id,
        descripcion=f"Eliminó «{document.nombre}»",
        detalles={"archivo": document.file_name, "sha256": document.sha256},
    )
    db.delete(document)
    db.commit()
    for storage_key in storage_keys:
        with contextlib.suppress(StorageError):
            # la fila ya no existe; un archivo huérfano no debe romper el borrado.
            # Con versionado S3 el objeto queda recuperable (delete marker).
            get_storage().delete(storage_key)


__all__ = [
    "Document",
    "DocumentVersion",
    "delete_document",
    "get_document_or_404",
    "get_version_or_404",
    "list_documents",
    "list_versions",
    "open_download",
    "open_preview",
    "open_version_download",
    "presigned_download",
    "register_view",
    "replace_file",
    "run_ocr",
    "set_expiry",
    "set_review_state",
    "upload",
    "verify_integrity",
]
