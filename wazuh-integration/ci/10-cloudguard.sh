#!/bin/bash
# Execute par l'image officielle avant le demarrage de Wazuh (/entrypoint-scripts).
set -euo pipefail
CONF=/var/ossec/etc/ossec.conf
install -o root -g wazuh -m 660 /cloudguard/rules/local_rules.xml /var/ossec/etc/rules/local_rules.xml
sed -i 's#<logall_json>no</logall_json>#<logall_json>yes</logall_json>#' "$CONF"
# Banc de test sans Indexer : le scan de vulnerabilites est inutile ici.
sed -i '/<vulnerability-detection>/,/<\/vulnerability-detection>/ s#<enabled>yes</enabled>#<enabled>no</enabled>#' "$CONF"
grep -q '/var/log/cloudguard/windows.jsonl' "$CONF" || cat /cloudguard/config/ossec-cloudguard.xml >> "$CONF"
grep -q '<logall_json>yes</logall_json>' "$CONF"
echo "CloudGuard: configuration appliquee"
