resource "aws_glue_catalog_database" "lab" {
  name = "cloudguard_dev_v2"
}
resource "aws_athena_workgroup" "lab" {
  name          = local.base
  force_destroy = false
  configuration {
    enforce_workgroup_configuration    = true
    publish_cloudwatch_metrics_enabled = false
    bytes_scanned_cutoff_per_query     = 10485760
    result_configuration {
      output_location = "s3://${aws_s3_bucket.lake["processed"].bucket}/results/"
      encryption_configuration { encryption_option = "SSE_S3" }
    }
  }
  depends_on = [aws_s3_bucket_policy.tls]
}
