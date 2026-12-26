variable "availability_zone" {
  description = "Zone proposée pour le pilote CloudGuard en Irlande."
  type        = string
  default     = "eu-west-1a"
  nullable    = false

  validation {
    condition     = contains(["eu-west-1a", "eu-west-1b", "eu-west-1c"], var.availability_zone)
    error_message = "Utiliser eu-west-1a, eu-west-1b ou eu-west-1c pour ce pilote."
  }
}

locals {
  name        = "cloudguard-dev"
  vpc_cidr    = "10.42.0.0/16"
  subnet_cidr = cidrsubnet(local.vpc_cidr, 8, 10) # 10.42.10.0/24
}

output "network_preview" {
  description = "Plan d'adressage proposé pour CloudGuard."
  value = {
    zone   = var.availability_zone
    vpc    = local.vpc_cidr
    subnet = local.subnet_cidr
  }
}
