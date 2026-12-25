terraform {
  required_version = ">= 1.7.0, < 2.0.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

# Les identifiants personnels restent hors du dépôt.
provider "aws" {
  region = "eu-west-1"

  default_tags {
    tags = {
      Project     = "CloudGuard-ML"
      Environment = "dev"
      ManagedBy   = "Terraform"
    }
  }
}
