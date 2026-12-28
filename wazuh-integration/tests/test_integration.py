"""Tests sans Wazuh : python -m unittest discover -s wazuh-integration/tests -v"""
import json
import re
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "scripts")]

from rule_simulator import Rules, flatten  # noqa: E402
from common import BASELINE, BASELINE_RULES, DATASET, DEV, FEATURES, ML_RULE, RULES, read_csv, read_jsonl  # noqa: E402
from build_windows import build_windows, windows_from_features  # noqa: E402
from calibrate_baseline import alert, calibrate  # noqa: E402
from export_alerts import export  # noqa: E402
from send_predictions import predictions  # noqa: E402
from trace_alert import trace  # noqa: E402

# Extrait de la regle native Wazuh 4.14 (0475-suricata_rules.xml)
SURICATA = r"""<group name="ids,suricata,"><rule id="86600" level="0"><decoded_as>json</decoded_as>
<field name="timestamp">\.+</field><field name="event_type">\.+</field>
<description>Suricata messages.</description></rule></group>"""


def archive(record, n):
    """Imite archives.json : champs en texte."""
    def text(v):
        if isinstance(v, dict):
            return {k: text(x) for k, x in v.items()}
        return v if isinstance(v, list) else flatten({"v": v})["v"]
    return {"id": f"sim.{n}", "data": text(record)}


class TestIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.xml = RULES.read_text(encoding="utf-8")
        cls.rules = Rules(SURICATA, cls.xml)
        cls.raw = [archive(r, i) for i, r in enumerate(read_jsonl(DEV / "cloudtrail_dev.jsonl"))]
        cls.windows = list(build_windows(cls.raw))
        cls.preds = list(predictions(cls.windows))
        cls.archives = cls.raw + [archive(r, f"d{i}") for i, r in enumerate(cls.windows + cls.preds)]
        cls.alerts = []
        for a, record in zip(cls.archives[len(cls.raw):], cls.windows + cls.preds):
            rule = cls.rules.evaluate(record)
            if rule and rule[1] >= 3:
                cls.alerts.append({**a, "rule": {"id": rule[0], "level": rule[1], "description": ""}})
        cls.rows = list(export(cls.windows, cls.alerts, cls.archives))

    def test_windows_equal_member2_dataset(self):
        """Fenetres recalculees depuis les journaux = jeu publie par le membre 2."""
        published = {r["window_id"]: r for r in read_csv(DEV / "development_windows.csv")}
        sample = {r["event_id"]: r["window_id"] for r in read_csv(DEV / "event_window_map.csv")}
        self.assertEqual(len(self.windows), 285)
        for w in self.windows:
            ids = {sample[e] for e in w["event_ids"]}
            self.assertEqual(len(ids), 1)
            row = published.pop(ids.pop())
            self.assertEqual([str(w[f]) for f in FEATURES], [row[f] for f in FEATURES])
        self.assertFalse(published)

    def test_no_label_sent_to_wazuh(self):
        for r in self.windows + self.preds:
            self.assertFalse({"label", "case", "split", "episode"} & set(r))
        fields = set(re.findall(r'<field name="([^"]+)"', self.xml))
        self.assertFalse({"label", "case", "split", "episode"} & fields)

    def test_rule_regex_equals_thresholds(self):
        """Les regex XML doivent valoir exactement les seuils figes."""
        thresholds = json.loads(BASELINE.read_text())["thresholds"]
        rules = ET.fromstring(re.sub(r"<!--.*?-->", "", self.xml, flags=re.S))
        found = {f.get("name"): f.text for r in rules.iter("rule") if r.get("id") in BASELINE_RULES
                 for f in r.findall("field")}
        self.assertEqual(set(found), set(thresholds))
        for name, t in thresholds.items():
            for n in [*range(0, 2 * t + 200), 10 * t - 1, 10 * t, 99 * t, 1000 * t]:
                self.assertEqual(bool(re.search(found[name], str(n))), n >= t, (name, n))

    def test_baseline_is_reproducible(self):
        self.assertEqual(calibrate(), json.loads(BASELINE.read_text()))

    def test_baseline_decisions(self):
        t = json.loads(BASELINE.read_text())["thresholds"]
        for w, row in zip(self.windows, self.rows):
            self.assertEqual(row["baseline_alert"], int(alert({k: w.get(k, "") for k in t}, t)))

    def test_ml_decisions_and_or(self):
        by_id = {p["window_id"]: p["prediction"] for p in self.preds}
        for row in self.rows:
            self.assertEqual(row["ml_alert"], by_id[row["window_id"]])
            self.assertEqual(row["enriched_alert"], row["baseline_alert"] | row["ml_alert"])

    def test_member3_test_predictions_unchanged(self):
        """Le pipeline fige redonne les predictions publiees par le membre 3."""
        windows = list(windows_from_features(read_csv(DATASET / "test_features.csv")))
        expected = {r["sample_id"]: r for r in read_csv(DATASET.parents[1] / "machine-learning/results/test_predictions.csv")}
        for p in predictions(windows):
            self.assertEqual(p["prediction"], int(expected[p["window_id"]]["predicted_label"]))
            self.assertAlmostEqual(p["risk_score"], float(expected[p["window_id"]]["anomaly_score"]), 5)

    def test_suricata_rule_does_not_steal_predictions(self):
        positive = next(p for p in self.preds if p["prediction"] == 1)
        negative = next(p for p in self.preds if p["prediction"] == 0)
        self.assertEqual(self.rules.evaluate(positive), (ML_RULE, 10))
        self.assertEqual(self.rules.evaluate(negative), ("100220", 1))
        broken = Rules(SURICATA, self.xml.replace("<if_sid>86600</if_sid>", "<decoded_as>json</decoded_as>"))
        self.assertEqual(broken.evaluate(positive), ("86600", 0))  # le bug evite

    def test_every_alert_is_traceable(self):
        self.assertTrue(self.alerts)
        for a in self.alerts:
            result = trace(a, self.windows, self.archives)
            self.assertEqual(len(result["raw_events"]), result["window"]["requests"])

    def test_missing_event_is_refused(self):
        with self.assertRaises(ValueError):
            list(export(self.windows, self.alerts, self.archives[:-1]))


if __name__ == "__main__":
    unittest.main()
