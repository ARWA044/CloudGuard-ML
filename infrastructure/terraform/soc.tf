# Extension du réseau CloudGuard existant. Les deux options sont indépendantes.
variable "soc_enabled" {
  description = "Créer le serveur SOC, son rôle et ses points de terminaison privés (payants)."
  type        = bool
  default     = false
  nullable    = false
}

variable "soc_audit_enabled" {
  description = "Créer les cinq buckets métier, le bucket des journaux et le trail régional."
  type        = bool
  default     = false
  nullable    = false
}

variable "soc_instance_type" {
  description = "xlarge pour le pilote SOC. large uniquement pour vérifier la connectivité."
  type        = string
  default     = "m7i-flex.xlarge"
  nullable    = false
  validation {
    condition     = contains(["m7i-flex.large", "m7i-flex.xlarge"], var.soc_instance_type)
    error_message = "Choisir m7i-flex.large ou m7i-flex.xlarge."
  }
}

variable "soc_hours" {
  description = "Heures par démarrage avant arrêt automatique du système invité."
  type        = number
  default     = 8
  nullable    = false
  validation {
    condition     = var.soc_hours == floor(var.soc_hours) && var.soc_hours >= 1 && var.soc_hours <= 12
    error_message = "Choisir entre 1 et 12 heures entières."
  }
}

module "cg_audit" {
  count  = var.soc_audit_enabled ? 1 : 0
  source = "./modules/cloudguard_audit"
  name   = local.name
}

module "cg_soc" {
  count         = var.soc_enabled ? 1 : 0
  source        = "./modules/cloudguard_soc"
  name          = "${local.name}-soc"
  vpc_id        = aws_vpc.cloudguard.id
  cidr          = cidrsubnet(local.vpc_cidr, 8, 20)
  zone          = var.availability_zone
  instance_type = var.soc_instance_type
  hours         = var.soc_hours
  audit_enabled = var.soc_audit_enabled
  audit_arn     = var.soc_audit_enabled ? module.cg_audit[0].log_bucket_arn : null
}

output "soc_instance_id" {
  description = "Identifiant EC2 utilisable dans Systems Manager."
  value       = one(module.cg_soc[*].instance_id)
}

output "soc_buckets" {
  value       = one(module.cg_audit[*].buckets)
  description = "Buckets de laboratoire uniquement. Le backend Terraform est exclu."
}
