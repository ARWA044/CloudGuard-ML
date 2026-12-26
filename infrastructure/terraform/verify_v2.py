"""Tests des garde-fous en mémoire. Aucun appel AWS."""
import unittest, json, copy
import infra as i

class Checks(unittest.TestCase):
    def setUp(self):
        self.opts=i.soc.config("audit")
        self.doc={"variables":{k:{"value":v} for k,v in self.opts.items()},"resource_changes":[]}
    def row(self,addr,action="create",before=None,after=None):
        self.doc["resource_changes"].append({"mode":"managed","type":addr.split(".")[-2],"address":addr,
            "change":{"actions":[action],"before":before,"after":after or {}}})
    def test_base(self):
        for a in i.BASE:self.row(a,after={"permissions_boundary":"arn:aws:iam::"+i.ACC+":policy/CloudGuardV2Boundary"})
        self.assertEqual(len(i.guard(self.doc,self.opts,"base")),28)
    def test_deletion(self):
        self.row(next(iter(i.BASE)),"delete")
        with self.assertRaises(SystemExit): i.guard(self.doc,self.opts,"base")
    def test_personas(self):
        self.row('module.cg_audit[0].aws_iam_role.business["FinanceRole"]')
        with self.assertRaises(SystemExit): i.guard(self.doc,self.opts,"base")
    def test_role(self):
        self.row(i.V+'aws_iam_role.technical["process"]')
        with self.assertRaises(SystemExit): i.guard(self.doc,self.opts,"base")
    def test_scheduler(self):
        self.row(i.V+'aws_scheduler_schedule.sample[0]',after={"state":"ENABLED"})
        with self.assertRaises(SystemExit):i.guard(self.doc,self.opts,"wiring")
    def test_drift(self):
        self.doc["resource_drift"]=[{"change":{"actions":["update"]}}]
        with self.assertRaises(SystemExit):i.guard(self.doc,self.opts,"base")
    def test_trail(self):
        before=dict(name="cloudguard-dev-objects",enable_logging=True,enable_log_file_validation=True,s3_bucket_name=i.RAW,
          event_selector=[dict(read_write_type="All",include_management_events=False,data_resource=[dict(
            type="AWS::S3::Object",values=["arn:aws:s3:::cloudguard-dev-"+v+"-7fcfe4cc85777ddf/" for v in ["shared","backups","hr","finance","confidential"]])])])
        after=copy.deepcopy(before)
        after.update(is_multi_region_trail=True,include_global_service_events=True)
        after["event_selector"][0]["include_management_events"]=True
        self.row(i.T,"update",before,after)
        i.guard(self.doc,self.opts,"monitoring")
        with self.assertRaises(SystemExit):i.guard(self.doc,self.opts,"base")
        after["enable_logging"]=False
        with self.assertRaises(SystemExit):i.guard(self.doc,self.opts,"monitoring")
    def test_policies(self):
        files=list((i.HOME/"access-v2").glob("*.json"))
        self.assertGreaterEqual(len(files),10)
        for f in files:
            doc=json.loads(f.read_text())
            self.assertNotIn(i.BUCKET,str(doc))
            for s in doc["Statement"]:
                for action in ([s["Action"]] if isinstance(s["Action"],str) else s["Action"]):
                    self.assertNotIn("*",action)
                    self.assertNotIn("Delete",action)
                    if action=="iam:PutRolePolicy":self.assertIn("iam:PermissionsBoundary",s["Condition"]["StringEquals"])
                    if action=="iam:PassRole":self.assertIn("iam:PassedToService",s["Condition"]["StringEquals"])
if __name__=="__main__": unittest.main()
