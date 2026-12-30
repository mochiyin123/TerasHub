# ADR 007 · Tenant MTU on the backup path

- Status: Implemented and tested in the Group 9 lab
- Date: 2026-12-30
- Component: Curveball, C1, C2, C4 and C5
- Owner: Group 9

## Problem

After traffic moved to Core 2, researchers could sign in and browse, but large dataset transfers stalled. Our
checks still passed because they used small pings. We had to decide how to make the backup usable for real
work, not only reachable. All three tenants use the same backup, so it matters to every tenant in Teras Hub.

## Decision

Apply a 1350-byte host MTU through the C4 pipeline to all six tenant hosts. All three tenants share the same underlay. The minimum tested link carries 1400 bytes and our IPv4 VXLAN encapsulation needs 50 bytes.

## Alternatives

| Option | Benefit | Cost or constraint |
|---|---|---|
| Raise every limiting link to at least 1500 bytes | Retains a 1450-byte host MTU on both paths | Requires control over every limiting link and verification in both directions |
| Reduce tenant MTU to 1350 bytes through C4 | Works while the 1400-byte link remains in service and can be applied before failover | Reduces the maximum tenant IP packet size by about 6.9% on both paths. More packets may be needed for a large transfer |

We chose the second option because it works within the restricted path capacity. Returning traffic to Core 1 alone leaves the next failover exposed. We did not benchmark throughput differences between the two options.

## Evidence and acceptance

In the [default experiment](../../results/curveball/20261230T102104Z-default.md), the guard and monitor alerted while all three large downloads still succeeded on the reduced path. In the [black-hole experiment](../../results/curveball/20261230T102439Z-blackhole.md), the local file and remote short request each passed 3/3 while all three remote dataset transfers timed out. After mitigation they passed 3/3. Reintroducing the unsafe host MTU triggered both alerts again and reproduced the failure. Repair restored 3/3 transfers.

The first repair wrote six hosts and the second wrote two. Each repeat wrote zero. Connectivity, isolation and the final Core 1 file recheck passed. See the [report and raw evidence links](../../Curveball/REPORT.md) and [C2 API demonstration](../../results/all/20261230T100316Z/09-C2.txt).

## Consequences and review

A plain C2 topology build still requires the C4 policy step. C5 warns about visible MTU mismatches. A hidden provider bottleneck could escape configuration checks, so retain the transfer test. Recalculate the overhead if we introduce IPsec or IPv6 outer headers. Reconsider the larger host MTU if we can verify sufficient capacity across both paths.
