# Ce groupe ne définit aucune règle entrante, y compris sur le port SSH.
resource "aws_security_group" "pilot" {
  name_prefix = "${local.name}-"
  description = "CloudGuard pilot - outbound HTTPS only"
  vpc_id      = aws_vpc.cloudguard.id

  tags = { Name = "${local.name}-pilot" }
}

# Prépare les connexions HTTPS sortantes de la future machine.
# Le rôle IAM et l'agent SSM seront à configurer avec EC2.
resource "aws_vpc_security_group_egress_rule" "https" {
  security_group_id = aws_security_group.pilot.id
  description       = "Outbound HTTPS for SSM and image downloads"
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}
