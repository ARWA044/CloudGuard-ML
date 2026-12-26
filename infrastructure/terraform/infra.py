"""Extension contrôlée du pilote CloudGuard-ML. Aucun déploiement implicite."""
import sys
sys.dont_write_bytecode = True
import os, json, subprocess, tempfile, pathlib, zipfile, copy, shutil
import soc

HOME = pathlib.Path(__file__).resolve().parent
AUD = HOME / "modules/cloudguard_audit"
DIR = AUD / "v2"
ACC = "643220021754"
BUCKET = "cloudguard-ml-tfstate-28ffd3ac4437b8886a37"
RAW = "cloudguard-dev-raw-logs-7fcfe4cc85777ddf"
V = "module.cg_audit[0].module.v2."
T = "module.cg_audit[0].aws_cloudtrail.objects"
MON = AUD/"management_override.tf"
BASE = {V+x for x in ["aws_athena_workgroup.lab","aws_glue_catalog_database.lab"]}
for sub in ["processed","ml","ground-truth"]:
    for typ in ["aws_s3_bucket.lake","aws_s3_bucket_public_access_block.private","aws_s3_bucket_policy.tls",
                "aws_s3_bucket_versioning.lake","aws_s3_bucket_server_side_encryption_configuration.lake",
                "aws_s3_bucket_lifecycle_configuration.lake"]:
        BASE.add(f'{V}{typ}["{sub}"]')
for job in ["process","activity","timer"]:
    BASE.update(f'{V}{r}.technical["{job}"]' for r in ["aws_iam_role","aws_iam_role_policy"])
    if job!="timer":
        BASE.add(f'{V}aws_cloudwatch_log_group.fn["{job}"]')
WIRES = {V+x for x in ['aws_lambda_function.fn["activity"]','aws_lambda_function.fn["process"]',
          'aws_lambda_permission.delivery[0]','aws_s3_bucket_notification.delivery[0]','aws_scheduler_schedule.sample[0]']}

def need(value,msg):
    if not value:
        raise SystemExit(msg)

def files_ok():
    need(not (AUD/"business_roles.tf").exists(),"Mettre business_roles.tf de côté avant le plan.")
    for p in (HOME/"access-v2").glob("*.json"):
        doc=json.loads(p.read_text())
        need(doc["Version"]=="2012-10-17" and doc["Statement"],"Politique invalide "+p.name)
    zips=[DIR/"code"/(stem+".zip") for stem in ["activity","process"]]
    if any(z.exists() for z in zips):
        for z in zips:
            need(z.is_file() and not z.is_symlink() and z.stat().st_size<50*1024**2,"Deux archives Lambda de moins de 50 Mio attendues.")
            with zipfile.ZipFile(z) as bundle:
                need(z.stem+".py" in bundle.namelist(),"Entrée manquante dans "+z.name)
        return True
    return False

def check():
    soc.run(sys.executable,"-B","verify_v2.py")
    files_ok()
    soc.run("terraform","fmt","-recursive","-check","-diff",str(AUD/"v2"))
    soc.run("terraform","fmt","-check","v2-output.tf")
    with tempfile.TemporaryDirectory() as d:
        soc.checks(pathlib.Path(d))
        temp = pathlib.Path(d)/"check"
        shutil.copyfile(HOME/"v2-output.tf",temp/"v2-output.tf")
        shutil.copyfile(HOME/"tests/v2.tftest.hcl",temp/"tests/v2.tftest.hcl")
        soc.run("terraform","validate","-no-color",cwd=temp)
        soc.run("terraform","test","-filter=tests/v2.tftest.hcl","-no-color",cwd=temp)

def query(*args):
    return json.loads(soc.run("aws",*args,"--output","json",capture=True).strip() or "{}")

def validate_trail(before,after):
    expected=copy.deepcopy(before)
    need(len(expected["event_selector"])==1 and expected["enable_logging"] and expected["enable_log_file_validation"]
         and expected["s3_bucket_name"]==RAW and expected["name"]=="cloudguard-dev-objects","Trail inattendu")
    sel=expected["event_selector"][0]
    need(sel["read_write_type"]=="All" and len(sel["data_resource"])==1,"Sélecteur inattendu")
    data=sel["data_resource"][0]
    need(data["type"]=="AWS::S3::Object" and set(data["values"])=={
        "arn:aws:s3:::cloudguard-dev-"+s+"-7fcfe4cc85777ddf/" for s in ("shared","backups","hr","finance","confidential")},"Sources S3 inattendues")
    expected.update(is_multi_region_trail=True,include_global_service_events=True)
    sel["include_management_events"]=True
    need(expected==after,"Le plan modifie aussi d’autres paramètres du trail. Arrêt.")

ACTORS = ("shared","hr","finance","backups","confidential")
SIM = {V+"aws_iam_role.runner[0]":"runner"}
for key in (*ACTORS,"runner"):
    for kind in ("aws_iam_policy.sim","aws_iam_role_policy_attachment.sim"):
        SIM[f'{V}{kind}["{key}"]']=key
    if key!="runner":
        SIM[f'{V}aws_iam_role.actor["{key}"]']=key

def guard(obj,settings,stage):
    checked=copy.deepcopy(obj)
    added=set()
    for row in checked["resource_changes"]:
        if row["mode"]!="managed": continue
        address=row["address"]
        diff=row["change"]
        if diff["actions"]==["no-op"]:continue
        if stage=="monitoring" and address==T and diff["actions"]==["update"]:
            validate_trail(diff["before"],diff["after"])
            # Cette seule mise à jour a été vérifiée champ par champ. Le plan sauvegardé reste intact.
            diff["actions"]=["no-op"]
            continue
        need(diff["actions"]==["create"],"Modification ou destruction bloquée : "+address)
        ok=((stage=="base" and address in BASE) or (stage=="wiring" and address in WIRES)
            or (stage=="simulation" and (address in SIM or address in WIRES))
            or (stage=="pilot" and address.startswith("module.cg_soc[0].")))
        need(ok,"Création hors étape : "+address)
        added.add(address)
        if row["type"]=="aws_iam_role":
            boundary="arn:aws:iam::"+ACC+":policy/CloudGuardV2Boundary"
            if address in SIM:
                name="cloudguard-dev-v2-m2-"+SIM[address]
                need(diff["after"].get("name")==name and diff["after"].get("path")=="/cloudguard/m2/","Unexpected simulation role")
                boundary="arn:aws:iam::"+ACC+":policy/cloudguard/m2/"+name
            need(diff["after"].get("permissions_boundary")==boundary,"Limite IAM absente")
        if row["type"]=="aws_scheduler_schedule":
            need(diff["after"]["state"]=="DISABLED","Planification active interdite")
    soc.guard(checked,settings)
    return added

def main(args):
    os.umask(0o077)
    os.environ.update(CHECKPOINT_DISABLE="1",AWS_EC2_METADATA_DISABLED="true",AWS_PAGER="")
    if args==["check"]: return check()
    need(len(args)==2 and args[0] in ["plan","deploy"] and args[1] in ["base","pilot","monitoring","wiring","simulation"],
        "infra.py check | plan ou deploy suivi de base, pilot, monitoring, wiring ou simulation")
    action,stage=args
    wiring=files_ok()
    need(not any(k.startswith(("TF_CLI_ARGS","AWS_ENDPOINT_URL")) or k in ("TF_WORKSPACE","TF_DATA_DIR") for k in os.environ),"Surcharge CLI détectée.")
    os.environ.update(AWS_REGION="eu-west-1",AWS_DEFAULT_REGION="eu-west-1",AWS_IGNORE_CONFIGURED_ENDPOINT_URLS="true")
    os.environ.setdefault("AWS_PROFILE","cloudguard-tf")
    ident=query("sts","get-caller-identity")
    need(ident["Account"]==ACC and ident["Arn"].startswith(("arn:aws:iam::"+ACC+":user/","arn:aws:sts::"+ACC+":assumed-role/")),"Mauvais compte ou identité root.")
    need((HOME/"backend.tf").exists(),"Backend absent.")
    soc.init(HOME)
    backend=json.loads((HOME/".terraform/terraform.tfstate").read_text())["backend"]
    cfg=backend["config"]
    need(backend["type"]=="s3" and cfg["bucket"]==BUCKET and cfg["key"]=="cloudguard/dev/network/terraform.tfstate"
        and cfg["region"]=="eu-west-1" and cfg["use_lockfile"] and soc.run("terraform","workspace","show",capture=True).strip()=="default","Backend ou workspace différent. Arrêt.")
    state=set(soc.run("terraform","state","list",capture=True).splitlines())
    need(T in state and len([a for a in state if a.startswith("module.cg_audit[0].aws_s3_bucket.lab[")])==6,"Audit initial manquant.")
    need(not any(".business[" in a for a in state),"Rôles métier déjà gérés. Arrêt sans suppression.")
    if stage!="base":need(BASE<=state,"Terminer la base avant cette étape.")
    if stage=="monitoring" and not MON.exists():
        print("L’option de gestion doit être activée dans le dépôt. Voir INFRA-V2.md.")
        raise SystemExit(1)
    if stage in ("simulation","wiring"):need(wiring,"Les deux archives de l’équipe sont requises.")
    pilot=stage=="pilot" or any(a.startswith("module.cg_soc[0].") for a in state)
    params=soc.config("audit")
    if pilot:params.update(soc_enabled=True,soc_instance_type="m7i-flex.large")
    soc.check_state(state,params)
    if soc.SETTINGS.exists():
        old=json.loads(soc.SETTINGS.read_text())
        need(not soc.SETTINGS.is_symlink() and old in (soc.config("audit"),params),"Options SOC différentes. Arrêt.")
    soc.run("terraform","validate","-no-color")
    with tempfile.TemporaryDirectory(prefix="cg-v2-") as work:
        tmp=pathlib.Path(work)
        options=tmp/"stage.tfvars.json"
        options.write_text(json.dumps(params))
        plan=tmp/"stage.tfplan"
        soc.run("terraform","plan","-input=false","-lock-timeout=60s","-var-file="+str(options),"-out="+str(plan))
        obj=json.loads(soc.run("terraform","show","-json",str(plan),capture=True))
        added=guard(obj,params,stage)
        if action=="plan":
            print("Plan contrôlé. Aucune ressource déployée.")
            return
        if not added and not any(r["change"]["actions"]==["update"] for r in obj["resource_changes"] if r["mode"]=="managed"):
            print("Aucune modification à déployer.")
            return
        if V+"aws_s3_bucket_notification.delivery[0]" in added:
            conf=query("s3api","get-bucket-notification-configuration","--bucket",RAW,"--expected-bucket-owner",ACC)
            need(not conf,"Notification S3 déjà configurée. Aucune substitution autorisée.")
        if stage=="pilot":
            types=query("ec2","describe-instance-types","--instance-types","m7i-flex.large")
            need(types["InstanceTypes"][0].get("FreeTierEligible") is True,"Éligibilité non confirmée, arrêt.")
            print("Pilote uniquement. Deux endpoints et un volume restent facturables après arrêt de l’EC2.")
        if stage=="monitoring":print("Vérifier les autres trails du compte pour éviter des copies payantes.")
        print("Compte finissant par 1754, eu-west-1. Des crédits peuvent être consommés.")
        term="DEPLOY "+stage
        need(input("Après revue du plan, saisir "+term+" pour appliquer : ")==term,"Annulé")
        with tempfile.NamedTemporaryFile(mode="w",dir=HOME,delete=False) as fp:
            json.dump(params,fp)
        os.replace(fp.name,soc.SETTINGS)
        soc.run("terraform","apply","-lock-timeout=60s",str(plan))
        print("Déploiement terminé. Relancer le même mode en plan.")
if __name__=="__main__":
    try:main(sys.argv[1:])
    except (OSError,ValueError,KeyError,IndexError,EOFError,zipfile.BadZipFile,subprocess.CalledProcessError) as ex:
        raise SystemExit("Arrêt : "+str(ex))
