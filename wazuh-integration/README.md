# CloudGuard-ML : intégration Wazuh (membre 4)

Détection classique (règles à seuils) et enrichie (règles + modèle ML figé), avec traçabilité de chaque alerte jusqu'aux journaux CloudTrail.

## Flux

```mermaid
flowchart LR
    CT[cloudtrail.jsonl] --> W1[Wazuh : règle 100200, archives.json]
    W1 --> B[build_windows.py : compte + 5 min UTC]
    B --> WJ[windows.jsonl] --> R1[Wazuh : règles 100211 à 100213]
    B --> P[send_predictions.py : modèle figé M3]
    P --> PJ[ml-predictions.jsonl] --> R2[Wazuh : règle 100221]
    R1 --> A[alerts.json]
    R2 --> A
    A --> E[export_alerts.py : b, m, b OU m] --> M5[Membre 5]
    A --> T[trace_alert.py : alerte, fenêtre, journaux]
```

## Règles

| ID | Niveau | Condition | Rôle |
|---|---:|---|---|
| 100200 | 1 | `eventSource` = s3.amazonaws.com | Journal brut reconnu et archivé, sans alerte |
| 100210 | 1 | `event_type` = cloudguard_window | Fenêtre reçue, sans alerte |
| 100211 | 7 | `distinct_objects` >= 5 | Alerte classique |
| 100212 | 7 | `max_repeats` >= 7 | Alerte classique |
| 100213 | 7 | `known_bytes` >= 150000 | Alerte classique |
| 100220 | 1 | `event_type` = cloudguard_prediction | Prédiction reçue, sans alerte |
| 100221 | 10 | `prediction` = 1 | Alerte ML |

Une fenêtre déclenche au plus une règle classique et une règle ML. L'alerte enrichie vaut « classique OU ML », calculée par `window_id`.

Les seuils maximisent le F1 sur les 235 fenêtres d'entraînement, puis sont figés dans `baseline_config.json`. Il n'y a pas de règle sur les échecs : le jeu ne contient aucune requête en erreur.

La règle 100220 est rattachée à la règle native Suricata 86600 par `if_sid`. Wazuh évalue les règles racines de niveau 0 avant toutes les autres, et 86600 accepte tout JSON contenant `timestamp` et `event_type`. Une règle racine séparée ne verrait jamais les prédictions : c'est ce qu'a montré le premier essai réel (0 alerte ML sur 94).

## Lancer

Depuis la racine du dépôt, avec Python 3.12 :

```bash
python -m pip install -r wazuh-integration/requirements.txt
python -m unittest discover -s wazuh-integration/tests -v   # sans Wazuh
python wazuh-integration/ci/run_wazuh.py                    # vrai Wazuh, Docker requis
```

Le workflow `CloudGuard Wazuh Integration` lance les deux sur GitHub Actions et publie l'artefact `wazuh-evidence`.

Le workflow `CloudGuard Wazuh Dashboard` lance Wazuh complet (`ci/run_full_stack.py`) : il indexe les archives et les alertes, refait l'extraction depuis l'Indexer, crée le tableau de bord et enregistre les captures.

## Tableau de bord

![Tableau de bord CloudGuard-ML](report/captures/dashboard-cloudguard.png)

Pour l'installer sur un autre Wazuh 4.14 :

1. Avant d'indexer, envoyer `dashboard/index-template.json` à l'Indexer (`PUT /_template/cloudguard`). Sans lui, dates et nombres sont indexés comme du texte.
2. Dans Wazuh Dashboard, ouvrir **Dashboards Management > Saved objects > Import** et choisir `dashboard/cloudguard-dashboard.ndjson`.

## Ce que chaque contrôle prouve

| Contrôle | Prouve | Ne prouve pas |
|---|---|---|
| Tests unitaires | Fenêtres identiques à celles du membre 2, regex égales aux seuils, aucun label transmis, traçabilité | Le comportement du vrai Wazuh (`rule_simulator.py` est une simulation) |
| `run_wazuh.py` | Collecte, archivage, règles et alertes sur Wazuh Manager 4.14.12 | Indexer, Dashboard, lecture S3 native |
| `run_full_stack.py` | Indexation complète, extraction depuis l'Indexer et tableau de bord | Lecture S3 native, instance AWS du projet |

## Limites

- Les journaux de développement sont la version assainie fournie par le membre 2, pas l'export AWS original.
- Les fenêtres de test viennent de `test_features.csv` : elles ont une décision, mais pas de trace brute, car leurs journaux sont privés.
- La validation a servi à choisir le modèle et son seuil. Ses métriques sont donc exploratoires.
- Le module `aws-s3` (`config/aws-s3-wodle.example.xml`) reste à déployer et à valider.
- Les dates des événements sont fictives : le tableau de bord montre le rythme de l'activité, pas une période réelle.
