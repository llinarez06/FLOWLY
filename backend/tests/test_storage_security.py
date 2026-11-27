"""Inspección de archivos y driver S3 (simulado con moto)."""

from __future__ import annotations

import hashlib
import io
from uuid import uuid4

import boto3
import pytest
from moto import mock_aws

from app.core.file_security import FileRejectedError, detect_kind, inspect_upload
from app.core.storage import S3Storage, build_key

MB = 1024 * 1024


def test_detects_real_type_and_hash() -> None:
    data = b"%PDF-1.7\n" + b"x" * 100
    result = inspect_upload(io.BytesIO(data), "contrato.pdf", max_bytes=MB)
    assert result.kind == "pdf"
    assert result.mime_type == "application/pdf"
    assert result.sha256 == hashlib.sha256(data).hexdigest()
    assert result.stream.read() == data


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("factura.pdf", b"MZ\x90\x00 ejecutable", "ejecutable"),
        ("foto.png", b"%PDF-1.4", "no corresponde"),
        ("script.js", b"alert(1)", "Extensión no permitida"),
        ("vacio.pdf", b"", "vacío"),
        ("malicioso.pdf", b"%PDF-1.4 /Launch /F (cmd.exe)", "/Launch"),
    ],
)
def test_rejects_dangerous_files(name: str, content: bytes, message: str) -> None:
    with pytest.raises(FileRejectedError, match=message):
        inspect_upload(io.BytesIO(content), name, max_bytes=MB)


def test_rejects_oversized_file() -> None:
    with pytest.raises(FileRejectedError, match="supera"):
        inspect_upload(io.BytesIO(b"%PDF-" + b"0" * (2 * MB)), "grande.pdf", max_bytes=MB)


def test_detect_kind_text_and_office() -> None:
    assert detect_kind(b"nombre;rif\nABC;J-1") == "text"
    assert detect_kind(b"PK\x03\x04....") == "zip"
    assert detect_kind(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == "webp"


@mock_aws
def test_s3_put_get_delete_with_encryption(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core import storage as storage_module

    monkeypatch.setattr(storage_module.settings, "S3_BUCKET", "gdd-docs-test")
    monkeypatch.setattr(storage_module.settings, "S3_SSE", "AES256")
    client = boto3.client("s3", region_name="us-east-1")
    client.create_bucket(Bucket="gdd-docs-test")
    s3 = S3Storage(client=client)

    data = b"%PDF-1.4 contenido confidencial"
    digest = hashlib.sha256(data).hexdigest()
    tenant = uuid4()
    key = build_key(tenant, uuid4(), uuid4(), ".pdf")
    assert key.startswith(f"{tenant}/") and key.endswith(".pdf")

    s3.put(
        key,
        io.BytesIO(data),
        size=len(data),
        mime_type="application/pdf",
        sha256=digest,
        tenant_id=tenant,
    )
    head = client.head_object(Bucket="gdd-docs-test", Key=key)
    assert head["ServerSideEncryption"] == "AES256"
    assert head["Metadata"]["sha256"] == digest
    tags = client.get_object_tagging(Bucket="gdd-docs-test", Key=key)["TagSet"]
    assert {"Key": "tenant", "Value": str(tenant)} in tags

    assert b"".join(s3.iter_chunks(key, chunk_size=8)) == data
    assert s3.read_bytes(key, 8) == data[:8]
    url = s3.presigned_url(key, "contrato firmado.pdf", "application/pdf")
    assert url and "Expires" in url and "Signature" in url

    s3.delete_prefix(key.rsplit("/", 2)[0])
    assert not s3.exists(key)


def test_s3_sends_checksum_and_kms_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Cada PutObject lleva SSE-KMS con la llave del tenant y el SHA-256 (S3 lo valida)."""
    import base64

    from app.core import storage as storage_module

    monkeypatch.setattr(storage_module.settings, "S3_BUCKET", "gdd-docs")
    monkeypatch.setattr(storage_module.settings, "S3_SSE", "aws:kms")
    monkeypatch.setattr(storage_module.settings, "S3_KMS_KEY_ID", "alias/gdd-documentos")
    calls: list[dict] = []

    class FakeClient:
        def put_object(self, **kwargs: object) -> None:
            calls.append(kwargs)

    data = b"%PDF-1.4 real"
    digest = hashlib.sha256(data).hexdigest()
    S3Storage(client=FakeClient()).put(
        "t/c/k/x.pdf",
        io.BytesIO(data),
        size=len(data),
        mime_type="application/pdf",
        sha256=digest,
        tenant_id=uuid4(),
    )
    sent = calls[0]
    assert sent["ServerSideEncryption"] == "aws:kms"
    assert sent["SSEKMSKeyId"] == "alias/gdd-documentos"
    assert sent["ChecksumSHA256"] == base64.b64encode(bytes.fromhex(digest)).decode()
    assert "ACL" not in sent  # nunca objetos públicos
