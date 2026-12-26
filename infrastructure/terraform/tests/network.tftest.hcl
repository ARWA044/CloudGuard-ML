# Pas de session AWS requise. Les deux scénarios utilisent un plan simulé.
mock_provider "aws" {}

run "network_defaults" {
  command = plan

  assert {
    condition = (
      aws_vpc.cloudguard.cidr_block == "10.42.0.0/16" &&
      aws_subnet.pilot.cidr_block == "10.42.10.0/24" &&
      aws_subnet.pilot.availability_zone == "eu-west-1a"
    )
    error_message = "Vérifier les CIDR et la zone du pilote."
  }

  assert {
    condition = (
      aws_vpc.cloudguard.enable_dns_hostnames &&
      aws_vpc.cloudguard.enable_dns_support &&
      !aws_subnet.pilot.map_public_ip_on_launch
    )
    error_message = "Le DNS doit rester activé et l'IPv4 publique automatique désactivée."
  }

  assert {
    condition = (
      aws_vpc_security_group_egress_rule.https.ip_protocol == "tcp" &&
      aws_vpc_security_group_egress_rule.https.from_port == 443 &&
      aws_vpc_security_group_egress_rule.https.to_port == 443
    )
    error_message = "La règle HTTPS doit cibler uniquement le port TCP 443."
  }
}

run "reject_another_region" {
  command = plan

  variables {
    availability_zone = "eu-west-3a"
  }

  expect_failures = [var.availability_zone]
}
