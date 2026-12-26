# CloudGuard-ML V2 | Livraison infrastructure

Le paquet complète le dépôt du pilote existant en Irlande. Il conserve le backend S3, le réseau, les cinq buckets de documents, le bucket brut et le trail. Aucun code métier n’est fourni. Ce dépôt et les JSON IAM sont propres au compte finissant par 1754. Garder ces fichiers dans un dépôt privé. Les commandes ci-dessous partent de la racine du clone dans WSL.

## Premier contrôle

```bash
cd ~/CloudGuard-ML-aws
python3 /mnt/c/Users/hp/Downloads/CloudGuard-V2-Infra.zip
```

Le programme ajoute les fichiers sans remplacer un fichier différent. Il renomme l’ancienne définition des rôles métier si elle correspond exactement au fichier fourni précédemment. Si elle a déjà été renommée, il la laisse en place. Il lance les tests, puis une prévisualisation avec le profil cloudguard-tf. Aucun droit IAM n'est ajouté automatiquement. Lors d'une reprise, les commandes directes sont les suivantes.

```bash
python3 infrastructure/terraform/infra.py check
python3 infrastructure/terraform/infra.py plan base
```

Sur le pilote avec six buckets et le trail actif, le premier plan attendu ajoute 28 ressources. Vérifier la liste, l'identité et le compte. Une différence, une suppression ou un accès refusé nécessitent une revue. En cas de session expirée, renouveler le profil source avec `aws login --profile cloudguard --region eu-west-1 --remote`. Utiliser l’utilisateur cloudguard-dev avec MFA. Ne jamais partager sa session, ses codes ou une clé. Ne jamais entrer de clé root dans un terminal.

| Lot | Périmètre |
|---|---|
| 18 ressources S3 | processed, ml, ground-truth, avec blocage public, TLS, chiffrement, versioning et abandon des envois incomplets après 7 jours. Aucune expiration des objets terminés |
| 6 ressources IAM | Trois rôles techniques et leurs politiques intégrées pour le calendrier, la fonction d’activité et le traitement |
| 2 groupes CloudWatch Logs | Rétention de sept jours pour les futures fonctions |
| 2 ressources analytiques | Base vide Glue cloudguard_dev_v2 et groupe Athena cloudguard-dev-v2 avec résultats chiffrés dans processed/results/ et limite de 10 Mio par requête |

## Autorisations et création

Faire utiliser la console IAM du compte par la personne habilitée. Les modèles JSON sont dans `infrastructure/terraform/access-v2/`. Vérifier chaque politique dans IAM. Les droits effectifs dépendent également des politiques existantes. Ne pas attacher toutes les politiques du dossier à la même identité.

1. Dans IAM, Politiques, Créer une politique, JSON, créer **CloudGuardV2Boundary** à partir du fichier homonyme, nom exact sans extension, chemin /. La conserver sans l’attacher à un utilisateur. Terraform la désigne comme limite des rôles de service. Elle ne confère aucun droit toute seule.
2. Créer **CloudGuardV2Read** et **CloudGuardV2Setup** puis les attacher à cloudguard-dev. La première sert aux contrôles ultérieurs, la seconde uniquement à la création. L’ancien CloudGuard-Roles-Read concernait les six exemples métier et ne remplace aucune des deux. Si cette ancienne politique a été ajoutée exclusivement pour ces exemples et qu'aucun rôle métier n'est en service, elle peut être détachée.
3. Après revue du plan de base, exécuter le bloc suivant. L’outil recalcule le plan, demande une confirmation avant application et refuse les destructions. Examiner le nouveau plan avant de saisir `DEPLOY base`. Un déploiement peut consommer les crédits AWS.

```bash
python3 infrastructure/terraform/infra.py deploy base
python3 infrastructure/terraform/infra.py plan base
terraform -chdir=infrastructure/terraform output -json infrastructure_v2
```

4. Vérifier la convergence puis détacher CloudGuardV2Setup. Si le fournisseur voit une dérive de l’état, examiner le détail avant toute synchronisation. En cas d’échec partiel, conserver l’état existant et refaire le plan du même lot. Ne pas exécuter destroy ou un apply direct. Utiliser infra.py pour les étapes V2. Les modes historiques de soc.py ne tiennent pas compte de toutes les limites de cette livraison.

## Étapes indépendantes après la base

### Journaux de gestion

Le trail original collecte seulement les opérations sur les objets des cinq buckets. Pour conserver les événements de gestion et les événements IAM globaux, l’option suivante étend ce même trail à plusieurs régions. Vérifier dans CloudTrail les autres trails et les restrictions du Free Plan avant activation. Une copie supplémentaire peut coûter des crédits. L’activation est distincte car elle modifie une ressource existante. Si elle est indisponible, conserver le trail régional et signaler la couverture incomplète.

```bash
d=infrastructure/terraform/modules/cloudguard_audit
mv -n "$d/management_override.tf.disabled" "$d/management_override.tf"
python3 infrastructure/terraform/infra.py plan monitoring
```

Attendre uniquement la mise à jour du trail cloudguard-dev-objects. Si la décision est de rester sur l’ancien mode et qu’il n’y a eu aucun déploiement de cette option, remettre le fichier en .disabled avant de poursuivre. Pour activer, attribuer temporairement CloudGuardV2Monitoring et exécuter `python3 infrastructure/terraform/infra.py deploy monitoring`. Vérifier le plan une deuxième fois puis détacher cette politique. Conserver le fichier actif après déploiement. L’intégration de traitement des objets reste limitée à eu-west-1. Le bucket brut est versionné, les rôles du projet n’ont aucun droit d’effacement dessus et CloudTrail valide les fichiers. Cela ne constitue pas un verrouillage immuable contre un administrateur. S3 Server Access Logging, GuardDuty et les Flow Logs sont laissés désactivés pour ce lot.

### Pilote SOC privé

Aucune EC2 dans la base. Le mode pilot réutilise le module SOC du clone, garde l’audit et demande une seule m7i-flex.large, Ubuntu, 80 Gio gp3 chiffrés, IMDSv2, sans IP publique ni port entrant. Cette taille permet de vérifier la connectivité. Elle est en dessous des 4 vCPU recommandés pour la pile Wazuh complète. L’outil ne passe jamais en Paid Plan.

Attribuer CloudGuardPilotRead, vérifier dans la console Free Tier la capacité du compte à créer les endpoints et la disponibilité en eu-west-1a. Vérifier la consommation de crédits avant toute confirmation. Les deux endpoints privés d’interface SSM et le volume peuvent rester facturables même après l'arrêt. L’arrêt systemd au bout de 8 h est un mécanisme de secours sans garantie de plafond.

```bash
python3 infrastructure/terraform/infra.py plan pilot
```

Attendre uniquement 16 ajouts du module cg_soc. Si ce pilote est retenu, faire vérifier par le responsable les droits réseau existants, attribuer temporairement CloudGuardPilotSetup, puis utiliser `python3 infrastructure/terraform/infra.py deploy pilot`. Le contrôle d’éligibilité de l’instance ne couvre ni les quotas ni les autres services. Détacher la politique de configuration après contrôle. Réserver PilotOperator aux administrateurs du serveur, une session shell peut conférer un accès complet à l’hôte.

```bash
export AWS_PROFILE=cloudguard-tf AWS_REGION=eu-west-1
id=$(terraform -chdir=infrastructure/terraform output -raw soc_instance_id)
aws ec2 describe-instances --instance-ids "$id" --query 'Reservations[].Instances[].{State:State.Name,Private:PrivateIpAddress,Public:PublicIpAddress,IMDS:MetadataOptions.HttpTokens}' --output table
aws ssm describe-instance-information --filters "Key=InstanceIds,Values=$id" --query 'InstanceInformationList[].PingStatus' --output text
```

Attendre Online sans IP publique. L’hôte lit les objets CloudTrail bruts par son rôle EC2. Les paquets Wazuh et Docker ne sont pas installés. L’hôte n’a aucune route Internet. Prévoir une image préparée ou une livraison privée vérifiée avant l'installation. Le rôle actuel se limite à SSM et aux logs. Un conteneur ne doit pas recevoir de clés statiques. Une session SSM d’administration ne remplace pas un accès applicatif d’équipe.

### Interfaces à remettre aux développeurs

Chaque membre utilise une identité individuelle et MFA. Les profils Team sont des modèles de permissions à affecter séparément par une personne habilitée. Ils ne créent pas d’utilisateurs. Aucun accès au backend Terraform. Les utilisateurs Athena du même workgroup peuvent voir des résultats communs.

| Équipe | Accès prévu |
|---|---|
| TeamSimulation | Écriture dans ground-truth/labels/ et invocation de la future fonction activity |
| TeamMonitoring | Journaux CloudTrail bruts en lecture et groupes CloudWatch |
| TeamAthena | Consultation de processed/events/ et travail SQL dans le groupe Athena. La table attend le schéma fourni par l’équipe |
| TeamML | Lecture des étiquettes pour évaluation et lecture/écriture dans ml/lab/. Les données d’entraînement devront venir de Wazuh |

Le calendrier est désactivé à sa création. Pour activer le raccordement uniquement lorsque les développeurs ont fourni les deux archives Python 3.12, placer dans `modules/cloudguard_audit/v2/code/` sous le dossier Terraform les fichiers suivants.

- activity.zip contient activity.py à la racine avec le point d’entrée activity.handler. Variables OWNER et TARGET. Droit limité à shared/lab/cloudguard/.
- process.zip contient process.py avec process.handler. Variables OWNER, RAW, DEST et ALLOWED. Accès aux fichiers CloudTrail régionaux et écriture sous processed/events/. Le traitement ne reçoit pas les journaux déjà livrés.

Conserver localement les deux archives validées pour les plans ultérieurs et les distribuer par le canal privé de l’équipe. Elles sont exclues de Git. Si la configuration de notification S3 existe déjà, l’outil refuse de l’écraser lors de la création. Vérifier l’absence d’autres modifications concurrentes du bucket. Exécuter `python3 infrastructure/terraform/infra.py plan wiring` et attendre cinq ajouts. Autoriser temporairement CloudGuardV2Wiring puis utiliser `python3 infrastructure/terraform/infra.py deploy wiring` après validation du code. Le traitement recevra immédiatement les nouveaux fichiers concernés. Retirer l’autorisation temporaire après vérification. L’activation du calendrier et les mises à jour applicatives restent des décisions séparées.

## GitHub Actions

Le workflow du paquet effectue la vérification Terraform sur demande ou en pull request sans identifiants AWS et sans déploiement. Il ne s’exécute qu’après publication sur GitHub. Contrôler git status et indexer les fichiers choisis explicitement. Exclure les archives, copies désactivées de l’ancien exemple, plans, états, secrets et fichiers de variables locaux. Les paramètres et numéros de compte du kit sont spécifiques au projet.
