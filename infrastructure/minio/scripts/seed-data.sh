#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

for i in $(seq -w 1 10); do

    printf "CloudGuard - Internal user guide %s\n" "$i" |
        python3 scripts/mc_cloudguard.py pipe \
        "cloudguard/public/guide_${i}.txt"

    printf "CloudGuard - Fictional financial report %s\n" "$i" |
        python3 scripts/mc_cloudguard.py pipe \
        "cloudguard/finance/report_${i}.txt"

    printf "CloudGuard - Fictional security report %s\n" "$i" |
        python3 scripts/mc_cloudguard.py pipe \
        "cloudguard/confidentiel/security_${i}.txt"

done

echo "CloudGuard test data initialized."
