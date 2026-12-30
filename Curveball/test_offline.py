"""No network changes. Synthetic assessment tests and local HTTP checks."""
import hashlib
import json
from pathlib import Path
from unittest.mock import patch
import unittest
import run
import fetch


class Tests(unittest.TestCase):
    def setUp(self):
        self.rows = []
        for limit in (1472, 1472, 1372, 1372, 1372, 1372):
            self.rows.append(dict(local=[dict(ok=True)], small=[dict(ok=True)],
                                  large=[dict(ok=True)], inner=[dict(ok=True)],
                                  outer=[dict(payload=n, ok=n <= limit) for n in (56,1372,1373,1472)]))
        self.rows[2]["large"] = [dict(ok=False, error="timed out")]*3

        self.rows[4]["large"] = self.rows[2]["large"]

    def test_positive(self):
        self.assertTrue(run.assess(self.rows).startswith("REPRODUCED"))

    def test_no_stall(self):
        self.rows[2]["large"] = [dict(ok=True)]
        self.assertTrue(run.assess(self.rows).startswith("NO CONSISTENT"))

    def test_server_problem(self):
        self.rows[2]["local"][0]["ok"] = False
        self.assertIn("INCONCLUSIVE", run.assess(self.rows))

    def test_bad_fix(self):
        self.rows[3]["large"][0]["ok"] = False
        self.assertIn("INCONCLUSIVE", run.assess(self.rows))

    def test_lab_mapping(self):
        hosts = list(run.c2.endpoints(run.c2.load_intent(run.ROOT / "C1/intent.json")))
        self.assertEqual([(h["name"], h["ip"], h["port"]) for h in hosts if h["tenant"]=="research"],
                         [("research-h1", "10.58.1.10", 2), ("research-h2","10.58.1.20",2)])

    def test_checksum_rejected(self):
        with patch.object(run.c2, "command", return_value=(0, json.dumps(
                dict(status=200, bytes=4, sha256="wrong")))):
            self.assertFalse(run.download(None, "unused", "test", [4, "correct"])["ok"])

    def test_guard_catches_recurrence(self):
        for value in [1450,1350,1450,1350]:
            state = {"backup":{"core2a":1400},"hosts":{"a":value,"b":1350}}
            if value == 1450:
                with self.assertRaises(run.pipeline.UnsafeMTU):
                    run.pipeline.guard(state)
            else:
                self.assertEqual(run.pipeline.guard(state),1400)

    def test_mtu_plan(self):
        from unittest.mock import Mock
        lab = Mock()
        state = {"backup":{"core2a":1400}, "hosts":{"a":1450,"b":1450}}
        def write(lab, name, old, value):
            state["hosts"][name] = value
        def snapshot(lab):
            return json.loads(json.dumps(state))
        with patch.object(run.pipeline, "policy", return_value={"host-mtu":1350, "min-underlay":1400}), \
             patch.object(run.live,"observe",return_value={"edge-a":"core2","edge-b":"core2"}), \
             patch.object(run.live,"check_core"), patch.object(run.mtu_api,"snapshot",side_effect=snapshot), \
             patch.object(run.mtu_api,"set_host",side_effect=write) as api_write:
            self.assertEqual(run.pipeline.reconcile(lab, []),2)
            self.assertEqual(run.pipeline.reconcile(lab, []),0)
            state["backup"]["core2a"] = 1300
            with self.assertRaises(run.pipeline.UnsafeMTU):
                run.pipeline.reconcile(lab, [])
            self.assertEqual(api_write.call_count,2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
