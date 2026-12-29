
"""Start the Mininet lab, collect C5 metrics and save them to CSV."""

import csv
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Import the existing C2 and C5 modules.
sys.path.insert(0, str(ROOT / "C2"))
sys.path.insert(0, str(ROOT / "C5"))

import network_api
from metrics import collect_all_metrics


def main():
    lab = None

    try:
        print("Starting TerasHub network...")

        # Start the actual Mininet topology using C2.
        intent_path = ROOT / "C2" / "intent.json"
        lab = network_api.configure_topology(str(intent_path))

        print("Network started successfully.")
        print("Collecting network metrics...\n")

        # Collect measurements from all three tenants.
        results = collect_all_metrics(lab)

        timestamp = datetime.now(timezone.utc)
        timestamp_text = timestamp.isoformat(timespec="seconds")

        # Prepare the output folder.
        output_dir = ROOT / "results" / "C5"
        output_dir.mkdir(parents=True, exist_ok=True)

        # Generate a unique CSV filename.
        filename = (
            "c5-metrics-"
            + timestamp.strftime("%Y%m%dT%H%M%SZ")
            + ".csv"
        )
        output_path = output_dir / filename

        # Save the measurements.
        fieldnames = [
            "timestamp",
            "active_core",
            "tenant",
            "source",
            "destination",
            "packet_loss_percent",
            "avg_latency_ms",
            "status",
            "error",
        ]

        with output_path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames)
            writer.writeheader()

            for result in results:
                writer.writerow({
                    "timestamp": timestamp_text,
                    "active_core": lab.active,
                    "tenant": result["tenant"],
                    "source": result["source"],
                    "destination": result["destination"],
                    "packet_loss_percent": result.get(
                        "packet_loss_percent"
                    ),
                    "avg_latency_ms": result.get("avg_latency_ms"),
                    "status": result["status"],
                    "error": result.get("error", ""),
                })

        # Display the measurements.
        print("NETWORK MONITORING RESULTS")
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
        print(f"Active path: {lab.active}")
        print(f"CSV saved to: {output_path}")

    finally:
        # Always stop Mininet, even if metric collection fails.
        if lab is not None:
            print("\nStopping Mininet...")
            network_api.stop_network(lab)
            print("Network stopped.")


if __name__ == "__main__":
    main()
