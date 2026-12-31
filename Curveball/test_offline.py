"""No network changes. Assessment, policy, guard, results table and local download tests.

From the repository root, either of these works:
    python3 Curveball/test_offline.py
    python3 -m unittest discover -s Curveball -p "test_*.py"
"""
import functools
import hashlib
import http.server
import json
from pathlib import Path
import sys
import tempfile
import threading
from unittest.mock import patch
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch
import run


class Tests(unittest.TestCase):
    def setUp(self):
        self.rows = []
        for i, stage in enumerate(run.STAGES):
            fault = i in (2, 4)
            sizes = run.INNER[:4] if i in (3, 5) else run.INNER
            row = {k: [dict(ok=True) for _ in range(3)] for k in ("local", "small", "large")}
            if fault:
                row["large"] = [dict(ok=False, error="timed out") for _ in range(3)]
            row.update(stage=stage,
                       inner=[dict(payload=n, ok=not fault or n <= 1322) for n in sizes for _ in range(2)],
                       outer=[dict(payload=n, ok=i < 2 or n <= 1372) for n in run.OUTER for _ in range(2)])
            self.rows.append(row)

    def test_incomplete_evidence(self):
        self.rows[2]["inner"].pop()
        self.assertEqual(run.exit_code(run.assess(self.rows)), 3)
        self.assertEqual(run.exit_code(run.assess([{}] * 6)), 3)

    def test_mixed_results(self):
        self.rows[2]["large"][0] = dict(ok=True)
        self.assertEqual(run.exit_code(run.assess(self.rows)), 3)

    def test_positive(self):
        self.assertTrue(run.assess(self.rows).startswith("REPRODUCED"))

    def test_no_stall(self):
        for i in (2, 4):
            self.rows[i]["large"] = [dict(ok=True)] * 3
        self.assertEqual(run.exit_code(run.assess(self.rows)), 2)
        self.assertTrue(run.assess(self.rows).startswith("NO CONSISTENT"))

    def test_default_can_deliver_all_inner_sizes(self):
        for i in (2, 4):
            self.rows[i]["large"] = [dict(ok=True)] * 3
            self.rows[i]["outer_df_requested"] = False
            for t in self.rows[i]["inner"]:
                t["ok"] = True
        self.assertEqual(run.exit_code(run.assess(self.rows)), 2)
        self.rows[2]["outer_df_requested"] = True
        self.assertEqual(run.exit_code(run.assess(self.rows)), 3)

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
            state = {"primary": {"core1a": 1500}, "backup":{"core2a":1400},"tunnels":{"vx2":1450},"hosts":{"a":value,"b":1350}}
            if value == 1450:
                with self.assertRaises(run.pipeline.UnsafeMTU):
                    run.pipeline.guard(state)
            else:
                self.assertEqual(run.pipeline.guard(state),1400)

    def test_policy(self):
        self.assertEqual(run.pipeline.policy()["host-mtu"], 1350)
        with tempfile.TemporaryDirectory() as folder:
            bad = Path(folder) / "bad.json"
            bad.write_text(json.dumps({"teras-mtu:policy": {
                "tenant": "all", "min-underlay": 1400, "host-mtu": 1360}}))
            with self.assertRaises(ValueError):
                run.pipeline.policy(bad)

    def test_fetch_from_local_server(self):
        with tempfile.TemporaryDirectory() as folder:
            data = b"x" * 200000
            (Path(folder) / "f.bin").write_bytes(data)
            quiet = type("Quiet", (http.server.SimpleHTTPRequestHandler,),
                         {"log_message": lambda *a: None})
            server = http.server.HTTPServer(("127.0.0.1", 0), functools.partial(quiet, directory=folder))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                good = fetch.fetch("127.0.0.1", "f.bin", server.server_port)
                missing = fetch.fetch("127.0.0.1", "none.bin", server.server_port)
            finally:
                server.shutdown()
                server.server_close()
        self.assertEqual((good["status"], good["bytes"], good["sha256"]),
                         (200, len(data), hashlib.sha256(data).hexdigest()))
        self.assertEqual(missing["status"], 404)
        self.assertIn("error", fetch.fetch("127.0.0.1", "f.bin", server.server_port))

    def test_results_table(self):
        good, bad = dict(ok=True, seconds=0.1), dict(ok=False, seconds=8)
        row = dict(stage="reduced", outer_df_requested=True, guard_alert="x", c5_warning="x",
                   mtu_writes=[], local=[good] * 3, small=[good] * 3, large=[good, bad, dict(ok=True, seconds=0.2)],
                   inner=[dict(payload=1322, ok=True), dict(payload=1323, ok=False)],
                   outer=[dict(payload=1373, ok=False)], c4_checks="PASS")
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "log.jsonl"
            log.write_text("\n".join(map(json.dumps, (row, {"primary_recheck": [good] * 3},
                                                      {"assessment": "DONE"}))))
            text = "\n".join(run.table(log))
        self.assertIn("| 2/3 | 0.1500 | 1322 | 1323 | 1373 | PASS |", text)
        self.assertIn("recheck after the fix: 3/3", text)
        self.assertIn("DONE", text)
        lines = [l for l in text.splitlines() if l.startswith("|")]
        self.assertEqual(len({l.count("|") for l in lines}), 1)

    def test_policy_works_on_either_core_but_not_mixed(self):
        state = {"primary": {"core1a": 1500}, "backup": {"core2a": 1400}, "tunnels": {"vx2": 1450}, "hosts": {"a": 1350}}
        lab = type("Lab", (), {"healthy": lambda self, core: True})()
        for paths, ok in ((("core1", "core1"), True), (("core2", "core2"), True), (("core1", "core2"), False)):
            with patch.object(run.live, "observe", return_value=dict(zip(("edge-a", "edge-b"), paths))), \
                 patch.object(run.live, "check_core"), \
                 patch.object(run.mtu_api, "snapshot", return_value=state):
                if ok:
                    self.assertEqual(run.pipeline.reconcile(lab, []), 0)
                else:
                    with self.assertRaises(RuntimeError):
                        run.pipeline.reconcile(lab, [])

    def test_mtu_plan(self):
        from unittest.mock import Mock
        lab = Mock()
        state = {"primary": {"core1a": 1500}, "backup":{"core2a":1400}, "tunnels":{"vx2":1450}, "hosts":{"a":1450,"b":1450}}
        def write(lab, name, old, value):
            state["hosts"][name] = value
        def snapshot(lab):
            return json.loads(json.dumps(state))
        with patch.object(run.pipeline, "policy", return_value={"host-mtu":1350, "min-underlay":1400}), \
             patch.object(run.live,"observe",return_value={"edge-a":"core2","edge-b":"core2"}), \
             patch.object(run.live,"check_core"), patch.object(run.mtu_api,"snapshot",side_effect=snapshot), \
             patch.object(run.mtu_api,"endpoints",return_value={"a":("a",""),"b":("b","")}), \
             patch.object(run.mtu_api,"read",side_effect=lambda node, dev: state["hosts"][node]), \
             patch.object(run.mtu_api,"set_host",side_effect=write) as api_write:
            self.assertEqual(run.pipeline.reconcile(lab, []),2)
            self.assertEqual(run.pipeline.reconcile(lab, []),0)
            state["backup"]["core2a"] = 1300
            with self.assertRaises(run.pipeline.UnsafeMTU):
                run.pipeline.reconcile(lab, [])
            state["backup"]["core2a"] = 1400
            state["hosts"]["a"] = 1450
            for group, name in (("primary", "core1a"), ("tunnels", "vx2")):
                old = state[group][name]
                state[group][name] = 1300
                with self.assertRaises(run.pipeline.UnsafeMTU):
                    run.pipeline.reconcile(lab, [])
                state[group][name] = old
            self.assertEqual(api_write.call_count,2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
