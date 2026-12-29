"""One disposable Mininet session. Offline unless --demo is supplied."""
import argparse
import re
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / "C1"), str(ROOT / "C2")]
from validate import validate, unique_object, InvalidIntent
import c2
import network_api as api


def check_path(name):
    path = HERE / (name + ".json")
    data = json.loads(path.read_text(), object_pairs_hook=unique_object)
    with tempfile.TemporaryDirectory() as folder:
        snapshot = Path(folder) / "path.json"
        snapshot.write_text(json.dumps(data))
        subprocess.run(["yanglint", "-t", "config", str(HERE / "teras-path.yang"),
                        str(snapshot)], check=True, timeout=15)
    return data["teras-path:core"]


def text_vnis(raw):
    """Read the interface header and its own VXLAN ID from ip -d link."""
    sections = re.split(r"(?m)^(?=\d+:\s)", raw)
    found = {}
    for block in sections[1:]:
        header = re.match(r"\d+:\s+([^@:\s]+)(?:@[^:]+)?:", block)
        ids = re.findall(r"(?m)^\s*vxlan\s+id\s+(\d+)\b", block)
        if not header or len(ids) != 1 or header[1] in found:
            raise RuntimeError("Ambiguous VXLAN interface or ID in ip link output")
        found[header[1]] = int(ids[0])
    if not found:
        raise RuntimeError("No readable VXLAN interfaces")
    return found


def read_vnis(node, raw):
    try:
        links = json.loads(raw)
    except json.JSONDecodeError as exc:
        # C2 merges diagnostics with data. Re-read live links in text mode
        # instead of guessing how to repair invalid JSON.
        print(f"CHECK {node.name}: invalid VXLAN JSON at char {exc.pos}; reading ip -d link")
        return text_vnis(c2.ip(node, "-d", "link", "show", "type", "vxlan"))
    if not isinstance(links, list):
        raise RuntimeError("Expected a VXLAN link list")
    found = {}
    for link in links:
        name = link["ifname"]
        value = link["linkinfo"]["info_data"]["id"]
        if name in found or type(value) is not int:
            raise RuntimeError("Duplicate interface or invalid VNI")
        found[name] = value
    return found


def check_core(lab, target):
    # A transit ping alone passed even with the return route missing.
    for side in ("a", "b"):
        dst = c2.vtep(side)
        via = c2.link_addresses(side, target)[0]
        rows = json.loads(c2.ip(lab.net[target], "-j", "route", "get", dst))
        if len(rows) != 1 or rows[0].get("gateway") != via or rows[0].get("dev") != target + side:
            raise RuntimeError(f"{target} needs {dst} via {via} dev {target}{side}")
        print(f"CHECK {target} reaches {dst} via {via} dev {target}{side}")


def observe(lab, tenants):
    # lab.active is cached. Read the routes installed in both namespaces.
    state = api.get_network_state(lab)
    expected = {f"vx{i}": t["vni"] for i, t in enumerate(tenants, 1)}
    paths = {}
    for side, peer in (("a", "b"), ("b", "a")):
        edge = "edge-" + side
        actual = read_vnis(lab.net["vt" + side], state["vxlan"][edge])
        if actual != expected:
            raise RuntimeError(f"{edge} VNI drift {actual}, expected {expected}. Stop for review.")
        routes = json.loads(state["routes"][edge])
        dst = c2.vtep(peer)
        matches = [r for r in routes if r.get("dst") in (dst, dst + "/32")]
        if not matches:
            paths[edge] = "none"
            continue
        if len(matches) != 1:
            raise RuntimeError(f"{edge} missing or ambiguous route to {dst}")
        gateway = matches[0].get("gateway")
        by_gateway = {c2.link_addresses(side, c)[1]: c for c in c2.CORES}
        if gateway not in by_gateway:
            raise RuntimeError(f"{edge} unexpected gateway {gateway}")
        paths[edge] = by_gateway[gateway]
    return paths


def reconcile(lab, tenants, target, previous):
    print("CHECK validated target", target)
    current = observe(lab, tenants)
    if any(c != previous for c in current.values()):
        print("DRIFT since last verified", previous, current)
    changes = [f"{e} {c} -> {target}" for e, c in current.items() if c != target]
    print("PLAN", changes or "no route changes")
    check_core(lab, target)
    if changes:
        if not lab.healthy(target):
            raise RuntimeError("Target path failed its health check")
        if observe(lab, tenants) != current:
            raise RuntimeError("Routes changed after plan. Stop and re-plan.")
        api.select_underlay_path(lab, target)
        print("APPLY one path API call")
    else:
        print("APPLY skipped, zero path writes")
    if any(c != target for c in observe(lab, tenants).values()):
        raise RuntimeError("Route verification failed")
    print("VERIFY both edges use", target, "and both VNI sets match")
    for probe, count in ((api.verify_connectivity, 6), (api.verify_isolation, 30)):
        result = probe(lab)
        if not result["passed"] or len(result["results"]) != count:
            print([r for r in result["results"] if not r["passed"]])
            raise RuntimeError(probe.__name__ + " failed or incomplete")
        print("VERIFY", probe.__name__, count, "passed")
    if observe(lab, tenants) != {"edge-a": target, "edge-b": target}:
        raise RuntimeError("Routes changed during verification")
    return bool(changes)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--intent", type=Path, default=ROOT / "C1/intent.json")
    args = parser.parse_args()
    data = validate(args.intent)
    primary, backup = check_path("primary"), check_path("backup")
    if (primary, backup) != ("core1", "core2"):
        raise ValueError("Demo requires primary core1 and backup core2")
    with tempfile.TemporaryDirectory() as folder:
        config = Path(folder) / "intent.json"
        config.write_text(json.dumps(data))
        tenants = c2.load_intent(config)
        print("CHECK C1 + path YANG + C2 parser passed")
        print("PLAN fresh lab", [(t["name"], t["vni"]) for t in tenants])
        print("PLAN primary, backup, repeat backup, inject one route change, repair, primary")
        if not args.demo:
            print("OFFLINE ONLY. No Mininet network started.")
            return
        c2.preflight()
        lab = api.configure_topology(config)
        try:
            if reconcile(lab, tenants, primary, primary):
                raise RuntimeError("Expected a fresh primary path")
            if not reconcile(lab, tenants, backup, primary):
                raise RuntimeError("Expected a backup path change")
            if reconcile(lab, tenants, backup, backup):
                raise RuntimeError("Unexpected repeat write")
            # Fault injection only in the temporary Mininet lab. No manual repair.
            print("TEST ONLY injecting edge-a drift while cached path stays core2")
            c2.ip(lab.net["vta"], "route", "replace", c2.vtep("b") + "/32",
                  "via", c2.link_addresses("a", primary)[1], "src", c2.vtep("a"))
            if observe(lab, tenants) != {"edge-a": primary, "edge-b": backup}:
                raise RuntimeError("Did not observe injected drift")
            if not reconcile(lab, tenants, backup, backup):
                raise RuntimeError("Expected drift repair")
            reconcile(lab, tenants, primary, backup)
        finally:
            api.stop_network(lab)
        print("PASS C4 Mininet path demo")


if __name__ == "__main__":
    try:
        run()
    except InvalidIntent as exc:
        sys.exit(f"REJECTED before Mininet started: {exc}")
