"""One bounded episode. Only touches this lab's synthetic objects."""
import os
import random

ROOT = "lab/cloudguard/m2/"
CASES = ("review", "batch", "edit", "wide_read", "repeat_read")


def run(client, ctx, case, rng):
    if case not in CASES + ("seed",):
        raise ValueError("unknown case")
    pool = list(range(12))
    rng.shuffle(pool)
    n = rng.randint(4, 10)
    width = {"review": rng.randint(2, 5), "batch": rng.randint(4, 10),
             "edit": rng.randint(1, 4), "wide_read": rng.randint(5, 12),
             "repeat_read": rng.randint(1, 3), "seed": 12}[case]
    ids = pool if case == "seed" else rng.choices(pool[:width], k=n)
    if case in ("batch", "wide_read"):
        ids = pool[:min(width, n)] + ids[min(width, n):]
    rows = []
    for i in ids:
        if ctx.get_remaining_time_in_millis() < 2500:
            raise TimeoutError("incomplete episode")
        args = dict(Bucket=os.environ["TARGET"], ExpectedBucketOwner=os.environ["OWNER"],
                    Key=ROOT + f"doc-{i:02}.txt")
        if case == "seed" or (case == "edit" and rng.random() < .5):
            resp = client.put_object(**args, Body=b"fictional\n" * (100 + 100*i))
            op = "PutObject"
        else:
            resp = client.get_object(**args)
            with resp["Body"] as body:
                body.read(16384)
            op = "GetObject"
        rows.append([resp["ResponseMetadata"]["RequestId"], op])
    return dict(episode=ctx.aws_request_id, case=case, requests=rows)


def handler(event, context):
    import boto3
    from botocore.config import Config
    rng = random.SystemRandom()
    client = boto3.client("s3", config=Config(connect_timeout=1, read_timeout=2,
                                              retries={"total_max_attempts": 1}))
    return run(client, context, event.get("case", rng.choice(CASES)), rng)
