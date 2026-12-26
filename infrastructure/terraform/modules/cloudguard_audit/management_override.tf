# Option explicite. Remplace uniquement ces attributs et le sélecteur du trail existant.
resource "aws_cloudtrail" "objects" {
  is_multi_region_trail         = true
  include_global_service_events = true
  event_selector {
    include_management_events = true
    read_write_type           = "All"
    data_resource {
      type   = "AWS::S3::Object"
      values = [for k in sort(tolist(local.business)) : "${aws_s3_bucket.lab[k].arn}/"]
    }
  }
}
