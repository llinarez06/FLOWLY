# ---------------------------------------------------------------------------
# Endpoint VPC (gateway): el tráfico a S3 no sale a Internet
# ---------------------------------------------------------------------------
resource "aws_vpc_endpoint" "s3" {
  vpc_id            = var.vpc_id
  service_name      = "com.amazonaws.${var.region}.s3"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = var.private_route_table_ids
  policy            = data.aws_iam_policy_document.endpoint.json

  tags = {
    Name = "${var.project}-${var.environment}-s3"
  }
}

data "aws_iam_policy_document" "endpoint" {
  statement {
    sid     = "SoloBucketDeDocumentos"
    actions = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:PutObjectTagging", "s3:ListBucket"]
    resources = [
      aws_s3_bucket.documentos.arn,
      "${aws_s3_bucket.documentos.arn}/*",
    ]
    principals {
      type        = "AWS"
      identifiers = ["*"]
    }
  }

  # ECR descarga las capas de las imágenes desde S3: sin esto las tareas no arrancan.
  statement {
    sid       = "CapasDeImagenesECR"
    actions   = ["s3:GetObject"]
    resources = ["arn:aws:s3:::prod-${var.region}-starport-layer-bucket/*"]
    principals {
      type        = "AWS"
      identifiers = ["*"]
    }
  }
}

# ---------------------------------------------------------------------------
# Permisos mínimos del backend (rol de tarea; sin llaves estáticas)
# ---------------------------------------------------------------------------
data "aws_iam_policy_document" "backend" {
  statement {
    sid       = "ObjetosDeDocumentos"
    actions   = ["s3:PutObject", "s3:GetObject", "s3:DeleteObject", "s3:PutObjectTagging"]
    resources = ["${aws_s3_bucket.documentos.arn}/*"]
  }

  statement {
    sid       = "ListarParaBorradoPorExpediente"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.documentos.arn]
  }

  statement {
    sid       = "LlaveDeDocumentos"
    actions   = ["kms:Encrypt", "kms:Decrypt", "kms:GenerateDataKey"]
    resources = [aws_kms_key.documentos.arn]
  }
}

resource "aws_iam_role_policy" "backend_documentos" {
  name   = "${var.project}-${var.environment}-documentos"
  role   = data.aws_iam_role.backend.id
  policy = data.aws_iam_policy_document.backend.json
}
