module "v2" {
  source  = "./v2"
  account = local.account
  raw     = aws_s3_bucket.lab["raw-logs"].bucket
  sources = { for k in local.business : k => aws_s3_bucket.lab[k].bucket }
  suffix  = local.suffix
}

output "v2" { value = module.v2.handoff }
