# CloudGuard-ML · Préparer le réseau AWS

Cette première étape de la partie A prépare un réseau pour un pilote en Irlande. Elle conserve les installations Docker locales de l’équipe. Elle ne déploie ni serveur, ni service applicatif.

## Vérifier sur Ubuntu ou WSL

Depuis la racine du dépôt, avec Terraform 1.7 ou plus récent dans la série 1.x et une connexion Internet pour le téléchargement initial, exécuter la commande suivante.

```bash
bash infrastructure/terraform/check.sh
```

Le script contrôle le format, installe le fournisseur AWS identifié par le fichier de verrouillage, valide la configuration et exécute les deux scénarios de `tests/network.tftest.hcl`. Ils utilisent un fournisseur simulé et des plans uniquement. Aucun identifiant AWS n’est nécessaire. L’initialisation peut prendre quelques minutes et le fournisseur occupe environ 800 Mo une fois installé sous Linux x86-64.

Le résultat attendu est `Success! 2 passed, 0 failed.` Un test vérifie les valeurs réseau par défaut et l’autre s’assure qu’une zone d’une autre région est refusée. Ces tests ne vérifient ni les droits AWS de création, ni les quotas, ni les performances de Wazuh.

## Lire le code

| Fichier | Ce qu’il définit |
| --- | --- |
| `versions.tf` | Région `eu-west-1`, versions Terraform et AWS, balises communes. |
| `addressing.tf` | VPC `10.42.0.0/16`, sous-réseau calculé `10.42.10.0/24`. Zone `eu-west-1a` par défaut, modifiable via `availability_zone`. |
| `network.tf` | VPC, DNS, sous-réseau, passerelle Internet, table de routage et association. |
| `security.tf` | Groupe de sécurité sans ouverture entrante. Une règle sortante autorise TCP 443 vers toute adresse IPv4. |

Le sous-réseau est public car il a une route vers la passerelle Internet. L’attribution automatique d’une adresse IPv4 publique est désactivée. Pour accéder à Internet par cette route, il faudrait explicitement attribuer une adresse IPv4 publique à la future instance et prévoir son coût. Le code ne crée aucune adresse, passerelle NAT ou instance.

## Avant un déploiement partagé

- Vérifier que ces plages IP ne chevauchent pas celles d’un réseau à interconnecter. Une seule zone suffit pour une démonstration et ne fournit pas de haute disponibilité.
- Garder `.terraform.lock.hcl` sous Git. Ne publier ni fichier d’état, ni secrets, ni clés AWS. Préparer un état distant chiffré et verrouillable et des droits de déploiement limités avant le premier déploiement en équipe.
- Prévoir un rôle d’instance et l’agent AWS Systems Manager pour Session Manager. Le groupe de sécurité proposé ne publie aucun des ports SSH, MinIO ou Wazuh.
- Tester le dimensionnement. Le type `m7i-flex.large` observé a 2 vCPU et 8 Gio de RAM. Wazuh en Docker sur un seul nœud demande au moins 4 cœurs, 8 Go de mémoire et 50 Go de stockage. Prévoir une marge pour MinIO et les autres composants.
- Distinguer la mise à jour du code et la mise à jour du serveur. L’équipe proposera ses changements via Git. Il faudra encore définir un déploiement commun après la validation des changements.

## Documentation

- [Tests Terraform avec fournisseur simulé](https://developer.hashicorp.com/terraform/language/tests/mocking)
- [Passerelle Internet AWS](https://docs.aws.amazon.com/vpc/latest/userguide/VPC_Internet_Gateway.html)
- [AWS Systems Manager Session Manager](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager.html)
- [Prérequis de Wazuh sous Docker](https://documentation.wazuh.com/current/deployment-options/docker/wazuh-container.html)
