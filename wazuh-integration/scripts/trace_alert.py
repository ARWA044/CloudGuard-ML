"""Remonte d'une alerte Wazuh a sa fenetre puis aux journaux CloudTrail bruts."""
import argparse
import json

from common import BASELINE_RULES, ML_RULE, read_jsonl


def trace(alert, windows, archives):
    wid = alert["data"]["window_id"]
    window = next(w for w in windows if w["window_id"] == wid)
    wanted = set(window.get("event_ids") or [])
    raw = {}
    for a in archives:
        d = a.get("data") or {}
        d = d.get("aws", d)
        if d.get("eventID") in wanted:
            raw[d["eventID"]] = {
                "wazuh_archive_id": a.get("id"), "eventID": d["eventID"],
                "requestID": d["requestID"], "eventTime": d["eventTime"],
                "eventName": d["eventName"],
                "object": d["requestParameters"]["bucketName"] + "/" + d["requestParameters"]["key"]}
    if set(raw) != wanted:
        raise ValueError(f"{len(wanted - set(raw))} journaux bruts introuvables pour {wid}")
    return {"alert_id": alert["id"], "rule_id": alert["rule"]["id"], "level": alert["rule"]["level"],
            "description": alert["rule"]["description"], "window": window,
            "raw_events": sorted(raw.values(), key=lambda r: (r["eventTime"], r["eventID"]))}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--alerts", required=True)
    p.add_argument("--windows", required=True)
    p.add_argument("--archives", required=True)
    p.add_argument("--window-id", help="par defaut : la premiere alerte de chaque type")
    p.add_argument("--all", action="store_true", help="verifie toutes les alertes")
    a = p.parse_args()
    windows, archives = list(read_jsonl(a.windows)), list(read_jsonl(a.archives))
    known = {w["window_id"] for w in windows if w.get("event_ids")}
    alerts = [x for x in read_jsonl(a.alerts)
              if str(x["rule"]["id"]) in BASELINE_RULES | {ML_RULE} and x["data"]["window_id"] in known]
    if a.all:
        for x in alerts:
            trace(x, windows, archives)
        print(f"{len(alerts)} alertes tracees jusqu'aux journaux bruts")
    else:
        if a.window_id:
            chosen = [x for x in alerts if x["data"]["window_id"] == a.window_id]
        else:
            chosen = [next((x for x in alerts if (str(x["rule"]["id"]) == ML_RULE) == ml), None) for ml in (False, True)]
        for x in filter(None, chosen):
            print(json.dumps(trace(x, windows, archives), indent=2, ensure_ascii=False))
