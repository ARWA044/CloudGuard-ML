resource "aws_s3_bucket" "lake" {
  for_each      = local.names
  bucket        = each.value
  force_destroy = false
  lifecycle { prevent_destroy = true }
  tags = { Name = "cloudguard-dev-${each.key}", Purpose = each.key }
}
resource "aws_s3_bucket_public_access_block" "private" {
  for_each                = aws_s3_bucket.lake
  bucket                  = each.value.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
resource "aws_s3_bucket_versioning" "lake" {
  for_each = aws_s3_bucket.lake
  bucket   = each.value.id
  versioning_configuration { status = "Enabled" }
}
resource "aws_s3_bucket_server_side_encryption_configuration" "lake" {
  for_each = aws_s3_bucket.lake
  bucket   = each.value.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}
resource "aws_s3_bucket_policy" "tls" {
  for_each   = aws_s3_bucket.lake
  bucket     = each.value.id
  depends_on = [aws_s3_bucket_public_access_block.private]
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Deny", Principal = "*", Action = "s3:*"
      Resource  = [each.value.arn, "${each.value.arn}/*"]
      Condition = { Bool = { "aws:SecureTransport" = "false", "aws:PrincipalIsAWSService" = "false" } }
    }]
  })
}
resource "aws_s3_bucket_lifecycle_configuration" "lake" {
  for_each   = aws_s3_bucket.lake
  bucket     = each.value.id
  depends_on = [aws_s3_bucket_versioning.lake]
  rule {
    id     = "AbortIncompleteUploads"
    status = "Enabled"
    filter {}
    abort_incomplete_multipart_upload { days_after_initiation = 7 }
  }
}
output "handoff" {
  value = {
    buckets    = merge(local.names, { raw = var.raw })
    log_groups = { for k, v in aws_cloudwatch_log_group.fn : k => v.name }
    workgroup  = aws_athena_workgroup.lab.name
    database   = aws_glue_catalog_database.lab.name
    roles      = { for k, v in aws_iam_role.technical : k => v.arn }
    functions  = sort(keys(aws_lambda_function.fn))
  }
}
