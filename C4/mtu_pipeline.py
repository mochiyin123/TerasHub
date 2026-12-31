"""Tenant MTU extension for C4. Use only in the isolated course topology."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / d) for d in ("C2", "C4")]
import live
import mtu_api

BASE = Path(__file__).resolve().parents[1] / "C1"


class UnsafeMTU(RuntimeError):
    pass


def policy(path=BASE / "research-mtu.json"):
    data = json.loads(path.read_text(), object_pairs_hook=live.unique_object)
    # unique_object rejects duplicate keys, which yanglint may not see. Validate a copy of
    # exactly what we parsed, so a later edit to the file cannot slip past the check.
    with tempfile.TemporaryDirectory() as d:
        copy = Path(d) / "policy.json"
        copy.write_text(json.dumps(data))
        done = subprocess.run(["yanglint", "-t", "config", str(BASE / "teras-mtu.yang"),
                               str(copy)], capture_output=True, text=True, timeout=15)
        if done.returncode:
            raise ValueError("MTU policy rejected: " + (done.stderr or done.stdout).strip())
    p = data["teras-mtu:policy"]
    if p["tenant"] != "all" or not 1280 <= p["host-mtu"] <= min(1450, p["min-underlay"] - 50):
        raise ValueError("Unsafe MTU policy")
    return p


def guard(state):
    floor = min(min(state[k].values()) for k in ("primary", "backup"))
    bad = {k: v for k, v in state["hosts"].items() if v + 50 > floor}
    if bad:
        raise UnsafeMTU(f"Host MTU {bad} plus 50 exceeds underlay minimum {floor}")
    tunnel = min(state["tunnels"].values())
    if max(state["hosts"].values()) > tunnel:
        raise UnsafeMTU(f"A host MTU is larger than its tunnel interface ({tunnel})")
    return floor


def reconcile(lab, tenants, path=BASE / "research-mtu.json"):
    """Make every host match the policy. Lowers or restores as needed; repeating writes nothing."""
    p = policy(path)
    target = p["host-mtu"]
    print("CHECK validated MTU policy", p)
    before = mtu_api.snapshot(lab)
    expected = {k: target for k in before["hosts"]}
    if guard({**before, "hosts": expected}) < p["min-underlay"]:
        raise UnsafeMTU("Underlay below design minimum")
    plan = [(k, v, target) for k, v in before["hosts"].items() if v != target]
    print("PLAN host MTU", plan)
    # Works on either core, so the policy can be applied before traffic ever moves.
    routes = live.observe(lab, tenants)
    paths = set(routes.values())
    if set(routes) != {"edge-a", "edge-b"} or paths not in ({"core1"}, {"core2"}):
        raise RuntimeError(f"Both edges must use the same core first, found {sorted(paths)}")
    for core in sorted(paths | {"core2"}):
        live.check_core(lab, core)
        if not lab.healthy(core):
            raise RuntimeError(f"Unhealthy path through {core}")
    if mtu_api.snapshot(lab) != before or live.observe(lab, tenants) != routes:
        raise RuntimeError("Unhealthy path or stale plan")
    mtu_api.set_hosts(lab, plan)
    after = mtu_api.snapshot(lab)
    guard(after)
    if after != {**before, "hosts": expected} or live.observe(lab, tenants) != routes:
        raise RuntimeError("MTU verification failed")
    print("VERIFY host MTU", after, "writes", len(plan))
    return len(plan)
