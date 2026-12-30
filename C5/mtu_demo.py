"""Show that the monitor warns about a small backup link while small pings pass.

Run from the repository root:  python3 C5/mtu_demo.py
"""
import csv
import sys
from datetime import datetime, timezone

import monitor as m

c2, api = m.c2, m.api


def set_link(lab, size):
    """Demo fault: change both ends of the edge A to core2 link."""
    for node, device in (("core2", "core2a"), ("vta", "thacore2")):
        c2.ip(lab.net[node], "link", "set", "dev", device, "mtu", str(size))


def main():
    m.validate(m.INTENT)
    tenants = c2.load_intent(m.INTENT)
    c2.preflight()
    folder = m.ROOT / "results" / "C5"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / datetime.now(timezone.utc).strftime("c5-mtu-%Y%m%dT%H%M%SZ.csv")
    lab = None
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["timestamp", "check", "active_core", "tenant",
                         "packet_loss_percent", "avg_latency_ms", "status", "action"])
        try:
            lab = api.configure_topology(str(m.INTENT))
            watch = m.Monitor(lab, tenants, writer, "core1", "core2")
            api.select_underlay_path(lab, "core2")
            results = {}
            for number, size, note in ((1, 1500, "healthy backup path"),
                                       (2, 1400, "backup link lowered to 1400"),
                                       (3, 1500, "link restored")):
                print(f"\n*** TEST: {note}")
                set_link(lab, size)
                watch.check(number)
                results[number] = m.mtu_warning(lab)
        finally:
            if lab is not None:
                api.stop_network(lab)
    ok = results[1] is None and results[2] is not None and results[3] is None
    print("\nEvidence saved to", path)
    print("PASS C5 MTU warning" if ok else "FAIL C5 MTU warning")
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
