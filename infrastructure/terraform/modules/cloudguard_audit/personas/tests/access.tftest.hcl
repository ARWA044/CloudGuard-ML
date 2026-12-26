# Compte fictif. Tests sur les documents IAM réellement produits par Terraform.
variables {
  account_id = "111122223333"
  buckets = {
    finance      = "cloudguard-dev-finance-3df37d1004d12aa0"
    hr           = "cloudguard-dev-hr-3df37d1004d12aa0"
    shared       = "cloudguard-dev-shared-3df37d1004d12aa0"
    confidential = "cloudguard-dev-confidential-3df37d1004d12aa0"
    backups      = "cloudguard-dev-backups-3df37d1004d12aa0"
  }
}

run "six_lambda_identities" {
  command = plan
  assert {
    condition = (
      toset(keys(output.roles)) == toset(["FinanceRole", "HRRole", "DeveloperRole", "BackupRole", "AuditorRole", "AnalyticsRole"]) &&
      length(distinct([for r in output.roles : r.function_name])) == 6 &&
      alltrue([for key, r in output.roles : r.name == "cloudguard-dev-${key}"]) &&
      output.lambda_trust_json == jsonencode({
        Version = "2012-10-17"
        Statement = [{
          Effect = "Allow", Principal = { Service = "lambda.amazonaws.com" }, Action = "sts:AssumeRole"
        }]
      })
    )
    error_message = "Vérifier les six identités et leur confiance exclusive envers Lambda."
  }
}

run "restricted_actions_and_origins" {
  command = plan
  assert {
    condition = alltrue(flatten([for r in output.roles : [
      for s in jsondecode(r.policy_json).Statement : (
        s.Effect == "Allow" && s.Resource != "*" &&
        !strcontains(s.Resource, "raw-logs") && !strcontains(s.Resource, "tfstate") &&
        length(s.Action) > 0 &&
        length(setsubtract(toset(s.Action), toset(["s3:ListBucket", "s3:GetObject", "s3:PutObject", "logs:CreateLogStream", "logs:PutLogEvents"]))) == 0 &&
        s.Condition.ArnEquals["lambda:SourceFunctionArn"] == "arn:aws:lambda:eu-west-1:111122223333:function:${r.function_name}"
      )
    ]]))
    error_message = "Source Lambda, région, ressources ou actions IAM trop larges."
  }
  assert {
    condition = alltrue(flatten([for r in output.roles : [
      for s in jsondecode(r.policy_json).Statement : (
        s.Condition.Bool["aws:SecureTransport"] == "true" &&
        s.Condition.StringEquals["s3:ResourceAccount"] == var.account_id &&
        (contains(s.Action, "s3:ListBucket") ?
          startswith(s.Condition.StringLike["s3:prefix"], "lab/") :
        strcontains(s.Resource, "/lab/"))
      ) if startswith(s.Resource, "arn:aws:s3:::")
    ]]))
    error_message = "Accès sans TLS ou hors des préfixes d'exercice."
  }
}

run "exact_business_access" {
  command = plan
  # Matrice de référence indépendante du code de génération.
  assert {
    condition = alltrue([
      for role, expected in {
        FinanceRole = {
          "finance/lab/"              = "rw"
          "confidential/lab/finance/" = "rw"
          "shared/lab/common/"        = "r"
        }
        HRRole = {
          "hr/lab/"              = "rw"
          "confidential/lab/hr/" = "rw"
          "shared/lab/common/"   = "r"
        }
        DeveloperRole = { "shared/lab/" = "rw" }
        BackupRole = {
          "finance/lab/"      = "r"
          "hr/lab/"           = "r"
          "confidential/lab/" = "r"
          "shared/lab/"       = "r"
          "backups/lab/"      = "w"
        }
        AuditorRole = { "confidential/lab/" = "r" }
        AnalyticsRole = {
          "shared/lab/exports/"  = "r"
          "finance/lab/exports/" = "r"
          "hr/lab/exports/"      = "r"
        }
        } : (
        toset(flatten([for s in jsondecode(output.roles[role].policy_json).Statement : [
          for a in s.Action : "${a}|${s.Resource}|${try(s.Condition.StringLike["s3:prefix"], "")}"
          ]])) == toset(concat(
          flatten([for path, mode in expected : concat(
            strcontains(mode, "r") ? [
              "s3:ListBucket|arn:aws:s3:::${var.buckets[split("/", path)[0]]}|${trimprefix(path, "${split("/", path)[0]}/")}*",
              "s3:GetObject|arn:aws:s3:::${var.buckets[split("/", path)[0]]}/${trimprefix(path, "${split("/", path)[0]}/")}*|"
            ] : [],
            strcontains(mode, "w") ? [
              "s3:PutObject|arn:aws:s3:::${var.buckets[split("/", path)[0]]}/${trimprefix(path, "${split("/", path)[0]}/")}*|"
            ] : []
          )]),
          [for a in ["logs:CreateLogStream", "logs:PutLogEvents"] :
            "${a}|arn:aws:logs:eu-west-1:111122223333:log-group:/aws/lambda/${output.roles[role].function_name}:log-stream:*|"
          ]
        ))
      )
    ])
    error_message = "Accès inattendu, manquant ou attribué au mauvais préfixe."
  }
}

run "no_read_on_backups" {
  command = plan
  assert {
    condition = alltrue(flatten([for r in output.roles : [
      for s in jsondecode(r.policy_json).Statement :
      toset(s.Action) == toset(["s3:PutObject"]) if strcontains(s.Resource, "cloudguard-dev-backups-")
    ]]))
    error_message = "La destination des sauvegardes est en écriture uniquement."
  }
}

run "read_only_analysts_and_auditors" {
  command = plan
  assert {
    condition = alltrue(flatten([for key in ["AuditorRole", "AnalyticsRole"] : [
      for s in jsondecode(output.roles[key].policy_json).Statement :
      !contains(s.Action, "s3:PutObject")
    ]]))
    error_message = "Les fonctions d'analyse et d'audit ne doivent pas écrire dans S3."
  }
}

run "reject_log_bucket_substitution" {
  command = plan
  variables {
    buckets = {
      finance      = "cloudguard-dev-raw-logs-3df37d1004d12aa0"
      hr           = "cloudguard-dev-hr-3df37d1004d12aa0"
      shared       = "cloudguard-dev-shared-3df37d1004d12aa0"
      confidential = "cloudguard-dev-confidential-3df37d1004d12aa0"
      backups      = "cloudguard-dev-backups-3df37d1004d12aa0"
    }
  }
  expect_failures = [var.buckets]
}

run "reject_foreign_buckets" {
  command = plan
  variables { account_id = "444455556666" }
  expect_failures = [var.buckets]
}
