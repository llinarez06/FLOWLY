data "aws_caller_identity" "current" {}

data "aws_iam_role" "backend" {
  name = var.backend_task_role_name
}

# Llave dedicada (CMK) para los documentos: rotación anual automática y uso
# restringido al backend a través de S3.
resource "aws_kms_key" "documentos" {
  description             = "${var.project}-${var.environment} cifrado de documentos (S3)"
  enable_key_rotation     = true
  deletion_window_in_days = 30
  policy                  = data.aws_iam_policy_document.kms.json
}

resource "aws_kms_alias" "documentos" {
  name          = "alias/${var.project}-${var.environment}-documentos"
  target_key_id = aws_kms_key.documentos.key_id
}

data "aws_iam_policy_document" "kms" {
  statement {
    sid       = "AdministracionCuenta"
    actions   = ["kms:*"]
    resources = ["*"]
    principals {
      type        = "AWS"
      identifiers = ["arn:aws:iam::${data.aws_caller_identity.current.account_id}:root"]
    }
  }

  statement {
    sid       = "UsoSoloDesdeS3PorElBackend"
    actions   = ["kms:Encrypt", "kms:Decrypt", "kms:GenerateDataKey*", "kms:DescribeKey"]
    resources = ["*"]
    principals {
      type        = "AWS"
      identifiers = [data.aws_iam_role.backend.arn]
    }
    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["s3.${var.region}.amazonaws.com"]
    }
  }
}
