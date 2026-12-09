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
4. Reglas estructurales (SEC-06):
   - PDF analizado por bloques (sin cargar 25 MB en RAM) decodificando escapes
     hexadecimales ``#XX`` y bloqueando ``/Launch``, ``/JavaScript``, ``/JS``,
     ``/OpenAction``, ``/AA``, ``/SubmitForm`` y ``/EmbeddedFile``.
   - ZIP/OOXML/ODF verificado contra ZIP bombs (límite de archivos, tamaño
     descomprimido y ratio de compresión) y macros VBA (``vbaProject.bin``).
5. Antivirus ClamAV (``clamd`` INSTREAM) si está configurado. Con
   ``ANTIVIRUS_REQUIRED=true`` el sistema falla cerrado si clamd no responde.
"""

from __future__ import annotations

import hashlib
import re
import socket
import struct
import zipfile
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

_OOXML_EXTS = frozenset({".docx", ".xlsx", ".pptx"})
_ODF_EXTS = frozenset({".odt", ".ods"})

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

# Tokens PDF activos peligrosos (verificados tras decodificar escapes #XX).
_PDF_HEX_ESCAPE = re.compile(rb"#([0-9A-Fa-f]{2})")
_PDF_FORBIDDEN_TOKEN = re.compile(
    rb"/(?:Launch|JavaScript|JS|OpenAction|AA|SubmitForm|EmbeddedFile)(?=[^A-Za-z0-9_]|$)"
)

# Límites anti ZIP-bomb para contenedores Office/ODF.
_ZIP_MAX_ENTRIES = 2_000
_ZIP_MAX_UNCOMPRESSED = 100 * 1024 * 1024  # 100 MB
_ZIP_MAX_RATIO = 100.0


def detect_kind(head: bytes) -> str:
    """Tipo de archivo según su firma binaria."""
    for signature, kind in _SIGNATURES:
        if head.startswith(signature):
            return kind
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    sample = head[:4096]
    if sample and b"\x00" not in sample:
        try:
            text = sample.decode("utf-8")
        except UnicodeDecodeError:
            return "binary"
        # Exigir texto mayoritariamente imprimible (evita clasificar binarios arbitrarios).
        printable = sum(1 for ch in text if ch.isprintable() or ch in "\r\n\t")
        if printable / max(1, len(text)) >= 0.85:
            return "text"
    return "binary"


def _decode_pdf_escapes(chunk: bytes) -> bytes:
    if b"#" not in chunk:
        return chunk
    return _PDF_HEX_ESCAPE.sub(lambda m: bytes([int(m.group(1), 16)]), chunk)


def _inspect_pdf_stream(stream: IO[bytes]) -> None:
    """Escanea el PDF en bloques con solapamiento para evitar picos de RAM (SEC-06 / PERF-03)."""
    stream.seek(0)
    tail = b""
    while raw := stream.read(64 * 1024):
        window = _decode_pdf_escapes(tail + raw)
        match = _PDF_FORBIDDEN_TOKEN.search(window)
        if match is not None:
            token = match.group(0).decode("ascii", "replace")
            raise FileRejectedError(f"PDF con contenido activo no permitido ({token})")
        tail = raw[-128:]
    stream.seek(0)


def _inspect_zip_office(stream: IO[bytes], extension: str) -> None:
    """Valida integridad OOXML/ODF, bloquea macros VBA y previene ZIP bombs (SEC-06)."""
    stream.seek(0)
    try:
        with zipfile.ZipFile(stream, "r") as zf:
            infos = zf.infolist()
            if len(infos) > _ZIP_MAX_ENTRIES:
                raise FileRejectedError("El archivo comprimido contiene demasiadas entradas")
            names = set()
            total_uncompressed = 0
            for info in infos:
                lower_name = info.filename.lower()
                names.add(info.filename)
                if ".." in info.filename or info.filename.startswith(("/", "\\")):
                    raise FileRejectedError("Estructura ZIP inválida")
                if "vbaproject.bin" in lower_name or lower_name.endswith(".vba"):
                    raise FileRejectedError("No se permiten documentos Office con macros VBA")
                total_uncompressed += max(0, info.file_size)
                if total_uncompressed > _ZIP_MAX_UNCOMPRESSED:
                    raise FileRejectedError("El archivo excede el tamaño seguro descomprimido")
                if (
                    info.compress_size > 0
                    and (info.file_size / info.compress_size) > _ZIP_MAX_RATIO
                ):
                    raise FileRejectedError("Ratio de compresión sospechoso (posible ZIP bomb)")
            if extension in _OOXML_EXTS and "[Content_Types].xml" not in names:
                raise FileRejectedError(
                    f"El archivo no tiene estructura Office válida para {extension}"
                )
            if extension in _ODF_EXTS and not ({"mimetype", "content.xml"} & names):
                raise FileRejectedError(
                    f"El archivo no tiene estructura OpenDocument válida para {extension}"
                )
    except zipfile.BadZipFile as exc:
        raise FileRejectedError(f"Archivo {extension} dañado o ZIP inválido") from exc
    finally:
        stream.seek(0)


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
            _inspect_pdf_stream(spooled)
        elif kind == "zip":
            _inspect_zip_office(spooled, extension)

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
