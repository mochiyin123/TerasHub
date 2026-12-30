"""C2 extension: read and change tenant host packet sizes (MTU).

It never changes the links between routers. Every write is checked first and read back after.
  set_host      lower one host (a smaller packet is always safe to send)
  restore_host  raise one host, only if both cores and the tunnel can carry the larger packet
  set_hosts     change several hosts: attempt safe rollback on failure
"""
import re
import c2

LOWEST, HIGHEST, OVERHEAD = 1280, 1450, 50   # OVERHEAD: bytes VXLAN adds to each packet


def node_of(lab, name):
    try:
        return lab.net[name]
    except KeyError:
        raise RuntimeError(f"{name} is not in the running network") from None


def endpoints(lab):
    result = {h["name"]: (node_of(lab, h["name"]), "th%sh%s" % (h["side"], h["port"]))
              for h in lab.hosts}
    if len(result) != 6:
        raise RuntimeError("Expected two hosts for each of the three tenants")
    return result


def read(node, dev):
    raw = c2.ip(node, "-o", "link", "show", "dev", dev)
    value = re.search(r"\bmtu\s+(\d+)\b", raw)
    if not value:
        raise RuntimeError("Unreadable MTU on " + dev)
    return int(value[1])


def core_links(lab, core):
    """All four interfaces along one core path."""
    links = {}
    for side in ("a", "b"):
        for name, dev in ((core, core + side), ("vt" + side, "th" + side + core)):
            links[dev] = read(node_of(lab, name), dev)
    return links


def tunnels(lab):
    """Each tenant's VXLAN interface and Linux bridge on both edges."""
    ports = sorted({h["port"] for h in lab.hosts})
    return {f"vt{side}:{kind}{port}": read(node_of(lab, "vt" + side), f"{kind}{port}")
            for side in ("a", "b") for port in ports for kind in ("vx", "br")}


def snapshot(lab):
    return {"primary": core_links(lab, "core1"), "backup": core_links(lab, "core2"),
            "tunnels": tunnels(lab),
            "hosts": {k: read(*pair) for k, pair in endpoints(lab).items()}}


def _write(lab, name, value):
    node, dev = endpoints(lab)[name]
    c2.ip(node, "link", "set", "dev", dev, "mtu", str(value))
    if read(node, dev) != value:
        raise RuntimeError(f"{name} MTU write did not take effect")


def _precheck(lab, name, before, target):
    if type(target) is not int or not LOWEST <= target <= HIGHEST:
        raise ValueError(f"MTU must be a whole number from {LOWEST} to {HIGHEST}")
    hosts = endpoints(lab)
    if name not in hosts:
        raise RuntimeError(f"{name} is not a tenant host")
    if read(*hosts[name]) != before:
        raise RuntimeError(f"{name} MTU changed since planning")


def set_host(lab, name, before, target):
    _precheck(lab, name, before, target)
    if target >= before:
        raise ValueError("set_host only lowers the MTU. Use restore_host to raise it")
    _write(lab, name, target)


def restore_host(lab, name, before, target):
    _precheck(lab, name, before, target)
    if target <= before:
        raise ValueError("restore_host only raises the MTU. Use set_host to lower it")
    for core in c2.CORES:   # check both, because traffic can move at any time
        links = core_links(lab, core)
        small = min(links, key=links.get)
        if target + OVERHEAD > links[small]:
            raise ValueError(f"{target} + {OVERHEAD} does not fit {small} ({links[small]}) on {core}")
    if target > min(tunnels(lab).values()):
        raise ValueError(f"{target} does not fit the tunnel interfaces")
    _write(lab, name, target)


def set_hosts(lab, plan):
    """plan: list of (name, before, target). If one fails, attempt safe rollback."""
    if not plan:
        return
    hosts, attempted = endpoints(lab), []
    try:
        for name, before, target in plan:
            change = set_host if target < before else restore_host
            print("APPLY C2 MTU API", name, before, "->", target)
            if name in hosts:   # remember the size it really has now, not the planned one
                attempted.append((name, read(*hosts[name]), target))
            change(lab, name, before, target)
    except Exception as error:
        stuck = []
        for name, original, attempted_target in reversed(attempted):
            try:
                actual = read(*hosts[name])
                if actual != original:
                    if actual != attempted_target:
                        raise RuntimeError("unexpected MTU during rollback")
                    print("ROLLBACK", name, "->", original)
                    undo = restore_host if original > actual else set_host
                    undo(lab, name, actual, original)
            except Exception as second:
                stuck.append(f"{name}: {second}")
        state = "ROLLBACK INCOMPLETE, check " + "; ".join(stuck) if stuck else "all hosts put back"
        raise RuntimeError(f"MTU change failed ({error}); {state}") from error
