# Each lab role can read/write only synthetic M2 objects in its own bucket.
locals {
  actors     = { for k in ["shared", "finance", "hr", "confidential", "backups"] : k => var.sources[k] }
  actor_arns = { for k, v in local.actors : k => "arn:aws:iam::${var.account}:role/cloudguard/m2/${local.base}-m2-${k}" }
  sim_rules = merge({ for k, bucket in local.actors : k => jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["s3:GetObject", "s3:PutObject"]
      Resource = "arn:aws:s3:::${bucket}/lab/cloudguard/m2/*"
    }]
    }) }, { runner = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = "sts:AssumeRole", Resource = values(local.actor_arns) },
      { Effect = "Allow", Action = "s3:PutObject", Resource = "arn:aws:s3:::${local.names["ground-truth"]}/labels/m2/*" },
      { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "arn:aws:logs:eu-west-1:${var.account}:log-group:/aws/lambda/${local.base}-activity:log-stream:*" }
    ]
  }) })
}

resource "aws_iam_policy" "sim" {
  for_each = local.ready ? local.sim_rules : {}
  name     = "${local.base}-m2-${each.key}"
  path     = "/cloudguard/m2/"
  policy   = each.value
}

resource "aws_iam_role" "runner" {
  count                = local.ready ? 1 : 0
  name                 = "${local.base}-m2-runner"
  path                 = "/cloudguard/m2/"
  permissions_boundary = "arn:aws:iam::${var.account}:policy/cloudguard/m2/${local.base}-m2-runner"
  depends_on           = [aws_iam_policy.sim]
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "lambda.amazonaws.com" } }]
  })
}

resource "aws_iam_role" "actor" {
  for_each             = local.ready ? local.actors : {}
  name                 = "${local.base}-m2-${each.key}"
  path                 = "/cloudguard/m2/"
  permissions_boundary = "arn:aws:iam::${var.account}:policy/cloudguard/m2/${local.base}-m2-${each.key}"
  depends_on           = [aws_iam_policy.sim]
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { AWS = aws_iam_role.runner[0].arn } }]
  })
}

resource "aws_iam_role_policy_attachment" "sim" {
  for_each   = local.ready ? local.sim_rules : {}
  role       = each.key == "runner" ? aws_iam_role.runner[0].name : aws_iam_role.actor[each.key].name
  policy_arn = aws_iam_policy.sim[each.key].arn
}
