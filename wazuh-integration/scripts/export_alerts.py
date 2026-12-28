"""Transforme alerts.json (Wazuh) en une decision par fenetre pour le membre 5.

baseline_alert = b, ml_alert = m, enriched_alert = b OU m.
Refuse d'exporter si une fenetre ou une prediction n'est pas archivee : une
absence d'alerte n'est negative que si l'evenement a bien ete recu.
"""
import argparse

from common import BASELINE_RULES, DEV, ML_RULE, read_csv, read_jsonl, write_csv


def export(windows, alerts, archives):
    received = {"cloudguard_window": set(), "cloudguard_prediction": set()}
    scores = {}
    for a in archives:
        d = a.get("data") or {}
        if d.get("event_type") in received:
            received[d["event_type"]].add(d["window_id"])
            if d["event_type"] == "cloudguard_prediction":
                scores[d["window_id"]] = d["risk_score"]
    ids = {w["window_id"] for w in windows}
    for kind, seen in received.items():
        if ids - seen:
            raise ValueError(f"{len(ids - seen)} evenements {kind} absents des archives Wazuh")

    base, ml = {}, {}
    for a in alerts:
        rule, wid = str(a["rule"]["id"]), (a.get("data") or {}).get("window_id")
        if rule in BASELINE_RULES:
            base.setdefault(wid, a)
        elif rule == ML_RULE:
            ml.setdefault(wid, a)

    sample = {r["event_id"]: r["window_id"] for r in read_csv(DEV / "event_window_map.csv")}
    for w in windows:
        wid = w["window_id"]
        events = w.get("event_ids") or []
        b, m = base.get(wid), ml.get(wid)
        yield {
            "window_id": wid,
            "sample_id": sample.get(events[0], "") if events else wid,
            "baseline_alert": int(b is not None),
            "ml_alert": int(m is not None),
            "enriched_alert": int(b is not None or m is not None),
            "risk_score": scores[wid],
            "baseline_rule_id": b["rule"]["id"] if b else "",
            "baseline_alert_id": b["id"] if b else "",
            "ml_alert_id": m["id"] if m else "",
        }


def metrics(rows, labels, column):
    """VP, FP, VN, FN, precision et rappel (None si denominateur nul)."""
    c = {"VP": 0, "FP": 0, "VN": 0, "FN": 0}
    for r in rows:
        y, p = labels[r["sample_id"]], r[column]
        c[("V" if y == p else "F") + ("P" if p else "N")] += 1
    vp = c["VP"]
    c["precision"] = round(vp / (vp + c["FP"]), 3) if vp + c["FP"] else None
    c["rappel"] = round(vp / (vp + c["FN"]), 3) if vp + c["FN"] else None
    return c


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--windows", required=True)
    p.add_argument("--alerts", required=True)
    p.add_argument("--archives", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    rows = list(export(list(read_jsonl(a.windows)), read_jsonl(a.alerts), read_jsonl(a.archives)))
    write_csv(a.out, rows)
    print(f"{len(rows)} fenetres : classique={sum(r['baseline_alert'] for r in rows)} "
          f"ML={sum(r['ml_alert'] for r in rows)} enrichie={sum(r['enriched_alert'] for r in rows)}")
    labels = {r["window_id"]: int(r["label"]) for r in read_csv(DEV / "development_windows.csv")
              if r["split"] == "validation"}
    val = [r for r in rows if r["sample_id"] in labels]
    if val:
        print(f"Validation ({len(val)} fenetres, exploratoire : le seuil ML y a ete choisi)")
        for col in ("baseline_alert", "ml_alert", "enriched_alert"):
            print(f"  {col:15}", metrics(val, labels, col))
