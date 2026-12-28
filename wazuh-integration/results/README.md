# Résultats par fenêtre, pour le membre 5

| Fichier | Fenêtres | Classiques | ML | Enrichies (OU) |
|---|---:|---:|---:|---:|
| `wazuh_test_results_sans_id_alerte.csv` | 55 (test) | 15 | 16 | 17 |
| `wazuh_dev_results_sans_id_alerte.csv` | 285 (entraînement et validation) | 102 | 78 | 104 |

Ces fichiers sont recalculés hors de Wazuh, sans identifiants d'alerte. L'exécution réelle a vérifié que les 211 alertes de Wazuh correspondent exactement à ce calcul. Les originaux, avec identifiants, sont dans l'artefact `wazuh-dashboard-evidence` de [l'exécution](https://github.com/zinebchaachoui/CloudGuard-ML/actions/runs/52214159944) (disponible jusqu'au 27 janvier 2027).

Aucun label n'est inclus. Joindre les labels de test avec la colonne `sample_id`.
