# Teras Hub – C1 Network Intent and YANG Validation

- Component: C1 – Intent with a Schema
- Owner: Nariesya
- Status: Implemented and tested

## 1. Overview

C1 defines the desired network configuration for Teras Hub using JSON intent files and custom YANG models.

The purpose of this component is to prevent invalid network configurations from reaching the running network. Configuration files are validated before deployment to reduce configuration errors and maintain tenant isolation.

The implementation supports three tenants, overlapping IP addresses, unique VXLAN identifiers and MTU policy validation for the curveball investigation.

The design decision is documented in [ADR 002 – Network Intent Validation Using YANG](../docs/adr/002-intent-validation.md).

## 2. File Structure

| File | Description |
|---|---|
| [intent.json](intent.json) | Defines the desired network configuration |
| [teras-hub.yang](teras-hub.yang) | Defines the network validation rules |
| [validate.py](validate.py) | Validates network intent using yanglint |
| [test_c1.py](test_c1.py) | Performs automated network intent validation tests |
| [examples/duplicate-vni.json](examples/duplicate-vni.json) | Provides an intentionally invalid configuration for negative testing |
| [research-mtu.json](research-mtu.json) | Defines the desired MTU policy for all tenants |
| [teras-mtu.yang](teras-mtu.yang) | Validates the MTU policy and VXLAN overhead requirements |

## 3. Network Intent

The network uses the address block allocated to Nariesya, whose student ID ends in 2158, the lowest student ID in Group 9.

| Parameter | Value |
|---|---|
| IPv4 address block | 10.58.0.0/16 |
| IPv6 address block | fd00:2158::/32 |
| Number of tenants | 3 |
| Number of tenant hosts | 6 |

### Tenant Configuration

| Tenant | VNI | IPv4 Subnet | Edge A Host | Edge B Host |
|---|---:|---|---|---|
| Startup | 101 | 10.58.1.0/24 | startup-h1 | startup-h2 |
| Research | 102 | 10.58.1.0/24 | research-h1 | research-h2 |
| Building | 103 | 10.58.2.0/24 | cctv-h1 | door-h2 |

The Startup and Research tenants share the same IPv4 subnet but use different VXLAN Network Identifiers (VNIs) to maintain logical isolation.

The Building tenant uses a separate subnet and VNI to isolate CCTV and door access systems from the other tenants.

## 4. YANG Validation Rules

The `teras-hub.yang` model uses YANG 1.1 to enforce the following configuration requirements.

- Exactly three predefined tenants.
- Unique tenant names.
- Unique VXLAN Network Identifiers.
- Valid VNI range from 1 to 16777215.
- Correct IPv4 and IPv6 address blocks.
- Shared subnet for Startup and Research.
- Separate subnet for Building.
- Exactly two hosts per tenant.
- Correct host names and edge assignments.
- Rejection of reserved subnets used for infrastructure and testing.

The Python validator also rejects duplicate JSON fields before YANG validation.

The original JSON configuration is temporarily wrapped inside the `teras-hub:intent` container required by yanglint. This allows C1 and C2 to share the same JSON configuration format without maintaining separate configuration structures.

## 5. Requirements

The following software is required for offline validation:

- Python 3.8 or later
- yanglint
- pyang (optional, for displaying the YANG model tree)

Offline C1 validation does not require Mininet, root privileges or a running network.

## 6. Running the Validation

Run the following commands from the project root inside the Linux container.

### 6.1 Check the YANG Validator

```bash
yanglint -v
```

### 6.2 Validate the Network Intent

```bash
python3 C1/validate.py
```

Expected output:

```text
VALID: intent.json matches teras-hub.yang
```

Expected exit code: `0`

### 6.3 Reject an Invalid Configuration

```bash
python3 C1/validate.py C1/examples/duplicate-vni.json
echo $?
```

The invalid configuration assigns VNI 101 to both the Startup and Research tenants.

The YANG model rejects the configuration because it violates the VNI uniqueness constraint.

Expected exit code: `1`

### 6.4 Run Automated Validation Tests

```bash
python3 C1/test_c1.py
```

Expected result:

```text
Ran 15 tests
OK
```

### 6.5 Display the YANG Model Tree (Optional)

```bash
pyang -f tree C1/teras-hub.yang
```

## 7. Exit Codes

The following exit codes apply to standalone network intent validation using `validate.py`.

| Exit Code | Meaning |
|---|---|
| 0 | The network intent passed validation |
| 1 | The network intent was rejected |
| 2 | Validation could not be completed due to an unavailable dependency or execution error |

Invalid configurations must be corrected before deployment.

## 8. Integration with C2 and C4

The file `C1/intent.json` is the main network intent file used by the integrated project.

### 8.1 C2 Integration

The C1 validator can validate the network intent before invoking the C2 topology builder.

Run the following command from the project root to validate the intent and generate the offline network plan.

```bash
python3 C1/validate.py C1/intent.json --c2 C2/c2.py
```

To validate the intent and execute the live C2 network test:

```bash
python3 C1/validate.py C1/intent.json --c2 C2/c2.py --mode test
```

The live test requires Mininet, Open vSwitch and appropriate network privileges. No other Mininet experiment should be running.

The validator passes a temporary snapshot of the validated configuration to C2. If validation fails, the C2 entry point is not executed.

Calling C2 directly bypasses the C1 YANG validation wrapper.

### 8.2 C4 Integration

The [C4 live pipeline](../C4/live.py) imports the C1 validation function and validates the network intent before creating the Mininet topology.

The configuration pipeline follows four stages:

1. Check the network intent and observed network state.
2. Plan the required configuration changes.
3. Apply the changes through the C2 API.
4. Verify the resulting network state.

The implementation and experimental evidence are documented in [ADR 003 – Live Path Control](../docs/adr/003-live-path-control.md).

## 9. Curveball – MTU Policy Validation

The C1 implementation was extended to support MTU policy validation following the investigation of large dataset transfer failures on the backup path.

The MTU policy is defined in `research-mtu.json` and validated using `teras-mtu.yang`.

### 9.1 MTU Configuration

| Parameter | Value |
|---|---|
| Tenant scope | All three tenants |
| Minimum underlay MTU | 1400 bytes |
| Host MTU | 1350 bytes |
| IPv4 VXLAN overhead | 50 bytes |
| Supported host MTU range | 1280–1450 bytes |
| Supported minimum underlay MTU range | 1330–9000 bytes |

Although the intent file is named `research-mtu.json`, the policy applies to all six tenant hosts because all three tenants share the same underlay network.

### 9.2 MTU Validation Rule

The YANG model enforces the following condition:

```yang
must "host-mtu + 50 <= min-underlay"
```

The 50-byte allowance accounts for IPv4 VXLAN encapsulation overhead.

```text
Maximum safe host MTU = Underlay MTU - VXLAN overhead
                      = 1400 - 50
                      = 1350 bytes
```

### 9.3 Validate the MTU Policy

Run the following command from the project root.

```bash
yanglint -t config C1/teras-mtu.yang C1/research-mtu.json
echo $?
```

Expected exit code: `0`

The [C4 MTU pipeline](../C4/mtu_pipeline.py) validates the policy before applying changes through the C2 MTU API.

The initial C2 network deployment retains the original host MTU of 1450 bytes. The corrected MTU policy is applied explicitly through the C4 pipeline.

Further details are available in:

- [ADR 007 – Research MTU Decision](../docs/adr/007-research-mtu.md)
- [Curveball README](../Curveball/README.md)
- [Curveball Investigation Report](../Curveball/REPORT.md)

## 10. Experimental Results

The following results were obtained during the integrated network testing conducted on 30 December 2026.

| Test | Result | Status |
|---|---|---|
| Valid network intent | Exit code 0 | PASS |
| Duplicate VNI rejection | Exit code 1 | PASS |
| Automated C1 validation tests | 15/15 passed | PASS |
| C1 automated test execution time | 0.313 seconds | Recorded |
| Integrated project test suite | 17/17 passed | PASS |

The automated tests confirmed that invalid network configurations are rejected before the simulated C2 entry point is executed.

### Supporting Evidence

- [Valid network intent](../results/all/20261230T100316Z/01-C1.txt)
- [Duplicate VNI rejection](../results/all/20261230T100316Z/02-C1.txt)
- [Automated validation tests](../results/all/20261230T100316Z/03-C1.txt)
- [Live C4 integration](../results/all/20261230T100316Z/11-C4.txt)
- [Full integrated test summary](../results/all/20261230T100316Z/summary.md)

## 11. Limitations and Future Improvements

The current YANG model supports three predefined tenants and fixed host assignments. Adding new tenants or changing the address allocation would require updates to the schema, topology implementation and automated tests.

YANG validation verifies the declared configuration but cannot independently confirm the actual running network state. Runtime verification is performed through C4.

The MTU validation rule assumes 50 bytes of IPv4 VXLAN encapsulation overhead. Introducing additional encapsulation, such as IPsec or IPv6 VXLAN, would require the overhead calculation to be revised.

Future improvements could include dynamic tenant provisioning and integration of MTU policy enforcement into the initial network deployment.

## 12. AI Assistance

ChatGPT assisted with drafting the YANG models, Python validation wrapper, automated tests, documentation and decision records.

Claude assisted with reviewing project components and extending the curveball implementation to support all tenants.

The experimental results were obtained from the group's Docker and Mininet environment.