"""Almacenamiento de documentos: sistema de archivos local o S3 (AWS / MinIO).

Ambos drivers implementan el mismo contrato (``DocumentStorage``) y reciben
archivos YA inspeccionados por ``app.core.file_security``.

Claves de objeto: ``{tenant}/{case}/{category}/{uuid}{ext}``. Nunca contienen
el nombre original (que puede tener datos personales) ni rutas controladas por
el usuario.

Medidas en S3:
- Cifrado en reposo SSE-KMS (o SSE-S3) en cada ``PutObject``; el bucket
  además debe exigirlo por política (ver ``infra/terraform``).
- Checksum SHA-256 enviado a S3 (``ChecksumSHA256``): S3 rechaza el objeto si
  llega alterado.
- Metadatos con el hash y etiqueta ``tenant`` para políticas y ciclo de vida.
- Descargas por streaming a través de la API (autorización + auditoría). Los
  enlaces prefirmados son opcionales y de vida corta.
"""

from __future__ import annotations

import base64
import shutil
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path
from typing import IO, Any, Protocol
from urllib.parse import quote
from uuid import UUID, uuid4

from app.core.config import settings


class StorageError(Exception):
    """Raised when a file cannot be stored or read."""


def build_key(tenant_id: UUID, case_id: UUID, category_id: UUID, extension: str) -> str:
    return f"{tenant_id}/{case_id}/{category_id}/{uuid4().hex}{extension[:12]}"


class DocumentStorage(Protocol):
    driver: str

    def put(
        self,
        key: str,
        stream: IO[bytes],
        *,
        size: int,
        mime_type: str,
        sha256: str,
        tenant_id: UUID,
    ) -> None: ...

    def iter_chunks(self, key: str, chunk_size: int = 1024 * 1024) -> Iterator[bytes]: ...

    def read_bytes(self, key: str, max_bytes: int) -> bytes: ...

    def exists(self, key: str) -> bool: ...

    def delete(self, key: str) -> None: ...

    def delete_prefix(self, prefix: str) -> None: ...

    def presigned_url(self, key: str, filename: str, mime_type: str) -> str | None: ...


class LocalFileStorage:
    """Driver para desarrollo o servidores on-premise con disco cifrado."""

    driver = "localfs"

    def __init__(self, root: str | None = None) -> None:
        self.root = Path(root or settings.STORAGE_LOCAL_ROOT).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if self.root not in path.parents and path != self.root:
            raise StorageError("Ruta de almacenamiento inválida")
        return path

    def put(
        self,
        key: str,
        stream: IO[bytes],
        *,
        size: int,
        mime_type: str,
        sha256: str,
        tenant_id: UUID,
    ) -> None:
        destination = self._resolve(key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            with destination.open("wb") as target:
                shutil.copyfileobj(stream, target, 1024 * 1024)
            destination.chmod(0o640)
        except Exception:
            destination.unlink(missing_ok=True)
            raise

    def _file(self, key: str) -> Path:
        path = self._resolve(key)
        if not path.is_file():
            raise StorageError("Archivo no encontrado")
        return path

    def iter_chunks(self, key: str, chunk_size: int = 1024 * 1024) -> Iterator[bytes]:
        path = self._file(key)

        def _gen() -> Iterator[bytes]:
            with path.open("rb") as fh:
                while chunk := fh.read(chunk_size):
                    yield chunk

        return _gen()

    def read_bytes(self, key: str, max_bytes: int) -> bytes:
        with self._file(key).open("rb") as fh:
            return fh.read(max_bytes)

    def exists(self, key: str) -> bool:
        return self._resolve(key).is_file()

    def delete(self, key: str) -> None:
        self._resolve(key).unlink(missing_ok=True)

    def delete_prefix(self, prefix: str) -> None:
        shutil.rmtree(self._resolve(prefix), ignore_errors=True)

    def presigned_url(self, key: str, filename: str, mime_type: str) -> str | None:
        return None


class S3Storage:
    """Driver S3 compatible (AWS S3, MinIO, Ceph RGW)."""

    driver = "s3"

    def __init__(self, client: Any | None = None) -> None:
        if not settings.S3_BUCKET:
            raise StorageError("S3_BUCKET no configurado")
        self.bucket = settings.S3_BUCKET
        if client is None:
            import boto3
            from botocore.config import Config

            client = boto3.client(
                "s3",
                region_name=settings.S3_REGION or None,
                endpoint_url=settings.S3_ENDPOINT_URL or None,
                # Credenciales explícitas solo para MinIO/dev; en AWS se usa el
                # rol IAM de la tarea (sin llaves en variables de entorno).
                aws_access_key_id=settings.S3_ACCESS_KEY_ID or None,
                aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY or None,
                config=Config(
                    signature_version="s3v4",
                    s3={"addressing_style": "path" if settings.S3_FORCE_PATH_STYLE else "auto"},
                    retries={"max_attempts": 5, "mode": "standard"},
                    request_checksum_calculation="when_required",
                ),
            )
        self.client = client

    def _sse_args(self) -> dict[str, str]:
        if settings.S3_SSE == "aws:kms":
            args = {"ServerSideEncryption": "aws:kms"}
            if settings.S3_KMS_KEY_ID:
                args["SSEKMSKeyId"] = settings.S3_KMS_KEY_ID
            return args
        if settings.S3_SSE == "AES256":
            return {"ServerSideEncryption": "AES256"}
        return {}

    def put(
        self,
        key: str,
        stream: IO[bytes],
        *,
        size: int,
        mime_type: str,
        sha256: str,
        tenant_id: UUID,
    ) -> None:
        checksum = base64.b64encode(bytes.fromhex(sha256)).decode()
        args: dict[str, Any] = {
            "Bucket": self.bucket,
            "Key": key,
            "Body": stream,
            "ContentLength": size,
            "ContentType": mime_type,
            "Metadata": {"sha256": sha256},
            "Tagging": f"tenant={tenant_id}",
            **self._sse_args(),
        }
        if settings.S3_SEND_CHECKSUM:
            args["ChecksumSHA256"] = checksum
        try:
            self.client.put_object(**args)
        except Exception as exc:  # botocore.ClientError, EndpointConnectionError…
            raise StorageError(f"No se pudo guardar el archivo en S3: {exc}") from exc

    def _get(self, key: str) -> Any:
        try:
            return self.client.get_object(Bucket=self.bucket, Key=key)
        except Exception as exc:
            raise StorageError("Archivo no encontrado") from exc

    def iter_chunks(self, key: str, chunk_size: int = 1024 * 1024) -> Iterator[bytes]:
        body = self._get(key)["Body"]

        def _gen() -> Iterator[bytes]:
            try:
                while chunk := body.read(chunk_size):
                    yield chunk
            finally:
                body.close()

        return _gen()

    def read_bytes(self, key: str, max_bytes: int) -> bytes:
        body = self._get(key)["Body"]
        try:
            data: bytes = body.read(max_bytes)
            return data
        finally:
            body.close()

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
        except Exception:
            return False
        return True

    def delete(self, key: str) -> None:
        # Con versionado activo esto crea un "delete marker": la versión previa
        # sigue recuperable y, con Object Lock, protegida hasta su retención.
        try:
            self.client.delete_object(Bucket=self.bucket, Key=key)
        except Exception as exc:
            raise StorageError(f"No se pudo eliminar el objeto: {exc}") from exc

    def delete_prefix(self, prefix: str) -> None:
        paginator = self.client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix.rstrip("/") + "/"):
            keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
            if keys:
                self.client.delete_objects(Bucket=self.bucket, Delete={"Objects": keys})

    def presigned_url(self, key: str, filename: str, mime_type: str) -> str | None:
        url: str = self.client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "ResponseContentDisposition": f"attachment; filename*=UTF-8''{quote(filename)}",
                "ResponseContentType": mime_type,
            },
            ExpiresIn=settings.S3_PRESIGNED_TTL_SECONDS,
        )
        return url


@lru_cache
def get_storage() -> DocumentStorage:
    """Singleton perezoso: los tests pueden cambiar la configuración antes del primer uso."""
    if settings.STORAGE_DRIVER == "localfs":
        return LocalFileStorage(settings.STORAGE_LOCAL_ROOT)
    if settings.STORAGE_DRIVER == "s3":
        return S3Storage()
    raise StorageError(f"STORAGE_DRIVER no soportado: {settings.STORAGE_DRIVER}")
