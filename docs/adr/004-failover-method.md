# ADR 004 - Failover Method

**Component:** C3 - One job, two ways
**Status:** Accepted

## 1. What did we have to decide, and why does it matter?

If core1 fails, all three tenants lose the connection between the two edges. That includes the
building's CCTV and door systems, so an outage affects safety as well as the tenants' work. Traffic
must move to core2 without anyone acting. We had to choose how the network does this.

## 2. Which options did we consider?

1. **Ordinary routing.** Each edge has two routes to the other edge: core1 (metric 10, preferred)
   and core2 (metric 20, backup). The Linux kernel uses the backup when the core1 cable goes down.
2. **OpenFlow fast failover.** The cores and uplinks are Open vSwitch switches. Each edge switch has
   a group that sends traffic to the core1 port while it is up, otherwise to the core2 port.

Both carried the same tenants, addresses and VXLAN tunnels, and faced the same failures.

## 3. What did we choose, and what is the evidence?

We ran 10 trials of each failure for each method on 28 December 2026. startup-h1 pinged startup-h2
every 5 ms for 5 seconds, and the failure happened after 1 second. Outage is lost pings x 5 ms.

| Method | Failure | Recovered | Mean outage | Min | Max |
|---|---|---|---|---|---|
| Routing | core1 dies | 10/10 | 3 ms | 0 ms | 5 ms |
| OpenFlow | core1 dies | 10/10 | 6 ms | 5 ms | 10 ms |
| Routing | only the edge A to core1 cable is cut | 0/10 | no recovery | - | - |
| OpenFlow | only the edge A to core1 cable is cut | 0/10 | no recovery | - | - |

Evidence: [full log](../../results/C3/c3-20261228T060947Z.txt) and
[data](../../results/C3/c3-20261228T060947Z.csv).

**We chose ordinary routing.**

- Both methods recovered every time when core1 died. Routing lost 0 or 1 ping per trial and OpenFlow
  lost 1 or 2. That gap is about one ping, close to the limit of what this test can measure, so we
  do not claim that routing is faster in general.
- Neither method recovered when only one cable was cut, so OpenFlow gave no extra protection.
- With similar results, the simpler design wins. Our C2 cores are already Linux routers, so routing
  adds one backup route per edge. OpenFlow would mean replacing the cores with switches and
  maintaining groups and flow rules.

## 4. What does it cost, and what would make us change it?

**Cost.** Each edge only watches its own cable. When the edge A to core1 cable was cut, edge A moved
to core2, but edge B still saw its own cable up and kept sending replies to core1, which could not
deliver them. Backup routes alone are therefore not enough. The C5 monitor covers this case: it
pings across the active core and moves both edges together. In its own test it recovered from this
cut cable ([data](../../results/C5/c5-monitor-20261228T212748Z.csv)), but that took about 80 seconds.

**How this fits with ADR 005.** This record compares routing with OpenFlow. The main network also uses
Linux routing, but with one active route that the C5 monitor changes through C4. Its 80 seconds were
for a cut cable and our 3 ms for a dead core1, so the two times are not a direct comparison.

**Not in the main network yet.** We tested the backup routes only in the C3 lab (`C3/c3.py`). The
main C2 network has one route per edge, so if core1 dies there, traffic stays down until the C5
monitor or a person switches cores. Adding the backup routes means changing C2's `select_path()`, and
C4's `observe()`, which stops if it finds more than one route. C2, C4, C5 and C6 would then need to be
tested again.

**Limits of the test.** One laptop, light traffic, and results accurate to about 5 ms. Open vSwitch
ran in software (`datapath=user`), which may have slowed OpenFlow. Real equipment would differ.

**We would change this if** the cores became OpenFlow switches for another reason, or if a test on
real equipment showed a clear difference. The next step is to add the backup routes to the main
network: they would react to a dead core within milliseconds, and the C5 monitor would cover the
failures they cannot see.

## Repeat measurement on 30 December 2026

In the [40-trial repeat](../../results/C3/c3-20261230T100555Z.csv), both methods recovered in 10/10 core failures and 0/10 single-link failures. Mean estimated outage for a core failure was 5.0 ms for routing and 6.5 ms for OpenFlow, calculated from the CSV. The [console table](../../results/C3/c3-20261230T100555Z.txt) rounds to whole milliseconds. These are separate measurements from the 28 December results above. The difference is smaller than one 5 ms probe interval. Mininet also warned that it could not set resource limits. Host scheduling may affect these estimates.
