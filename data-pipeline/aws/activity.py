"""One bounded episode. Only touches this lab's synthetic objects."""
import json
import os
import random

ROOT = "lab/cloudguard/m2/"
WEIGHTS = {"review": 30, "batch": 25, "edit": 25, "wide_read": 8,
           "repeat_read": 6, "wide_edit": 6}
CASES = tuple(WEIGHTS)
UNUSUAL = frozenset(("wide_read", "repeat_read", "wide_edit"))


COLUMNS = {
    "finance": ("invoice", "cost_center", "amount_cents"),
    "hr": ("employee", "team", "leave_hours"),
    "confidential": ("project", "milestone", "progress_pct"),
    "backups": ("snapshot", "volume", "object_count"),
    "shared": ("ticket", "queue", "priority"),
}


def document(actor, index, version):
    """Synthetic CSV with a stable size tier and changing values per edit."""
    rng = random.Random(f"{actor}/{index}/{version}")
    columns = COLUMNS[actor]
    rows = [",".join(columns)]
    limit = {"finance": 500000, "hr": 160, "confidential": 100,
             "backups": 90000, "shared": 5}[actor]
    for j in range((16, 80, 320, 1024)[index % 4]):
        rows.append(f"LAB-{index:02}-{j:04},G{rng.randrange(8)},{rng.randint(1,limit)}")
    return ("\n".join(rows)+"\n").encode()


def choose(rng):
    return rng.choices(CASES, weights=list(WEIGHTS.values()))[0]


def run(client, ctx, case, rng, target=None, actor="shared"):
    if case not in CASES + ("seed",):
        raise ValueError("unknown case")
    pool = list(range(12))
    rng.shuffle(pool)
    n = rng.randint(4, 10)
    width = {"review": rng.randint(2, 5), "batch": rng.randint(4, 10),
             "edit": rng.randint(1, 5), "wide_edit": rng.randint(4, 10), "wide_read": rng.randint(5, 12),
             "repeat_read": rng.randint(1, 3), "seed": 12}[case]
    ids = pool if case == "seed" else rng.choices(pool[:width], k=n)
    if case in ("batch", "wide_read", "wide_edit"):
        ids = pool[:min(width, n)] + ids[min(width, n):]
    # Same write-count distribution for both edit intents. Only the
    # working set differs. No case-specific markers in keys or payloads.
    writes = set()
    if case in ("edit", "wide_edit"):
        writes = set(rng.sample(range(n), rng.randint(1, n-1)))
    rows = []
    for index, i in enumerate(ids):
        if ctx.get_remaining_time_in_millis() < 2500:
            raise TimeoutError("incomplete episode")
        args = dict(Bucket=target or os.environ["TARGET"], ExpectedBucketOwner=os.environ["OWNER"],
                    Key=ROOT + f"doc-{i:02}.csv")
        if case == "seed" or index in writes:
            resp = client.put_object(**args, Body=document(actor, i, f"{ctx.aws_request_id}/{index}"),
                                     ContentType="text/csv")
            op = "PutObject"
        else:
            resp = client.get_object(**args)
            with resp["Body"] as body:
                body.read(65536)
            op = "GetObject"
        rows.append([resp["ResponseMetadata"]["RequestId"], op])
    return dict(episode=ctx.aws_request_id, case=case, requests=rows)


def simulate(event, context, rng, sts, writer, make_client):
    actors = json.loads(os.environ["ACTORS"])
    roles = json.loads(os.environ["ROLES"])
    if set(event) - {"actor", "case"}:
        raise ValueError("unexpected input")
    actor = event.get("actor") or rng.choice(sorted(actors))
    case = event.get("case") or choose(rng)
    if actor not in actors or case not in (*CASES, "seed"):
        raise ValueError("unknown lab actor or case")
    auth = sts.assume_role(RoleArn=roles[actor], RoleSessionName="m2-"+context.aws_request_id,
                           DurationSeconds=900)["Credentials"]
    manifest = run(make_client(auth), context, case, rng, actors[actor], actor)
    manifest["actor"] = actor
    writer.put_object(Bucket=os.environ["TRUTH"], Key="labels/m2/"+context.aws_request_id+".json",
                      ExpectedBucketOwner=os.environ["OWNER"], ContentType="application/json",
                      Body=json.dumps(manifest).encode())
    return manifest


def handler(event, context):
    import boto3
    from botocore.config import Config
    config = Config(connect_timeout=1, read_timeout=2, retries={"total_max_attempts":1})

    def scoped(c):
        return boto3.client("s3", config=config, aws_access_key_id=c["AccessKeyId"],
                            aws_secret_access_key=c["SecretAccessKey"], aws_session_token=c["SessionToken"])

    return simulate(event, context, random.SystemRandom(), boto3.client("sts", config=config),
                    boto3.client("s3", config=config), scoped)
