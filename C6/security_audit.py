
"""C6 security audit for TerasHub tenant isolation."""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

sys.path[:0] = [
    str(ROOT / "C1"),
    str(ROOT / "C2"),
    str(ROOT / "C4"),
]

import c2
import network_api as api
import live as c4_live
from validate import validate


INTENT_PATH = ROOT / "C1" / "intent.json"
OUTPUT_DIR = ROOT / "results" / "C6"


def report(message):
    print(message)


def main():
    lab = None
    evidence = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "vni_checks": [],
        "connectivity": {},
        "tenant_isolation": {},
        "passed": False,
    }

    try:
        # 1. Validate the network intent.
        report("CHECK: Validating network intent...")
        validate(INTENT_PATH)

        tenants = c2.load_intent(INTENT_PATH)

        # 2. Start a fresh Mininet network.
        c2.preflight()
        report("\nStarting Mininet network...")

        lab = api.configure_topology(str(INTENT_PATH))
        report("Network started successfully.")

        # 3. Check the VXLAN VNI assignments on both edges.
        report("\nSECURITY CHECK 1: VXLAN tenant separation")

        state = api.get_network_state(lab)

        expected_vnis = {
            f"vx{index}": tenant["vni"]
            for index, tenant in enumerate(tenants, 1)
        }

        for side in ("a", "b"):
            edge_name = "edge-" + side
            node = lab.net["vt" + side]

            actual_vnis = c4_live.read_vnis(
                node,
                state["vxlan"][edge_name],
            )

            passed = actual_vnis == expected_vnis

            result = {
                "edge": edge_name,
                "expected": expected_vnis,
                "actual": actual_vnis,
                "passed": passed,
            }

            evidence["vni_checks"].append(result)

            report(
                f"{'PASS' if passed else 'FAIL'}: "
                f"{edge_name} VNI assignments: {actual_vnis}"
            )

        # 4. Check that same-tenant communication works.
        report("\nSECURITY CHECK 2: Same-tenant connectivity")

        connectivity = api.verify_connectivity(lab)

        connectivity_passed = (
            connectivity["passed"]
            and len(connectivity["results"]) == 6
        )

        evidence["connectivity"] = {
            "passed": connectivity_passed,
            "total_tests": len(connectivity["results"]),
            "results": connectivity["results"],
        }

        report(
            f"{'PASS' if connectivity_passed else 'FAIL'}: "
            f"Same-tenant connectivity "
            f"{sum(r['passed'] for r in connectivity['results'])}/"
            f"{len(connectivity['results'])} tests passed."
        )

        # 5. Check that different tenants cannot communicate.
        report("\nSECURITY CHECK 3: Cross-tenant isolation")

        isolation = api.verify_isolation(lab)

        isolation_passed = (
            isolation["passed"]
            and len(isolation["results"]) == 30
        )

        evidence["tenant_isolation"] = {
            "passed": isolation_passed,
            "total_tests": len(isolation["results"]),
            "results": isolation["results"],
        }

        report(
            f"{'PASS' if isolation_passed else 'FAIL'}: "
            f"Tenant isolation "
            f"{sum(r['passed'] for r in isolation['results'])}/"
            f"{len(isolation['results'])} tests passed."
        )

        # Show any failed isolation tests.
        for result in isolation["results"]:
            if not result["passed"]:
                report(
                    "FAILED: "
                    f"{result['source']} -> {result['destination']}"
                )

        # 6. Overall security audit result.
        vni_passed = (
            len(evidence["vni_checks"]) == 2
            and all(item["passed"] for item in evidence["vni_checks"])
        )

        evidence["passed"] = (
            vni_passed
            and connectivity_passed
            and isolation_passed
        )

        report("\n" + "=" * 55)
        report(
            "OVERALL SECURITY AUDIT: "
            + ("PASS" if evidence["passed"] else "FAIL")
        )
        report("=" * 55)

    except Exception as error:
        evidence["error"] = str(error)
        report(f"\nSECURITY AUDIT ERROR: {error}")

    finally:
        if lab is not None:
            report("\nStopping Mininet...")
            api.stop_network(lab)
            report("Network stopped.")

        # 7. Save the security evidence.
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

        filename = (
            "c6-security-"
            + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            + ".json"
        )

        output_path = OUTPUT_DIR / filename

        output_path.write_text(
            json.dumps(evidence, indent=2),
            encoding="utf-8",
        )

        report(f"\nSecurity evidence saved to: {output_path}")

    if not evidence["passed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
