#!/bin/sh
# Inicializa MinIO para el Gestor Documental:
#  - bucket privado (sin acceso anónimo) con versionado
#  - usuario de servicio del backend con permisos mínimos sobre ESE bucket
#  - cifrado en reposo por defecto (SSE-KMS) cuando MINIO_ENCRYPT=true
set -eu

mc alias set gdd http://minio:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"

mc mb --ignore-existing "gdd/$S3_BUCKET"
mc anonymous set none "gdd/$S3_BUCKET"
mc version enable "gdd/$S3_BUCKET"

if [ "${MINIO_ENCRYPT:-false}" = "true" ]; then
  mc encrypt set sse-kms gdd-key "gdd/$S3_BUCKET"
fi

cat > /tmp/gdd-backend-policy.json <<POLICY
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["s3:PutObject", "s3:GetObject", "s3:DeleteObject", "s3:PutObjectTagging"],
      "Resource": ["arn:aws:s3:::${S3_BUCKET}/*"]
    },
    {
      "Effect": "Allow",
      "Action": ["s3:ListBucket"],
      "Resource": ["arn:aws:s3:::${S3_BUCKET}"]
    }
  ]
}
POLICY

mc admin policy create gdd gdd-backend /tmp/gdd-backend-policy.json 2>/dev/null \
  || mc admin policy create gdd gdd-backend /tmp/gdd-backend-policy.json || true
mc admin user add gdd "$S3_ACCESS_KEY_ID" "$S3_SECRET_ACCESS_KEY"
mc admin policy attach gdd gdd-backend --user "$S3_ACCESS_KEY_ID" || true

echo "MinIO listo: bucket $S3_BUCKET privado, versionado y usuario $S3_ACCESS_KEY_ID con permisos mínimos."
