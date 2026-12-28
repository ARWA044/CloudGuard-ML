"""Applique le modele fige du membre 3 et ecrit les predictions pour Wazuh.

Aucun reentrainement, aucun changement de seuil : tout vient de model_config.json.
"""
import argparse
from datetime import datetime, timezone

import pandas as pd

from common import FEATURES, read_jsonl, write_jsonl
from predict import load_artifacts, predict_windows  # membre 3


def predictions(windows):
    model, config = load_artifacts()
    data = pd.DataFrame(windows).reindex(columns=FEATURES)
    result = predict_windows(data, model, config)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for w, label, score in zip(windows, result["predicted_label"], result["anomaly_score"]):
        yield {
            "event_type": "cloudguard_prediction",
            "timestamp": now,
            "window_id": w["window_id"],
            "model_version": config["model_version"],
            "risk_score": round(float(score), 6),
            "prediction": int(label),
            "threshold": config["threshold"],
        }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--windows", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    result = list(predictions(list(read_jsonl(a.windows))))
    write_jsonl(a.out, result)
    print(f"{len(result)} predictions, {sum(r['prediction'] for r in result)} suspectes -> {a.out}")
