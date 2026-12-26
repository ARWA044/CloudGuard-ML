terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 6.0" }
  }
}
variable "account" { type = string }
variable "raw" { type = string }
variable "sources" { type = map(string) }
variable "suffix" { type = string }

locals {
  names = { for k in ["processed", "ml", "ground-truth"] : k => "cloudguard-dev-${k}-${var.suffix}" }
  # Aucune archive applicative n'est livrée avec l'infrastructure.
  ready     = alltrue([for n in local.functions : fileexists("${path.module}/code/${n}.zip")])
  base      = "cloudguard-dev-v2"
  functions = toset(["activity", "process"])
  roles     = setunion(local.functions, toset(["timer"]))
  prefix    = "AWSLogs/${var.account}/CloudTrail/eu-west-1/"
  boundary  = "arn:aws:iam::${var.account}:policy/CloudGuardV2Boundary"
  args = {
    account = var.account
    raw     = var.raw
    target  = var.sources["shared"]
    dest    = local.names["processed"]
  }
  rights = jsondecode(templatefile("${path.module}/rights.json.tftpl", local.args))
}

resource "aws_iam_role" "technical" {
  for_each             = local.roles
  name                 = "${local.base}-${each.key}"
  path                 = "/cloudguard/v2/"
  permissions_boundary = local.boundary
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [merge({
      Effect    = "Allow"
      Principal = { Service = each.key == "timer" ? "scheduler.amazonaws.com" : "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
      }, each.key == "timer" ? {
      Condition = {
        StringEquals = { "aws:SourceAccount" = var.account }
        ArnEquals    = { "aws:SourceArn" = "arn:aws:scheduler:eu-west-1:${var.account}:schedule-group/default" }
      }
    } : {})]
  })
}
resource "aws_iam_role_policy" "technical" {
  for_each = local.roles
  role     = aws_iam_role.technical[each.key].name
  name     = "CloudGuardV2"
  policy   = jsonencode({ Version = "2012-10-17", Statement = local.rights[each.key] })
}
resource "aws_cloudwatch_log_group" "fn" {
  for_each          = local.functions
  name              = "/aws/lambda/${local.base}-${each.key}"
  retention_in_days = 7
}
resource "aws_lambda_function" "fn" {
  for_each = local.ready ? local.functions : toset([])
  lifecycle { prevent_destroy = true }
  function_name    = "${local.base}-${each.key}"
  role             = each.key == "activity" ? aws_iam_role.runner[0].arn : aws_iam_role.technical[each.key].arn
  runtime          = "python3.12"
  handler          = "${each.key}.handler"
  timeout          = each.key == "activity" ? 15 : 60
  memory_size      = each.key == "activity" ? 128 : 512
  filename         = "${path.module}/code/${each.key}.zip"
  source_code_hash = filebase64sha256("${path.module}/code/${each.key}.zip")
  environment {
    variables = merge({ OWNER = var.account }, each.key == "activity" ? tomap({
      ACTORS = jsonencode(local.actors)
      ROLES  = jsonencode(local.actor_arns)
      TRUTH  = local.names["ground-truth"]
    }) : tomap({ RAW = var.raw, DEST = local.names["processed"], ALLOWED = join(",", sort(values(var.sources))) }))
  }
  depends_on = [aws_iam_role_policy_attachment.sim, aws_iam_role_policy.technical, aws_cloudwatch_log_group.fn, aws_s3_bucket_policy.tls, aws_s3_bucket_versioning.lake, aws_s3_bucket_server_side_encryption_configuration.lake]
}

resource "aws_lambda_permission" "delivery" {
  count          = local.ready ? 1 : 0
  statement_id   = "CloudGuardDelivery"
  action         = "lambda:InvokeFunction"
  function_name  = aws_lambda_function.fn["process"].function_name
  principal      = "s3.amazonaws.com"
  source_account = var.account
  source_arn     = "arn:aws:s3:::${var.raw}"
}

resource "aws_s3_bucket_notification" "delivery" {
  count = local.ready ? 1 : 0
  lifecycle { prevent_destroy = true }
  bucket = var.raw
  lambda_function {
    id                  = "CloudGuardTrail"
    lambda_function_arn = aws_lambda_function.fn["process"].arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = local.prefix
    filter_suffix       = ".json.gz"
  }
  depends_on = [aws_lambda_permission.delivery]
}

resource "aws_scheduler_schedule" "sample" {
  count               = local.ready ? 1 : 0
  name                = "${local.base}-sample"
  group_name          = "default"
  schedule_expression = "rate(15 minutes)"

  state = "DISABLED"
  flexible_time_window { mode = "OFF" }
  target {
    arn      = aws_lambda_function.fn["activity"].arn
    role_arn = aws_iam_role.technical["timer"].arn
    input    = "{}"
    retry_policy {
      maximum_retry_attempts       = 0
      maximum_event_age_in_seconds = 60
    }
  }

  depends_on = [aws_s3_bucket_notification.delivery, aws_glue_catalog_database.lab, aws_athena_workgroup.lab]
}
