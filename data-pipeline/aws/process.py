"""S3 notification to normalized JSON Lines. Keep CloudTrail originals intact."""
import gzip
import hashlib
import json
import os
from datetime import datetime, timezone
from urllib.parse import unquote_plus


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def normalize(e):
    if e.get("eventSource") != "s3.amazonaws.com" or e.get("eventName") not in ("GetObject","PutObject","DeleteObject"):
        return None
    p = e.get("requestParameters") or {}
    u = e.get("userIdentity") or {}
    role = (u.get("sessionContext") or {}).get("sessionIssuer") or {}
    actor = role.get("arn") or u.get("arn") or u.get("principalId")
    if not actor or not p.get("bucketName") or not p.get("key"):
        return None
    ts = datetime.fromisoformat(e["eventTime"])
    if not ts.tzinfo or not e.get("requestID") or not e.get("eventID"):
        raise ValueError("missing event identity or timezone")
    extra = e.get("additionalEventData") or {}
    size = extra.get("bytesTransferredOut" if e["eventName"]=="GetObject" else "bytesTransferredIn")
    return dict(event_id=e["eventID"], request_id=e["requestID"],
                utc=ts.astimezone(timezone.utc).isoformat(), actor=digest(actor),
                bucket=digest(p["bucketName"]), obj=digest(p["bucketName"]+"/"+p["key"]),
                op=e["eventName"], error=bool(e.get("errorCode")),
                nbytes=int(size) if str(size).isdigit() else None)


def process(client, event):
    owner, raw, dest = (os.environ[x] for x in ("OWNER","RAW","DEST"))
    allowed = set(os.environ["ALLOWED"].split(","))
    count = 0
    for notification in event["Records"]:
        s = notification["s3"]
        key = unquote_plus(s["object"]["key"])
        if (s["bucket"]["name"] != raw or not key.startswith(f"AWSLogs/{owner}/CloudTrail/eu-west-1/")
                or not key.endswith(".json.gz") or raw == dest):
            raise ValueError("invalid source")
        stream = client.get_object(Bucket=raw, Key=key, ExpectedBucketOwner=owner)["Body"]
        with stream as body, gzip.GzipFile(fileobj=body) as gz:
            data = gz.read(16777217)
            if len(data)>16777216:
                raise ValueError("file exceeds pilot limit")
        rows = {}
        for e in json.loads(data)["Records"]:
            if e.get("awsRegion") != "eu-west-1" or (e.get("requestParameters") or {}).get("bucketName") not in allowed:
                continue
            row = normalize(e)
            if row:
                rows[row["event_id"]] = row
        if rows:
            client.put_object(Bucket=dest, ExpectedBucketOwner=owner,
                              Key="events/"+digest(key)+".jsonl",
                              Body="".join(json.dumps(r)+"\n" for r in rows.values()).encode())
        count += len(rows)
    return {"normalized":count}


def handler(event, context):
    import boto3
    return process(boto3.client("s3"), event)
