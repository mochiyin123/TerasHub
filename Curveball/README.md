# Curveball (Group 9) – The Backup Works for Small Requests

## 1. Overview

The curveball investigates a network problem where small requests remain successful after traffic moves to Core 2, but large research dataset transfers stall.

The implementation reproduces the problem in a controlled Mininet environment, identifies the root cause, applies an MTU correction through the C4 automation pipeline and verifies that the automatic checks detect the problem when it is recreated.

The selected solution reduces the tenant host MTU from 1450 bytes to 1350 bytes to accommodate the restricted backup link and IPv4 VXLAN encapsulation overhead.

Supporting documentation:

- [ADR 007 – Research MTU Decision](../docs/adr/007-research-mtu.md)
- [Curveball Investigation Report](REPORT.md)

## 2. Requirements

The experiment requires the following components:

- Docker
- Python 3
- Mininet
- Open vSwitch (OVS)
- yanglint
- iproute2
- iptables
- iputils-ping

The Docker container must have sufficient privileges to create and manage the Mininet topology. Only one Mininet experiment should run in the container at a time.

The commands below assume that the Docker container is named `terashub` and the working directory is the project root. Replace the container name if necessary.

## 3. Running the Experiment

### 3.1 Offline Tests

Run the C2 MTU API tests and curveball offline tests before starting the live experiment.

```powershell
docker exec terashub python3 C2/test_mtu_api.py

docker exec terashub python3 Curveball/test_offline.py
```

Expected exit code: `0`

### 3.2 MTU API Demonstration

```powershell
docker exec terashub python3 C2/mtu_demo.py
```

This demonstration verifies the following:

- Applying the MTU policy before failover.
- Rejecting an unsafe MTU restoration.
- Attempting rollback when a configuration change fails.
- Restoring the original host MTU after the restricted link is repaired.
- Maintaining tenant connectivity and isolation.
- Confirming that repeated execution produces zero unnecessary writes.

Expected exit code: `0`

### 3.3 Default Experiment

```powershell
docker exec terashub python3 Curveball/run.py
```

The default experiment reduces the backup link MTU to 1400 bytes while allowing outer fragmentation.

The C4 guard and C5 monitor are expected to detect the MTU mismatch. Large file transfers may remain successful because fragmentation is permitted.

In the recorded experiment, all large file transfers succeeded despite the MTU warnings.

Expected result for the recorded configuration:

```text
NO CONSISTENT FILE STALL - inspect fragmentation and retries
```

Expected exit code: `2`

This is an expected control result for the recorded experiment and is accepted by the integrated test runner.

### 3.4 Black-Hole Experiment

```powershell
docker exec terashub python3 Curveball/run.py --black-hole
```

The black-hole experiment introduces controlled network conditions that reproduce the reported transfer problem.

- The Core 2 link MTU is reduced to 1400 bytes.
- Outer IPv4 fragmentation is prevented using the Don't Fragment (DF) flag.
- ICMP fragmentation-needed feedback is suppressed on Core 2.

These conditions cause oversized packets to be dropped without the required feedback for the sender to adjust its packet size.

Expected result:

```text
REPRODUCED AND RECOVERED for this workload and configuration
```

Expected exit code: `0`

### 3.5 Optional Outer DF Experiment

```powershell
docker exec terashub python3 Curveball/run.py --outer-df
```

This optional experiment prevents outer fragmentation while allowing ICMP fragmentation-needed feedback.

It can be used to investigate whether the sender successfully adjusts its packet size when feedback is available.

### 3.6 Running All Curveball Checks

The integrated test runner can execute the curveball offline tests, default experiment and black-hole experiment together.

```powershell
docker exec terashub python3 run_all.py --only CURVEBALL
```

Expected result:

```text
3 of 3 passed
```

Expected exit code: `0`

## 4. Experiment Modes

| Mode | Network Conditions | Expected Behaviour |
|---|---|---|
| Default | Backup link MTU reduced to 1400 bytes | MTU warnings are generated, but file transfers may still succeed |
| `--outer-df` | Reduced MTU with outer fragmentation prevented and ICMP feedback available | The sender may adjust its packet size using the available feedback |
| `--black-hole` | Reduced MTU with outer fragmentation prevented and ICMP feedback suppressed | Large file transfers stall until the MTU policy is applied |

## 5. Exit Codes

The following exit codes apply to `Curveball/run.py`.

| Exit Code | Meaning |
|---|---|
| 0 | The transfer failure was reproduced and successfully repaired |
| 1 | An execution or verification error occurred |
| 2 | All six large downloads during the two fault stages succeeded while the required control checks passed |
| 3 | The experimental results were inconclusive |

The default experiment and black-hole experiment have different expected outcomes. The integrated test runner evaluates each experiment according to its expected exit code.

## 6. Experimental Stages

| Stage | Active Path | Core 2 Link MTU | Host MTU | Purpose |
|---|---|---:|---:|---|
| Primary | Core 1 | 1500 | 1450 | Establish normal network behaviour |
| Backup | Core 2 | 1500 | 1450 | Verify the backup path before introducing the fault |
| Reduced | Core 2 | 1400 | 1450 | Introduce the MTU mismatch |
| Mitigated | Core 2 | 1400 | 1350 | Apply the MTU correction through C4 |
| Recreated | Core 2 | 1400 | 1450 (Research only) | Reintroduce the fault and verify automatic detection |
| Repaired | Core 2 | 1400 | 1350 | Restore the correct MTU through C4 |

Each stage performs the following checks:

- Transfer a 24-byte message three times.
- Transfer a 4 MiB research dataset three times.
- Download the same dataset locally on the server three times.
- Verify the HTTP status, expected file size and SHA-256 digest.
- Perform inner and outer ICMP packet-size tests.
- Verify the active network path and VXLAN identifiers.
- Perform six connectivity checks and 30 directed isolation checks.
- Evaluate the C4 MTU guard and C5 monitoring warning.

Each MTU repair is executed twice to verify idempotency. The second execution must produce zero additional configuration writes.

A final file transfer test is performed three times through Core 1 to verify that the correction does not disrupt the primary path.

## 7. MTU Calculation

VXLAN encapsulation over IPv4 introduces an additional 50 bytes of overhead in the current topology.

| Parameter | Value |
|---|---:|
| Original underlay MTU | 1500 bytes |
| Restricted backup underlay MTU | 1400 bytes |
| Original host MTU | 1450 bytes |
| IPv4 VXLAN overhead | 50 bytes |
| Corrected host MTU | 1350 bytes |
| Maximum safe inner ICMP payload | 1322 bytes |
| Maximum safe outer ICMP payload on the restricted path | 1372 bytes |

The maximum safe host MTU is calculated as follows.

```text
Maximum host MTU = Underlay MTU - VXLAN overhead
                 = 1400 - 50
                 = 1350 bytes
```

The maximum safe inner ICMP payload is calculated as follows.

```text
Maximum ICMP payload = Host MTU - IPv4 header - ICMP header
                     = 1350 - 20 - 8
                     = 1322 bytes
```

## 8. Integration with the Automation Pipeline

### 8.1 C1 – Network Intent and Validation

The desired MTU configuration is stored in the following files:

- [research-mtu.json](../C1/research-mtu.json)
- [teras-mtu.yang](../C1/teras-mtu.yang)

The YANG model validates the MTU policy and ensures that sufficient capacity is reserved for IPv4 VXLAN encapsulation.

The policy applies to all six hosts because all three tenants share the same underlay network.

### 8.2 C2 – MTU Management API

The [MTU API](../C2/mtu_api.py) provides functions to inspect network interface MTUs and safely update tenant host MTU values.

The API supports:

- Reading primary and backup underlay MTU values.
- Reading VXLAN and Linux bridge MTU values.
- Reading tenant host MTU values.
- Reducing host MTU values.
- Restoring host MTU values when configured capacity permits.
- Attempting safe rollback when a configuration change fails.

### 8.3 C4 – Automated Configuration Pipeline

The [MTU pipeline](../C4/mtu_pipeline.py) applies the correction through four stages.

| Stage | Implementation |
|---|---|
| Check | Validate the MTU policy and inspect configured network capacity |
| Plan | Identify hosts whose MTU differs from the desired configuration |
| Apply | Update affected hosts through the C2 MTU API |
| Verify | Confirm that the resulting host MTU values match the validated policy |

The pipeline supports execution while either Core 1 or Core 2 is active.

The initial correction updates all six tenant hosts. Repeated execution produces zero additional writes.

When the fault is recreated on the two Research hosts, the pipeline updates only those two hosts.

### 8.4 C5 – Automatic Monitoring

The [C5 monitor](../C5/monitor.py) compares tenant host MTU values, including VXLAN overhead, against the smallest configured link MTU on the active core.

An alert is generated when the required packet size exceeds the available configured capacity.

An example warning recorded during recurrence testing is shown below.

```text
ALERT MTU: smallest core2 link is 1400, too small for research. Large transfers may stall
```

C5 provides automatic detection of the MTU mismatch. The C4 pipeline performs the configuration repair when invoked.

## 9. Experimental Results

The following results were obtained from the Mininet experiments conducted on 30 December 2026.

| Stage | Default Large Transfer | Black-Hole Large Transfer | MTU Alert |
|---|---|---|---|
| Primary | 3/3 | 3/3 | No |
| Backup | 3/3 | 3/3 | No |
| Reduced | 3/3 | 0/3 | Yes |
| Mitigated | 3/3 | 3/3 | No |
| Recreated | 3/3 | 0/3 | Yes |
| Repaired | 3/3 | 3/3 | No |

Additional verification results:

- Local dataset downloads passed 3/3 at every stage.
- Short message transfers passed 3/3 at every stage.
- Initial MTU correction produced six writes.
- Repeated MTU correction produced zero writes.
- Recurrence repair produced two writes.
- Repeated recurrence repair produced zero writes.
- All six connectivity checks passed.
- All 30 directed isolation checks passed.
- Final Core 1 dataset transfers passed 3/3 in both experiments.

## 10. Limitations and Future Improvements

The current implementation has several limitations.

- The reduced link MTU, outer DF setting and suppressed ICMP feedback are controlled experimental conditions introduced to reproduce the reported problem.
- The C4 guard and C5 MTU warning rely on configured interface values. A lower effective path MTU may remain undetected when the interface settings appear correct.
- The initial C2 network deployment retains the original host MTU of 1450 bytes. The MTU policy must be explicitly applied through the C4 pipeline.
- The 50-byte encapsulation allowance applies to the current IPv4 VXLAN topology. Additional encapsulation, including IPsec, would require the MTU policy to be recalculated.
- Large file transfer testing was limited to the Research hosts.

Future improvements could include active packet-size probing to verify the effective forwarding capacity of both network paths and automatic application of the MTU policy during initial network deployment.

## 11. Supporting Evidence

- [Full integrated test summary](../results/all/20261230T100316Z/summary.md)
- [C2 MTU API demonstration](../results/all/20261230T100316Z/09-C2.txt)
- [Default experiment table](../results/curveball/20261230T102104Z-default.md)
- [Default experiment measurements](../results/curveball/20261230T102104Z-default.jsonl)
- [Default experiment log](../results/all/20261230T100316Z/16-CURVEBALL.txt)
- [Black-hole experiment table](../results/curveball/20261230T102439Z-blackhole.md)
- [Black-hole experiment measurements](../results/curveball/20261230T102439Z-blackhole.jsonl)
- [Black-hole experiment log](../results/all/20261230T100316Z/17-CURVEBALL.txt)

## 12. Related Files

| File | Purpose |
|---|---|
| [run.py](run.py) | Executes the live curveball experiment |
| [fetch.py](fetch.py) | Performs HTTP file transfers and records measurements |
| [summary.py](summary.py) | Generates Markdown result tables |
| [test_offline.py](test_offline.py) | Runs offline regression tests |
| [REPORT.md](REPORT.md) | Documents the investigation, experimental results and reflection |
| [ADR 007](../docs/adr/007-research-mtu.md) | Records the selected solution and its justification |