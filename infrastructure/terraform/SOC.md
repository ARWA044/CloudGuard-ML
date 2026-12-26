# CloudGuard-ML • Premier déploiement du SOC

Cette extension s’exécute **dans le clone du réseau existant**. Elle réutilise les sept ressources du pilote et son backend S3. Aucun nouveau compte ni aucune clé AWS à créer. Ne pas copier ce dossier dans un second projet Terraform. Les fichiers du précédent déploiement doivent rester présents, notamment `backend.tf`, `.terraform.lock.hcl`, `versions.tf`, `network.tf`, `addressing.tf`, `security.tf`, le test réseau et `.gitignore`.

## 1. Vérifier dans WSL

Toutes les commandes partent de la racine du dépôt. Utiliser Terraform 1.17.1 comme dans le pilote, Python 3, AWS CLI v2 et le profil `cloudguard-tf`. Le fournisseur AWS est verrouillé à 6.75.0 par le projet.

```bash
cd ~/CloudGuard-ML-aws
python3 infrastructure/terraform/soc.py check
git status --short
```

Le contrôle utilise une copie temporaire sans backend ni données de compte. Il vérifie le format, valide les modules et exécute les tests Terraform avec le fournisseur simulé. Il réutilise le fournisseur local si disponible. Sinon Terraform le télécharge en vérifiant le verrou. Les tests simulés ne lancent aucune machine. Si une erreur apparaît, s'arrêter avant le plan.

## 2. Prévisualiser un seul mode

| Mode | Créations prévues depuis les sept ressources initiales |
|---|---|
| `soc` | Une EC2 Ubuntu 24.04 x86_64 m7i-flex.xlarge, disque gp3 chiffré de 80 Gio, son rôle et son réseau privé. 15 ajouts. |
| `audit` | Cinq buckets métier privés et un bucket dédié aux journaux, leurs protections et un trail régional. 31 ajouts. Aucune EC2. |
| `both` | Les deux modules et une politique de lecture des logs pour l’EC2. 47 ajouts. |
| `small-test` | Même infrastructure que soc avec une m7i-flex.large, pour un essai de connectivité uniquement. Frais possibles. |

```bash
export AWS_PROFILE=cloudguard-tf AWS_REGION=eu-west-1
python3 infrastructure/terraform/soc.py plan soc
```

Un plan interroge AWS et prend temporairement le verrou S3. Il ne lance pas de serveur. Pour une session expirée, utiliser `aws login --profile cloudguard --region eu-west-1 --remote` avec sa propre identité puis relancer le plan. Ne jamais publier le QR MFA, les jetons, les états ou les plans. Si le QR de configuration MFA initial a été partagé, enregistrer et tester un nouveau dispositif puis retirer l’ancien avant tout élargissement des droits.

Le nom de la zone doit rester `eu-west-1a` pour ce pilote. La disponibilité du type dans la zone ne garantit ni sa capacité immédiate ni son éligibilité au plan du compte. La xlarge (4 vCPU, 16 Gio) ne figure pas dans la liste Free Plan. Ne pas changer d’offre automatiquement. Si le compte est limité au Free Plan, rester au stade du plan ou utiliser le module audit si autorisé. Ne pas sélectionner small-test en pensant héberger confortablement Wazuh.

## 3. Droits AWS à distinguer

- **Prévisualisation.** Le profil réseau existant garde ses permissions et l’accès au backend. Si la recherche de l’image Ubuntu est refusée, une personne habilitée peut examiner `soc-access/CloudGuard-SOC-Preview.json` et attribuer les lectures nécessaires. Cette politique n’autorise aucune création. L’inventaire est visible pour la région entière. Pour rafraîchir des ressources déjà déployées, il faut aussi les droits de lecture correspondants.
- **Déploiement.** Utiliser un profil de déploiement habilité et temporaire dans le même compte, avec accès au même état. Les politiques du pilote initial seules ne suffisent pas. Le mode soc demande la gestion du subnet, des routes et groupes de sécurité du projet, des règles HTTPS, des endpoints VPC, de l’instance, de son volume et de leurs tags. Il faut aussi gérer le rôle et le profil d’instance `cloudguard-dev-soc-ec2` ainsi que leurs politiques intégrées. Limiter `iam:PassRole` à ce rôle et `iam:PassedToService` à `ec2.amazonaws.com`. La gestion des politiques IAM doit rester réservée au responsable habilité. Éviter les droits administrateur permanents et ne partager aucun compte. Le mode audit demande la création, le paramétrage et la lecture des six buckets du plan et du trail `cloudguard-dev-objects`. Les droits du backend sont distincts.
- **Machine.** Terraform crée un rôle EC2 restreint aux canaux SSM et, en mode both, à la lecture du bucket du trail. Aucun droit au backend Terraform. Les personnes qui ouvrent des sessions SSM doivent avoir leur propre autorisation. Un terminal SSM est un accès d’administration.

## 4. Lancer uniquement après approbation des coûts et des droits

```bash
python3 infrastructure/terraform/soc.py deploy soc
```

Le script recalcule et affiche le plan, bloque les modifications et suppressions de ressources, puis demande de retaper une phrase de confirmation. Il applique exactement le plan affiché. Le mode both se lance avec `deploy both` après `plan both`. Pour compléter une installation audit ou soc existante, utiliser both. Vérifier zéro suppression, zéro modification et aucun remplacement avant confirmation.

Les options approuvées sont inscrites dans `soc.auto.tfvars.json` avant l’application afin de survivre à une application partielle. Vérifier que ce fichier est ignoré par Git. Dans un nouveau clone, utiliser le même mode avec le script. Ne jamais appliquer directement une configuration désactivée après déploiement. Terraform protège l’instance et les buckets contre les destructions accidentelles tant que les blocs restent présents. Ne pas utiliser `terraform destroy` à la racine. Ne jamais supprimer l’état après un échec.

## 5. Contrôler l’instance et la facture

```bash
export AWS_PROFILE=cloudguard-tf AWS_REGION=eu-west-1
SOC_ID=$(terraform -chdir=infrastructure/terraform output -raw soc_instance_id)
aws ec2 describe-instances --instance-ids "$SOC_ID" --query 'Reservations[].Instances[].{Etat:State.Name,Prive:PrivateIpAddress,Public:PublicIpAddress,IMDS:MetadataOptions.HttpTokens}' --output table
aws ssm describe-instance-information --filters "Key=InstanceIds,Values=$SOC_ID" --query 'InstanceInformationList[].{SSM:PingStatus,Version:AgentVersion}' --output table
```

Attendre quelques minutes. Valeurs attendues : `running`, une adresse dans `10.42.20.0/24`, aucune IPv4 publique, IMDS `required`, puis SSM `Online`. Dans AWS Systems Manager → Session Manager, ouvrir une session autorisée et vérifier le démarrage.

```bash
cloud-init status --long
systemctl list-timers cloudguard-stop.timer
sysctl vm.max_map_count
```

Si SSM reste hors ligne, vérifier les deux endpoints, le DNS privé du VPC, la présence du rôle et la version de SSM Agent (au moins 3.3.40.0). Ne pas ouvrir le port 22 pour dépanner. Si le minuteur ne fonctionne pas, arrêter l’instance dans la console EC2.

Le minuteur systemd demande un arrêt huit heures après chaque démarrage. Ce mécanisme dépend du bon fonctionnement du serveur. Il ne plafonne pas les coûts. L’arrêt conserve le disque et ne supprime pas les endpoints payants. Les deux endpoints d’interface et le stockage continuent à consommer des crédits. Pour arrêter plus tôt, avec les permissions adaptées, sélectionner **Arrêter l’instance** dans EC2. Ne pas choisir Résilier. Pour relancer, utiliser **Démarrer l’instance**. Un changement de durée dans le user data impliquerait un remplacement et sera bloqué.

Pour retirer une fois le laboratoire terminé, sauvegarder les données, désactiver uniquement la protection de l’instance après revue, garder le module audit si ses logs restent nécessaires et planifier manuellement le retrait du seul module SOC. Vérifier que seules les adresses `module.cg_soc[0]` du projet sont supprimées. La résiliation efface le disque racine. Réactiver la protection dans le code après le retrait. Prévoir séparément la conservation des journaux, des versions et du trail.

## 6. Périmètre de cette livraison

Le serveur est privé sans SSH, sans IP publique, sans route Internet ni NAT. Seules les communications sortantes en HTTPS vers les endpoints SSM et S3 sont prévues. Le rôle n’a accès à aucun objet métier. Le point S3 n’autorise que des lectures par ce rôle selon ses permissions IAM. L’image Canonical est recherchée à la création, puis son remplacement automatique est ignoré.

Le serveur démarre avec l’agent SSM préinstallé et le paramètre noyau pour l’indexeur. Docker, Wazuh, l’entraînement ML, Lambda, EventBridge, Streamlit et la passerelle web ne sont pas installés. Une étape applicative distincte devra fournir une AMI préparée ou des paquets et images vérifiés via un canal privé avant le déploiement applicatif. Docker Hub et les dépôts Ubuntu publics sont inaccessibles depuis ce sous-réseau. Avec la limite IMDS de 1, prévoir le collecteur autorisé sur l’hôte ou un mécanisme d’identité dédié au conteneur.

Le trail optionnel enregistre les événements de données S3 en lecture et écriture dans les cinq buckets métier uniquement. Ils sont facturables. Il exclut le bucket des logs, celui de l’état et les événements de gestion. Les buckets sont versionnés, privés, chiffrés SSE-S3 et protégés contre le trafic HTTP. Le versioning ne remplace pas une politique de rétention immuable.
