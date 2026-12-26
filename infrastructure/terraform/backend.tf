# À activer uniquement dans le dossier du réseau, après création du bucket.
# Les identifiants et le nom du profil restent sur le poste de chaque opérateur.
terraform {
  backend "s3" {
    bucket       = "cloudguard-ml-tfstate-28ffd3ac4437b8886a37"
    key          = "cloudguard/dev/network/terraform.tfstate"
    region       = "eu-west-1"
    encrypt      = true
    use_lockfile = true
  }
}
