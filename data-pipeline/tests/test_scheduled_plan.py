import importlib.util
import unittest
from pathlib import Path
P = Path(__file__).resolve().parents[1] / 'scripts/run_scheduled_activity.py'
spec = importlib.util.spec_from_file_location('scheduled', P)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class WorkloadPlanTests(unittest.TestCase):
    def test_repeatable_plan(self):
        a = module.make_plan(42, 25, 3, 'demo', 300)
        b = module.make_plan(42, 25, 3, 'demo', 300)
        self.assertEqual(a, b)
    def test_no_multiple_scenarios_for_one_user_per_window(self):
        plan = module.make_plan(42, 25, 3, 'demo', 300)
        for win in plan['episodes']:
            names = [e['user'] for e in win['episodes']]
            self.assertEqual(len(names), len(set(names)))
    def test_both_classes_per_user(self):
        plan = module.make_plan(42, 100, 3, 'demo', 300)
        observed = {}
        for win in plan['episodes']:
            for ep in win['episodes']:
                observed.setdefault(ep['user'], set()).add(ep['label'])
        for user in module.USERS:
            self.assertEqual(observed.get(user), {0, 1}, user)

if __name__ == '__main__':
    unittest.main()
