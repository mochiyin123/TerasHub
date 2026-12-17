"""Teras Hub C4 client. Run from a checkout containing C1/ and C4/."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from api_client import Client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "C1"))
from validate import validate, InvalidIntent

INTENT = ROOT / "C1" / "intent.json"


def fields(state):
    if not isinstance(state, dict) or set(state) != {"ipv4_block", "ipv6_block", "tenants"}:
        raise RuntimeError("Incomplete API state or unexpected fields")
    items = state["tenants"]
    if not isinstance(items, list):
        raise RuntimeError("Malformed tenant list")
    names = [item["name"] for item in items]
    if len(names) != len(set(names)) or any(not isinstance(name, str) for name in names):
        raise RuntimeError("Ambiguous tenant names")
    # C2 assigns its local switch ports by list order, so order is significant.
    result = {"ipv4_block": state["ipv4_block"], "ipv6_block": state["ipv6_block"],
              "tenant_order": names}
    for item in items:
        if set(item) != {"name", "hosts", "vni", "subnet"}:
            raise RuntimeError("Unexpected or missing tenant fields")
        for key in ("hosts", "vni", "subnet"):
            result[item["name"] + "." + key] = item[key]
    return result


def differences(old, new):
    left, right = fields(old), fields(new)
    changes = []
    for key in sorted(left.keys() | right.keys()):
        before = json.dumps(left[key]) if key in left else "<absent>"
        after = json.dumps(right[key]) if key in right else "<absent>"
        if before != after:
            changes.append(f"{key}: {before} -> {after}")
    return changes


def run(client, action, intent=INTENT):
    print(f"\n[MOCK] {action.upper()} | CHECK {intent.name}", flush=True)
    desired = validate(intent)
    print("CHECK passed using C1 and yanglint")
    running, baseline, version = client.read()
    drift = differences(baseline, running)
    changes = differences(running, desired)
    for change in drift:
        print("DRIFT since last applied:", change)
    print(f"PLAN {len(changes)} field change(s)")
    for change in changes:
        print("  " + change)
    if action == "plan":
        return 0
    if action == "audit":
        return 3 if drift or changes else 0
    if action != "apply":
        raise ValueError("Unknown action")
    if changes:
        client.apply(desired, version)
        print("APPLY sent one conditional PUT")
    else:
        print("APPLY skipped | zero writes")
    actual, _, new_version = client.read()
    remaining = differences(actual, desired)
    if remaining:
        raise RuntimeError("VERIFY mismatch: " + ", ".join(remaining))
    client.verify(new_version)
    print("VERIFY passed | mock state matches intent. No Mininet packets tested.")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["plan", "apply", "audit"])
    parser.add_argument("--intent", type=Path, default=INTENT)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    try:
        return run(Client(args.port), args.action, args.intent)
    except InvalidIntent as error:
        print("CHECK rejected before any API request:", error, file=sys.stderr)
        return 1
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        print("STOP:", error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
