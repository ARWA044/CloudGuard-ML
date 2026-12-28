"""Captures d'ecran du tableau de bord (Playwright, machine jetable de GitHub Actions)."""
import json
import os
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "report" / "captures"
URL = "https://wazuh.dashboard"
stack = Path(os.environ["WAZUH_DOCKER"])
env = json.loads(subprocess.check_output(["docker", "compose", "config", "--format", "json"], cwd=stack))[
    "services"]["wazuh.dashboard"]["environment"]


def discover(index, query, columns):
    return (f"{URL}/app/data-explorer/discover#?_a=(discover:(columns:!({columns}),isDirty:!f,sort:!()),"
            f"metadata:(indexPattern:{index},view:discover))&_g=(filters:!(),time:(from:now-7d,to:now))"
            f"&_q=(filters:!(),query:(language:kuery,query:'{query}'))")


with sync_playwright() as p:
    page = p.chromium.launch().new_context(ignore_https_errors=True, viewport={"width": 1600, "height": 1000}).new_page()
    page.goto(URL + "/app/login", timeout=120000)
    page.fill('[data-test-subj="user-name"]', env["INDEXER_USERNAME"], timeout=120000)
    page.fill('[data-test-subj="password"]', env["INDEXER_PASSWORD"])
    page.click('[data-test-subj="submit"]')
    page.wait_for_url(lambda u: "login" not in u, timeout=120000)
    page.wait_for_timeout(8000)
    OUT.mkdir(parents=True, exist_ok=True)
    failed = 0
    for name, url, height in (
            ("dashboard-cloudguard", URL + "/app/dashboards#/view/cloudguard", 1900),
            ("alertes-ml", discover("cg-alerts", "rule.groups:cloudguard_ml",
                                    "rule.id,rule.description,data.risk_score"), 1000),
            ("journaux-archives", discover("cg-archives", 'data.eventSource:"s3.amazonaws.com"',
                                           "data.eventName,data.requestParameters.bucketName,data.eventID"), 1000)):
        try:
            page.set_viewport_size({"width": 1600, "height": height})
            page.goto(url, timeout=120000)
            page.reload()
            page.wait_for_timeout(25000)
            page.screenshot(path=OUT / f"{name}.png")
            print("[OK] capture", name, page.title())
        except Exception as e:
            failed += 1
            print("[ECHEC] capture", name, e)
sys.exit(bool(failed))
