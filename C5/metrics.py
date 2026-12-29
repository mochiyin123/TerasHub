
"""Collect network performance metrics from the live Mininet lab."""

import re
import sys
from pathlib import Path

# Find the project root directory.
ROOT = Path(__file__).resolve().parent.parent

# Import the existing C2 network functions.
sys.path.insert(0, str(ROOT / "C2"))

import c2


# Each test starts from the correct tenant's Mininet host.
TENANT_PROBES = [
    {
        "tenant": "startup",
        "source": "startup-h1",
        "destination": "10.58.1.20",
    },
    {
        "tenant": "research",
        "source": "research-h1",
        "destination": "10.58.1.20",
    },
    {
        "tenant": "building",
        "source": "cctv-h1",
        "destination": "10.58.2.20",
    },
]


def collect_metric(lab, tenant, source, destination):
    """Send five ping packets and calculate network metrics."""

    try:
        status, output = c2.command(
            lab.net.get(source),
            "ping",
            "-4",
            "-c", "5",
            "-W", "1",
            destination,
            check=False,
            timeout=8,
        )

    except Exception as error:
        return {
            "tenant": tenant,
            "source": source,
            "destination": destination,
            "packet_loss_percent": None,
            "avg_latency_ms": None,
            "status": "UNKNOWN",
            "error": str(error),
        }

    # Extract packet loss percentage.
    loss_match = re.search(
        r"([\d.]+)% packet loss",
        output,
    )

    # Extract average round-trip latency.
    latency_match = re.search(
        r"rtt min/avg/max/mdev = [\d.]+/([\d.]+)/",
        output,
    )

    packet_loss = (
        float(loss_match.group(1))
        if loss_match else None
    )

    avg_latency = (
        float(latency_match.group(1))
        if latency_match else None
    )

    # Do not report missing measurements as zero.
    if packet_loss is None:
        result_status = "UNKNOWN"
    elif packet_loss == 0 and status == 0:
        result_status = "HEALTHY"
    else:
        result_status = "DEGRADED"

    return {
        "tenant": tenant,
        "source": source,
        "destination": destination,
        "packet_loss_percent": packet_loss,
        "avg_latency_ms": avg_latency,
        "status": result_status,
    }


def collect_all_metrics(lab):
    """Collect metrics for all three tenants."""

    results = []

    for probe in TENANT_PROBES:
        result = collect_metric(
            lab,
            probe["tenant"],
            probe["source"],
            probe["destination"],
        )

        results.append(result)

    return results
