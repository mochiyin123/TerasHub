# ADR 003 – Safe Network Configuration and Live Path Verification

- Component: C4 – Safe Change Pipeline
- Status: Implemented and tested
- Owner: Nariesya

## 1. Context

Teras Hub requires a reliable mechanism to switch traffic between Core 1 and Core 2 without disrupting tenant connectivity or isolation.

A manual configuration change may affect only one edge, resulting in inconsistent routing between Edge A and Edge B. Relying only on previously stored network information may cause configuration changes to remain undetected.

The configuration pipeline must therefore identify the actual network state, apply changes through an API and verify the resulting configuration.

## 2. Options Considered

### Option A – Cached Network State

Use the active core information stored by the Mininet lab to determine whether a configuration change is required.

This approach is simple and requires fewer network queries. However, manual route changes may leave the cached information unchanged, preventing configuration drift from being detected.

### Option B – Live Network State Verification

Read the installed routes and VXLAN identifiers at both edges before applying configuration changes.

The observed network state is compared against the validated network intent. The C2 Python API is called only when a recognised configuration difference requires correction.

This approach introduces additional network queries but provides more reliable configuration verification and drift detection.

## 3. Decision and Evidence

Option B was selected because it allows the pipeline to identify configuration differences directly from the running network while reducing unnecessary configuration changes.

The implementation uses the following files:

- [live.py](../../C4/live.py) – Implements the live configuration pipeline.
- [primary.json](../../C4/primary.json) – Defines the preferred Core 1 path.
- [backup.json](../../C4/backup.json) – Defines the alternative Core 2 path.
- [teras-path.yang](../../C4/teras-path.yang) – Validates the selected path.
- [network_api.py](../../C2/network_api.py) – Provides the network configuration API.
- [test_vxlan.py](../../C4/test_vxlan.py) – Performs automated VXLAN verification tests.

### Configuration Pipeline

| Stage | Implementation |
|---|---|
| Check | Validate the network and path intent, read the installed routes and verify VXLAN identifiers at both edges |
| Plan | Compare the observed network state against the desired configuration and identify the required changes |
| Apply | Confirm target path health, recheck the current state and apply the required changes through the C2 API |
| Verify | Confirm both edge routes, VXLAN identifiers, tenant connectivity and isolation |

### Experimental Results

The following results were recorded during the live Mininet experiment conducted on 30 December 2026.

| Test | Result | Status |
|---|---|---|
| Initial Core 1 configuration | Zero path writes | PASS |
| Switch from Core 1 to Core 2 | One path API call | PASS |
| Repeat Core 2 configuration | Zero path writes | PASS |
| Manual configuration drift | Edge A drift detected | PASS |
| Configuration drift repair | One path API call | PASS |
| Return to Core 1 | One path API call | PASS |
| Connectivity verification | 6/6 checks per round | PASS |
| Isolation verification | 30/30 directed probes per round | PASS |
| VXLAN regression tests | 5/5 tests passed | PASS |

### Idempotency and Configuration Drift Detection

When Core 2 was requested for the second time, both edges were already using the intended path. The pipeline produced an empty configuration plan and performed zero additional path writes, demonstrating idempotency.

Configuration drift was introduced by deliberately changing Edge A back to Core 1 while Edge B remained on Core 2. The cached network state still indicated that Core 2 was active.

The pipeline detected the following difference:

```text
DRIFT since last verified core2 {'edge-a': 'core1', 'edge-b': 'core2'}
PLAN ['edge-a core1 -> core2']
APPLY one path API call
```
The C2 API restored the intended configuration, and subsequent verification confirmed that both edges were using Core 2. All six connectivity checks and 30 directed isolation checks passed.

### Error Handling

An earlier live experiment stopped because the VXLAN interface information contained invalid JSON.

The implementation was improved to retrieve fresh interface information using `ip -d link show type vxlan` when JSON decoding fails.

The pipeline also supports repairing missing edge routes through the C2 API. Ambiguous routes, unexpected gateways and mismatched VXLAN identifiers stop the operation for further investigation.

### Supporting Evidence

- [Live Mininet pipeline results](../../results/all/20261230T100316Z/11-C4.txt)
- [VXLAN regression tests](../../results/all/20261230T100316Z/05-C4.txt)
- [Mock API demonstration](../../results/all/20261230T100316Z/06-C4.txt)
- [Initial VXLAN JSON parsing failure](../../results/c4-live-20261217T184025Z.txt)
- [Earlier successful live experiment](../../results/c4-live-20261217T184306Z.txt)

## 4. Consequences and Trade-offs

### Advantages

- Detects configuration drift at both network edges.
- Prevents unnecessary configuration writes.
- Ensures corrective configuration changes are applied through an API.
- Verifies tenant connectivity and isolation after configuration changes.
- Supports integration with the C5 automatic recovery mechanism.

### Limitations

- Live network queries and connectivity tests increase execution time.
- Text-based VXLAN parsing depends on the output format of the installed networking tools.
- The C2 path API updates both edges even when only one edge has experienced configuration drift.
- A concurrent configuration change may occur between the final state check and the API write.
- The path selection pipeline does not provide automatic rollback for failed route changes.

The current implementation should be reconsidered if Teras Hub requires multiple concurrent network operators, transactional configuration changes or dynamic VXLAN provisioning.

The MTU configuration extension introduced for the curveball is documented separately in [ADR 007](007-research-mtu.md).
