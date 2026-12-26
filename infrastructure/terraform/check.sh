#!/usr/bin/env bash
# Vérification locale. Le premier init télécharge le fournisseur depuis HashiCorp.
set -euo pipefail
cd -- "$(dirname -- "$0")"

export CHECKPOINT_DISABLE=1
export AWS_EC2_METADATA_DISABLED=true
terraform fmt -check -recursive -diff
terraform init -backend=false -input=false -lockfile=readonly -no-color
terraform validate -no-color
terraform test -filter=tests/network.tftest.hcl -no-color
