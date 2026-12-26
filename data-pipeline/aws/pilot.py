"""CloudGuard M2 coverage pilot. Preview by default. Run once with --run."""
import argparse
import os
import json
import random
import subprocess
import time
from pathlib import Path

ACTORS = "finance hr shared confidential backups".split()
CASES = "review batch edit wide_read repeat_read wide_edit".split()
ACCOUNT = "643220021754"
AWS = ["aws", "--profile", "cloudguard-admin", "--region", "eu-west-1", "--no-cli-pager", "--output", "json"]
DIR = Path(__file__).resolve().parent / "private" / "coverage01"


def plan():
    rng = random.Random(20261226)
    columns = [rng.sample(CASES, len(CASES)) for _ in ACTORS]
    for row in zip(*columns):
        pairs = list(zip(ACTORS, row))
        rng.shuffle(pairs)
        yield pairs


def aws(*args):
    command = AWS + list(args)
    result = subprocess.run(command, check=True, capture_output=True, text=True,
                            env=dict(os.environ, AWS_MAX_ATTEMPTS="1"))
    return json.loads(result.stdout)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", action="store_true")
    args = p.parse_args()
    for i, pairs in enumerate(plan(), 1):
        print(i, *[f"{a}/{c}" for a,c in pairs])
    if not args.run:
        print("Preview only. No AWS calls.")
        return
    identity = aws("sts", "get-caller-identity")
    if identity["Arn"] != f"arn:aws:iam::{ACCOUNT}:user/cloudguard-admin":
        raise SystemExit("Unexpected identity")
    if aws("scheduler","get-schedule","--name","cloudguard-dev-v2-sample")["State"] != "DISABLED":
        raise SystemExit("Schedule already active")
    DIR.mkdir(parents=True,exist_ok=False)
    start = (int(time.time())//300+1)*300
    for i,pairs in enumerate(plan()):
        slot = start + i*300
        print("Waiting for",time.strftime("%H:%M:%S UTC",time.gmtime(slot+30)),flush=True)
        time.sleep(max(0,slot+30-time.time()))
        for a,c in pairs:
            if not slot <= time.time() < slot+260:
                raise SystemExit("Missed slot. Check saved episodes before continuing.")
            dest = DIR / f"{i+1}-{a}.json"
            payload = DIR / "input.tmp"
            payload.write_bytes(json.dumps(dict(actor=a,case=c)).encode())
            meta = aws("lambda","invoke","--function-name","cloudguard-dev-v2-activity",
                       "--payload","fileb://"+str(payload),str(dest))
            payload.unlink()
            if meta.get("FunctionError") or meta.get("StatusCode") != 200:
                raise SystemExit(f"Stopped. Inspect {dest} privately.")
            m = json.loads(dest.read_bytes())
            if m["actor"] != a or m["case"] != c or not m["requests"]:
                raise SystemExit("Unexpected manifest")
            print(i+1,a,c,len(m["requests"]),m["episode"],flush=True)
    print("Finished. Check processed logs and Wazuh before scaling.")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as err:
        raise SystemExit(err.stderr)
