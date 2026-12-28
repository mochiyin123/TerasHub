"""Teras Hub C3: the same job (failover) built two ways, on the group's C2 network.

Method 1 "routing"   Linux routers. Each edge has two routes to the other edge:
                     core1 with metric 10 (preferred) and core2 with metric 20 (backup).
Method 2 "openflow"  The cores and uplinks are Open vSwitch switches. Each edge has a
                     fast-failover group: use the core1 port while it is up, else core2.

Both methods carry the same C2 tenants, addresses and VXLAN tunnels, and both face the
same failure while startup-h1 pings startup-h2:
  core   core1 dies (both of its links go down)
  link   only the link between edge A and core1 goes down

Run from the repository root, as root:   python3 C3/c3.py --trials 10
"""
import argparse
import csv
import os
import re
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "C1"), str(ROOT / "C2")]
import c2
from c2 import CORES, SIDES, ip, link_addresses, vtep
from validate import validate

PEER = {"a": "b", "b": "a"}
WAIT_BEFORE_FAILURE = 1.0   # seconds of healthy traffic first
RUN_SECONDS = 5.0           # length of each ping run


def new_net():
    from mininet.net import Mininet
    from mininet.node import OVSSwitch
    # C3_DATAPATH=user helps on machines without the Open vSwitch kernel module.
    switch = partial(OVSSwitch, datapath=os.environ.get("C3_DATAPATH", "kernel"))
    return Mininet(controller=None, build=False, switch=switch)


class RoutingLab(c2.Lab):
    """Method 1. The C2 network, plus a backup route the kernel can use by itself."""
    name = "routing"

    def __init__(self, tenants):
        super().__init__(tenants)
        self.net = new_net()

    def build(self):
        super().build()
        for side in SIDES:
            edge = self.net["vt" + side]
            # Skip a route as soon as its cable loses link.
            c2.command(edge, "sysctl", "-qw", "net.ipv4.conf.all.ignore_routes_with_linkdown=1")
            for core in CORES:
                c2.command(edge, "sysctl", "-qw",
                           f"net.ipv4.conf.th{side}{core}.ignore_routes_with_linkdown=1")
            ip(edge, "route", "del", vtep(PEER[side]) + "/32")   # C2's single route
        self.set_routes()

    def set_routes(self):
        """Preferred and backup route on each edge, and core1's routes to both edges."""
        for side in SIDES:
            for core, metric in (("core1", "10"), ("core2", "20")):
                ip(self.net["vt" + side], "route", "replace", vtep(PEER[side]) + "/32",
                   "via", link_addresses(side, core)[1], "src", vtep(side), "metric", metric)
            ip(self.net["core1"], "route", "replace", vtep(side) + "/32",
               "via", link_addresses(side, "core1")[0])

    def fail(self, kind):
        ip(self.net["core1"], "link", "set", "core1a", "down")
        if kind == "core":
            ip(self.net["core1"], "link", "set", "core1b", "down")

    def restore(self):
        for side in SIDES:
            ip(self.net["core1"], "link", "set", "core1" + side, "up")
        self.set_routes()   # Linux deletes a router's routes when its interface goes down

    def rules(self):
        return "\n".join(f"edge {s}: {ip(self.net['vt' + s], 'route', 'show', vtep(PEER[s]))}"
                         for s in SIDES)


class OpenFlowLab(c2.Lab):
    """Method 2. Same tenants and tunnels, but the switches choose the core."""
    name = "openflow"
    # Edge switch ports: 1 = tunnel endpoint, 2 = core1, 3 = core2
    GROUP = "group_id=1,type=ff,bucket=watch_port:2,output:2,bucket=watch_port:3,output:3"

    def __init__(self, tenants):
        super().__init__(tenants)
        self.net = new_net()

    def build(self):
        net = self.net
        options = dict(failMode="secure", inband=False, protocols="OpenFlow13")
        for number, core in enumerate(CORES, 1):
            net.addSwitch("of" + core, dpid=f"{0x10 + number:016x}", **options)
        for number, side in enumerate(SIDES, 1):
            access = net.addSwitch("th" + side.upper(), dpid=f"{number:016x}",
                                   failMode="secure", inband=False)
            uplink = net.addSwitch("of" + side.upper(), dpid=f"{0x20 + number:016x}", **options)
            edge = net.addHost("vt" + side, ip=None)
            net.addLink(edge, uplink, port2=1, intfName1=f"th{side}up")
            for port, core in enumerate(CORES, 2):
                net.addLink(uplink, net["of" + core], port1=port, port2=number,
                            intfName2=f"of{core}{side}")
            for host in self.hosts:   # identical to C2 from here
                if host["side"] == side:
                    client = net.addHost(host["name"], ip=None)
                    net.addLink(client, access, port2=host["port"],
                                intfName1=f"th{side}h{host['port']}")
                    net.addLink(edge, access, port2=host["port"] + 3,
                                intfName1=f"th{side}p{host['port']}")
        net.build()
        net.start()
        for number, side in enumerate(SIDES, 1):
            edge = net["vt" + side]
            ip(edge, "addr", "add", f"10.58.0.{16 + number}/30", "dev", f"th{side}up")
            ip(edge, "addr", "add", vtep(side) + "/32", "dev", "lo")
        for number, side in enumerate(SIDES, 1):
            ip(net["vt" + side], "route", "add", vtep(PEER[side]) + "/32",
               "via", f"10.58.0.{19 - number}", "src", vtep(side))
        self.flows()
        for side in SIDES:
            self.overlay(side)
        for host in self.hosts:
            self.configure_host(host)
        time.sleep(1.3)

    def overlay(self, side):
        """C2's tunnels, re-created without the optional outer UDP checksum (RFC 7348 allows
        zero). Software switches can forward it unfilled, and the far end then drops it."""
        super().overlay(side)
        for host in self.hosts:
            if host["side"] == side:
                edge, tunnel = self.net["vt" + side], f"vx{host['port']}"
                ip(edge, "link", "del", tunnel)
                ip(edge, "link", "add", tunnel, "type", "vxlan", "id", str(host["vni"]),
                   "local", vtep(side), "remote", vtep(PEER[side]), "dstport", "4789", "noudpcsum")
                ip(edge, "link", "set", tunnel, "mtu", "1450", "master", f"br{host['port']}", "up")

    def flows(self):
        for side in SIDES:
            switch = "of" + side.upper()
            ofctl("add-group", switch, self.GROUP)
            ofctl("add-flow", switch, "in_port=1,actions=group:1")
            ofctl("add-flow", switch, "in_port=2,actions=output:1")
            ofctl("add-flow", switch, "in_port=3,actions=output:1")
        for core in CORES:
            ofctl("add-flow", "of" + core, "in_port=1,actions=output:2")
            ofctl("add-flow", "of" + core, "in_port=2,actions=output:1")

    def fail(self, kind):
        subprocess.run(["ip", "link", "set", "ofcore1a", "down"], check=True)
        if kind == "core":
            subprocess.run(["ip", "link", "set", "ofcore1b", "down"], check=True)

    def restore(self):
        for side in SIDES:
            subprocess.run(["ip", "link", "set", "ofcore1" + side, "up"], check=True)

    def rules(self):
        return "\n".join(ofctl(what, "of" + s.upper())
                         for s in SIDES for what in ("dump-groups", "dump-flows"))


def ofctl(*args):
    return subprocess.check_output(["ovs-ofctl", "-O", "OpenFlow13", *args], text=True).strip()


def ping_run(lab, interval_ms, action=None):
    """Ping across the start-up tunnel. Returns (packets sent, packets lost)."""
    count = int(RUN_SECONDS * 1000 / interval_ms)
    process = lab.net["startup-h1"].popen(
        ["ping", "-q", "-c", str(count), "-i", str(interval_ms / 1000), "-W", "1", "10.58.1.20"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if action:
        time.sleep(WAIT_BEFORE_FAILURE)
        action()
    output = process.communicate(timeout=60)[0].decode()
    match = re.search(r"(\d+) packets transmitted, (\d+) received", output)
    if not match:
        raise RuntimeError("Unexpected ping output: " + output)
    return int(match[1]), int(match[1]) - int(match[2])


def measure(lab_class, tenants, kinds, trials, interval_ms, say):
    lab, rows = lab_class(tenants), []
    try:
        lab.build()
        say(f"\n=== {lab.name}: installed failover rules ===\n{lab.rules()}")
        sent, lost = ping_run(lab, interval_ms)
        say(f"{lab.name} baseline, no failure: lost {lost}/{sent}")
        if lost > sent * 0.01:
            raise RuntimeError("Network is not healthy before the test")
        for kind in kinds:
            for trial in range(1, trials + 1):
                sent, lost = ping_run(lab, interval_ms, lambda: lab.fail(kind))
                # Still down at the end of the run means it never recovered.
                recovered = c2.ping(lab.net["startup-h1"], "10.58.1.20")[0] == 0
                rows.append(dict(method=lab.name, failure=kind, trial=trial, sent=sent, lost=lost,
                                 outage_ms=lost * interval_ms if recovered else "",
                                 recovered="yes" if recovered else "no"))
                say(f"{lab.name} {kind} trial {trial}: lost {lost}/{sent}, "
                    + (f"about {lost * interval_ms} ms" if recovered else "DID NOT RECOVER"))
                lab.restore()
                for _ in range(10):
                    time.sleep(1)
                    if c2.ping(lab.net["startup-h1"], "10.58.1.20")[0] == 0:
                        break
                else:
                    raise RuntimeError("core1 was restored but traffic did not come back")
    finally:
        lab.close()
    return rows


def summary(rows):
    lines = ["| Method | Failure | Recovered | Mean outage | Min | Max |", "|---|---|---|---|---|---|"]
    for key in dict.fromkeys((r["method"], r["failure"]) for r in rows):
        group = [r for r in rows if (r["method"], r["failure"]) == key]
        ms = [r["outage_ms"] for r in group if r["recovered"] == "yes"]
        times = [f"{f(ms):.0f} ms" for f in (statistics.mean, min, max)] if ms else ["no recovery", "-", "-"]
        lines.append(f"| {key[0]} | {key[1]} | {len(ms)}/{len(group)} | " + " | ".join(times) + " |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--trials", type=int, default=10)
    parser.add_argument("--interval-ms", type=int, default=5, help="time between pings")
    parser.add_argument("--method", choices=["both", "routing", "openflow"], default="both")
    parser.add_argument("--failure", choices=["both", "core", "link"], default="both")
    args = parser.parse_args()
    if args.trials < 1 or args.interval_ms < 1:
        parser.error("--trials and --interval-ms must be at least 1")
    intent = ROOT / "C1" / "intent.json"
    validate(intent)                       # C1 check comes first, as in the C4 pipeline
    tenants = c2.load_intent(intent)
    c2.preflight()
    folder = ROOT / "results" / "C3"
    folder.mkdir(parents=True, exist_ok=True)
    base = folder / datetime.now(timezone.utc).strftime("c3-%Y%m%dT%H%M%SZ")
    kinds = ["core", "link"] if args.failure == "both" else [args.failure]
    rows = []
    with open(f"{base}.txt", "w") as log:
        def say(text):
            print(text, flush=True)
            print(text, file=log, flush=True)
        say(f"C3 failover, {args.trials} trials each, one ping every {args.interval_ms} ms")
        for lab_class in (RoutingLab, OpenFlowLab):
            if args.method in ("both", lab_class.name):
                rows += measure(lab_class, tenants, kinds, args.trials, args.interval_ms, say)
        with open(f"{base}.csv", "w", newline="") as stream:
            writer = csv.DictWriter(stream, rows[0])
            writer.writeheader()
            writer.writerows(rows)
        say("\n" + summary(rows))
    print(f"\nSaved {base}.txt and {base}.csv")


if __name__ == "__main__":
    main()
