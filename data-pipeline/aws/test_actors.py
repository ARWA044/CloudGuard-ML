import json
import os
import random
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from activity import simulate

class Actors(unittest.TestCase):
    def setUp(self):
        self.actors = {a:"bucket-"+a for a in ["finance","hr","shared","confidential","backups"]}
        self.roles = {a:"role-"+a for a in self.actors}
        env = patch.dict(os.environ, ACTORS=json.dumps(self.actors), ROLES=json.dumps(self.roles),
                         TRUST="unused", OWNER="123", TRUTH="truth")
        env.start()
        self.addCleanup(env.stop)
        self.sts,self.writer,self.client = MagicMock(),MagicMock(),MagicMock()
        self.client.put_object.return_value={"ResponseMetadata":{"RequestId":"req"}}
        self.ctx=SimpleNamespace(aws_request_id="sample", get_remaining_time_in_millis=lambda:14000)

    def call(self,event):
        return simulate(event,self.ctx,random.Random(1),self.sts,self.writer,lambda c:self.client)

    def test_all_actors(self):
        for actor in self.actors:
            self.client.reset_mock()
            result=self.call({"actor":actor,"case":"seed"})
            self.assertEqual(self.sts.assume_role.call_args.kwargs["RoleArn"],self.roles[actor])
            self.assertEqual(self.client.put_object.call_count,12)
            for call in self.client.put_object.call_args_list:
                self.assertEqual(call.kwargs["Bucket"],self.actors[actor])
                self.assertTrue(call.kwargs["Key"].startswith("lab/cloudguard/m2/"))
            truth=self.writer.put_object.call_args.kwargs
            self.assertEqual((truth["Bucket"],truth["Key"]),("truth","labels/m2/sample.json"))
            self.assertEqual(json.loads(truth["Body"]),result)

    def test_reject_overrides(self):
        for event in ({"actor":"admin"},{"bucket":"override"},{"case":"other"}):
            with self.assertRaises(ValueError):
                self.call(event)
        self.sts.assume_role.assert_not_called()

    def test_no_truth_after_failure(self):
        self.client.put_object.side_effect=RuntimeError()
        with self.assertRaises(RuntimeError):
            self.call({"case":"seed"})
        self.writer.put_object.assert_not_called()

class Documents(unittest.TestCase):
    def test_csv(self):
        from activity import COLUMNS, document
        for actor, columns in COLUMNS.items():
            sizes = set()
            for i in range(12):
                body = document(actor, i, "first")
                rows = body.decode().splitlines()
                self.assertEqual(rows[0], ",".join(columns))
                self.assertTrue(all(len(row.split(",")) == 3 for row in rows))
                self.assertLess(len(body), 65536)
                sizes.add(len(rows))
            self.assertEqual(len(sizes), 4)

    def test_revision(self):
        from activity import document
        a = document("hr", 2, "one")
        b = document("hr", 2, "two")
        self.assertNotEqual(a,b)
        self.assertEqual(len(a.splitlines()),len(b.splitlines()))
