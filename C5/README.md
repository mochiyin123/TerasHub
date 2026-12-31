# TerasHub C5: monitoring and automatic recovery

## Run (PowerShell, container `terashub`, no other lab running, about 4 minutes)

    docker exec terashub python3 C5/monitor.py

A good run ends with `PASS C5 monitor`. Results are saved in `results/C5/`.

## What it does

Each check measures packet loss and average latency for each tenant (`metrics.py`), shows them in a
table, and tests the active core.

Safeguards: three failures in a row before switching, the other core must be healthy, and at most one
switch per run. Route changes go through C4.

| Checks | Injected fault | Expected response |
|---|---|---|
| 3 to 4 | Short core1 glitch | Warning, no switch |
| 6 to 8 | Edge A to core1 cable cut | Switch to core2 |
| 10 to 13 | Core2 broken | Alert, no second switch |

See [ADR 005](../docs/adr/005-monitoring-and-automatic-recovery.md) for the reasons and limits.

`python3 C5/test_metrics.py` takes one set of measurements without injecting faults.

## MTU warning

Each check also warns (`ALERT MTU`) when a tenant's packet size plus 50 bytes does not fit the
smallest link on the active core. It only warns.

    docker exec terashub python3 C5/mtu_demo.py

A good run ends with `PASS C5 MTU warning`.

## AI use

ChatGPT helped draft the first version of the C5 code. Claude rewrote `monitor.py`, suggested the
`C4/live.py` fix and redrafted these documents. We ran the tests in our own Mininet environment.

[Monitor chart](../results/C5/c5-monitor-chart.png)
