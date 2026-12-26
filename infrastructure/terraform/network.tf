resource "aws_vpc" "cloudguard" {
  cidr_block           = local.vpc_cidr
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = { Name = "${local.name}-vpc" }
}

# Une seule zone pour le pilote. Aucune attribution automatique d'IPv4 publique.
resource "aws_subnet" "pilot" {
  vpc_id                  = aws_vpc.cloudguard.id
  availability_zone       = var.availability_zone
  cidr_block              = local.subnet_cidr
  map_public_ip_on_launch = false

  tags = { Name = "${local.name}-pilot" }
}

# La route rend le sous-réseau public. Une machine devra aussi avoir une
# adresse IPv4 publique explicite pour sortir directement par cette passerelle.
resource "aws_internet_gateway" "cloudguard" {
  vpc_id = aws_vpc.cloudguard.id
  tags   = { Name = "${local.name}-igw" }
}

resource "aws_route_table" "pilot" {
  vpc_id = aws_vpc.cloudguard.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.cloudguard.id
  }

  tags = { Name = "${local.name}-public" }
}

resource "aws_route_table_association" "pilot" {
  subnet_id      = aws_subnet.pilot.id
  route_table_id = aws_route_table.pilot.id
}
