# Module de calcul pur. Les tests de ce dossier ne nécessitent ni AWS ni fournisseur.
terraform {
  required_version = ">= 1.10.0, < 2.0.0"
}

variable "account_id" {
  type        = string
  description = "Compte de déploiement obtenu par STS dans le module d'audit."
  nullable    = false
  validation {
    condition     = can(regex("^[0-9]{12}$", var.account_id))
    error_message = "Le compte doit contenir douze chiffres."
  }
}

variable "buckets" {
  type        = map(string)
  description = "Le nom exact des cinq buckets de simulation déjà gérés par le module d'audit."
  nullable    = false
  validation {
    condition = (
      toset(keys(var.buckets)) == toset(["finance", "hr", "shared", "confidential", "backups"]) &&
      alltrue([for k, name in var.buckets :
        name == "cloudguard-dev-${k}-${substr(sha256("${var.account_id}-cloudguard-dev-eu-west-1"), 0, 16)}"
      ])
    )
    error_message = "Utiliser uniquement les cinq buckets métier CloudGuard du compte en Irlande."
  }
}

locals {
  region = "eu-west-1"
  # Un seul préfixe par bucket et par rôle. Tout préfixe se termine par /.
  # r = lire et lister, w = déposer, rw = les deux.
  profiles = {
    FinanceRole = {
      slug = "finance"
      access = {
        finance      = { prefix = "lab/", mode = "rw" }
        confidential = { prefix = "lab/finance/", mode = "rw" }
        shared       = { prefix = "lab/common/", mode = "r" }
      }
    }
    HRRole = {
      slug = "hr"
      access = {
        hr           = { prefix = "lab/", mode = "rw" }
        confidential = { prefix = "lab/hr/", mode = "rw" }
        shared       = { prefix = "lab/common/", mode = "r" }
      }
    }
    DeveloperRole = {
      slug = "developer"
      access = {
        shared = { prefix = "lab/", mode = "rw" }
      }
    }
    BackupRole = {
      slug = "backup"
      access = {
        shared       = { prefix = "lab/", mode = "r" }
        finance      = { prefix = "lab/", mode = "r" }
        hr           = { prefix = "lab/", mode = "r" }
        confidential = { prefix = "lab/", mode = "r" }
        backups      = { prefix = "lab/", mode = "w" }
      }
    }
    AuditorRole = {
      slug = "auditor"
      access = {
        confidential = { prefix = "lab/", mode = "r" }
      }
    }
    AnalyticsRole = {
      slug = "analytics"
      access = {
        finance = { prefix = "lab/exports/", mode = "r" }
        hr      = { prefix = "lab/exports/", mode = "r" }
        shared  = { prefix = "lab/exports/", mode = "r" }
      }
    }
  }
  functions = { for key, p in local.profiles : key => "cloudguard-dev-${p.slug}" }

  lambda_trust = {
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  }

  # Condition d'identité sur les appels de la fonction, ARN sans alias ni version.
  # Ne pas placer cette condition sur la politique de confiance du rôle.
  source_condition = {
    for key, fn in local.functions : key => {
      ArnEquals = { "lambda:SourceFunctionArn" = "arn:aws:lambda:${local.region}:${var.account_id}:function:${fn}" }
    }
  }
  object_condition = {
    for key, source in local.source_condition : key => merge(source, {
      Bool         = { "aws:SecureTransport" = "true" }
      StringEquals = { "s3:ResourceAccount" = var.account_id }
    })
  }
  # Les permissions sur la liste d'un bucket et celles sur ses objets ont des ARN distincts.
  documents = {
    for key, p in local.profiles : key => {
      Version = "2012-10-17"
      Statement = concat(
        [for b, access in p.access : {
          Effect   = "Allow"
          Action   = ["s3:ListBucket"]
          Resource = "arn:aws:s3:::${var.buckets[b]}"
          Condition = merge(local.object_condition[key], {
            StringLike = { "s3:prefix" = "${access.prefix}*" }
          })
        } if contains(["r", "rw"], access.mode)],
        [for b, access in p.access : {
          Effect = "Allow"
          Action = concat(
            contains(["r", "rw"], access.mode) ? ["s3:GetObject"] : [],
            contains(["w", "rw"], access.mode) ? ["s3:PutObject"] : []
          )
          Resource  = "arn:aws:s3:::${var.buckets[b]}/${access.prefix}*"
          Condition = local.object_condition[key]
        }],
        [{
          Effect    = "Allow"
          Action    = ["logs:CreateLogStream", "logs:PutLogEvents"]
          Resource  = "arn:aws:logs:${local.region}:${var.account_id}:log-group:/aws/lambda/${local.functions[key]}:log-stream:*"
          Condition = local.source_condition[key]
        }]
      )
    }
  }
}

output "lambda_trust_json" {
  value = jsonencode(local.lambda_trust)
}
output "roles" {
  value = {
    for key, p in local.profiles : key => {
      name          = "cloudguard-dev-${key}"
      function_name = local.functions[key]
      policy_json   = jsonencode(local.documents[key])
    }
  }
}
