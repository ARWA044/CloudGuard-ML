variable "instance_type" { type = string }
variable "hours" { type = number }

# Image officielle Canonical en Irlande. La première AMI reste épinglée dans l'état.
data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"]
  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }
  filter {
    name   = "architecture"
    values = ["x86_64"]
  }
  filter {
    name   = "state"
    values = ["available"]
  }
  filter {
    name   = "root-device-type"
    values = ["ebs"]
  }
  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

resource "aws_instance" "soc" {
  ami                                  = data.aws_ami.ubuntu.id
  instance_type                        = var.instance_type
  subnet_id                            = aws_subnet.soc.id
  associate_public_ip_address          = false
  vpc_security_group_ids               = [aws_security_group.host.id]
  iam_instance_profile                 = aws_iam_instance_profile.soc.name
  instance_initiated_shutdown_behavior = "stop"
  user_data                            = templatefile("${path.module}/boot.sh.tftpl", { hours = var.hours })
  # cloud-init ne rejoue pas un script utilisateur au redémarrage.
  user_data_replace_on_change = true

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
    instance_metadata_tags      = "disabled"
  }
  root_block_device {
    volume_type           = "gp3"
    volume_size           = 80
    encrypted             = true
    delete_on_termination = true
  }
  volume_tags = { Name = "${var.name}-os", Project = "CloudGuard-ML", Environment = "dev", ManagedBy = "Terraform" }
  tags        = { Name = var.name, Purpose = "SOC" }

  lifecycle {
    prevent_destroy = true
    ignore_changes  = [ami]
  }
  depends_on = [
    aws_iam_role_policy.channels, aws_iam_role_policy.logs,
    aws_route_table_association.soc, aws_vpc_endpoint.ssm,
    aws_vpc_security_group_ingress_rule.from_soc,
    aws_vpc_security_group_egress_rule.to_services,
    aws_vpc_security_group_egress_rule.to_s3
  ]
}

output "instance_id" { value = aws_instance.soc.id }
