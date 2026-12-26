"""Read-only Wazuh archive export from a trusted SOC workstation."""
import argparse
import getpass
import json
from pathlib import Path
from urllib.parse import urlsplit
import requests

p = argparse.ArgumentParser()
for arg in ("url","user","ca","start","end","output"):
    p.add_argument(arg)
a = p.parse_args()
url = a.url.rstrip("/")
if urlsplit(url).scheme!="https" or urlsplit(url).username:
    raise ValueError("Provide HTTPS indexer URL without credentials")
s = requests.Session()
s.auth = (a.user,getpass.getpass("Indexer password: "))
s.verify = a.ca
fields = ["eventSource","eventName","eventID","requestID","eventTime","errorCode",
          "requestParameters.key","requestParameters.bucketName","userIdentity.arn",
          "userIdentity.sessionContext.sessionIssuer.arn","userIdentity.principalId",
          "additionalEventData.bytesTransferredIn","additionalEventData.bytesTransferredOut"]
q = {"size":500,"sort":["_doc"],"_source":["data.aws."+f for f in fields],
     "query":{"bool":{"filter":[{"range":{"timestamp":{"gte":a.start,"lt":a.end}}},
                                {"match_phrase":{"data.aws.eventSource":"s3.amazonaws.com"}}]}}}

def post(path,body):
    r = s.post(url+path,json=body,timeout=60,allow_redirects=False)
    r.raise_for_status()
    page = r.json()
    if page.get("timed_out") or page["_shards"]["failed"]:
        raise RuntimeError("Partial results")
    return page

dest = Path(a.output)
dest.parent.mkdir(parents=True,exist_ok=True)
if dest.exists():
    raise FileExistsError(dest)
tmp = dest.with_suffix(".partial")
scroll = None
count = 0
try:
    with tmp.open("x",encoding="utf-8") as f:
        page = post("/wazuh-archives-*/_search?scroll=2m",q)
        while True:
            scroll = page["_scroll_id"]
            hits = page["hits"]["hits"]
            if not hits:
                break
            for h in hits:
                aws = h["_source"]["data"]["aws"]
                if ((aws.get("requestParameters") or {}).get("key") or "").startswith("lab/cloudguard/m2/"):
                    f.write(json.dumps(h["_source"])+"\n")
                    count += 1
            page = post("/_search/scroll",{"scroll":"2m","scroll_id":scroll})
    if not count:
        raise ValueError("No lab events. Check time range, archive indexing and field names.")
    tmp.rename(dest)
    print(count,"archive hits")
finally:
    if scroll:
        s.delete(url+"/_search/scroll",json={"scroll_id":[scroll]},timeout=15,allow_redirects=False)
