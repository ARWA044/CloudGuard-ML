"""Test de bout en bout sur un VRAI gestionnaire Wazuh 4.14.12 (conteneur officiel).

Concu pour GitHub Actions : rien ne tourne sur l'ordinateur du membre 4.
Sans Indexer ni Dashboard : preuves prises dans archives.json et alerts.json.
"""
import json
import os
import shutil
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE / "scripts"), str(HERE / "tests")]

from common import BASELINE_RULES, DATASET, DEV, ML_RULE, RULES, read_jsonl  # noqa: E402
from test_integration import SURICATA  # noqa: E402
from rule_simulator import Rules  # noqa: E402

IMAGE = "wazuh/wazuh-manager:4.14.12"
NAME = "cloudguard-wazuh-test"
OUT = Path(os.environ.get("EVIDENCE_DIR", "evidence")).resolve()
LOGS = OUT / "input"
PY = sys.executable
TIMEOUT = int(os.environ.get("WAIT_SECONDS", "300"))


def sh(*args, check=True, **kw):
    return subprocess.run([str(a) for a in args], check=check, text=True, capture_output=True, **kw)


def inside(*args, **kw):
    return sh("docker", "exec", "-i", NAME, *args, **kw)


def wait(label, test):
    end = time.monotonic() + TIMEOUT
    while time.monotonic() < end:
        if test():
            print(f"[OK] {label}", flush=True)
            return
        time.sleep(3)
    print(sh("docker", "logs", "--tail", "80", NAME, check=False).stdout)
    print(inside("tail", "-n", "80", "/var/ossec/logs/ossec.log", check=False).stdout)
    raise SystemExit(f"[ECHEC] {label} : delai de {TIMEOUT} s depasse")


def wazuh_json(name):
    """Lit archives.json ou alerts.json ; ignore une derniere ligne incomplete."""
    text = inside("cat", f"/var/ossec/logs/{name}/{name}.json", check=False).stdout
    for line in text.splitlines():
        try:
            yield json.loads(line)
        except json.JSONDecodeError:
            pass


def archived(filename):
    return sum(a.get("location", "").endswith("/" + filename) for a in wazuh_json("archives"))


def send(filename, records, batch=250):
    """Ajoute les lignes par lots et attend l'archivage de chaque lot.

    La file de wazuh-logcollector est limitee a 1024 messages : un envoi massif
    perd des lignes (constate le 28/12/2026 avec 2010 lignes d'un coup).
    """
    target = LOGS / filename
    count = archived(filename)
    for i in range(0, len(records), batch):
        part = records[i:i + batch]
        with target.open("a", encoding="utf-8", newline="\n") as f:
            f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in part)
        count += len(part)
        wait(f"{filename} : {i + len(part)}/{len(records)} evenements archives par Wazuh",
             lambda: archived(filename) >= count)


def save(name):
    path = OUT / f"{name}.json"
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for r in wazuh_json(name):
            if "/cloudguard/" in r.get("location", ""):
                f.write(json.dumps(r, separators=(",", ":")) + "\n")
    return path


def script(name, *args):
    r = sh(PY, HERE / "scripts" / name, *args, check=False)
    print(r.stdout, r.stderr, flush=True)
    if r.returncode:
        raise SystemExit(f"[ECHEC] {name}")
    return r.stdout


def start_container():
    """Gestionnaire Wazuh seul, sans Indexer ni Dashboard."""
    print(f"Demarrage de {IMAGE}", flush=True)
    r = sh("docker", "run", "-d", "--name", NAME, "--hostname", "wazuh.manager",
           "-v", f"{LOGS}:/var/log/cloudguard:ro", "-v", f"{HERE}:/cloudguard:ro",
           "-v", f"{HERE / 'ci' / '10-cloudguard.sh'}:/entrypoint-scripts/10-cloudguard.sh:ro",
           IMAGE, check=False)
    if r.returncode:
        raise SystemExit("[ECHEC] docker run : " + r.stderr)


def main(start=start_container, scope="gestionnaire Wazuh seul. Indexer, Dashboard et lecture S3 native non testes ici."):
    if OUT.exists():
        shutil.rmtree(OUT)
    LOGS.mkdir(parents=True)
    for n in ("cloudtrail.jsonl", "windows.jsonl", "ml-predictions.jsonl"):
        (LOGS / n).touch()

    start()

    def ready():
        log = inside("cat", "/var/ossec/logs/ossec.log", check=False).stdout
        return "Analyzing file: '/var/log/cloudguard/ml-predictions.jsonl'" in log
    wait("Wazuh demarre et surveille les trois fichiers", ready)
    time.sleep(5)

    check = inside("/var/ossec/bin/wazuh-analysisd", "-t", check=False)
    (OUT / "rules-check.txt").write_text(check.stdout + check.stderr, encoding="utf-8")
    if check.returncode:
        raise SystemExit("[ECHEC] regles refusees par Wazuh :\n" + check.stdout + check.stderr)
    print("[OK] regles et configuration acceptees par wazuh-analysisd -t", flush=True)

    # Etape 1 : journaux bruts, puis fenetres construites depuis les ARCHIVES Wazuh
    raw = list(read_jsonl(DEV / "cloudtrail_dev.jsonl"))
    send("cloudtrail.jsonl", raw)
    archives = save("archives")
    windows, preds = OUT / "windows.jsonl", OUT / "ml-predictions.jsonl"
    script("build_windows.py", "--events", archives, "--out", windows)
    script("send_predictions.py", "--windows", windows, "--out", preds)

    # Etape 2 : les 55 fenetres de test, sans label (regles et modele deja figes)
    test_windows, test_preds = OUT / "test-windows.jsonl", OUT / "test-predictions.jsonl"
    script("build_windows.py", "--features-csv", DATASET / "test_features.csv", "--out", test_windows)
    script("send_predictions.py", "--windows", test_windows, "--out", test_preds)

    sent = []
    for name, paths in (("windows.jsonl", (windows, test_windows)),
                        ("ml-predictions.jsonl", (preds, test_preds))):
        records = [r for p in paths for r in read_jsonl(p)]
        send(name, records)
        sent += records

    # Etape 3 : les alertes reelles doivent etre exactement les alertes attendues
    rules = Rules(SURICATA, RULES.read_text(encoding="utf-8"))
    expected = sorted((rules.evaluate(r)[0], r["window_id"]) for r in sent if rules.evaluate(r)[1] >= 3)
    ours = BASELINE_RULES | {ML_RULE}

    def real():
        return sorted((a["rule"]["id"], a["data"]["window_id"]) for a in wazuh_json("alerts")
                      if a["rule"]["id"] in ours)
    end = time.monotonic() + TIMEOUT
    while len(real()) < len(expected) and time.monotonic() < end:
        time.sleep(3)
    got = real()
    print(f"Alertes : {len(got)} reelles, {len(expected)} attendues", flush=True)
    if got != expected:
        a, e = Counter(got), Counter(expected)
        print("Manquantes par regle :", Counter(r for r, _ in (e - a).elements()), list((e - a))[:5])
        print("En trop par regle :", Counter(r for r, _ in (a - e).elements()), list((a - e))[:5])
        save("alerts"), save("archives")
        rules_seen = Counter((x["data"].get("event_type"), (x.get("rule") or {}).get("id"))
                             for x in wazuh_json("archives") if "/cloudguard/" in x.get("location", ""))
        print("Regle finale par type dans les archives :", dict(rules_seen))
        raise SystemExit("[ECHEC] les alertes reelles different des alertes attendues")
    print("[OK] alertes reelles identiques aux alertes attendues", flush=True)

    archives, alerts = save("archives"), save("alerts")
    common = ("--alerts", alerts, "--archives", archives)
    dev = script("export_alerts.py", "--windows", windows, *common, "--out", OUT / "wazuh_dev_results.csv")
    test = script("export_alerts.py", "--windows", test_windows, *common, "--out", OUT / "wazuh_test_results.csv")
    traced = script("trace_alert.py", "--windows", windows, *common, "--all")
    (OUT / "trace-example.json").write_text(
        "\n".join(script("trace_alert.py", "--windows", windows, *common).splitlines()) + "\n", encoding="utf-8")

    # Cas positif et cas negatif montres avec l'outil officiel wazuh-logtest
    records = list(read_jsonl(preds))
    cases = [next(r for r in records if r["prediction"] == v) for v in (1, 0)]
    demo = inside("/var/ossec/bin/wazuh-logtest", check=False,
                  input="".join(json.dumps(c, separators=(",", ":")) + "\n" for c in cases))
    (OUT / "logtest-positive-negative.txt").write_text(demo.stdout + demo.stderr, encoding="utf-8")
    print("--- wazuh-logtest : cas positif puis cas negatif ---\n" + demo.stdout + demo.stderr, flush=True)

    version = inside("/var/ossec/bin/wazuh-control", "info", check=False).stdout
    report = (f"# Preuve d'execution Wazuh\n\nDate UTC : {datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}\n\n"
              f"Image : {IMAGE}\n\n```\n{version}```\n\n"
              f"- {len(raw)} journaux CloudTrail (jeu assaini du membre 2) archives\n"
              f"- {len(expected)} alertes reelles, identiques aux alertes attendues\n"
              f"- {traced}\n## Developpement\n\n```\n{dev}```\n\n## Test (labels prives, non fournis)\n\n```\n{test}```\n\n"
              f"Perimetre : {scope}\n")
    (OUT / "REPORT.md").write_text(report, encoding="utf-8")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(report)
    print(report)


if __name__ == "__main__":
    try:
        main()
    finally:
        sh("docker", "rm", "-f", NAME, check=False)
