output "infrastructure_v2" {
  description = "Ressources à communiquer à l’équipe. Aucun secret."
  value       = one(module.cg_audit[*].v2)
}
