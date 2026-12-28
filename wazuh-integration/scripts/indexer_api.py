"""Acces HTTPS a Wazuh Indexer et Wazuh Dashboard (bibliotheque standard).

Variables d'environnement, jamais de secret dans le code :
  WAZUH_INDEXER_USER, WAZUH_INDEXER_PASSWORD, WAZUH_CA_CERT (root-ca.pem)
  WAZUH_INDEXER_URL   (defaut https://wazuh.indexer:9200)
  WAZUH_DASHBOARD_URL (defaut https://wazuh.dashboard)
Le certificat est verifie : ces deux noms doivent pointer vers la machine.
"""
import base64
import json
import os
import ssl
import urllib.error
import urllib.request


def call(base, method, path, body=None):
    auth = f"{os.environ['WAZUH_INDEXER_USER']}:{os.environ['WAZUH_INDEXER_PASSWORD']}"
    request = urllib.request.Request(
        base + path, method=method, data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": "Basic " + base64.b64encode(auth.encode()).decode(),
                 "Content-Type": "application/json", "osd-xsrf": "true"})
    context = ssl.create_default_context(cafile=os.environ["WAZUH_CA_CERT"])
    try:
        with urllib.request.urlopen(request, context=context, timeout=60) as r:
            return r.read().decode()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {path} : HTTP {e.code} {e.read().decode()[:600]}") from e


def indexer(method, path, body=None):
    return json.loads(call(os.getenv("WAZUH_INDEXER_URL", "https://wazuh.indexer:9200"), method, path, body))


def dashboard(method, path, body=None):
    return call(os.getenv("WAZUH_DASHBOARD_URL", "https://wazuh.dashboard"), method, path, body)
