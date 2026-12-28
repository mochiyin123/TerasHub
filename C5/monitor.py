
"""C5 monitoring and automatic failover demonstration."""

import csv
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Make the existing project modules available.
sys.path[:0] = [
    str(ROOT / "C1"),
    str(ROOT / "C2"),
    str(ROOT / "C4"),
    str(ROOT / "C5"),
]

import c2
import network_api as api
import live as c4_live

from metrics import collect_all_metrics
from validate import validate


INTENT_PATH = ROOT / "C1" / "intent.json"
OUTPUT_DIR = ROOT / "results" / "C5"

MAX_RECOVERY_ATTEMPTS = 1


def show_metrics(results, active_core, phase):
    """Display the measurements collected during one monitoring cycle."""

    print(f"\n{phase}")
    print(f"Active path: {active_core}")
    print("-" * 65)
    print(
        f"{'Tenant':<12}"
        f"{'Packet Loss':<18}"
        f"{'Avg Latency':<18}"
        f"{'Status'}"
    )
    print("-" * 65)

    for result in results:
        loss = result["packet_loss_percent"]
        latency = result["avg_latency_ms"]

        loss_text = (
            "N/A" if loss is None else f"{loss:.1f}%"
        )
        latency_text = (
            "N/A" if latency is None else f"{latency:.3f} ms"
        )

        print(
            f"{result['tenant']:<12}"
            f"{loss_text:<18}"
            f"{latency_text:<18}"
            f"{result['status']}"
        )

    print("-" * 65)


def save_metrics(writer, results, active_core, phase):
    """Save one monitoring cycle to the CSV file."""

    timestamp = datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    )

    for result in results:
        writer.writerow({
            "timestamp": timestamp,
            "phase": phase,
            "active_core": active_core,
            "tenant": result["tenant"],
            "source": result["source"],
            "destination": result["destination"],
            "packet_loss_percent": result["packet_loss_percent"],
            "avg_latency_ms": result["avg_latency_ms"],
            "status": result["status"],
            "error": result.get("error", ""),
        })


def detect_recovery_target(lab, active_core, primary, backup):
    """Find a healthy alternative to the currently active path."""

    print("\nMONITOR: Checking active path health...")

    if lab.healthy(active_core):
        print(f"MONITOR: {active_core} is healthy.")
        return None

    print(f"ALERT: {active_core} is unhealthy!")

    # Only consider the other path configured by C4.
    candidates = [
        core for core in (primary, backup)
        if core != active_core
    ]

    for candidate in candidates:
        print(f"MONITOR: Checking {candidate}...")

        if lab.healthy(candidate):
            print(f"MONITOR: {candidate} is healthy.")
            return candidate

        print(f"WARNING: {candidate} is also unhealthy.")

    raise RuntimeError(
        "No healthy alternative path. Automatic recovery stopped."
    )


def main():
    lab = None

    # Validate the network intent before starting Mininet.
    print("CHECK: Validating C1 network intent...")
    validate(INTENT_PATH)

    tenants = c2.load_intent(INTENT_PATH)

    # Read the primary and backup paths from C4.
    primary = c4_live.check_path("primary")
    backup = c4_live.check_path("backup")

    if (primary, backup) != ("core1", "core2"):
        raise RuntimeError("Unexpected primary or backup configuration.")

    print(f"Primary path: {primary}")
    print(f"Backup path: {backup}")

    # Ensure another lab is not already running.
    c2.preflight()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    filename = (
        "c5-monitor-"
        + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + ".csv"
    )

    output_path = OUTPUT_DIR / filename

    fieldnames = [
        "timestamp",
        "phase",
        "active_core",
        "tenant",
        "source",
        "destination",
        "packet_loss_percent",
        "avg_latency_ms",
        "status",
        "error",
    ]

    try:
        print("\nStarting Mininet network...")
        lab = api.configure_topology(str(INTENT_PATH))

        print("Network started successfully.")

        with output_path.open(
            "w",
            newline="",
            encoding="utf-8",
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=fieldnames,
            )
            writer.writeheader()

            # Monitoring cycle 1: baseline.
            baseline = collect_all_metrics(lab)

            show_metrics(
                baseline,
                lab.active,
                "BASELINE METRICS",
            )

            save_metrics(
                writer,
                baseline,
                lab.active,
                "baseline",
            )

            file.flush()

            if lab.active != primary:
                raise RuntimeError(
                    "Network did not start on the configured primary path."
                )

            print("\nTEST: Injecting a temporary core1 forwarding failure.")

            # TEST ONLY: Disable packet forwarding on Core 1.
            # The network routes remain available for C4 to inspect.
            status, output = c2.command(
                lab.net["core1"],
                "sysctl",
                "-w",
                "net.ipv4.ip_forward=0",
                check=False,
            )

            if status != 0:
                raise RuntimeError(
                    "Could not inject core1 forwarding failure: " + output
                )

            time.sleep(0.5)


            # Monitor detects the failed path and chooses a healthy backup.
            active_before = lab.active

            target = detect_recovery_target(
                lab,
                active_before,
                primary,
                backup,
            )

            if target is None:
                raise RuntimeError(
                    "The injected failure was not detected."
                )

            # Safeguard: only one automatic recovery attempt per run.
            recovery_attempts = 0

            if recovery_attempts >= MAX_RECOVERY_ATTEMPTS:
                raise RuntimeError(
                    "Recovery attempt limit reached."
                )

            recovery_attempts += 1

            print("\nAUTOMATIC RECOVERY")
            print(
                f"Requesting C4 pipeline: "
                f"{active_before} -> {target}"
            )

            # All configuration changes go through C4.
            changed = c4_live.reconcile(
                lab,
                tenants,
                target,
                previous=active_before,
            )

            if not changed:
                raise RuntimeError(
                    "C4 did not apply the expected recovery change."
                )

            # Confirm that the selected path is still healthy.
            if lab.active != target or not lab.healthy(target):
                raise RuntimeError(
                    "Recovery verification failed."
                )

            print(f"PASS: Automatically recovered to {target}.")

            # Monitoring cycle 2: after automatic recovery.
            recovered = collect_all_metrics(lab)

            show_metrics(
                recovered,
                lab.active,
                "POST-RECOVERY METRICS",
            )

            save_metrics(
                writer,
                recovered,
                lab.active,
                "post_recovery",
            )

            file.flush()

        print("\nPASS C5 automatic recovery demonstration.")
        print(f"Recovery attempts: {recovery_attempts}")
        print(f"Evidence saved to: {output_path}")

    finally:
        if lab is not None:
            print("\nStopping Mininet...")
            api.stop_network(lab)
            print("Network stopped.")


if __name__ == "__main__":
    main()
