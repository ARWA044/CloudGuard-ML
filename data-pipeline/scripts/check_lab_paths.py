"""Read-only diagnostic for one-checkout Docker bind-mount consistency."""
import json, subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
expected={
  "cloudguard-audit-collector":ROOT/"data-pipeline",
  "cloudguard-wazuh-wazuh.manager-1":ROOT/"infrastructure/shared/logs",
}
for name, needed in expected.items():
    try:
        result=subprocess.run(["docker","inspect",name],capture_output=True,text=True,check=True)
        mounts=json.loads(result.stdout)[0].get("Mounts",[])
    except (OSError,subprocess.CalledProcessError,ValueError,IndexError):
        print(f"[FAIL] {name}: unavailable; check Docker and container names")
        continue
    expected_path=str(needed.resolve()).replace("\\","/").lower().rstrip("/")
    found=[m for m in mounts if m.get("Type")=="bind" and str(m.get("Source","")).replace("\\","/").lower().rstrip("/")==expected_path]
    if found: print(f"[OK] {name}: mount uses this checkout")
    else:
        print(f"[MISMATCH] {name}: no bind mount for {needed}")
        print("  Existing bind sources:", [m.get("Source") for m in mounts if m.get("Type")=="bind"])
        print("  Use the checkout already bound to the running container, or explicitly reconfigure the deployment.")
