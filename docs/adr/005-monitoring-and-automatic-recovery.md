
# ADR 005: Network Monitoring and Automatic Recovery

- Status: Accepted
- Date: 2026-12-29
- Decision owner: C5

## Context

TerasHub requires network monitoring to detect performance problems and
recover from underlay failures without manually changing network routes.

The monitoring component must measure network performance, identify an
unhealthy path, select a healthy alternative, and verify that recovery
does not affect tenant connectivity or isolation.

## Decision

C5 uses Python-based monitoring integrated with the existing C2 network
and C4 safe change pipeline.

Two metrics are collected:

1. Packet loss percentage, measured using five IPv4 ping packets.
2. Average round-trip latency, measured in milliseconds.

Measurements are collected separately from Startup, Research, and Building
tenant hosts.

When the active path becomes unhealthy, C5 checks the configured alternative
path. It requests recovery through C4 rather than modifying routes directly.

## Recovery Workflow

1. Collect baseline network metrics.
2. Check the active underlay path.
3. Detect an unhealthy active path.
4. Check whether the alternative path is healthy.
5. Request the C4 CHECK, PLAN, APPLY, and VERIFY workflow.
6. Verify tenant connectivity and isolation.
7. Collect post-recovery metrics.
8. Save monitoring results in CSV format.

## Safeguards

- Only the configured Core 1 and Core 2 paths are considered.
- C5 does not select an alternative path unless its health check passes.
- Automatic recovery is limited to one attempt per demonstration run.
- If neither path is healthy, recovery stops with an error.
- All route changes go through the existing C4 pipeline.
- Recovery is considered successful only after route, VXLAN, connectivity,
  and tenant isolation verification.

## Test Evidence

A controlled failure was injected by disabling IPv4 forwarding on Core 1
inside a disposable Mininet lab.

C5 detected that Core 1 was unhealthy and that Core 2 was healthy.

The C4 pipeline successfully switched both edges to Core 2.

Verification results:

- Same-tenant connectivity: 6/6 passed.
- Tenant isolation: 30/30 passed.
- Automatic recovery: passed.
- Post-recovery measurements: all three tenants healthy.

### Baseline Measurements

| Tenant | Packet Loss | Average Latency |
|---|---:|---:|
| Startup | 0.0% | 0.896 ms |
| Research | 0.0% | 0.449 ms |
| Building | 0.0% | 0.319 ms |

### Post-Recovery Measurements

| Tenant | Packet Loss | Average Latency |
|---|---:|---:|
| Startup | 0.0% | 0.324 ms |
| Research | 0.0% | 0.398 ms |
| Building | 0.0% | 0.149 ms |

Evidence file:

`results/C5/c5-monitor-20261228T183418Z.csv`

## Consequences and Limitations

The monitoring component provides measurable network metrics and a
controlled automatic recovery demonstration.

The current implementation is a demonstration runner rather than a
continuously running monitoring service. It collects baseline and
post-recovery measurements during one execution.

The failure test simulates a Core 1 forwarding failure. It does not
demonstrate every possible physical-link or network failure.

The measured latency values are specific to the test environment and
should not be treated as long-term network performance guarantees.
