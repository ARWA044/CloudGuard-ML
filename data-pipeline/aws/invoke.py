"""Run once per scheduled slot using M2 temporary credentials."""
import argparse
import json
from pathlib import Path
import random
import boto3
from botocore.config import Config
from activity import CASES, choose

p = argparse.ArgumentParser()
p.add_argument("--actor", choices=["finance","hr","shared","backups","confidential"], required=True)
p.add_argument("--case", choices=CASES+("seed",))
args = p.parse_args()
case = args.case or choose(random.SystemRandom())
session = boto3.Session(region_name="eu-west-1")
r = session.client("lambda", config=Config(retries={"total_max_attempts":1})).invoke(
    FunctionName="cloudguard-dev-v2-activity", Payload=json.dumps({"case":case,"actor":args.actor}).encode())
if r.get("FunctionError"):
    raise RuntimeError("Incomplete episode. Inspect Lambda logs before continuing.")
data = r["Payload"].read()
episode = json.loads(data)["episode"]
folder = Path("private")
folder.mkdir(exist_ok=True)
path = folder/(episode+".json")
path.write_bytes(data)
print(case, args.actor, path)
