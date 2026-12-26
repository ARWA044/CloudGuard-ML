mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = { account_id = "111122223333" }
  }
}
run "infra_only" {
  command = plan
  variables {
    soc_audit_enabled = true
    soc_enabled       = false
  }
  assert {
    condition     = length(module.cg_soc) == 0 && length(output.infrastructure_v2.functions) == 0
    error_message = "Aucune fonction ou EC2 dans la base."
  }
  assert {
    condition     = length(output.infrastructure_v2.log_groups) == 2 && length(output.infrastructure_v2.roles) == 3
    error_message = "Deux groupes CloudWatch et trois rôles techniques attendus."
  }
  assert {
    condition     = toset(keys(output.infrastructure_v2.buckets)) == toset(["processed", "raw", "ml", "ground-truth"]) && length(output.soc_buckets) == 6
    error_message = "La séparation des buckets doit être conservée."
  }
}
