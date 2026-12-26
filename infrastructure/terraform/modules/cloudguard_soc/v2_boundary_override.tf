# Seulement le rôle de l'instance du pilote privé du compte de ce projet.
resource "aws_iam_role" "soc" {
  permissions_boundary = "arn:aws:iam::643220021754:policy/CloudGuardV2Boundary"
}
