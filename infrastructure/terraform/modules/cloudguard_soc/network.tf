terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 6.0" }
  }
}
variable "name" { type = string }
variable "vpc_id" { type = string }
variable "zone" { type = string }
variable "cidr" { type = string }

resource "aws_subnet" "soc" {
  vpc_id                  = var.vpc_id
  cidr_block              = var.cidr
  availability_zone       = var.zone
  map_public_ip_on_launch = false
  tags                    = { Name = "${var.name}-private" }
}

# Aucun itinéraire par défaut, aucune passerelle NAT.
resource "aws_route_table" "soc" {
  vpc_id = var.vpc_id
  tags   = { Name = "${var.name}-private" }
}

resource "aws_route_table_association" "soc" {
  subnet_id      = aws_subnet.soc.id
  route_table_id = aws_route_table.soc.id
}

resource "aws_security_group" "host" {
  name_prefix = "${var.name}-host-"
  vpc_id      = var.vpc_id
  description = "No inbound connections to SOC"
  tags        = { Name = "${var.name}-host" }
}

resource "aws_security_group" "endpoints" {
  name_prefix = "${var.name}-vpce-"
  vpc_id      = var.vpc_id
  description = "Accept private TLS only from SOC"
  tags        = { Name = "${var.name}-endpoints" }
}

resource "aws_vpc_security_group_egress_rule" "to_services" {
  security_group_id            = aws_security_group.host.id
  referenced_security_group_id = aws_security_group.endpoints.id
  ip_protocol                  = "tcp"
  from_port                    = 443
  to_port                      = 443
  description                  = "SSM endpoints only"
  tags                         = { Name = "${var.name}-ssm-out" }
}

resource "aws_vpc_security_group_ingress_rule" "from_soc" {
  security_group_id            = aws_security_group.endpoints.id
  referenced_security_group_id = aws_security_group.host.id
  ip_protocol                  = "tcp"
  from_port                    = 443
  to_port                      = 443
  description                  = "TLS from SOC only"
  tags                         = { Name = "${var.name}-ssm-in" }
}

# SSM Agent récent (>= 3.3.40.0). Un seul point par service dans cette AZ.
resource "aws_vpc_endpoint" "ssm" {
  for_each            = toset(["ssm", "ssmmessages"])
  vpc_id              = var.vpc_id
  service_name        = "com.amazonaws.eu-west-1.${each.key}"
  vpc_endpoint_type   = "Interface"
  subnet_ids          = [aws_subnet.soc.id]
  security_group_ids  = [aws_security_group.endpoints.id]
  private_dns_enabled = true
  tags                = { Name = "${var.name}-${each.key}" }
}
resource "aws_vpc_endpoint" "s3" {
  # Le rôle ne reçoit de droits S3 que si l’audit est activé.
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = "*"
      Action    = ["s3:GetObject", "s3:GetBucketLocation", "s3:ListBucket"]
      Resource  = "*"
      Condition = { ArnEquals = { "aws:PrincipalArn" = aws_iam_role.soc.arn } }
    }]
  })
  vpc_id            = var.vpc_id
  service_name      = "com.amazonaws.eu-west-1.s3"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = [aws_route_table.soc.id]
  tags              = { Name = "${var.name}-s3" }
}
resource "aws_vpc_security_group_egress_rule" "to_s3" {
  security_group_id = aws_security_group.host.id
  prefix_list_id    = aws_vpc_endpoint.s3.prefix_list_id
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  description       = "Regional S3 only"
  tags              = { Name = "${var.name}-s3-out" }
}
