"""Offline regression tests. No Mininet processes are started."""
import unittest
from unittest.mock import Mock, patch
import live

TEXT = """info: Using default fan map value (33)
8: vx1: <UP> mtu 1450
    vxlan id 101 remote 10.58.255.2
10: vx2: <UP> mtu 1450
    vxlan id 102 remote 10.58.255.2
12: vx3: <UP> mtu 1450
    vxlan id 103 remote 10.58.255.2
"""


class ParsingTests(unittest.TestCase):
    def test_json(self):
        raw = '[{"ifname":"vx1","linkinfo":{"info_data":{"id":101}}}]'
        self.assertEqual(live.read_vnis(None, raw), {"vx1": 101})

    def test_broken_json_reads_live_text(self):
        node = Mock()
        node.name = "test-vta"
        with patch.object(live.c2, "ip", return_value=TEXT) as read:
            actual = live.read_vnis(node, '[{"id":101 invalid}]')
            read.assert_called_once_with(node, "-d", "link", "show", "type", "vxlan")
        self.assertEqual(actual, {"vx1": 101, "vx2": 102, "vx3": 103})

    def test_incomplete_record_stops(self):
        with self.assertRaises(RuntimeError):
            live.text_vnis(TEXT.replace("vxlan id 102", "no id"))

    def test_duplicate_interface_stops(self):
        with self.assertRaises(RuntimeError):
            live.text_vnis(TEXT.replace("vx2", "vx1"))

    def test_drift_blocks_apply(self):
        lab = Mock()
        lab.net = {"vta": Mock()}
        lab.net["vta"].name = "test-vta"
        state = {"vxlan": {"edge-a": "invalid JSON"}}
        with patch.object(live.api, "get_network_state", return_value=state), \
             patch.object(live.c2, "ip", return_value=TEXT.replace("102", "999")), \
             patch.object(live.api, "select_underlay_path") as write:
            with self.assertRaisesRegex(RuntimeError, "VNI drift"):
                live.reconcile(lab, [{"vni": i} for i in (101, 102, 103)], "core2", "core1")
            write.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
