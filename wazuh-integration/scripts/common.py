"""Chemins et fonctions partages par l'integration Wazuh (membre 4)."""
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
REPO = HERE.parent
DATASET = REPO / "dataset" / "aws-pilot-v1"
DEV = DATASET / "integration"
RULES = HERE / "rules" / "local_rules.xml"
BASELINE = HERE / "baseline_config.json"

# Le code des membres 2 et 3 est reutilise, pas recopie.
sys.path[:0] = [str(REPO / "data-pipeline" / "aws"), str(REPO / "machine-learning")]

FEATURES = ["requests", "distinct_objects", "max_repeats", "reads", "writes",
            "known_bytes", "missing_bytes"]
BASELINE_RULES = {"100211", "100212", "100213"}
ML_RULE = "100221"


def read_jsonl(path):
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def write_jsonl(path, records):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for r in records:
            f.write(json.dumps(r, separators=(",", ":")) + "\n")


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, records):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(records[0]))
        w.writeheader()
        w.writerows(records)
