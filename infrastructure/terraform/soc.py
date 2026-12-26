#!/usr/bin/env python3
"""Assistant WSL Terraform. Un plan ne crée aucune ressource AWS."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
SETTINGS = HERE / "soc.auto.tfvars.json"
NET = {
    "aws_vpc.cloudguard", "aws_internet_gateway.cloudguard", "aws_subnet.pilot",
    "aws_route_table.pilot", "aws_route_table_association.pilot",
    "aws_security_group.pilot", "aws_vpc_security_group_egress_rule.https"
}
PREFIXES = ("module.cg_soc[0].", "module.cg_audit[0].")
MODES = {
    "audit": (False, True, "m7i-flex.xlarge"),
    "soc": (True, False, "m7i-flex.xlarge"),
    "both": (True, True, "m7i-flex.xlarge"),
    "small-test": (True, False, "m7i-flex.large")
}

def stop(message):
    raise SystemExit(message)

def run(*argv, cwd=HERE, capture=False):
    result = subprocess.run(argv, cwd=cwd, check=True, text=True,
                            stdout=subprocess.PIPE if capture else None)
    return result.stdout.strip() if capture else None

def init(path, offline=False):
    cmd = ["terraform", "init", "-input=false", "-lockfile=readonly", "-no-color"]
    if offline:
        cmd.append("-backend=false")
        mirror = HERE / ".terraform/providers"
        if (mirror / "registry.terraform.io/hashicorp/aws").is_dir():
            cmd.append("-plugin-dir=" + str(mirror))
    run(*cmd, cwd=path)

def checks(tmp):
    base = tmp / "check"
    base.mkdir()
    for name in ("versions.tf", "network.tf", "addressing.tf", "security.tf",
                 ".terraform.lock.hcl", "soc.tf", "tests/network.tftest.hcl",
                 "tests/soc.tftest.hcl"):
        (base / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(HERE / name, base / name)
    for module in ("cloudguard_soc", "cloudguard_audit"):
        src = HERE / "modules" / module
        for f in src.rglob("*"):
            if f.is_file() and f.suffix in (".tf",".hcl",".tftpl") and ".terraform" not in f.parts:
                dest = base / f.relative_to(HERE)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(f,dest)
    run("terraform","fmt","-check","-recursive","-diff",cwd=base)
    for sub in (base, base / "modules/cloudguard_soc"):
        if sub != base:
            shutil.copyfile(base / ".terraform.lock.hcl",sub / ".terraform.lock.hcl")
        init(sub, offline=True)
        run("terraform","validate","-no-color",cwd=sub)
        run("terraform","test","-no-color",cwd=sub)
    print("Validation et tests terminés sur une copie, sans backend AWS.")

def config(mode):
    soc,audit,flavor = MODES[mode]
    return dict(soc_enabled=soc, soc_audit_enabled=audit,
                soc_instance_type=flavor, soc_hours=8)

def check_state(addresses, settings):
    missing = NET - addresses
    if missing:
        stop("Réseau incomplet ou mauvais état. Arrêt. Vérifier le backend S3.")
    for key,prefix in zip(("soc_enabled","soc_audit_enabled"), PREFIXES):
        if not settings[key] and any(a.startswith(prefix) for a in addresses):
            stop("Ce mode désactiverait un module existant. Choisir both.")
    if any(a not in NET and not a.startswith(PREFIXES) for a in addresses):
        stop("Ressources imprévues dans cet état. Relecture manuelle nécessaire.")

def guard(plan, settings):
    if plan.get("errored") or plan.get("complete") is False:
        stop("Plan incomplet.")
    for k,v in settings.items():
        if plan.get("variables",{}).get(k,{}).get("value") != v:
            stop("Options du plan inattendues.")
    for r in plan.get("resource_changes",[]):
        if r["mode"] != "managed":
            continue
        actions = r["change"]["actions"]
        if actions != ["no-op"] and (actions != ["create"] or not r["address"].startswith(PREFIXES)):
            stop("Changement bloqué par sécurité : " + r["address"] + " " + str(actions))
    if any(d["change"]["actions"] != ["no-op"] for d in plan.get("resource_drift", [])):
        stop("Dérive détectée. Vérifier le plan avant de continuer.")
    if not settings["soc_enabled"]:
        return
    instances = [r for r in plan["resource_changes"] if r["mode"] == "managed"
                 and r["type"] == "aws_instance"]
    if len(instances) != 1:
        stop("Instance manquante ou en surnombre.")
    ec2 = instances[0]["change"]["after"]
    if (ec2.get("associate_public_ip_address") is not False
            or ec2.get("instance_type") != settings["soc_instance_type"]
            or ec2["root_block_device"][0].get("encrypted") is not True
            or ec2["metadata_options"][0].get("http_tokens") != "required"):
        stop("Configuration EC2 non conforme.")

def main():
    os.umask(0o077)
    os.environ["CHECKPOINT_DISABLE"]="1"
    os.environ["AWS_EC2_METADATA_DISABLED"]="true"
    if any(k.startswith("TF_CLI_ARGS") or k in ("TF_DATA_DIR","TF_WORKSPACE") for k in os.environ):
        stop("Désactiver les surcharges TF_CLI_ARGS, TF_DATA_DIR ou TF_WORKSPACE.")
    args=sys.argv[1:]
    with tempfile.TemporaryDirectory(prefix="cloudguard-soc-") as work:
        tmp=pathlib.Path(work)
        if args == ["check"]:
            return checks(tmp)
        if len(args) != 2 or args[0] not in ("plan","deploy") or args[1] not in MODES:
            stop("Usage : soc.py check | soc.py plan|deploy audit|soc|both|small-test")
        action,mode=args
        if not (HERE/"backend.tf").is_file():
            stop("Backend S3 introuvable. Ne pas créer de second état.")
        if os.getenv("AWS_REGION", "eu-west-1") != "eu-west-1":
            stop("Sélectionner eu-west-1.")
        if any(k.startswith("AWS_ENDPOINT_URL") for k in os.environ):
            stop("Désactiver les URL AWS personnalisées.")
        os.environ.update(AWS_REGION="eu-west-1",AWS_DEFAULT_REGION="eu-west-1",
                          AWS_IGNORE_CONFIGURED_ENDPOINT_URLS="true",AWS_PAGER="")
        os.environ.setdefault("AWS_PROFILE","cloudguard-tf")
        print("Profil AWS :",os.environ["AWS_PROFILE"],"— région eu-west-1",flush=True)
        arn=run("aws","sts","get-caller-identity","--query","Arn","--output","text",capture=True)
        if arn.endswith(":root") or not arn.startswith("arn:aws:"):
            stop("Utiliser un rôle ou une identité IAM autorisée.")
        init(HERE)
        meta=json.loads((HERE/".terraform/terraform.tfstate").read_text())["backend"]
        if (meta["type"] != "s3" or meta["config"].get("region") != "eu-west-1" or
            meta["config"].get("key") != "cloudguard/dev/network/terraform.tfstate" or
            not meta["config"].get("use_lockfile")):
            stop("Backend, clé, région ou verrouillage S3 inattendu.")
        if run("terraform","workspace","show",capture=True) != "default":
            stop("Utiliser le workspace default du pilote.")
        run("terraform","validate","-no-color")
        options=config(mode)
        check_state(set(run("terraform","state","list",capture=True).splitlines()),options)
        opts=tmp/"mode.tfvars.json"
        opts.write_text(json.dumps(options,indent=2)+"\n")
        plan=tmp/"soc.tfplan"
        run("terraform","plan","-input=false","-lock-timeout=60s",
            "-var-file="+str(opts),"-out="+str(plan))
        obj=json.loads(run("terraform","show","-json",str(plan),capture=True))
        guard(obj,options)
        if action=="plan":
            print("Fin de la prévisualisation. Aucun apply. Plan temporaire supprimé en sortie.")
            return
        print("Des frais sont possibles, même une fois EC2 arrêtée.")
        print("Vérifier le compte dans la console et le plan ci-dessus. Mode :", mode)
        if input("Pour appliquer ce plan, retaper DEPLOY "+mode+" : ") != "DEPLOY "+mode:
            stop("Annulé.")
        # Enregistrer les options même si AWS n'applique ensuite qu'une partie du plan.
        if SETTINGS.is_symlink():
            stop("Lien symbolique inattendu.")
        if SETTINGS.exists():
            old=json.loads(SETTINGS.read_text())
            if old not in [config(k) for k in MODES]:
                stop("Paramètres personnalisés détectés. Aucun écrasement.")
        with tempfile.NamedTemporaryFile(mode="w",dir=HERE,delete=False,suffix=".tfvars.json") as h:
            h.write(opts.read_text())
        os.replace(h.name,SETTINGS)
        run("terraform","apply","-lock-timeout=60s",str(plan))

if __name__=="__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        stop("Commande interrompue. Vérifier l’erreur ci-dessus. Code "+str(e.returncode))
    except (OSError,ValueError,KeyError,IndexError,EOFError) as e:
        stop("Vérification interrompue : "+str(e))
