import unittest, random, gzip, io, json, tempfile, os
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from activity import run, CASES, UNUSUAL, WEIGHTS
from process import process
from export import export

class S3:
    def __init__(self):
        self.events = []
        self.objects = {}
        self.minute = 0

    def record(self, op, args):
        i = str(len(self.events))
        self.events.append(dict(eventID="e"+i,requestID=i,awsRegion="eu-west-1",
            eventSource="s3.amazonaws.com", eventName=op,
            eventTime=f"2026-12-01T12:{self.minute:02}:01Z",
            userIdentity={"arn":"test"}, requestParameters={"bucketName":args["Bucket"],"key":args["Key"]}))
        return {"ResponseMetadata":{"RequestId":i}}

    def put_object(self, **args):
        self.objects[args["Key"]] = args["Body"]
        if args["Bucket"]=="shared":
            return self.record("PutObject",args)

    def get_object(self, **args):
        r = self.record("GetObject",args) if args["Bucket"]=="shared" else {}
        return dict(r,Body=io.BytesIO(self.objects[args["Key"]]))


@patch.dict(os.environ,OWNER="123",TARGET="shared",RAW="raw",DEST="processed",ALLOWED="shared")
class Pipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name)/"result"

    def sample(self):
        self.s = S3()
        self.labels = []
        for i, case in enumerate(("seed",)+CASES):
            self.s.minute = i*5
            ctx = SimpleNamespace(aws_request_id=str(i), get_remaining_time_in_millis=lambda:12000)
            self.labels.append(run(self.s,ctx,case,random.Random(i)))
        self.hits = [{"_source":{"data":{"aws":e}}} for e in self.s.events]

    def test_handoff(self):
        self.sample()
        r = export(self.hits*2,self.labels,self.out)
        self.assertEqual(r["classes"],{0:3,1:3})
        self.assertNotIn("case",(self.out/"windows_features.csv").read_text())

    def test_missing(self):
        self.sample()
        self.assertEqual(export(self.hits[:-1],self.labels,self.out)["windows"],5)

    def test_boundary(self):
        self.sample()
        self.s.events[-1]["eventTime"]="2026-12-01T12:35:00Z"
        self.assertEqual(export(self.hits,self.labels,self.out)["windows"],5)

    def test_mixed(self):
        self.sample()
        for e in self.s.events:
            e["eventTime"]=e["eventTime"].replace("12:25","12:20")
        self.assertEqual(export(self.hits,self.labels,self.out)["windows"],4)

    def test_operation_overlap(self):
        self.sample()
        for case in ("edit", "wide_edit"):
            for seed in range(40):
                ctx = SimpleNamespace(aws_request_id="x", get_remaining_time_in_millis=lambda:12000)
                result = run(self.s, ctx, case, random.Random(seed))
                self.assertEqual({op for _,op in result["requests"]}, {"GetObject","PutObject"})
        self.assertEqual(sum(WEIGHTS.values()), 100)
        self.assertEqual(sum(WEIGHTS[c] for c in UNUSUAL), 20)

    def test_processing(self):
        self.sample()
        key="AWSLogs/123/CloudTrail/eu-west-1/test.json.gz"
        notification={"Records":[{"s3":{"bucket":{"name":"raw"},"object":{"key":key}}}]}
        self.s.objects[key]=gzip.compress(json.dumps({"Records":self.s.events*2+[{}]}).encode())
        for _ in range(2):
            self.assertEqual(process(self.s,notification)["normalized"],len(self.s.events))
        self.assertEqual(sum(k.startswith("events/") for k in self.s.objects),1)
        notification["Records"][0]["s3"]["bucket"]["name"]="wrong"
        with self.assertRaises(ValueError):
            process(self.s,notification)

if __name__=="__main__":
    unittest.main()
