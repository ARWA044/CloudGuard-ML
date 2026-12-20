import importlib.util
import unittest
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / 'scripts' / 'minio_to_canonical.py'
spec = importlib.util.spec_from_file_location('minio_to_canonical', PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class MinioAdapterTests(unittest.TestCase):
    def test_get_object_redacts_headers(self):
        raw = {
            'deploymentid': 'deployment', 'requestID': 'REQ123',
            'time': '2026-12-17T08:59:15.18697526Z', 'accessKey': 'employee',
            'remotehost': '172.30.0.3', 'requestHeader': {'Authorization': 'SECRET'},
            'api': {'name': 'GetObject', 'bucket': 'public', 'object': 'guide_01.txt',
                    'tx': 37, 'statusCode': 200}
        }
        normalized = module.normalize(raw)
        self.assertEqual(normalized['bytes_transferred'], 37)
        self.assertEqual(normalized['event_id'], 'deployment_REQ123')
        self.assertNotIn('Authorization', str(normalized))
        self.assertEqual(normalized['timestamp'], '2026-12-17T08:59:15.186975Z')

    def test_failed_request_has_zero_bytes(self):
        raw = {'requestID': 'REQ', 'time': '2026-12-17T08:59:15Z',
               'accessKey':'external-user','remotehost':'172.30.0.3',
               'api':{'name':'GetObject','bucket':'confidentiel','object':'security_01.txt',
                      'tx':15,'statusCode':403}}
        x=module.normalize(raw)
        self.assertEqual(x['status'],'failure')
        self.assertEqual(x['bytes_transferred'],0)

    def test_admin_request_ignored(self):
        self.assertIsNone(module.normalize({'api':{'name':'SetConfigKV'}}))

if __name__ == '__main__':
    unittest.main()
