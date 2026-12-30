"""Offline tests for mtu_api.py with a pretend network. Run: python3 C2/test_mtu_api.py"""
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mtu_api


class Tests(unittest.TestCase):
    def setUp(self):
        hosts = [dict(name=n, side=n[-1].replace("1", "a").replace("2", "b"), port=p)
                 for p, pair in enumerate((("s1", "s2"), ("r1", "r2"), ("b1", "b2")), 1) for n in pair]
        self.lab = SimpleNamespace(hosts=hosts, net={h["name"]: h["name"] for h in hosts})
        for name in ("core1", "core2", "vta", "vtb"):
            self.lab.net[name] = name
        self.mtu = {}
        self.broken = None        # writes to this node silently do nothing
        for core in ("core1", "core2"):
            for side in "ab":
                self.mtu[core, core + side] = self.mtu["vt" + side, "th" + side + core] = 1500
        for side in "ab":
            for port in (1, 2, 3):
                self.mtu["vt" + side, f"vx{port}"] = self.mtu["vt" + side, f"br{port}"] = 1450
        for h in hosts:
            self.mtu[h["name"], f"th{h['side']}h{h['port']}"] = 1450
        mock = patch.object(mtu_api.c2, "ip", side_effect=self.ip)
        mock.start()
        self.addCleanup(mock.stop)

    def ip(self, node, *args):
        if "set" in args:
            if node != self.broken:
                self.mtu[node, args[3]] = int(args[5])
            return ""
        return f"1: {args[-1]}: <UP> mtu {self.mtu[node, args[-1]]} qdisc"

    def hosts(self):
        return mtu_api.snapshot(self.lab)["hosts"]

    def test_lower_then_restore(self):
        mtu_api.set_host(self.lab, "r1", 1450, 1350)
        self.assertEqual(self.hosts()["r1"], 1350)
        mtu_api.restore_host(self.lab, "r1", 1350, 1450)
        self.assertEqual(self.hosts()["r1"], 1450)

    def test_restore_refused_while_either_core_is_small(self):
        mtu_api.set_host(self.lab, "r1", 1450, 1350)
        for core in ("core1", "core2"):
            self.mtu[core, core + "a"] = 1400
            with self.assertRaisesRegex(ValueError, core):
                mtu_api.restore_host(self.lab, "r1", 1350, 1450)
            self.mtu[core, core + "a"] = 1500
        self.assertEqual(self.hosts()["r1"], 1350)

    def test_restore_refused_while_tunnel_is_small(self):
        mtu_api.set_host(self.lab, "r1", 1450, 1350)
        self.mtu["vta", "vx2"] = 1400
        with self.assertRaisesRegex(ValueError, "tunnel"):
            mtu_api.restore_host(self.lab, "r1", 1350, 1450)

    def test_bad_values_and_stale_plans(self):
        for value in (True, "1350", 1350.0, 1200, 1500, 1450):
            with self.assertRaises(ValueError):
                mtu_api.set_host(self.lab, "r1", 1450, value)
        with self.assertRaisesRegex(RuntimeError, "since planning"):
            mtu_api.set_host(self.lab, "r1", 1400, 1350)

    def test_missing_host_is_a_clear_error(self):
        del self.lab.net["r2"]
        with self.assertRaisesRegex(RuntimeError, "r2 is not in the running network"):
            mtu_api.snapshot(self.lab)

    def test_snapshot_covers_both_cores_and_tunnels(self):
        state = mtu_api.snapshot(self.lab)
        self.assertEqual([len(state[k]) for k in ("primary", "backup", "tunnels", "hosts")], [4, 4, 12, 6])

    def test_unsafe_rollback_refused(self):
        self.mtu["core2", "core2a"] = 1400
        self.broken = "r2"
        with self.assertRaisesRegex(RuntimeError, "ROLLBACK INCOMPLETE"):
            mtu_api.set_hosts(self.lab, [("r1", 1450, 1350), ("r2", 1450, 1350)])
        self.assertEqual(self.hosts()["r1"], 1350)

    def test_rollback_puts_every_host_back(self):
        self.broken = "r2"
        with self.assertRaisesRegex(RuntimeError, "all hosts put back"):
            mtu_api.set_hosts(self.lab, [("r1", 1450, 1350), ("r2", 1450, 1350)])
        self.assertEqual(set(self.hosts().values()), {1450})

    def test_rollback_ignores_a_wrong_planned_size(self):
        with self.assertRaisesRegex(RuntimeError, "all hosts put back"):
            mtu_api.set_hosts(self.lab, [("r1", 1450, 1350), ("r2", 1400, 1350)])
        self.assertEqual(set(self.hosts().values()), {1450})


if __name__ == "__main__":
    unittest.main(verbosity=2)
