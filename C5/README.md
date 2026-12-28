
# TerasHub | C5 monitoring and automatic recovery

C5 monitors the performance of the TerasHub multi-tenant network and
demonstrates automatic recovery when the active underlay path becomes
unhealthy.

It uses the existing C2 Mininet topology and C4 safe change pipeline.
Python 3.8+ and the project's Mininet, Open vSwitch and Linux networking
environment are required.

## Quick demonstration

Run both commands from PowerShell using the group's Docker container.

First, collect network performance metrics:

```bash
docker exec terashub python3 C5/test_metrics.py
```

Then, demonstrate monitoring and automatic recovery:

```bash
docker exec terashub python3 C5/monitor.py
```

Both commands create a fresh Mininet lab and stop it when finished.
Do not run another Mininet lab at the same time.

Only a completed run ending in PASS counts as a successful demonstration.

## How it works

### 1. Network performance monitoring

metrics.py collects two metrics from each tenant:

- Packet loss percentage.
- Average round-trip latency in milliseconds.

Each measurement sends five IPv4 ping packets from the correct
tenant namespace to its paired destination.

| Tenant | Source | Destination |
|---|---|---|
| Startup | startup-h1 | 10.58.1.20 |
| Research | research-h1 | 10.58.1.20 |
| Building | cctv-h1 | 10.58.2.20 |

Startup and Research share the same IPv4 subnet, so measurements
must originate from the correct Mininet host namespace.

The metric status is classified as:

- HEALTHY: zero packet loss and a successful ping command.
- DEGRADED: packet loss or an unsuccessful measurement.
- UNKNOWN: packet loss measurement could not be read.

test_metrics.py starts the topology, collects measurements, displays
a results table and saves the output as a UTC-timestamped CSV file.

### 2. Automatic recovery

monitor.py performs a controlled recovery demonstration.

The process is:

1. Validate the network intent using C1.
2. Start the Mininet topology with C2.
3. Collect baseline metrics.
4. Check the health of the active Core 1 path.
5. Simulate a Core 1 forwarding failure by disabling IPv4 forwarding
   inside the disposable Mininet lab.
6. Detect the unhealthy active path and check Core 2.
7. Request a path change through the C4 live pipeline.
8. Verify both edge routes, VXLAN VNIs, connectivity and tenant isolation.
9. Collect post-recovery metrics.
10. Save the measurements and stop the Mininet lab.

The recovery change uses the existing C4 CHECK, PLAN, APPLY and VERIFY
process. C5 does not directly modify the edge routes.

## Safeguards

- Only configured Core 1 and Core 2 paths are considered.
- C5 checks the health of the alternative path before requesting recovery.
- Recovery is limited to one attempt per demonstration run.
- If no healthy alternative exists, the process stops with an error.
- The C4 pipeline verifies the routes and tenant connectivity after recovery.

The current implementation is a controlled demonstration runner,
not a continuously running monitoring service.

The simulated failure tests a Core 1 forwarding failure. It does not
cover every possible physical-link or network failure.

## What the evidence means

Metric collection results are saved in:

`results/C5/c5-metrics-<timestamp>.csv`

Automatic recovery results are saved in:

`results/C5/c5-monitor-<timestamp>.csv`

The monitoring CSV records the baseline and post-recovery measurements,
including the active core, tenant, packet loss, average latency and status.

The successful recovery demonstration produced these verification results:

- Core 1 failure detected.
- Core 2 health check passed.
- C4 automatic path change completed.
- Same-tenant connectivity: 6/6 passed.
- Tenant isolation: 30/30 passed.
- Post-recovery measurements: all three tenants HEALTHY.

Latency values may differ between runs because they depend on the
Mininet and Docker environment. They are individual test measurements,
not long-term performance guarantees.

## AI use

ChatGPT helped draft the C5 metric collection and monitoring code, recovery demonstration and troubleshooting instructions.

The team ran the network tests in its own Mininet environment and should review and understand the implementation and actual results
before submission.
