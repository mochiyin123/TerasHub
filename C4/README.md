# Teras Hub C4 – Safe Change Pipeline

- Component: C4
- Owner: Nariesya
- Status: Implemented and tested

## 1. Overview

C4 provides an automated configuration pipeline that validates network
intent, identifies required changes, applies changes through an API
and verifies the resulting network state.

The pipeline follows four stages.

| Stage | Description |
|---|---|
| Check | Validate the network intent using C1 and inspect the current network state. |
| Plan | Compare the current configuration with the desired configuration and identify required changes. |
| Apply | Apply the required changes through an API. |
| Verify | Confirm that the resulting configuration matches the intended state. |

C4 supports two testing environments.

- A local HTTP mock API for testing configuration changes without a running network.
- A live Mininet environment integrated with the C2 Python network API.

The pipeline also supports idempotency, configuration drift detection
and the MTU policy introduced for the curveball.

## 2. Requirements

The local mock demonstration requires the following.

- Python 3.8 or later
- yanglint
- C1/validate.py
- C1/intent.json
- C1/teras-hub.yang

No additional Python packages or Mininet privileges are required
for the mock demonstration.

The live implementation requires the C2 network environment,
Mininet, Open vSwitch and appropriate privileges.

Run all commands from the repository root inside the Linux container.

## 3. Local Mock Demonstration

Run the automated demonstration.

```bash
python3 C4/demo.py
```

The demonstration starts a temporary HTTP server and performs the
following checks.

1. Reject an invalid configuration containing a duplicate VNI.
2. Generate a read-only configuration plan.
3. Apply the validated configuration.
4. Repeat the same configuration to verify idempotency.
5. Simulate a manual configuration change.
6. Detect configuration drift.
7. Reject an outdated API request.
8. Repair the configuration and verify the result.

The demonstration uses the following Research VNI values under
the baseline configuration.

| Configuration | Research VNI |
|---|---:|
| Initial mock configuration | 202 |
| Desired configuration | 102 |
| Simulated manual change | 999 |
| Repaired configuration | 102 |

The mock server selects alternative unused values if necessary.
It shuts down automatically when the demonstration finishes.

## 4. Step-by-Step Demonstration

Start the mock API in the first terminal.

```bash
python3 C4/mock_api.py
```

Open a second terminal in the same container and run each command
separately.

### 4.1 Generate a configuration plan

```bash
python3 C4/pipeline.py plan
```

### 4.2 Apply the configuration

```bash
python3 C4/pipeline.py apply
```

### 4.3 Verify idempotency

```bash
python3 C4/pipeline.py apply
```

The second execution should produce zero additional writes.

### 4.4 Simulate configuration drift

```bash
python3 C4/mock_api.py drift
```

### 4.5 Detect configuration drift

```bash
python3 C4/pipeline.py audit
```

The audit should detect the configuration difference and return
exit code 3.

### 4.6 Repair and verify the configuration

```bash
python3 C4/pipeline.py apply
python3 C4/pipeline.py audit
```

The final audit should return exit code 0.

### 4.7 Reject invalid intent

```bash
python3 C4/pipeline.py apply --intent C1/examples/duplicate-vni.json
```

The invalid configuration should be rejected before any HTTP
request is made.

Stop the mock server using Ctrl+C. Restarting the server resets
its temporary configuration.

## 5. Exit Codes

The following exit codes apply to the mock pipeline.

| Exit code | Meaning |
|---|---|
| 0 | Successful operation |
| 1 | Invalid network intent |
| 2 | Tool, communication or verification failure |
| 3 | Configuration difference detected during an audit |

## 6. Mock HTTP API

The standalone mock server runs on `127.0.0.1:8765`.

| Request | Function |
|---|---|
| GET /state | Retrieve the running configuration, last applied configuration and write count. |
| PUT /state | Apply a validated configuration using an If-Match version check. |
| GET /verify | Verify configuration consistency and VNI uniqueness. |
| POST /mock/drift | Simulate a manual configuration change for testing. |

The mock API uses ETag and If-Match headers to prevent outdated
requests from overwriting newer configurations.

An outdated write returns HTTP 412, while invalid configuration
input returns HTTP 422.

## 7. Live Mininet Integration

The live implementation uses `C4/live.py` and the C2 Python API
provided by `C2/network_api.py`.

Run the offline validation.

```bash
python3 C4/live.py
```

Run the live Mininet demonstration in the privileged lab container
with Open vSwitch running.

```bash
python3 C4/live.py --demo
```

The live pipeline reads the installed routes and VXLAN identifiers
at both edges before applying changes.

The demonstration performs the following operations.

1. Verify the initial Core 1 configuration.
2. Switch traffic to Core 2 through the C2 API.
3. Repeat the Core 2 request to verify idempotency.
4. Introduce configuration drift at Edge A.
5. Detect and repair the configuration drift.
6. Return traffic to Core 1.

The pipeline performs six connectivity checks and 30 directed
isolation probes during each verification round.

Missing edge routes can be repaired through the path API when
the target path is healthy. Ambiguous routes, unexpected gateways
and incorrect VXLAN identifiers stop the operation for review.

Detailed execution instructions are available in
[LIVE.md](LIVE.md).

## 8. Idempotency and Configuration Drift Detection

Idempotency prevents unnecessary configuration changes when the
network already matches the desired state.

During the live experiment, repeating the Core 2 request produced
an empty configuration plan and zero additional path writes.

Configuration drift was introduced by deliberately changing
Edge A to Core 1 while Edge B remained on Core 2.

The pipeline detected the difference by reading the installed
routes at both edges, even though the cached active path still
indicated Core 2.

The intended configuration was restored through one C2 API call
and verified successfully.

## 9. Curveball Integration

The C4 pipeline was extended to support MTU configuration following
the investigation of large Research file transfers stalling
on Core 2.

The implementation uses the following files.

| File | Purpose |
|---|---|
| C1/research-mtu.json | Defines the desired MTU policy. |
| C1/teras-mtu.yang | Validates the MTU policy. |
| C2/mtu_api.py | Provides the host MTU configuration API. |
| C4/mtu_pipeline.py | Checks, plans, applies and verifies MTU changes. |
| Curveball/run.py | Reproduces the problem and verifies recovery. |

The minimum underlay MTU is 1400 bytes. After reserving 50 bytes
for IPv4 VXLAN encapsulation, the maximum permitted host MTU
is 1350 bytes.

The policy applies to all six tenant hosts because all three
tenants share the same underlay paths.

The initial application updated six hosts. Repeating the same
policy produced zero additional writes.

When the unsafe MTU was deliberately restored on the two Research
hosts, the C4 guard and C5 monitor detected the problem again.

The MTU policy must be applied explicitly through the C4 pipeline.
A standard C2 topology build does not apply it automatically.

The C4 guard checks configured interface MTU values. A hidden
packet-size restriction that is absent from the interface
configuration may remain undetected. The curveball experiment
includes separate packet-size probes and file transfers to
evaluate actual network behaviour.

Further details are available in the
[Curveball README](../Curveball/README.md) and
[Curveball Report](../Curveball/REPORT.md).

## 10. Experimental Results

The following results were recorded during the Docker and Mininet
experiments on 30 December 2026.

| Test | Result | Status |
|---|---|---|
| Invalid intent rejection | Zero HTTP requests | PASS |
| Mock configuration update | One initial write | PASS |
| Mock idempotency | Zero repeat writes | PASS |
| Outdated mock API request | Rejected | PASS |
| VXLAN regression tests | 5/5 passed | PASS |
| Live Core 1 to Core 2 switch | One path API call | PASS |
| Live idempotency | Zero repeat path writes | PASS |
| Configuration drift detection | Edge A drift detected | PASS |
| Configuration drift repair | One path API call | PASS |
| Connectivity verification | 6/6 per round | PASS |
| Isolation verification | 30/30 directed probes per round | PASS |
| Initial MTU configuration | Six host writes | PASS |
| MTU idempotency | Zero repeat writes | PASS |
| MTU recurrence repair | Two host writes | PASS |

## 11. Testing Evidence

- [VXLAN regression tests](../results/all/20261230T100316Z/05-C4.txt)
- [Mock API demonstration](../results/all/20261230T100316Z/06-C4.txt)
- [Live Mininet pipeline](../results/all/20261230T100316Z/11-C4.txt)
- [Curveball default experiment](../results/all/20261230T100316Z/16-CURVEBALL.txt)
- [Curveball black-hole experiment](../results/all/20261230T100316Z/17-CURVEBALL.txt)
- [Complete test summary](../results/all/20261230T100316Z/summary.md)

The mock demonstration reports that live verification is pending
because it only tests the temporary HTTP environment. Live network
verification is performed separately by `C4/live.py`.

## 12. Architectural Decision Records

- [ADR 002 – Network Intent Validation](../docs/adr/002-intent-validation.md)
- [ADR 003 – Safe Network Configuration and Live Path Verification](../docs/adr/003-live-path-control.md)
- [ADR 007 – Research MTU Policy](../docs/adr/007-research-mtu.md)

## 13. AI Assistance

ChatGPT assisted with the configuration pipeline, mock HTTP API,
live integration, MTU policy, test preparation and documentation.

The experimental results were obtained from the group's Docker
and Mininet environment.