mock_provider "aws" {
  mock_data "aws_ami" {
    defaults = { id = "ami-0123456789abcdef0" }
  }
}
variables {
  name          = "cloudguard-dev-soc"
  vpc_id        = "vpc-0123456789abcdef0"
  cidr          = "10.42.20.0/24"
  zone          = "eu-west-1a"
  instance_type = "m7i-flex.xlarge"
  hours         = 8
  audit_enabled = false
  audit_arn     = null
}
run "isolated_host" {
  command = plan
  assert {
    condition = (
      !aws_instance.soc.associate_public_ip_address &&
      !aws_subnet.soc.map_public_ip_on_launch &&
      aws_instance.soc.metadata_options[0].http_tokens == "required" &&
      aws_instance.soc.root_block_device[0].encrypted &&
      aws_instance.soc.root_block_device[0].volume_size == 80 &&
      aws_instance.soc.instance_initiated_shutdown_behavior == "stop"
    )
    error_message = "Le SOC doit rester privé, avec un disque chiffré et IMDSv2."
  }
  assert {
    condition = (
      length(aws_vpc_endpoint.ssm) == 2 &&
      aws_vpc_endpoint.s3.vpc_endpoint_type == "Gateway" &&
      aws_vpc_security_group_ingress_rule.from_soc.from_port == 443 &&
      aws_vpc_security_group_egress_rule.to_services.to_port == 443 &&
      length(aws_iam_role_policy.logs) == 0
    )
    error_message = "Contrôler les accès HTTPS et l'absence de droits S3 sans audit."
  }
}
