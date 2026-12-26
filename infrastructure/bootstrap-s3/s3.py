"""Préparer le bucket ou migrer le réseau sur demande explicite. Aucun apply."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

SETUP = Path(__file__).resolve().parent
NETWORK = SETUP.parent / "terraform"
REGION = "eu-west-1"
PROFILE = "cloudguard-tf"
TEMPLATE = (SETUP / "backend.tf.example").read_text()
BUCKET = re.search(r'bucket\s*=\s*"([^"]+)"', TEMPLATE)[1]
KEY = re.search(r'key\s*=\s*"([^"]+)"', TEMPLATE)[1]
EXPECTED = {
    "aws_vpc.cloudguard", "aws_subnet.pilot", "aws_internet_gateway.cloudguard",
    "aws_route_table.pilot", "aws_route_table_association.pilot",
    "aws_security_group.pilot", "aws_vpc_security_group_egress_rule.https",
}


def require(ok, message):
    if not ok:
        raise SystemExit("Arrêt. " + message)


def terraform(root, *args, capture=False):
    result = subprocess.run(["terraform", "-chdir=" + str(root), *args],
                            text=True, stdout=subprocess.PIPE if capture else None,
                            check=True)
    return result.stdout.strip() if capture else None


def aws(*args):
    cmd = ["aws", "--profile", PROFILE, "--region", REGION, "--output", "json",
           "--no-cli-pager", *args]
    return json.loads(subprocess.check_output(cmd, text=True))


def cached():
    meta = NETWORK / ".terraform/terraform.tfstate"
    if not meta.exists():
        return {}
    return json.loads(meta.read_text()).get("backend") or {}


def source():
    kind = cached().get("type")
    require(kind in (None, "local"), "Un backend est déjà configuré (" + str(kind) +
            "). Aucun deuxième bucket à créer. Vérifie le backend existant.")
    require(not (NETWORK / "backend.tf").exists(), "backend.tf existe déjà. Vérifie la configuration.")
    require(not any(re.search(r'\bbackend\s+"', p.read_text()) for p in NETWORK.glob("*.tf")),
            "Une déclaration de backend existe déjà. Aucune modification.")
    require((NETWORK / "terraform.tfstate").is_file(), "Aucun état local du réseau dans ce dépôt.")
    require(terraform(NETWORK, "workspace", "show", capture=True) == "default",
            "Cet outil attend le workspace default.")
    ws = NETWORK / "terraform.tfstate.d"
    require(not ws.exists() or not any(ws.iterdir()), "Plusieurs workspaces à vérifier.")
    listed = set(terraform(NETWORK, "state", "list", capture=True).splitlines())
    require(listed == EXPECTED, "La liste des ressources diffère des sept ressources prévues.")
    data = json.loads((NETWORK / "terraform.tfstate").read_text())
    attrs = next(r["instances"][0]["attributes"] for r in data["resources"]
                 if r["type"] == "aws_vpc" and r["name"] == "cloudguard")
    require(attrs["cidr_block"] == "10.42.0.0/16" and
            attrs["tags"].get("Name") == "cloudguard-dev-vpc", "Réseau inattendu.")
    acct = aws("sts", "get-caller-identity")["Account"]
    require(acct == attrs.get("owner_id"), "Le compte AWS diffère du propriétaire du VPC.")
    print("Réseau local vérifié : sept ressources, compte AWS correspondant au VPC.", flush=True)
    return acct, data


def backup():
    path = Path.home() / ".local/state/cloudguard-ml"
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="avant-s3-", dir=path))
    for source_dir, filename in [(NETWORK, "network.tfstate"), (SETUP, "bootstrap.tfstate")]:
        f = source_dir / "terraform.tfstate"
        if f.is_file():
            target = folder / filename
            target.write_bytes(f.read_bytes())
            require(target.read_bytes() == f.read_bytes(), "Copie locale incomplète.")
    print("Copie privée hors de Git :", folder, flush=True)


def plan():
    source()
    backup()
    terraform(SETUP, "fmt", "-check")
    terraform(SETUP, "init", "-input=false", "-lockfile=readonly", "-no-color")
    terraform(SETUP, "validate", "-no-color")
    terraform(SETUP, "plan", "-input=false", "-no-color")


def ids(state):
    return {(r["type"], r["name"], i["attributes"]["id"])
            for r in state["resources"] if r.get("mode") == "managed" for i in r["instances"]}


def migrate():
    account, before = source()
    require((SETUP / "terraform.tfstate").is_file(), "Aucun état du bucket dans bootstrap-s3.")
    require(terraform(SETUP, "output", "-raw", "state_bucket", capture=True) == BUCKET,
            "Le bucket du bootstrap ne correspond pas à la destination.")

    def s3(action, *args):
        return aws("s3api", action, "--bucket", BUCKET, "--expected-bucket-owner", account, *args)

    require(s3("get-bucket-location").get("LocationConstraint") in (REGION, "EU"),
            "Le bucket doit être en Irlande.")
    require(s3("get-bucket-versioning").get("Status") == "Enabled", "Versioning inactif.")
    block = s3("get-public-access-block")["PublicAccessBlockConfiguration"]
    require(all(block.get(k) is True for k in
                ["BlockPublicAcls","IgnorePublicAcls","BlockPublicPolicy","RestrictPublicBuckets"]),
            "Le blocage de l'accès public est incomplet.")
    rules = s3("get-bucket-encryption")["ServerSideEncryptionConfiguration"]["Rules"]
    require(any(r.get("ApplyServerSideEncryptionByDefault",{}).get("SSEAlgorithm") == "AES256"
                for r in rules), "Chiffrement SSE-S3 attendu.")
    history = s3("list-object-versions", "--prefix", KEY, "--no-paginate")
    require(not history.get("Versions") and not history.get("DeleteMarkers"),
            "La destination S3 ou son verrou a déjà un historique. Ne rien écraser.")
    backup()
    print("Une seule copie de l'état local du réseau vers S3 est prévue.", flush=True)
    print("Attendre 15 minutes après la première activation du versioning avant de copier.")
    require(input("Pour préparer cette migration, saisir MIGRER : ").strip() == "MIGRER",
            "Migration annulée avant toute modification du réseau.")
    backend = NETWORK / "backend.tf"
    with backend.open("x") as f:
        f.write(TEMPLATE)
    print("Terraform va demander la copie. Vérifie que la source est locale et la cible S3.", flush=True)
    terraform(NETWORK, "init", "-migrate-state", "-lockfile=readonly", "-no-color")
    remote = cached()
    config = remote.get("config") or {}
    require(remote.get("type") == "s3" and config.get("bucket") == BUCKET and
            config.get("key") == KEY and config.get("use_lockfile") is True,
            "Backend non confirmé. Ne pas appliquer le réseau.")
    after = json.loads(terraform(NETWORK, "state", "pull", capture=True))
    require(ids(before) == ids(after) and len(ids(after)) == 7,
            "Les sept identifiants du réseau ne sont pas confirmés. Ne pas appliquer.")
    print("État S3 vérifié : les sept identifiants sont inchangés.", flush=True)
    terraform(NETWORK, "plan", "-detailed-exitcode", "-input=false", "-no-color")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["plan","migrate"])
    action = parser.parse_args().action
    os.umask(0o077)
    require(not any(k.startswith("TF_CLI_ARGS") or k in ("TF_DATA_DIR","TF_WORKSPACE")
                    for k in os.environ), "Utiliser un terminal sans surcharge TF_CLI_ARGS, TF_DATA_DIR ou TF_WORKSPACE.")
    for var in ("AWS_ACCESS_KEY_ID","AWS_SECRET_ACCESS_KEY","AWS_SESSION_TOKEN","AWS_SECURITY_TOKEN"):
        os.environ.pop(var, None)
    os.environ.update(AWS_REGION=REGION, AWS_DEFAULT_REGION=REGION, AWS_PROFILE=PROFILE,
                      AWS_EC2_METADATA_DISABLED="true", CHECKPOINT_DISABLE="1")
    require(not any(k.startswith("AWS_ENDPOINT_URL") for k in os.environ),
            "Une URL AWS personnalisée est active. Vérifie que LocalStack est désactivé.")
    try:
        if action == "plan":
            plan()
        else:
            migrate()
    except (OSError, ValueError, KeyError, IndexError, StopIteration, subprocess.CalledProcessError, EOFError) as err:
        print("Étape interrompue (" + type(err).__name__ +
              "). Conserve les états et les sauvegardes. Ne lance pas apply sur le réseau.", file=sys.stderr)
        sys.exit(1)
