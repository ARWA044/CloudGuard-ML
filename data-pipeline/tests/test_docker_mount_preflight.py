"""Regression checks: never accept containers mounted to a different checkout."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import cloudguard_pipeline as pipeline


class DockerMountPreflightTests(unittest.TestCase):
    def test_path_normalization_windows_and_docker_desktop(self):
        self.assertEqual(pipeline._host_path(r'C:\Users\PC\CloudGuard-ML\data-pipeline'),
                         'c:/users/pc/cloudguard-ml/data-pipeline')
        self.assertEqual(pipeline._host_path('/run/desktop/mnt/host/c/Users/PC/CloudGuard-ML/data-pipeline'),
                         'c:/users/pc/cloudguard-ml/data-pipeline')
        self.assertEqual(pipeline._host_path('/host_mnt/c/Users/PC/CloudGuard-ML/data-pipeline'),
                         'c:/users/pc/cloudguard-ml/data-pipeline')

    def test_existing_collector_matching_mount_succeeds(self):
        with tempfile.TemporaryDirectory() as temp:
            expected = Path(temp) / 'data-pipeline'
            expected.mkdir()
            mounts = [{'Type': 'bind', 'Source': str(expected.resolve()),
                       'Destination': '/work'}]
            with patch.object(pipeline, 'run',
                              return_value=SimpleNamespace(returncode=0,
                                                           stdout=json.dumps([{'Mounts': mounts}]))):
                pipeline.check_mount('cloudguard-audit-collector', expected)

    def test_different_checkout_rejected_before_activity(self):
        with tempfile.TemporaryDirectory() as temp:
            expected = Path(temp) / 'clean-checkout' / 'data-pipeline'
            expected.mkdir(parents=True)
            actual = Path(temp) / 'old-checkout' / 'data-pipeline'
            actual.mkdir(parents=True)
            mounts = [{'Type': 'bind', 'Source': str(actual.resolve()),
                       'Destination': '/work'}]
            with patch.object(pipeline, 'run',
                              return_value=SimpleNamespace(returncode=0,
                                                           stdout=json.dumps([{'Mounts': mounts}]))):
                with self.assertRaisesRegex(RuntimeError, 'MISMATCH'):
                    pipeline.check_mount('cloudguard-audit-collector', expected)

    def test_preflight_checks_both_running_containers(self):
        with patch.object(pipeline, 'docker_running', return_value=True), \
             patch.object(pipeline, 'check_mount') as check:
            pipeline.preflight_mounts()
        self.assertEqual(check.call_count, 2)
        self.assertEqual([call.args[0] for call in check.call_args_list],
                         [pipeline.COLLECTOR, pipeline.MANAGER])


if __name__ == '__main__':
    unittest.main()
