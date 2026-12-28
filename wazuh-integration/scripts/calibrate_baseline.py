"""Choisit les seuils classiques sur l'ENTRAINEMENT seulement (F1 maximal).

La validation n'est pas lue ici. A egalite de F1 : le moins de faux positifs.
"""
import itertools
import json

from common import BASELINE, DEV, read_csv

GRID = {
    "distinct_objects": range(3, 11),
    "max_repeats": range(3, 11),
    "known_bytes": (50000, 75000, 100000, 120000, 150000, 200000),
}


def alert(row, thresholds):
    return any(row[k] != "" and float(row[k]) >= v for k, v in thresholds.items())


def counts(rows, decide):
    c = {"VP": 0, "FP": 0, "VN": 0, "FN": 0}
    for r in rows:
        c[("V" if decide(r) == (r["label"] == "1") else "F") + ("P" if decide(r) else "N")] += 1
    return c


def f1(c):
    return 2 * c["VP"] / (2 * c["VP"] + c["FP"] + c["FN"])


def calibrate():
    train = [r for r in read_csv(DEV / "development_windows.csv") if r["split"] == "train"]
    best = None
    for values in itertools.product(*GRID.values()):
        t = dict(zip(GRID, values))
        c = counts(train, lambda r: alert(r, t))
        key = (f1(c), -c["FP"])
        if best is None or key > best[0]:
            best = (key, t, c)
    return {"selection": "F1 maximal, entrainement uniquement (235 fenetres)",
            "thresholds": best[1], "train_counts": best[2], "train_f1": round(best[0][0], 4)}


if __name__ == "__main__":
    result = calibrate()
    BASELINE.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
