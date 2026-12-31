# ADR 005: Monitoring and automatic recovery

- Status: Accepted
- Component: C5
- Owner: Yan Ping

## 1. What did we have to decide, and why does it matter?

Teras Hub needs a warning when something goes wrong, and recovery that cannot make things worse.
Backup routes alone did not recover from a single cut cable (ADR 004), which would cut tenants and
building systems off between the two edges.

## 2. Which options did we consider?

1. **Switch on the first failed check.** Fast, but one short glitch would move all traffic.
2. **Switch after three failed checks, once per run.** Slower, but ignores short glitches and cannot
   keep flipping between cores.
3. **Backup routes only (no monitor).** ADR 004: 0 of 10 recoveries from a single cut cable.

## 3. What did we choose, and what is the evidence?

Option 2. Each check measures packet loss and average latency for every tenant and tests the active
core. A switch needs three failures in a row, a healthy target and an unused switch allowance. It goes
through the C4 check, plan, apply and verify steps.

| Test (check number) | Result |
|---|---|
| Short core1 glitch (3 to 4) | Warned, did not switch |
| Edge A to core1 cable cut (6 to 8) | Switched to core2; 6 connectivity and 30 isolation checks passed |
| Core2 broken after the switch (10 to 13) | Refused a second switch and raised an alert |

Evidence: `results/C5/c5-monitor-20261228T212748Z.csv`

The first verification after switching had one failed ping (cctv-h1 to door-h2), probably because the
host still remembered the outage. The monitor waits 5 seconds and verifies once more, without writing
any route. The second verification passed.

### Added after the curveball: MTU warning

Small pings pass even when a backup link is too small for large packets. Each check now also compares
every tenant's MTU plus 50 bytes (VXLAN) with the smallest link on the core in use. If it does not fit,
the monitor warns. It does not switch cores or change sizes.

| Test | Result |
|---|---|
| Backup path healthy (1500) | No warning |
| Edge A to core2 link lowered to 1400 | All tenants HEALTHY by ping, but ALERT MTU for all three |
| Link restored | Warning gone |

Evidence: `results/C5/c5-mtu-20261230T044328Z.csv`. The earlier safeguard tests passed again with this
change: `results/C5/c5-monitor-20261230T044527Z.csv`.

The warning reads MTU settings on the core in use only. It cannot see a smaller limit hidden inside a
real network, and it does not warn about the backup core before traffic moves there.

## 4. What does it cost, and what would make us change it?

- Recovery waits for three checks, and our run took about 80 seconds from cut to verified switch. This is far slower
  than the backup routes in ADR 004. Check times are in the CSV.
- After one switch, a person must look before anything else moves. A second failure means an outage.
- It does not switch back to core1 by itself.
- The cut-cable case needed a change in `C4/live.py`: a missing route is now repaired, not treated as
  a reason to stop.
- The demonstration runs 13 checks with injected faults. It is not a permanent service.

We would shorten the checks if this outage is too long for CCTV and door systems.

## 30 December repeat

In the [monitor CSV](../../results/C5/c5-monitor-20261230T101457Z.csv), the first persistent warning was logged at 10:16:34 UTC, the switch at 10:17:39 and the next healthy sample at 10:17:54. These are log times. The [monitor log](../../results/all/20261230T100316Z/12-C5.txt) records a failed connectivity check immediately after switching. Verification passed on retry after five seconds. The monitor refused a further switch at its configured limit. The [MTU warning test](../../results/all/20261230T100316Z/13-C5.txt) also passed.
