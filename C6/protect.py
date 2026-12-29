"""C6 protection: each edge accepts VXLAN (UDP 4789) only from the other edge.

Demo: core1 plays a compromised router and tries to reach the CCTV (VNI 103),
first without the rule, then with it. Run from the repository root:
    python3 C6/protect.py
"""
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "C1"), str(ROOT / "C2")]

import c2
import network_api as api
from validate import validate

INTENT = ROOT / "C1" / "intent.json"


def run(node, *args):
    """Run a command inside one Mininet node. Returns (exit code, output)."""
    return c2.command(node, *args, check=False, timeout=10)


def must(node, *args):
    return c2.command(node, *args, timeout=10)[1]


def apply_protection(lab):
    """Drop VXLAN packets that do not come from the other edge's address."""
    for side, peer in (("a", "b"), ("b", "a")):
        edge = lab.net["vt" + side]
        rule = ["INPUT", "-p", "udp", "--dport", "4789",
                "!", "-s", c2.vtep(peer), "-j", "DROP"]
        if run(edge, "iptables", "-C", *rule)[0] != 0:   # add only once
            must(edge, "iptables", "-A", *rule)


def attack(lab, target):
    """Ping the CCTV from core1. 0 means the attacker got through."""
    core = lab.net["core1"]
    run(core, "ip", "neigh", "flush", "dev", "attack0")
    return run(core, "ping", "-c", "3", "-W", "1", target)


def main():
    validate(INTENT)
    tenants = c2.load_intent(INTENT)
    cctv = next(h for h in c2.endpoints(tenants) if h["name"] == "cctv-h1")
    c2.preflight()

    folder = ROOT / "results" / "C6"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / datetime.now(timezone.utc).strftime("c6-protection-%Y%m%dT%H%M%SZ.txt")

    lab = None
    with path.open("w", encoding="utf-8") as stream:
        def say(text):
            print(text, flush=True)
            print(text, file=stream, flush=True)

        try:
            lab = api.configure_topology(str(INTENT))
            core = lab.net["core1"]
            # The attacker: a fake tunnel end on core1 using the building VNI.
            must(core, "ip", "link", "add", "attack0", "type", "vxlan",
                 "id", str(cctv["vni"]), "local", c2.link_addresses("a", "core1")[1],
                 "remote", c2.vtep("a"), "dstport", "4789")
            must(core, "ip", "addr", "add", "10.58.2.99/24", "dev", "attack0")
            must(core, "ip", "link", "set", "attack0", "up")

            status, output = attack(lab, cctv["ip"])
            say("1. ATTACK WITHOUT PROTECTION\n" + output)
            if status != 0:
                raise RuntimeError("Attack did not work, so this run proves nothing")

            apply_protection(lab)
            status, output = attack(lab, cctv["ip"])
            say("\n2. ATTACK WITH PROTECTION\n" + output)
            if status != 1:
                raise RuntimeError("Attack was not cleanly blocked")
            say("\n3. RULE AND DROPPED PACKET COUNT ON EDGE A")
            say(must(lab.net["vta"], "iptables", "-L", "INPUT", "-v", "-n", "-x"))

            say("\n4. NORMAL TRAFFIC STILL WORKS")
            for core_name in ("core1", "core2"):
                api.select_underlay_path(lab, core_name)
                ok = api.verify_connectivity(lab)["passed"]
                say(f"Same-tenant connectivity via {core_name}: {'PASS' if ok else 'FAIL'}")
                if not ok:
                    raise RuntimeError("Protection broke normal traffic")
            if not api.verify_isolation(lab)["passed"]:
                raise RuntimeError("Tenant isolation failed")
            say("Tenant isolation: PASS")

            say("\n5. LIMIT TEST: THE ATTACKER FORGES EDGE B'S ADDRESS")
            api.select_underlay_path(lab, "core1")
            must(core, "ip", "link", "del", "attack0")
            must(core, "ip", "addr", "add", c2.vtep("b") + "/32", "dev", "lo")
            must(core, "ip", "link", "add", "attack0", "type", "vxlan",
                 "id", str(cctv["vni"]), "local", c2.vtep("b"),
                 "remote", c2.vtep("a"), "dstport", "4789")
            must(core, "ip", "addr", "add", "10.58.2.99/24", "dev", "attack0")
            must(core, "ip", "link", "set", "attack0", "up")
            status, output = attack(lab, cctv["ip"])
            say(output)
            say("Result: the rule was BYPASSED" if status == 0 else "Result: still blocked")
            say("\nPASS C6 protection")
        except Exception as error:
            say(f"\nFAIL: {error}")
            raise
        finally:
            if lab is not None:
                api.stop_network(lab)
    print("Evidence saved to", path)


if __name__ == "__main__":
    main()
