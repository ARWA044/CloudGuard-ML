
import json
from datetime import datetime, timezone
import os
import subprocess
from pathlib import Path

REPORTS = Path("reports")

BASELINE = Path(
    "infrastructure/security/trivy-baseline.json"
)

IMAGES = [
    "wazuh-manager",
    "wazuh-indexer",
    "wazuh-dashboard",
    "minio",
    "minio-client"
]

FIELDS = (
    "image",
    "target",
    "type",
    "package",
    "installed_version",
    "cve"
)

current = set()

print("=" * 65)
print("CLOUDGUARD - SECURITY QUALITY GATE")
print("=" * 65)

for image in IMAGES:

    report = REPORTS / f"{image}.json"

    if not report.is_file():
        raise SystemExit(
            f"[ERROR] Missing report: {report}"
        )

    data = json.loads(report.read_text())

    results = data.get("Results")

    if not isinstance(results, list) or not results:
        raise SystemExit(
            f"[ERROR] Invalid scan results: {report}"
        )

    high = 0
    critical = 0

    for result in results:

        for vulnerability in result.get("Vulnerabilities") or []:

            severity = vulnerability.get("Severity")

            if severity == "HIGH":
                high += 1

            if severity != "CRITICAL":
                continue

            critical += 1

            finding = (
                image,
                result.get("Target", ""),
                result.get("Type", ""),
                vulnerability["PkgName"],
                vulnerability["InstalledVersion"],
                vulnerability["VulnerabilityID"]
            )

            current.add(finding)

    print(
        f"[SCAN] {image:<20} "
        f"HIGH={high:<5} CRITICAL={critical}"
    )

candidate = {
    "schema_version": 1,
    "source_run": os.environ.get("GITHUB_RUN_ID", "local"),
    "source_commit": os.environ.get("GITHUB_SHA", "local"),
    "findings": [
        dict(zip(FIELDS, item))
        for item in sorted(current)
    ]
}

(REPORTS / "baseline-candidate.json").write_text(
    json.dumps(candidate, indent=2) + "\n"
)

print()
print(f"Current critical findings: {len(current)}")

base_sha = os.environ.get("BASE_SHA", "")

if base_sha:

    result = subprocess.run(
        ["git", "show", f"{base_sha}:{BASELINE}"],
        text=True,
        capture_output=True
    )

    if result.returncode != 0:
        raise SystemExit(
            "[FAIL] Approved baseline missing from base branch"
        )

    baseline_data = json.loads(result.stdout)

else:

    if not BASELINE.is_file():

        print("[FAIL] Approved baseline not found")
        print("[INFO] Baseline candidate generated")
        print("[INFO] Review and approve it before continuing")

        raise SystemExit(1)

    baseline_data = json.loads(BASELINE.read_text())

if baseline_data.get("schema_version") != 1:
    raise SystemExit("[ERROR] Invalid baseline schema")

previous = {
    tuple(item[field] for field in FIELDS)
    for item in baseline_data["findings"]
}

EXCEPTIONS = Path(
    "infrastructure/security/security-exceptions.json"
)

approved = set()
today = datetime.now(timezone.utc).date()

if base_sha:
    result = subprocess.run(
        ["git", "show", f"{base_sha}:{EXCEPTIONS}"],
        text=True,
        capture_output=True
    )
    if result.returncode == 0:
        data = json.loads(result.stdout)

        if data.get("schema_version") != 1:
            raise SystemExit("[ERROR] Invalid exceptions schema")

        for item in data["exceptions"]:
            if item.get("status") != "approved":
                continue

            expiry = datetime.strptime(
                item["expires"], "%Y-%m-%d"
            ).date()

            if today >= expiry:
                print(f"[EXPIRED] {item['cve']}")
                continue

            approved.add(tuple(item[field] for field in FIELDS))

accepted = (current - previous) & approved

for finding in sorted(accepted):
    print(f"[WARNING] Temporary exception: {finding[-1]}")

new_findings = current - previous - approved
known_findings = current & previous
absent_findings = previous - current

print(f"Baseline critical findings: {len(previous)}")
print(f"Known critical findings: {len(known_findings)}")
print(f"New critical findings: {len(new_findings)}")
print(f"No longer detected: {len(absent_findings)}")

print()

if new_findings:

    for finding in sorted(new_findings):

        image, target, kind, package, version, cve = finding

        print(
            f"[NEW CRITICAL] {image} | "
            f"{package} | {version} | {cve} | {target}"
        )

    print()
    print("[FAIL] Security Quality Gate rejected")

    raise SystemExit(1)

print("[PASS] No unapproved new critical vulnerabilities detected")
print("[PASS] Security Quality Gate completed")

raise SystemExit(0)
