# CloudGuard-ML • Identités Lambda du laboratoire

Cette extension ajoute six rôles et six politiques IAM intégrées au module d’audit. Les identités servent aux futures fonctions de simulation. Les membres de l’équipe continuent à utiliser leurs propres identités. Aucune clé d’accès n’est créée.

## Vérifier depuis la racine du dépôt sous WSL

```bash
cd ~/CloudGuard-ML-aws
terraform -chdir=infrastructure/terraform/modules/cloudguard_audit/personas test
python3 infrastructure/terraform/soc.py check
AWS_PROFILE=cloudguard-tf AWS_REGION=eu-west-1 python3 infrastructure/terraform/soc.py plan audit
```

La première commande Terraform teste les documents IAM avec un compte fictif, sans fournisseur AWS. La deuxième vérifie le projet sur une copie temporaire avec le fournisseur simulé. La troisième prépare le plan sur le backend S3 existant. Si la session a expiré, renouveler le profil source avec `aws login --profile cloudguard --region eu-west-1 --remote` puis relancer uniquement le plan.

À partir du déploiement de l’étape 22, le premier plan attendu contient 12 ajouts, aucune modification et aucune suppression. Les seules adresses ajoutées commencent par `module.cg_audit[0].aws_iam_role.business` ou `module.cg_audit[0].aws_iam_role_policy.business`. Aucune EC2 ni fonction Lambda ne doit apparaître. Le plan ne vérifie pas les autorisations d’écriture du déployeur.

## Portée des accès

Chaque rôle porte le préfixe `cloudguard-dev-` sous le chemin IAM `/cloudguard/dev/`. Les noms de fonctions réservés sont indiqués en entier. La première partie de chaque chemin S3 dans le tableau désigne le bucket métier. Le reste indique le préfixe de clé. Une lecture permet aussi de lister les clés du préfixe.

| Rôle | Fonction prévue | Lecture et écriture | Lecture seule | Écriture seule |
|---|---|---|---|---|
| FinanceRole | cloudguard-dev-finance | finance/lab/ et confidential/lab/finance/ | shared/lab/common/ | — |
| HRRole | cloudguard-dev-hr | hr/lab/ et confidential/lab/hr/ | shared/lab/common/ | — |
| DeveloperRole | cloudguard-dev-developer | shared/lab/ | — | — |
| BackupRole | cloudguard-dev-backup | — | lab/ dans finance, hr, shared et confidential | backups/lab/ |
| AuditorRole | cloudguard-dev-auditor | — | confidential/lab/ | — |
| AnalyticsRole | cloudguard-dev-analytics | — | lab/exports/ dans finance, hr et shared | — |

Choix pour le laboratoire : données fictives uniquement. Aucun droit S3 sur les journaux bruts ou sur l’état Terraform, aucune suppression, aucune gestion IAM. L’écriture autorise la création d’une nouvelle version d’une clé existante. Le premier fichier test-cloudguard.txt déposé à la racine reste hors du préfixe lab/. Pour appeler ListObjectsV2, la fonction doit spécifier un préfixe autorisé, barre finale incluse.

## Mise en service

1. Faire relire le plan et la matrice. Les politiques S3 chargées précédemment ne permettent pas de créer des rôles. Utiliser une session de déploiement autorisée sur le même compte et le même backend. Éviter de confier la gestion des politiques IAM aux membres applicatifs. Aucun besoin de réattacher la politique temporaire CloudGuard-Audit-Setup.
2. Après validation, le responsable IAM habilité peut utiliser `python3 infrastructure/terraform/soc.py deploy audit` avec le profil de déploiement. Le script exige une confirmation explicite. Il ne faut pas déployer le mode both à cette étape. Les futures lectures Terraform nécessiteront notamment les droits de lecture IAM sur ces six rôles et leurs politiques intégrées.
3. Relancer le plan audit pour vérifier la convergence. En cas d’erreur, conserver l’état et examiner le plan restant avant une nouvelle tentative.

La relation de confiance autorise uniquement le service Lambda. Les règles d’identité limitent l’accès à l’ARN sans version de la fonction correspondante en Irlande. À l’étape Lambda, prévoir le groupe CloudWatch Logs /aws/lambda/<nom-de-fonction> avec une rétention courte avant la première invocation. Les rôles peuvent ouvrir des flux et y écrire, sans créer de groupe. Limiter le droit PassRole du futur déployeur Lambda aux rôles prévus et au service Lambda. Aucun droit de déploiement n’est accordé par cette extension.

Les tests contrôlent les permissions générées. Ils ne simulent pas l’ensemble des politiques effectives du compte AWS. Vérifier les autorisations réelles après la création des fonctions, avec des objets fictifs. Les changements IAM relèvent des événements de gestion. Le trail actuel observe les événements de données S3 sur les cinq buckets.
