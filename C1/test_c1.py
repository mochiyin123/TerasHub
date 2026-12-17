"""Repeatable offline schema checks. No root, Mininet or running API needed."""
import json
import tempfile
from pathlib import Path
import subprocess
import sys
import unittest

from validate import ROOT, InvalidIntent, validate


class IntentTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "case.json"
        self.data = json.loads((ROOT / "intent.json").read_text())
        self.startup, self.research, self.building = self.data["tenants"]

    def check(self):
        self.path.write_text(json.dumps(self.data))
        return validate(self.path)

    def reject(self):
        with self.assertRaises(InvalidIntent):
            self.check()

    def test_shared_subnet_allowed(self):
        self.assertEqual(self.check(), self.data)

    def test_new_unique_vni_allowed(self):
        self.research["vni"] = 202
        self.assertEqual(self.check(), self.data)

    def test_duplicate_vni(self):
        self.research["vni"] = self.startup["vni"]
        self.reject()

    def test_missing_tenant(self):
        self.data["tenants"].pop()
        self.reject()

    def test_duplicate_tenant(self):
        self.research["name"] = "startup"
        self.reject()

    def test_vni_range_and_type(self):
        for value in (0, 16777216, -1, "102", True):
            with self.subTest(value=value):
                self.research["vni"] = value
                self.reject()

    def test_missing_vni(self):
        del self.research["vni"]
        self.reject()

    def test_different_research_subnet(self):
        self.research["subnet"] = "10.58.4.0/24"
        self.reject()

    def test_building_overlap(self):
        self.building["subnet"] = self.startup["subnet"]
        self.reject()

    def test_reserved_and_invalid_subnets(self):
        for octets in ("0.0", "99.0", "255.0", "256.0", "2.10"):
            with self.subTest(octets=octets):
                self.building["subnet"] = f"10.58.{octets}/24"
                self.reject()

    def test_other_address_block(self):
        self.data["ipv4_block"] = "10.7.0.0/16"
        self.reject()

    def test_swapped_host_ports(self):
        self.building["hosts"].reverse()
        self.reject()

    def test_unknown_field(self):
        self.research["vnii"] = 333
        self.reject()

    def test_duplicate_json_key(self):
        self.path.write_text('{"tenants":[],"tenants":[]}')
        with self.assertRaisesRegex(InvalidIntent, "Duplicate JSON field"):
            validate(self.path)

    def test_rejection_stops_before_c2(self):
        marker = self.path.with_suffix(".called")
        fake = self.path.with_suffix(".py")
        fake.write_text("from pathlib import Path\nPath(__file__).with_suffix('.called').touch()\n")
        run = subprocess.run([sys.executable, str(ROOT / "validate.py"),
                              str(ROOT / "examples" / "duplicate-vni.json"), "--c2", str(fake)],
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertIn("REJECTED", run.stderr)
        self.assertFalse(marker.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
