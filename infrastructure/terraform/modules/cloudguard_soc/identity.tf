variable "audit_enabled" { type = bool }
variable "audit_arn" { type = string }

resource "aws_iam_role" "soc" {
  name = "${var.name}-ec2"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

# Seulement les canaux Session Manager. Aucun accès au Parameter Store.
resource "aws_iam_role_policy" "channels" {
  name = "SessionChannels"
  role = aws_iam_role.soc.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "ssm:UpdateInstanceInformation",
        "ssmmessages:CreateControlChannel", "ssmmessages:OpenControlChannel",
        "ssmmessages:CreateDataChannel", "ssmmessages:OpenDataChannel"
      ]
      Resource = "*"
    }]
  })
}

resource "aws_iam_role_policy" "logs" {
  count = var.audit_enabled ? 1 : 0
  name  = "ReadCloudGuardTrail"
  role  = aws_iam_role.soc.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["s3:ListBucket", "s3:GetBucketLocation"], Resource = var.audit_arn },
      { Effect = "Allow", Action = "s3:GetObject", Resource = "${var.audit_arn}/AWSLogs/*" }
    ]
  })
}

resource "aws_iam_instance_profile" "soc" {
  name = "${var.name}-ec2"
  role = aws_iam_role.soc.name
}
