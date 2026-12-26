# Ces plans sont simulés. Aucune API AWS ni aucun apply.
mock_provider "aws" {
  mock_data "aws_ami" {
    defaults = { id = "ami-0123456789abcdef0" }
  }
  mock_data "aws_caller_identity" {
    defaults = { account_id = "111122223333" }
  }
}

run "off_by_default" {
  command = plan
  variables {
    soc_enabled       = false
    soc_audit_enabled = false
  }
  assert {
    condition     = length(module.cg_soc) == 0 && length(module.cg_audit) == 0
    error_message = "Les deux modules doivent rester facultatifs."
  }
}

run "only_audit" {
  command = plan
  variables {
    soc_audit_enabled = true
    soc_enabled       = false
  }
  assert {
    condition     = length(module.cg_soc) == 0 && length(keys(output.soc_buckets)) == 6 && contains(keys(output.soc_buckets), "raw-logs")
    error_message = "Cinq buckets métier et un bucket de journaux, sans serveur."
  }
}

run "one_soc" {
  command = plan
  variables {
    soc_enabled       = true
    soc_audit_enabled = true
  }
  assert {
    condition     = length(module.cg_soc) == 1 && length(module.cg_audit) == 1
    error_message = "Un seul SOC doit être prévu."
  }
}

run "invalid_hours" {
  command = plan
  variables { soc_hours = 24 }
  expect_failures = [var.soc_hours]
}
run "invalid_type" {
  command = plan
  variables { soc_instance_type = "m7i-flex.16xlarge" }
  expect_failures = [var.soc_instance_type]
}
