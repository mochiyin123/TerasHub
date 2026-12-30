"""C5 monitor: check the network repeatedly, warn, and recover through C4.

Each check measures packet loss and latency for every tenant and tests the
active core. Safeguards before any switch:
  1. the active core must fail FAILS_NEEDED checks in a row
  2. the other core must pass its own health check
  3. at most MAX_SWITCHES switches per run, then a person must look

This run injects faults on a fixed schedule to demonstrate each safeguard.
Run from the repository root:  python3 C5/monitor.py
"""
import csv
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / name) for name in ("C1", "C2", "C4", "C5")]

import c2
import network_api as api
import live as c4_live
from metrics import collect_all_metrics
from validate import validate

INTENT = ROOT / "C1" / "intent.json"
INTERVAL = 2       # seconds between checks
FAILS_NEEDED = 3
MAX_SWITCHES = 1
LAST_CHECK = 13
VXLAN_OVERHEAD = 50   # bytes VXLAN adds to every tenant packet


def mtu_of(node, device):
    text = c2.ip(node, "-o", "link", "show", "dev", device)
    return int(text.split(" mtu ")[1].split()[0])


def mtu_warning(lab):
    """Compare tenant packet size + 50 with the smallest link on the active core.

    Small pings still pass when this is wrong, so read the MTU settings instead.
    This only warns: changing cores or sizes is left to a person.
    """
    core = lab.active
    smallest = min(min(mtu_of(lab.net[core], core + side),
                       mtu_of(lab.net["vt" + side], "th" + side + core))
                   for side in ("a", "b"))
    too_big = sorted({h["tenant"] for h in lab.hosts
                      if mtu_of(lab.net[h["name"]], f"th{h['side']}h{h['port']}")
                      + VXLAN_OVERHEAD > smallest})
    if not too_big:
        return None
    return (f"ALERT MTU: smallest {core} link is {smallest}, too small for "
            f"{', '.join(too_big)}. Large transfers may stall")


class Monitor:
    def __init__(self, lab, tenants, writer, primary, backup):
        self.lab, self.tenants, self.writer = lab, tenants, writer
        self.primary, self.backup = primary, backup
        self.failures = 0
        self.switches = 0

    def decide(self):
        """Test the active core and act. Returns a short description."""
        active = self.lab.active
        if self.lab.healthy(active):
            self.failures = 0
            return "OK"
        self.failures += 1
        if self.failures < FAILS_NEEDED:
            return f"WARNING {active} failed {self.failures}/{FAILS_NEEDED}"
        other = self.backup if active == self.primary else self.primary
        if self.switches >= MAX_SWITCHES:
            return "ALERT switch limit reached, not switching. A person must check"
        if not self.lab.healthy(other):
            return "ALERT both cores unhealthy, not switching"
        self.switches += 1     # a failed attempt counts too
        try:
            c4_live.reconcile(self.lab, self.tenants, other, previous=active)
        except Exception as error:
            if self.lab.active != other:   # the routes were never changed
                return f"ALERT recovery through C4 failed: {error}"
            # Hosts can still remember the outage for a few seconds (failed ARP).
            print("MONITOR: verify failed just after switching, checking once more in 5 s")
            time.sleep(5)
            try:   # same target, so this writes nothing and only verifies
                c4_live.reconcile(self.lab, self.tenants, other, previous=other)
            except Exception as second:
                return f"ALERT switched to {other} but verify failed: {second}"
        self.failures = 0
        return f"SWITCHED {active} -> {other}"

    def check(self, number):
        active = self.lab.active
        results = collect_all_metrics(self.lab)
        print(f"\nCHECK {number} | active path {active}")
        print(f"{'tenant':<10}{'loss':<9}{'latency':<12}status")
        for r in results:
            loss = r["packet_loss_percent"]
            delay = r["avg_latency_ms"]
            loss_text = "N/A" if loss is None else f"{loss:.0f}%"
            delay_text = "N/A" if delay is None else f"{delay:.3f} ms"
            print(f"{r['tenant']:<10}{loss_text:<9}{delay_text:<12}{r['status']}")
        action = self.decide()
        print("MONITOR:", action, flush=True)
        warning = mtu_warning(self.lab)   # checks the core in use after deciding
        if warning:
            print("MONITOR:", warning, flush=True)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for r in results:
            self.writer.writerow([now, number, active, r["tenant"], r["packet_loss_percent"],
                                  r["avg_latency_ms"], r["status"],
                                  f"{action} | {warning}" if warning else action])
        return action


def forwarding(lab, core, value):
    c2.command(lab.net[core], "sysctl", "-qw", f"net.ipv4.ip_forward={value}")


def inject(lab, number):
    """Demo faults. A real deployment would not have this function."""
    if number == 3:
        print("\n*** TEST: short core1 glitch")
        forwarding(lab, "core1", 0)
    elif number == 4:
        forwarding(lab, "core1", 1)
    elif number == 6:
        print("\n*** TEST: cut the cable between edge A and core1")
        lab.primary_link(False)
    elif number == 10:
        print("\n*** TEST: repair that cable, then break core2")
        lab.primary_link(True)
        forwarding(lab, "core2", 0)


def main():
    validate(INTENT)
    tenants = c2.load_intent(INTENT)
    primary, backup = c4_live.check_path("primary"), c4_live.check_path("backup")
    c2.preflight()

    folder = ROOT / "results" / "C5"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / datetime.now(timezone.utc).strftime("c5-monitor-%Y%m%dT%H%M%SZ.csv")

    lab = None
    actions = {}
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["timestamp", "check", "active_core", "tenant",
                         "packet_loss_percent", "avg_latency_ms", "status", "action"])
        try:
            lab = api.configure_topology(str(INTENT))
            monitor = Monitor(lab, tenants, writer, primary, backup)
            for number in range(1, LAST_CHECK + 1):
                inject(lab, number)
                actions[number] = monitor.check(number)
                stream.flush()
                time.sleep(INTERVAL)
        finally:
            if lab is not None:
                api.stop_network(lab)

    expected = {
        "short glitch ignored": actions[3].startswith("WARNING") and actions[4] == "OK",
        "cut cable recovered": actions[8] == "SWITCHED core1 -> core2",
        "switch limit held": actions[12].startswith("ALERT switch limit") and monitor.switches == 1,
    }
    print()
    for name, ok in expected.items():
        print(("PASS " if ok else "FAIL ") + name)
    print("Evidence saved to", path)
    if not all(expected.values()):
        sys.exit(1)
    print("PASS C5 monitor")


if __name__ == "__main__":
    main()
