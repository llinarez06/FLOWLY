"""Inspección de archivos antes de persistirlos (defensa en profundidad).

Pipeline aplicado a TODO archivo que entra al sistema, sin importar el
driver de almacenamiento:

1. Lectura en streaming a un archivo temporal (en memoria hasta 4 MB,
   luego en disco) con corte inmediato al superar ``MAX_UPLOAD_MB``.
2. Hash SHA-256 calculado al vuelo (integridad y cadena de custodia).
3. Detección del tipo REAL por firma binaria (magic bytes). Se ignora el
   ``Content-Type`` que envía el cliente y se exige que la extensión
   coincida con el contenido (un ``.pdf`` que en realidad es un ``.exe``
   se rechaza).
4. Reglas específicas: PDF con acciones ``/Launch`` se rechaza.
5. Antivirus ClamAV (``clamd`` INSTREAM) si está configurado. Con
   ``ANTIVIRUS_REQUIRED=true`` el sistema falla cerrado si clamd no responde.
"""

from __future__ import annotations

import hashlib
import socket
import struct
from dataclasses import dataclass
from pathlib import Path
from tempfile import SpooledTemporaryFile
from typing import IO, BinaryIO

from app.core.config import settings
from app.core.logging import log


class FileRejectedError(Exception):
    """El archivo no supera las validaciones de seguridad."""


# extensión -> (tipo detectado esperado, mime canónico)
ALLOWED_TYPES: dict[str, tuple[str, str]] = {
    ".pdf": ("pdf", "application/pdf"),
    ".png": ("png", "image/png"),
    ".jpg": ("jpeg", "image/jpeg"),
    ".jpeg": ("jpeg", "image/jpeg"),
    ".tif": ("tiff", "image/tiff"),
    ".tiff": ("tiff", "image/tiff"),
    ".webp": ("webp", "image/webp"),
    ".docx": (
        "zip",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
    ".xlsx": ("zip", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    ".pptx": (
        "zip",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ),
    ".odt": ("zip", "application/vnd.oasis.opendocument.text"),
    ".ods": ("zip", "application/vnd.oasis.opendocument.spreadsheet"),
    ".doc": ("ole2", "application/msword"),
    ".xls": ("ole2", "application/vnd.ms-excel"),
    ".txt": ("text", "text/plain"),
    ".csv": ("text", "text/csv"),
    ".xml": ("text", "application/xml"),
}

_SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"%PDF-", "pdf"),
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"\xff\xd8\xff", "jpeg"),
    (b"II*\x00", "tiff"),
    (b"MM\x00*", "tiff"),
    (b"PK\x03\x04", "zip"),
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "ole2"),
    (b"MZ", "executable"),
    (b"\x7fELF", "executable"),
)


def detect_kind(head: bytes) -> str:
    """Tipo de archivo según su firma binaria."""
    for signature, kind in _SIGNATURES:
        if head.startswith(signature):
            return kind
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head and b"\x00" not in head[:4096]:
        try:
            head[:4096].decode("utf-8")
        except UnicodeDecodeError:
            try:
                head[:4096].decode("latin-1")
            except UnicodeDecodeError:  # pragma: no cover - latin-1 decodifica todo
                return "binary"
        return "text"
    return "binary"


@dataclass(slots=True)
class InspectedFile:
    """Archivo validado listo para persistir. ``stream`` queda en posición 0."""

    stream: IO[bytes]
    size: int
    sha256: str
    mime_type: str
    extension: str
    kind: str


def _clamd_scan(stream: IO[bytes]) -> None:
    host = settings.CLAMAV_HOST
    if not host:
        if settings.ANTIVIRUS_REQUIRED:
            raise FileRejectedError("Antivirus requerido pero no configurado (CLAMAV_HOST)")
        return
    try:
        with socket.create_connection((host, settings.CLAMAV_PORT), timeout=30) as sock:
            sock.sendall(b"zINSTREAM\0")
            stream.seek(0)
            while chunk := stream.read(64 * 1024):
                sock.sendall(struct.pack("!L", len(chunk)) + chunk)
            sock.sendall(struct.pack("!L", 0))
            reply = sock.recv(4096).decode("utf-8", "replace").strip("\0 \n")
    except OSError as exc:
        log.warning("antivirus.unavailable", error=str(exc))
        if settings.ANTIVIRUS_REQUIRED:
            raise FileRejectedError("El antivirus no está disponible; intente más tarde") from exc
        return
    finally:
        stream.seek(0)
    if reply.endswith("FOUND"):
        log.warning("antivirus.infected", reply=reply)
        raise FileRejectedError("El archivo fue bloqueado por el antivirus")
    if not reply.endswith("OK"):
        log.warning("antivirus.error", reply=reply)
        if settings.ANTIVIRUS_REQUIRED:
            raise FileRejectedError("No se pudo verificar el archivo con el antivirus")


def inspect_upload(source: BinaryIO, filename: str, *, max_bytes: int) -> InspectedFile:
    """Copia, mide, hashea y valida el archivo. Lanza ``FileRejectedError``."""
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_TYPES:
        permitidas = ", ".join(sorted(ALLOWED_TYPES))
        raise FileRejectedError(
            f"Extensión no permitida: {extension or '(sin extensión)'}. Permitidas: {permitidas}"
        )

    spooled: SpooledTemporaryFile[bytes] = SpooledTemporaryFile(  # noqa: SIM115
        max_size=4 * 1024 * 1024
    )
    digest = hashlib.sha256()
    size = 0
    head = b""
    try:
        while chunk := source.read(1024 * 1024):
            size += len(chunk)
            if size > max_bytes:
                raise FileRejectedError(
                    f"El archivo supera el máximo de {max_bytes // (1024 * 1024)} MB"
                )
            if len(head) < 8192:
                head += chunk[: 8192 - len(head)]
            digest.update(chunk)
            spooled.write(chunk)
        if size == 0:
            raise FileRejectedError("El archivo está vacío")

        expected_kind, mime = ALLOWED_TYPES[extension]
        kind = detect_kind(head)
        if kind == "executable":
            raise FileRejectedError("El contenido del archivo es un ejecutable")
        if kind != expected_kind:
            raise FileRejectedError(
                f"El contenido no corresponde a la extensión {extension} (detectado: {kind})"
            )
        if kind == "pdf":
            spooled.seek(0)
            if b"/Launch" in spooled.read():
                raise FileRejectedError("PDF con acciones de ejecución (/Launch) no permitido")

        _clamd_scan(spooled)
        spooled.seek(0)
        return InspectedFile(
            stream=spooled,
            size=size,
            sha256=digest.hexdigest(),
            mime_type=mime,
            extension=extension,
            kind=kind,
        )
    except BaseException:
        spooled.close()
        raise
