"""Wazuh complet (Manager, Indexer, Dashboard 4.14.12) : indexation et tableau de bord.

Reprend le test de run_wazuh.py, puis verifie que tout est indexe, refait
l'extraction depuis l'Indexer et cree le tableau de bord. Pour GitHub Actions.
WAZUH_DOCKER : dossier single-node du depot officiel wazuh-docker, certificats generes.
"""
import json
import os
import subprocess
import time
from pathlib import Path

import run_wazuh as rw
from common import read_csv, read_jsonl
from indexer_api import dashboard, indexer

STACK = Path(os.environ["WAZUH_DOCKER"]).resolve()
OVERRIDE = STACK / "cloudguard.override.yml"


def compose(*args):
    r = subprocess.run(["docker", "compose", "-f", str(STACK / "docker-compose.yml"), "-f", str(OVERRIDE), *args],
                       text=True, capture_output=True, cwd=STACK)
    if r.returncode:
        raise RuntimeError(f"docker compose {' '.join(args)} : {r.stderr[-1500:]}")
    return r.stdout


def until(label, test, seconds=300):
    end, last = time.monotonic() + seconds, None
    while time.monotonic() < end:
        try:
            last = test()
            if last is True:
                print(f"[OK] {label}", flush=True)
                return
        except Exception as e:  # service pas encore pret
            last = repr(e)[:300]
        time.sleep(4)
    raise SystemExit(f"[ECHEC] {label} : {last}")


def start():
    OVERRIDE.write_text(json.dumps({"services": {"wazuh.manager": {"volumes": [
        f"{rw.LOGS}:/var/log/cloudguard:ro", f"{rw.HERE}:/cloudguard:ro",
        f"{rw.HERE / 'ci' / '10-cloudguard.sh'}:/entrypoint-scripts/10-cloudguard.sh:ro"]}}}))
    env = json.loads(compose("config", "--format", "json"))["services"]["wazuh.dashboard"]["environment"]
    os.environ["WAZUH_INDEXER_USER"] = env["INDEXER_USERNAME"]
    os.environ["WAZUH_INDEXER_PASSWORD"] = env["INDEXER_PASSWORD"]  # valeur de demonstration, machine jetable

    compose("up", "-d", "wazuh.indexer")
    until("Wazuh Indexer pret", lambda: indexer("GET", "/_cluster/health")["status"] in ("green", "yellow"))
    # Avant toute indexation : dates et nombres types, sinon tout serait du texte.
    template = json.loads((rw.HERE / "dashboard" / "index-template.json").read_text())
    indexer("PUT", "/_template/cloudguard", template)
    compose("up", "-d", "wazuh.manager")
    rw.NAME = compose("ps", "-q", "wazuh.manager").strip()


def indexed(kind, field, value):
    return indexer("POST", f"/wazuh-{kind}-4.x-*/_count", {"query": {"term": {field: value}}})["count"]


def main():
    rw.main(start, "Wazuh complet (Manager, Indexer, Dashboard). Lecture S3 native non testee.")
    out = rw.OUT
    alerts = sum(a["rule"]["id"] in rw.BASELINE_RULES | {rw.ML_RULE} for a in read_jsonl(out / "alerts.json"))
    logs = "/var/log/cloudguard/"
    wanted = {("archives", "location", logs + "cloudtrail.jsonl"): 2010,
              ("archives", "location", logs + "windows.jsonl"): 340,
              ("archives", "location", logs + "ml-predictions.jsonl"): 340,
              ("alerts", "rule.groups", "cloudguard"): alerts}
    counts = {}

    def complete():
        counts.update({k: indexed(*k) for k in wanted})
        return counts == wanted or str(counts)
    until("Indexer : 2010 journaux, 340 fenetres, 340 predictions et " + str(alerts) + " alertes indexes", complete)

    # La meme chaine, mais depuis l'Indexer : resultats identiques exiges.
    for kind in ("archives", "alerts"):
        rw.script("extract_indexer.py", kind, "--out", out / f"indexer-{kind}.jsonl")
    rw.script("build_windows.py", "--events", out / "indexer-archives.jsonl", "--out", out / "indexer-windows.jsonl")
    if list(read_jsonl(out / "indexer-windows.jsonl")) != list(read_jsonl(out / "windows.jsonl")):
        raise SystemExit("[ECHEC] fenetres differentes depuis l'Indexer")
    source = ("--windows", out / "windows.jsonl", "--alerts", out / "indexer-alerts.jsonl",
              "--archives", out / "indexer-archives.jsonl")
    rw.script("export_alerts.py", *source, "--out", out / "indexer_dev_results.csv")
    if read_csv(out / "indexer_dev_results.csv") != read_csv(out / "wazuh_dev_results.csv"):
        raise SystemExit("[ECHEC] decisions differentes depuis l'Indexer")
    rw.script("trace_alert.py", *source, "--all")
    print("[OK] fenetres, decisions et traces identiques depuis l'Indexer", flush=True)

    compose("up", "-d", "wazuh.dashboard")  # lie au Manager, donc lance en dernier
    until("Wazuh Dashboard pret", lambda: '"overall"' in dashboard("GET", "/api/status"))
    rw.script("create_dashboard.py")


if __name__ == "__main__":
    main()
