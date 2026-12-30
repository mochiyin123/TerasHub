"""Live demo of mtu_api.py: lower, refuse an unsafe restore, roll back, then restore safely.

Run from the repository root, with no other lab running:  python3 C2/mtu_demo.py
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / d) for d in ("C1", "C2", "C4")]
import c2
import network_api as api
import mtu_api
import mtu_pipeline as pipeline
from validate import validate


def check(ok, text):
    print(("PASS " if ok else "FAIL ") + text, flush=True)
    if not ok:
        sys.exit(1)


def refused(action, expected):
    try:
        action()
    except (RuntimeError, ValueError) as error:
        print("REFUSED:", error)
        return expected in str(error)
    return False


def set_link(lab, size):
    for node, dev in (("core2", "core2a"), ("vta", "thacore2")):
        c2.ip(lab.net[node], "link", "set", "dev", dev, "mtu", str(size))


def main():
    intent = ROOT / "C1" / "intent.json"
    validate(intent)
    tenants = c2.load_intent(intent)
    c2.preflight()
    print("C2 MTU demo", datetime.now(timezone.utc).isoformat(timespec="seconds"))
    lab = api.configure_topology(str(intent))
    try:
        hosts = lambda: set(mtu_api.snapshot(lab)["hosts"].values())

        print("\n1. Core 2 link is only 1400. Traffic is still on Core 1. Apply the policy before any failover")
        set_link(lab, 1400)
        check(pipeline.reconcile(lab, tenants) == 6 and hosts() == {1350}, "six hosts lowered to 1350 while Core 1 is in use")
        api.select_underlay_path(lab, "core2")
        full = str(1350 - 28)
        code, _ = c2.command(lab.net["research-h1"], "ping", "-4", "-M", "do", "-c", "2", "-W", "1",
                             "-s", full, "10.58.1.20", check=False)
        check(code == 0, "after moving to Core 2, full-size research packets arrive")

        print("\n2. Restore while the link is still small")
        check(refused(lambda: mtu_api.restore_host(lab, "research-h1", 1350, 1450), "does not fit"),
              "unsafe restore refused")
        check(hosts() == {1350}, "nothing changed")

        print("\n3. Two hosts change, the second one fails (planned with a wrong starting size)")
        check(refused(lambda: mtu_api.set_hosts(lab, [("research-h1", 1350, 1300),
                                                      ("research-h2", 1400, 1300)]), "all hosts put back"),
              "failure reported")
        check(hosts() == {1350}, "first host rolled back, both match again")

        print("\n4. Link repaired, then a full-size policy is applied through C4")
        set_link(lab, 1500)
        with tempfile.TemporaryDirectory() as folder:
            full = Path(folder) / "full.json"
            full.write_text(json.dumps({"teras-mtu:policy": {
                "tenant": "all", "min-underlay": 1500, "host-mtu": 1450}}))
            writes = [pipeline.reconcile(lab, tenants, full) for _ in range(2)]
        check(writes == [6, 0] and hosts() == {1450}, "six hosts restored to 1450, repeat wrote nothing")
        check(api.verify_connectivity(lab)["passed"], "tenant connectivity")
        check(api.verify_isolation(lab)["passed"], "tenant isolation")
    finally:
        api.stop_network(lab)
    print("\nPASS C2 MTU demo")


if __name__ == "__main__":
    main()
