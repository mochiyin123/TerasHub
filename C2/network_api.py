
"""
Teras Hub C2 Network API
Reusable interface for Member 3's C4 automation pipeline.
"""

import json
from pathlib import Path

from c2 import (
    Lab,
    load_intent,
    endpoints,
    command,
    ping,
    ovs,
    vtep
)


def configure_topology(intent_path="intent.json"):
    """
    Validate intent and create the complete Mininet topology.

    Returns a running Lab instance.
    """
    intent_path = Path(intent_path)
    tenants = load_intent(intent_path)

    lab = Lab(tenants)
    lab.build()

    return lab


def get_network_state(lab):
    """
    Retrieve actual running network state.
    Used by Member 3 for comparison and drift detection.
    """

    state = {
        "active_core": lab.active,
        "bridges": {},
        "routes": {},
        "vxlan": {}
    }

    for switch in ("thA", "thB"):
        state["bridges"][switch] = ovs(
            "show"
        )

    for side in ("a", "b"):
        edge = lab.net["vt" + side]

        state["routes"]["edge-" + side] = command(
            edge, "ip", "-j", "route", "show"
        )[1]

        state["vxlan"]["edge-" + side] = command(
            edge, "ip", "-d", "-j", "link",
            "show", "type", "vxlan"
        )[1]

    return state


def verify_connectivity(lab):
    """
    Verify same-tenant IPv4 and IPv6 connectivity.
    """

    results = []

    for host in lab.hosts:
        if host["side"] != "a":
            continue

        peer = next(
            item for item in lab.hosts
            if item["tenant"] == host["tenant"]
            and item["side"] == "b"
        )

        node = lab.net[host["name"]]

        for address in (peer["ip"], peer["ip6"]):
            status, output = ping(node, address)

            results.append({
                "source": host["name"],
                "destination": peer["name"],
                "address": address,
                "passed": status == 0,
                "output": output
            })

    return {
        "passed": all(item["passed"] for item in results),
        "results": results
    }


def verify_isolation(lab):
    """
    Verify that different tenants cannot communicate.
    Uses unique secondary probe addresses.
    """

    results = []

    for source in lab.hosts:
        node = lab.net[source["name"]]

        for target in lab.hosts:
            if source["name"] == target["name"]:
                continue

            status, output = ping(
                node, target["probe"]
            )

            same_tenant = (
                source["tenant"] == target["tenant"]
            )

            passed = (
                status == 0 if same_tenant
                else status == 1
            )

            results.append({
                "source": source["name"],
                "destination": target["name"],
                "expected_reachable": same_tenant,
                "passed": passed,
                "output": output
            })

    return {
        "passed": all(item["passed"] for item in results),
        "results": results
    }


def select_underlay_path(lab, core):
    """
    Select the requested underlay path.
    Only accepts the two configured core routers.
    """

    if core not in ("core1", "core2"):
        raise ValueError("Invalid core router")

    lab.select_path(core)

    return lab.active


def stop_network(lab):
    """
    Stop Mininet and clean up network processes.
    """

    lab.close()


if __name__ == "__main__":

    lab = None

    try:
        lab = configure_topology()

        print("\nNETWORK STATE")
        print(json.dumps(
            get_network_state(lab),
            indent=2
        ))

        print("\nCONNECTIVITY")
        print(json.dumps(
            verify_connectivity(lab),
            indent=2
        ))

        print("\nTENANT ISOLATION")
        print(json.dumps(
            verify_isolation(lab),
            indent=2
        ))

    finally:
        if lab is not None:
            stop_network(lab)
