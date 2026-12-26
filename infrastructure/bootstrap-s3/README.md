# CloudGuard-ML — État Terraform du réseau sur Amazon S3

Ce dossier gère un seul bucket dédié en Irlande. Le réseau déjà déployé reste dans `infrastructure/terraform`. L’état du bucket lui-même reste local et privé pour éviter de dépendre du bucket lors de sa création. Conserver cette copie en lieu sûr. Le nom du bucket est proposé avec un suffixe aléatoire. Sa disponibilité ne peut être garantie avant la création.

Les commandes suivantes partent de `~/CloudGuard-ML-aws` sous WSL, avec Python 3, Terraform 1.10 ou plus récent de la série 1.x, le profil `cloudguard-tf` et le workspace `default`. Travailler dans le clone qui contient les sept ressources du pilote. Si un bucket existe déjà pour ce projet ou si la migration a déjà eu lieu, ne pas en créer un autre.

## 1. Vérifier sans déployer

```bash
python3 infrastructure/bootstrap-s3/s3.py plan
```

Le script vérifie le compte et les sept ressources, vérifie que le réseau utilise encore son état local, puis en garde une copie privée dans `~/.local/state/cloudguard-ml/`. Il initialise et valide uniquement le nouveau dossier Terraform et affiche le plan. Le premier plan doit proposer quatre ajouts, zéro modification et zéro destruction. Un bucket, son blocage des accès publics, son chiffrement SSE-S3 et son versioning. Aucun serveur.

## 2. Accorder les droits et créer le bucket

Dans IAM, depuis une session habilitée à administrer les politiques, créer deux politiques gérées par le client avec les JSON du dossier `iam`. Vérifier leur contenu et les résultats de la validation IAM avant de les attacher à l'utilisateur personnel qui alimente le profil `cloudguard-tf`.

- `CloudGuard-S3-Setup` donne les droits temporaires de création et de configuration du seul bucket proposé. Cette politique permet notamment de modifier le blocage des accès publics et le versioning. La détacher après la vérification du bucket.
- `CloudGuard-S3-State` donne les droits de lecture et d’écriture de l’objet d’état du réseau. Elle autorise la suppression du fichier de verrouillage uniquement. Elle permet également de consulter la liste des objets et des versions et de vérifier les protections du bucket dédié.

Ne pas utiliser de clés root. Ne pas partager les identifiants AWS. Les politiques actuelles du réseau doivent rester en place. Une éventuelle consommation S3 dépend du stockage, des versions conservées et des requêtes.

Seulement après examen du plan, si le bucket doit être créé, exécuter la commande interactive suivante. Vérifier les quatre ajouts avant de confirmer avec `yes`.

```bash
AWS_PROFILE=cloudguard-tf AWS_REGION=eu-west-1 terraform -chdir=infrastructure/bootstrap-s3 apply
```

En cas d’erreur, conserver tous les états. Ne pas passer à la migration. Si le nom est déjà pris, ne pas utiliser un bucket tiers.

Après la création, vérifier les quatre ressources du bucket et détacher la politique temporaire de l’utilisateur. Ne laisser que les droits S3 de l’état et les droits antérieurs du projet.

```bash
terraform -chdir=infrastructure/bootstrap-s3 state list
```

## 3. Déplacer l’état uniquement après validation

AWS recommande d’attendre 15 minutes après la première activation du versioning avant d’écrire les objets. Pendant la migration, aucune autre personne ni automatisation ne doit modifier le réseau ou son état. Fermer tous les plans enregistrés précédemment et ne jamais les réutiliser.

```bash
python3 infrastructure/bootstrap-s3/s3.py migrate
```

Ce mode est distinct de `plan`. Il vérifie le propriétaire et la région du bucket, le chiffrement, le blocage des accès publics, le versioning et l’absence d’un historique à la destination. Il crée une nouvelle sauvegarde locale privée des deux états. Après saisie volontaire de `MIGRER`, il installe `backend.tf` dans le réseau et lance `terraform init -migrate-state`. Confirmer seulement la copie de l’état local du réseau vers le nouvel emplacement S3 vide. Si Terraform propose de remplacer des données existantes, interrompre l’opération et examiner la situation.

Le script compare ensuite les sept identifiants du réseau et exécute un plan sans déployer. Résultat attendu, sept identifiants inchangés et `No changes`. Si la copie est refusée ou si une vérification échoue, conserver le fichier backend et les sauvegardes et ne pas lancer de déploiement. Examiner d’abord le contenu du backend et l’existence de l’objet distant. Ne pas forcer la copie ni déverrouiller un autre opérateur.

## 4. Travailler en équipe

Après vérification, le fichier `infrastructure/terraform/backend.tf` et les sources du bootstrap peuvent être suivis dans Git. Relire les modifications avant tout commit. Ne jamais ajouter les fichiers d’état, de plan ou de sauvegarde, le dossier `.terraform`, ni les identifiants. L’état peut contenir des secrets. Réserver l’accès aux personnes chargées de déployer le réseau. Les collègues qui travaillent sur les applications n’ont pas besoin d’accéder au fichier d’état.

Un poste autorisé qui utilise un nouveau clone initialisera le dossier du réseau avec `terraform init`, sans refaire la migration. L’état S3 permet de suivre les ressources et de verrouiller les opérations Terraform. Le code applicatif sera partagé par Git, puis déployé séparément sur EC2.

- [Backend Terraform S3 et verrouillage](https://developer.hashicorp.com/terraform/language/backend/s3)
- [Migration de backend avec Terraform](https://developer.hashicorp.com/terraform/cli/commands/init)
- [AWS et la première activation du versioning](https://docs.aws.amazon.com/AmazonS3/latest/userguide/manage-versioning-examples.html)
