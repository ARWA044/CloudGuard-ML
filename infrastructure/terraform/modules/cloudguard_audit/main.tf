terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 6.0" }
  }
}
variable "name" { type = string }
data "aws_caller_identity" "current" {}

locals {
  account   = data.aws_caller_identity.current.account_id
  suffix    = substr(sha256("${local.account}-${var.name}-eu-west-1"), 0, 16)
  business  = toset(["finance", "hr", "confidential", "shared", "backups"])
  names     = setunion(local.business, toset(["raw-logs"]))
  trail     = "${var.name}-objects"
  trail_arn = "arn:aws:cloudtrail:eu-west-1:${local.account}:trail/${local.trail}"
}

resource "aws_s3_bucket" "lab" {
  for_each      = local.names
  bucket        = "${var.name}-${each.key}-${local.suffix}"
  force_destroy = false
  lifecycle { prevent_destroy = true }
  tags = { Name = "${var.name}-${each.key}", Purpose = each.key }
}

resource "aws_s3_bucket_public_access_block" "private" {
  for_each                = aws_s3_bucket.lab
  bucket                  = each.value.id
  block_public_acls       = true
  ignore_public_acls      = true
  block_public_policy     = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "lab" {
  for_each = aws_s3_bucket.lab
  bucket   = each.value.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "lab" {
  for_each = aws_s3_bucket.lab
  bucket   = each.value.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_policy" "lab" {
  for_each   = aws_s3_bucket.lab
  bucket     = each.value.id
  depends_on = [aws_s3_bucket_public_access_block.private]
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat([{
      Sid       = "DenyPlainHTTP"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource  = [each.value.arn, "${each.value.arn}/*"]
      Condition = { Bool = { "aws:SecureTransport" = "false", "aws:PrincipalIsAWSService" = "false" } }
      }], each.key == "raw-logs" ? [
      {
        Sid       = "CloudTrailAclCheck"
        Effect    = "Allow"
        Principal = { Service = "cloudtrail.amazonaws.com" }
        Action    = "s3:GetBucketAcl"
        Resource  = each.value.arn
        Condition = { StringEquals = { "aws:SourceArn" = local.trail_arn } }
      },
      {
        Sid       = "CloudTrailWrite"
        Effect    = "Allow"
        Principal = { Service = "cloudtrail.amazonaws.com" }
        Action    = "s3:PutObject"
        Resource  = "${each.value.arn}/AWSLogs/${local.account}/*"
        Condition = { StringEquals = {
          "aws:SourceArn" = local.trail_arn
          "s3:x-amz-acl"  = "bucket-owner-full-control"
        } }
      }
    ] : [])
  })
}

# Périmètre régional. Les buckets des logs et du tfstate ne sont jamais des sources.
resource "aws_cloudtrail" "objects" {
  name                          = local.trail
  s3_bucket_name                = aws_s3_bucket.lab["raw-logs"].id
  is_multi_region_trail         = false
  include_global_service_events = false
  enable_log_file_validation    = true
  enable_logging                = true
  event_selector {
    include_management_events = false
    read_write_type           = "All"
    data_resource {
      type   = "AWS::S3::Object"
      values = [for k in sort(tolist(local.business)) : "${aws_s3_bucket.lab[k].arn}/"]
    }
  }
  depends_on = [
    aws_s3_bucket_policy.lab,
    aws_s3_bucket_versioning.lab,
    aws_s3_bucket_server_side_encryption_configuration.lab
  ]
}
output "log_bucket_arn" { value = aws_s3_bucket.lab["raw-logs"].arn }
output "buckets" { value = { for k, b in aws_s3_bucket.lab : k => b.bucket } }
