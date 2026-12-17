import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS=Path(__file__).resolve().parents[1]/'scripts'
sys.path.insert(0,str(SCRIPTS))
from stream_minio_audit import existing_ids,forward_once
from export_ml_handoff import export, make_window_id
from minio_to_canonical import normalize


def raw(request, timestamp, user='manager', bucket='confidentiel', obj='cg-lab-01.bin', code=200):
    return {'version':'1','deploymentid':'labtest','requestID':request,'time':timestamp,
            'accessKey':user,'remotehost':'127.0.0.1:50000',
            'api':{'name':'GetObject','bucket':bucket,'object':obj,'statusCode':code,'tx':65536},
            'requestHeader':{'Authorization':'SECRET:DO_NOT_COPY'}}

class StreamAndHandoff(unittest.TestCase):
    def test_idempotent_stream_redacts_secret_and_handles_partial(self):
        with tempfile.TemporaryDirectory() as t:
            d=Path(t);src=d/'raw.jsonl';dst=d/'wazuh.jsonl';cur=d/'cursor.json'
            one=json.dumps(raw('abc','2026-12-17T10:00:10Z'))
            src.write_bytes((one+'\n'+one[:18]).encode())
            seen=existing_ids(dst)
            self.assertEqual(forward_once(src,dst,cur,seen), (1,0,1))
            self.assertNotIn('SECRET',dst.read_text())
            with src.open('ab') as f:f.write((one[18:]+'\n').encode())
            seen=existing_ids(dst)
            self.assertEqual(forward_once(src,dst,cur,seen),(0,1,0))
            self.assertEqual(len(dst.read_text().splitlines()),1)
            self.assertEqual(forward_once(src,dst,cur,existing_ids(dst)),(0,0,0))

    def test_export_keeps_labels_separate(self):
        with tempfile.TemporaryDirectory() as t:
            d=Path(t);src=d/'raw.jsonl';m=d/'manifest.csv'
            src.write_text(json.dumps(raw('abc','2026-12-17T10:00:10Z'))+'\n',encoding='utf-8')
            with m.open('w',newline='',encoding='utf-8') as f:
                w=csv.DictWriter(f,['request_id','user','bucket','object','operation','label','scenario_id','episode_id']);w.writeheader()
                w.writerow(dict(request_id='abc',user='manager',bucket='confidentiel',object='cg-lab-01.bin',operation='GetObject',label='1',scenario_id='sensitive_burst',episode_id='episode-1'))
            report=export(src,m,d/'ml',mode='collect')
            self.assertEqual(report['matched_events'],1)
            self.assertEqual(report['labeled_groups'],1)
            ev=(d/'ml/events.jsonl').read_text()
            self.assertNotIn('SECRET',ev)
            self.assertNotIn('"label"',ev)
            self.assertIn('window_start_utc',(d/'ml/windows_features.csv').read_text())
            with (d/'ml/windows_features.csv').open(newline='') as f:
                feature = next(csv.DictReader(f))
            with (d/'ml/windows_ground_truth.csv').open(newline='') as f:
                target = next(csv.DictReader(f))
            expected = make_window_id('2026-12-17T10:00:00Z', 'manager')
            self.assertEqual(feature['window_id'], expected)
            self.assertEqual(target['window_id'], expected)
            self.assertEqual(feature['user'], target['user'])
            self.assertEqual(feature['window_start_utc'], target['window_start_utc'])
            self.assertNotIn('label', feature)
            canonical=d/'canonical.jsonl'
            canonical.write_text(json.dumps(normalize(raw('abc','2026-12-17T10:00:10Z')))+'\\n',encoding='utf-8')
            replay=export(canonical,m,d/'replay',mode='collect',input_kind='canonical')
            self.assertEqual(replay['matched_events'],1)
            with (d/'replay/windows_features.csv').open(newline='') as f:
                self.assertEqual(next(csv.DictReader(f)),feature)

            export(src,m,d/'smoke',mode='smoke')
            with (d/'smoke/episodes_ground_truth.csv').open(newline='') as f:
                self.assertEqual(len(next(csv.reader(f))),4) # no duplicated episode_id column

if __name__=='__main__':unittest.main()
