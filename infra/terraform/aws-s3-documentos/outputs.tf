output "bucket_name" {
  description = "Valor para S3_BUCKET."
  value       = aws_s3_bucket.documentos.bucket
}

output "kms_key_arn" {
  description = "Valor para S3_KMS_KEY_ID (con S3_SSE=aws:kms)."
  value       = aws_kms_key.documentos.arn
}

output "vpc_endpoint_id" {
  value = aws_vpc_endpoint.s3.id
}

output "logs_bucket_name" {
  value = aws_s3_bucket.logs.bucket
}
