"""Teras Hub C2. Run with Python 3.8+ in the course Mininet environment."""
import argparse
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
SIDES = ("a", "b")
CORES = ("core1", "core2")
HOST_NAMES = {"startup": ["startup-h1", "startup-h2"],
              "research": ["research-h1", "research-h2"],
              "building": ["cctv-h1", "door-h2"]}


def load_intent(path):
    data = json.loads(path.read_text())
    block = ipaddress.IPv4Network(data["ipv4_block"])
    block6 = ipaddress.IPv6Network(data["ipv6_block"])
    if str(block) != "10.58.0.0/16" or str(block6) != "fd00:2158::/32":
        raise ValueError("This topology is allocated to 2158")
    tenants = data["tenants"]
    if len(tenants) != 3 or {t["name"] for t in tenants} != set(HOST_NAMES):
        raise ValueError("Expected one startup, research and building tenant")
    seen = set()
    networks = {}
    for tenant in tenants:
        name = tenant["name"]
        vni = tenant["vni"]
        if type(vni) is not int or not 1 <= vni <= 16777215 or vni in seen:
            raise ValueError("Each VNI must be a unique integer in 1..16777215")
        seen.add(vni)
        if tenant["hosts"] != HOST_NAMES[name]:
            raise ValueError("Unexpected endpoint names for " + name)
        network = ipaddress.IPv4Network(tenant["subnet"])
        if network.prefixlen != 24 or not network.subnet_of(block) or network.network_address.packed[2] in (0, 99, 255):
            raise ValueError("Use a /24 in the group block outside reserved subnets 0, 99 and 255")
        networks[name] = network
    if networks["startup"] != networks["research"] or networks["building"] == networks["startup"]:
        raise ValueError("Startup and research must overlap, building must be separate")
    return tenants


def endpoints(tenants):
    for index, tenant in enumerate(tenants, 1):
        subnet = ipaddress.IPv4Network(tenant["subnet"])
        for position, side in enumerate(SIDES):
            yield dict(name=tenant["hosts"][position], side=side, tenant=tenant["name"],
                       ip=str(subnet[10 * (position + 1)]), vni=tenant["vni"],
                       vlan=index * 10, port=index, probe=f"10.58.99.{10 * index + position + 1}",
                       ip6=f"fd00:2158:{subnet.network_address.packed[2]}::{10 * (position + 1)}")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def command(node, *args, check=True, timeout=6):
    # Node.popen executes an argument vector inside the selected Mininet namespace.
    process = node.popen(list(args), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        output = process.communicate(timeout=timeout)[0].decode(errors="replace").strip()
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
        raise RuntimeError(f"{node.name}: timed out running {args}")
    if check and process.returncode:
        raise RuntimeError(f"{node.name}: {args} failed: {output}")
    return process.returncode, output


def ip(node, *args):
    return command(node, "ip", *args)[1]


def ovs(*args):
    return subprocess.check_output(["ovs-vsctl", "--timeout=5", *args], text=True).strip()


def preflight():
    missing = [binary for binary in ("mnexec", "ip", "ping", "ovs-vsctl", "ovs-ofctl", "sysctl")
               if not shutil.which(binary)]
    require(not missing, "Missing Linux tools: " + ", ".join(missing))
    require(os.geteuid() == 0, "Run the live lab as root in the course Linux environment")
    existing = ovs("list-br").splitlines()
    require(not {"thA", "thB"}.intersection(existing), "Bridge thA or thB already exists. Stop the other lab first.")


# Each routed link has its own /30. The first usable address belongs to the
# edge namespace. The second belongs to its core router.
def link_addresses(side, core):
    base = 8 * CORES.index(core) + 4 * SIDES.index(side)
    return f"10.58.0.{base + 1}", f"10.58.0.{base + 2}"


def vtep(side):
    return "10.58.255." + str(SIDES.index(side) + 1)


class Lab:
    def __init__(self, tenants):
        from mininet.net import Mininet
        self.net = Mininet(controller=None, build=False)
        self.hosts = list(endpoints(tenants))
        self.servers = []
        self.active = None

    def build(self):
        net = self.net
        for core in CORES:
            net.addHost(core, ip=None)
        for number, side in enumerate(SIDES, 1):
            switch = net.addSwitch("th" + side.upper(), dpid=f"{number:016x}",
                                   failMode="secure", inband=False)
            edge = net.addHost("vt" + side, ip=None)
            for core in CORES:
                net.addLink(edge, net[core], intfName1=f"th{side}{core}", intfName2=f"{core}{side}")
            for host in self.hosts:
                if host["side"] != side:
                    continue
                port = host["port"]
                client = net.addHost(host["name"], ip=None)
                net.addLink(client, switch, port2=port, intfName1=f"th{side}h{port}")
                net.addLink(edge, switch, port2=port + 3, intfName1=f"th{side}p{port}")
        net.build()
        net.start()
        self.underlay()
        self.select_path("core1")
        for side in SIDES:
            self.overlay(side)
        for host in self.hosts:
            self.configure_host(host)
        time.sleep(1.3)

    def underlay(self):
        for core in CORES:
            router = self.net[core]
            command(router, "sysctl", "-qw", "net.ipv4.ip_forward=1")
            for side in SIDES:
                edge = self.net["vt" + side]
                local, gateway = link_addresses(side, core)
                ip(router, "addr", "add", gateway + "/30", "dev", core + side)
                ip(router, "route", "add", vtep(side) + "/32", "via", local)
                ip(edge, "addr", "add", local + "/30", "dev", "th" + side + core)
                peer = "b" if side == "a" else "a"
                remote, _ = link_addresses(peer, core)
                # A health probe to this /32 must cross this particular core.
                ip(edge, "route", "add", remote + "/32", "via", gateway)
        for side in SIDES:
            ip(self.net["vt" + side], "addr", "add", vtep(side) + "/32", "dev", "lo")

    def select_path(self, core):
        for side, peer in (("a", "b"), ("b", "a")):
            _, gateway = link_addresses(side, core)
            ip(self.net["vt" + side], "route", "replace", vtep(peer) + "/32",
               "via", gateway, "src", vtep(side))
        self.active = core

    def overlay(self, side):
        switch = "th" + side.upper()
        edge = self.net["vt" + side]
        peer = "b" if side == "a" else "a"
        for host in self.hosts:
            if host["side"] != side:
                continue
            port = host["port"]
            for number in (port, port + 3):
                ovs("set", "Port", f"{switch}-eth{number}", "vlan_mode=access", f"tag={host['vlan']}")
            bridge = f"br{port}"
            tunnel = f"vx{port}"
            ip(edge, "link", "add", bridge, "type", "bridge")
            ip(edge, "link", "add", tunnel, "type", "vxlan", "id", str(host["vni"]),
               "local", vtep(side), "remote", vtep(peer), "dstport", "4789")
            for device in (f"th{side}p{port}", tunnel):
                ip(edge, "link", "set", device, "mtu", "1450", "master", bridge, "up")
            ip(edge, "link", "set", bridge, "up")
        # Enable local switching only after all access ports have their tags.
        subprocess.run(["ovs-ofctl", "add-flow", switch, "priority=0,actions=NORMAL"], check=True)

    def configure_host(self, host):
        node = self.net[host["name"]]
        dev = f"th{host['side']}h{host['port']}"
        ip(node, "link", "set", dev, "mtu", "1450", "up")
        ip(node, "addr", "add", host["ip"] + "/24", "dev", dev)
        ip(node, "-6", "addr", "add", host["ip6"] + "/64", "dev", dev, "nodad")
        # Unique on-link addresses make leaks observable even with overlapping IPs.
        ip(node, "addr", "add", host["probe"] + "/24", "dev", dev)
        if host["tenant"] != "building":
            # Give the denied HTTP test a real on-link route and a usable
            # return address should two broadcast domains accidentally merge.
            door = next(h for h in self.hosts if h["name"] == "door-h2")
            ip(node, "route", "add", door["ip"] + "/32", "dev", dev, "src", host["probe"])
        if host["side"] == "b":
            self.servers.append(node.popen([sys.executable, str(ROOT / "identity.py"),
                                            host["ip"], host["name"]]))

    
    def primary_link(self, up):
        self.net.configLinkStatus("vta", "core1", "up" if up else "down")

        if up:
            # Restore Edge A's health-probe route through Core 1.
            remote, _ = link_addresses("b", "core1")
            local, gateway = link_addresses("a", "core1")

            ip(self.net["vta"], "route", "replace",
               remote + "/32", "via", gateway)

            # Restore Core 1's route to Edge A's VTEP.
            ip(self.net["core1"], "route", "replace",
               vtep("a") + "/32", "via", local, "dev", "core1a")

    def healthy(self, core):
        target, _ = link_addresses("b", core)
        status, output = command(self.net["vta"], "ping", "-4", "-c", "1", "-W", "1",
                                 target, check=False)
        if status and status != 1 and "Network is unreachable" not in output and "Network is down" not in output:
            raise RuntimeError("Health check failed to execute: " + output)
        return status == 0

    def reconcile(self):
        if self.healthy("core1"):
            chosen = "core1"
        elif self.healthy("core2"):
            chosen = "core2"
        else:
            raise RuntimeError("Neither core path passed the health check")
        if chosen != self.active:
            self.select_path(chosen)
        return chosen

    def close(self):
        try:
            for process in self.servers:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
        finally:
            self.net.stop()


def counter(lab, core):
    # Read the core's egress towards B around an actual tenant transfer.
    result = ip(lab.net[core], "-j", "-s", "link", "show", "dev", core + "b")
    record = json.loads(result)[0]
    return record.get("stats64", record.get("stats"))["tx"]["packets"]


def ping(node, target, size=32):
    family = "-6" if ":" in target else "-4"
    return command(node, "ping", family, "-c", "1", "-W", "1", "-s", str(size),
                   target, check=False)


def verify(lab, expected, log):
    require(lab.active == expected, f"Expected {expected}, selected {lab.active}")
    for side, peer in (("a", "b"), ("b", "a")):
        route = ip(lab.net["vt" + side], "route", "get", vtep(peer))
        log(f"Route at edge-{side.upper()}: {route}")
        require("via " + link_addresses(side, expected)[1] + " " in route, "Wrong next hop")
    require(all(p.poll() is None for p in lab.servers), "An identity service stopped")
    before = counter(lab, expected)
    client = ("import http.client,sys; c=http.client.HTTPConnection(sys.argv[1],8080,timeout=2); "
              "c.request('GET','/'); print(c.getresponse().read().decode().strip())")
    for host in lab.hosts:
        if host["side"] != "a":
            continue
        node = lab.net[host["name"]]
        peer = next(h for h in lab.hosts if h["tenant"] == host["tenant"] and h["side"] == "b")
        _, reply = command(node, sys.executable, "-c", client, peer["ip"])
        log(f"{node.name} GET {peer['ip']}:8080 -> {reply}")
        require(reply == peer["name"], "Wrong server identity")
        for address, size in ((peer["ip"], 1422), (peer["ip6"], 32)):
            status, output = ping(node, address, size)
            log(f"{node.name} -> {address}: {output}")
            require(status == 0, "Intra-tenant connectivity failed")
    delta = counter(lab, expected) - before
    log(f"{expected} packets transmitted towards B during tenant checks: +{delta}")
    require(delta > 0, "No traffic seen on selected core")
    door = next(h for h in lab.hosts if h["name"] == "door-h2")
    for host in lab.hosts:
        if host["tenant"] == "building":
            continue
        node = lab.net[host["name"]]
        route = ip(node, "route", "get", door["ip"])
        require(host["probe"] in route.split(), "Missing on-link test route")
        status, output = command(node, sys.executable, str(ROOT / "identity.py"),
                                 "--expect-block", door["ip"], check=False)
        log(f"{node.name} -> door-h2 TCP 8080: {output}")
        require(status == 0, "Door isolation failed or probe error")
    # Test all directions. An error executing ping must never count as a block.
    for source in lab.hosts:
        node = lab.net[source["name"]]
        for target in lab.hosts:
            if source == target:
                continue
            status, output = ping(node, target["probe"])
            same = source["tenant"] == target["tenant"]
            log(f"{node.name} -> {target['name']} ({target['probe']}), ping exit {status}, "
                f"expected {'reachable' if same else 'isolated'}")
            require(status == (0 if same else 1), f"Unexpected probe result: {output}")
    log(f"PASS {expected}: three identities, both IP families and 30 directed probes")



def exercise(lab, log):
    verify(lab, "core1", log)

    log("Injecting failure on edge-A to core1")
    try:
        lab.primary_link(False)
        log("Health-based selection: " + lab.reconcile())
        verify(lab, "core2", log)
    finally:
        lab.primary_link(True)
        log("Restored link. Health-based selection: " + lab.reconcile())
        time.sleep(2)

    # Temporary diagnostics after restoring Core 1
    for side in ("a", "b"):
        edge = lab.net["vt" + side]
        log(f"edge-{side} links: " + ip(edge, "-br", "link"))
        log(f"edge-{side} routes: " + ip(edge, "route", "show"))
        log(f"edge-{side} neighbours: " + ip(edge, "neigh", "show"))

    for core in CORES:
        router = lab.net[core]
        log(f"{core} links: " + ip(router, "-br", "link"))
        log(f"{core} routes: " + ip(router, "route", "show"))

    # Check post-restoration host connectivity
    startup = lab.net["startup-h1"]
    target = lab.net["startup-h2"]

    log("Post-restore IPv4 ping: " +
        startup.cmd("ping -c 2 -W 2 10.58.1.20"))

    log("Post-restore TCP listener: " +
        target.cmd("ss -lnt"))

    log("Post-restore TCP connection: " +
        startup.cmd(
            "python3 -c \"import socket; "
            "s=socket.socket(); s.settimeout(3); "
            "print(s.connect_ex(('10.58.1.20',8080))); s.close()\""
        ))


    # Diagnose restored Core 1 underlay connectivity
    edge_a = lab.net["vta"]
    edge_b = lab.net["vtb"]
    core1 = lab.net["core1"]

    checks = [
        ("edge-A to Core 1", edge_a, "10.58.0.2"),
        ("edge-A to edge-B underlay", edge_a, "10.58.0.5"),
        ("edge-A to edge-B VTEP", edge_a, "10.58.255.2"),
        ("edge-B to Core 1", edge_b, "10.58.0.6"),
        ("edge-B to edge-A underlay", edge_b, "10.58.0.1"),
        ("edge-B to edge-A VTEP", edge_b, "10.58.255.1"),
        ("Core 1 to edge-A", core1, "10.58.0.1"),
        ("Core 1 to edge-B", core1, "10.58.0.5"),
    ]

    for label, node, address in checks:
        log(f"{label}: " +
            node.cmd(f"ping -c 2 -W 2 {address}"))

    log("Core 1 ARP neighbours: " +
        ip(core1, "neigh", "show"))

    log("Edge-A VXLAN forwarding database: " +
        command(edge_a, "bridge", "fdb", "show")[1])

    log("Edge-B VXLAN forwarding database: " +
        command(edge_b, "bridge", "fdb", "show")[1])

    verify(lab, "core1", log)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["plan", "test", "cli"])
    parser.add_argument("--intent", type=Path, default=ROOT / "intent.json")
    args = parser.parse_args()
    tenants = load_intent(args.intent)
    if args.mode == "plan":
        print("OFFLINE PLAN ONLY. No Mininet tests have run.")
        for host in endpoints(tenants):
            print(host["name"], host["ip"], host["ip6"], "VNI", host["vni"], "probe", host["probe"])
        for core in CORES:
            print(core, {side: link_addresses(side, core) for side in SIDES})
        return
    preflight()
    lab = Lab(tenants)
    try:
        lab.build()
        if args.mode == "cli":
            from mininet.cli import CLI
            print("Use nodes, net, or startup-h1 ping -c 3 10.58.1.20. Type exit to clean up.")
            CLI(lab.net)
        else:
            results = ROOT.parent / "results" / "C2"
            results.mkdir(parents=True, exist_ok=True)
            filename = results / datetime.now(timezone.utc).strftime("c2-%Y%m%dT%H%M%S%fZ.log")
            print("Live evidence file:", filename)
            with filename.open("x") as stream:
                def log(message):
                    line = datetime.now(timezone.utc).isoformat() + " " + message
                    print(line, flush=True)
                    print(line, file=stream, flush=True)
                log("Intent SHA256 " + hashlib.sha256(args.intent.read_bytes()).hexdigest())
                for host in lab.hosts:
                    log(json.dumps(host, sort_keys=True))
                for side in SIDES:
                    log(ip(lab.net["vt" + side], "-d", "link", "show", "type", "vxlan"))
                try:
                    exercise(lab, log)
                except BaseException as error:
                    log("INCOMPLETE OR FAILED: " + repr(error))
                    raise
                log("PASS C2 live checks")
    finally:
        lab.close()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"C2 stopped: {error}")
