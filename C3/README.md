# C3: one job, two ways (failover)

The job: when core1 fails, traffic must move to core2 by itself. Built twice on the C2 network,
with the same tenants, addresses and VXLAN tunnels.

| | Method 1: routing | Method 2: OpenFlow |
|---|---|---|
| Cores | Linux routers (as in C2) | Open vSwitch switches |
| Rule | Two routes per edge: core1 metric 10, core2 metric 20 | Fast-failover group: core1 port, else core2 port |
| Who reacts | The Linux kernel at each edge | The switch at each edge, with no controller |

## Run

One command, as root, from the repository root, with no other lab running (about 8 minutes):

    python3 C3/c3.py --trials 10

With the group's container (PowerShell):

    docker exec terashub python3 C3/c3.py --trials 10

Quick check first: add `--trials 1`. If a run is interrupted, clean up with `mn -c`.
If Open vSwitch has no kernel module, set `C3_DATAPATH=user`:
`docker exec -e C3_DATAPATH=user terashub python3 C3/c3.py --trials 10`

## What one trial does

1. startup-h1 pings startup-h2 (10.58.1.20) every 5 ms for 5 seconds, through the tunnel.
2. After 1 second the failure happens.
3. Outage = lost pings x 5 ms, so results are accurate to about 5 ms, not better.
4. core1 is restored and the script waits until traffic flows again.

Two failures are tested:

- `core`: core1 dies, so both edges see their cable to core1 go down.
- `link`: only the edge A to core1 cable goes down. Edge B still sees its own cable up.

Both methods look only at the edge's own cable. In the `link` case edge B can therefore keep
sending replies to core1, which cannot deliver them. Check whether your results show this. C2's
`reconcile()` handles this case because it pings across the core and then moves both edges.

## Output

`results/C3/c3-<time>.txt` (rules installed, every trial, summary table) and the matching `.csv`.

## Limits

- One virtual machine, light traffic. Real switches and links will give different times.
- Method 2 replaces the C2 routers with switches, so it is a separate lab from Method 1.
- Method 2's tunnels leave out the optional outer UDP checksum.
